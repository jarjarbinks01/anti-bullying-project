"""One verified portable checkpoint of main data, reviews and required assets."""
from __future__ import annotations

import functools
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
import zlib
from pathlib import Path

from .common import PipelineError, atomic_json, dumps, file_hash, secure_directory, utcnow


def _gzip(source, target, *, level=9):
    from .artifacts import write_gzip
    with Path(source).open('rb') as origin:
        return write_gzip(iter(lambda: origin.read(1024*1024), b''), Path(target), level=level)


def _safe_relative(name):
    path=Path(name)
    if path.is_absolute() or '..' in path.parts or not path.parts:raise PipelineError('Unsafe checkpoint asset path')
    return path


def _unpack(archive,target,expected):
    h=hashlib.sha256();secure_directory(Path(target).parent)
    try:
        with gzip.open(archive,'rb') as origin,Path(target).open('xb') as output:
            Path(target).chmod(0o600)
            for chunk in iter(lambda:origin.read(1024*1024),b''):h.update(chunk);output.write(chunk)
    except (OSError,EOFError,zlib.error) as error:raise PipelineError('Checkpoint archive is corrupt or cannot be restored') from error
    if h.hexdigest()!=expected:raise PipelineError('Checkpoint restored content checksum mismatch')


def checkpoint_manifest(folder):
    folder=Path(folder)
    manifest=json.loads((folder/'manifest.json').read_text())
    expected=json.loads((folder/'manifest.sha256.json').read_text())['manifest.json']
    if file_hash(folder/'manifest.json')!=expected or manifest.get('format_version')!=1:
        raise PipelineError('Checkpoint manifest checksum or version mismatch')
    return manifest


def restore_checkpoint(folder,destination,verify_only=False):
    folder=Path(folder);destination=Path(destination)
    if destination.exists():raise PipelineError('Checkpoint restore destination must be new')
    manifest=checkpoint_manifest(folder);secure_directory(destination)
    try:
        for name,entry in manifest['files'].items():
            relative=_safe_relative(name);source=folder/relative
            if source.is_symlink() or file_hash(source)!=entry['sha256']:raise PipelineError('Checkpoint file checksum mismatch')
            target=destination/_safe_relative(entry.get('restore_path',name))
            if entry.get('gzip'):_unpack(source,target,entry['uncompressed_sha256'])
            else:
                secure_directory(target.parent);shutil.copy2(source,target);target.chmod(0o600)
        sqlite_paths=[destination/name for name in ['study2.sqlite','review.sqlite']]
        for name in manifest['files']:
            if not name.startswith('dependencies/'):continue
            entry=manifest['files'][name]
            path=destination/_safe_relative(entry.get('restore_path',name))
            with path.open('rb') as stream:
                if stream.read(16)==b'SQLite format 3\0':sqlite_paths.append(path)
        for p in sqlite_paths:
            if not p.exists():continue
            db=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
            try:
                if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchall():
                    raise PipelineError('Restored checkpoint database integrity failed')
            finally:db.close()
        config=json.loads((destination/'checkpoint_config.json').read_text())
        config.update(state_dir=str(destination),release_dir=str(destination/'releases'),
                      mapping_dir=str(destination/'code/mappings'),project_root=str(destination/'source_project'),
                      inbox_dir=str(destination/'inbox'))
        bindings=manifest.get('recovery_bindings')
        if bindings:
            environment={name:str(destination/_safe_relative(relative)) if relative!='.' else str(destination)
                         for name,relative in bindings['environment'].items()}
            atomic_json(destination/'recovery_environment.json',environment)
            config['runtime_environment']={**config.get('runtime_environment',{}),**environment}
            relocated=[]
            for item in bindings.get('external_dependencies',[]):
                relocated.append({**item,'path':str(destination/_safe_relative(item['restore_path']))})
            config['recovery_policy']={**config.get('recovery_policy',{}),'required_assets':relocated}
            atomic_json(destination/'recovery_paths.json',{
                source:str(destination/_safe_relative(relative)) for source,relative in bindings['source_to_restore'].items()})
        if config.get('runtime_environment'):
            from .lean_recovery import ENVIRONMENT_PATHS
            for name,value in config['runtime_environment'].items():
                if name in ENVIRONMENT_PATHS and value and (not bindings or name not in bindings['environment']):
                    raise PipelineError('Checkpoint runtime dependency has no recovery binding: '+name)
        if config.get('compatibility') is not None:
            profile=destination/'dependencies/compatibility/trust.json'
            if not profile.is_file() or file_hash(profile)!=config['compatibility'].get('profile_sha256'):
                raise PipelineError('Restored compatibility profile checksum mismatch')
            config['compatibility']={**config['compatibility'],'profile_path':str(profile)}
        atomic_json(destination/'config.restored.json',config)
        if manifest.get('release_id'):
            new_path=destination/'releases'/manifest['release_id']
            if not (new_path/'backup.sqlite').exists() and not (new_path/'backup.sqlite.gz').exists():
                atomic_json(new_path/'backup.retention.json',{'full_restore_available':False,
                            'checkpoint_id':manifest['checkpoint_id'],'reason':'Portable complete checkpoint replaces release DB copy'})
            atomic_json(destination/'release_locations.json',{manifest['release_id']:str(new_path)})
            secure_directory(destination/'releases')
            atomic_json(destination/'releases/CURRENT.json',{'release_id':manifest['release_id'],'path':str(new_path)})
        from .lean_recovery import compact_archives
        tracking = None
        if compact_archives(config):
            from .dyad_operator import _verify_compact_restore
            # A consistently re-sealed archive can still omit an entire database.
            # Source hashes describe the live files. SQLite backup headers may
            # differ, so compare membership here and verify image bytes below.
            sources = manifest.get('source_hashes')
            archived = {n.removesuffix('.gz') for n in manifest['files']
                        if '/' not in n and n.endswith('.sqlite.gz')}
            restored = {p.name for p in destination.glob('*.sqlite')}
            if (not isinstance(sources, dict)
                    or set(sources) not in ({'study2.sqlite'}, {'study2.sqlite', 'review.sqlite'})
                    or set(sources) != archived or archived != restored):
                raise PipelineError('Compact checkpoint database inventory mismatch')
            tracking = _verify_compact_restore(destination, manifest['files'])
        elif (destination/'recovered_tracking/manifest.json').exists():
            from .dyad_operator import verify_bundle
            tracking, _ = verify_bundle(destination/'recovered_tracking')
        if tracking is not None:
            atomic_json(destination/'DYAD_LEDGER.json',{'bundle':str(destination/'recovered_tracking'),'hash':tracking['tracking_hash']})
        return {'restored_state':str(destination),'checkpoint_id':manifest['checkpoint_id'],
                'requires_config_and_source_check':True,'verified':True}
    except BaseException:
        shutil.rmtree(destination,ignore_errors=True);raise


def _add_asset(folder,manifest,source,relative,object_root=None):
    source=Path(source);relative=_safe_relative(relative);target=folder/relative
    if source.is_symlink() or not source.is_file():raise PipelineError('Checkpoint asset must be a regular file')
    original=file_hash(source)
    if object_root is not None:
        from .artifacts import freeze_file
        freeze_file(source,target,root=object_root)
    else:
        secure_directory(target.parent);shutil.copy2(source,target);target.chmod(0o600)
    if file_hash(target)!=original or file_hash(source)!=original:raise PipelineError('Checkpoint asset changed while being captured')
    manifest['files'][str(relative)]={'sha256':original,'restore_path':str(relative)}


def _reuse_asset(source, target):
    """Reuse immutable bytes without chmod changing a historical source inode."""
    if source.stat().st_mode & 0o777 == 0o600:
        from .artifacts import copy_object
        copy_object(source, target)
    else:
        secure_directory(target.parent)
        shutil.copy2(source, target)
        target.chmod(0o600)


def _asset_inventory(cfg,main):
    """Use the same complete source inventory for freshness and capture."""
    from .store import current
    state=Path(cfg['state_dir']);release=current(main)
    code=Path(__file__).parent.parent;assets={}
    for p in (code/'study2').rglob('*'):
        if p.is_file() and p.suffix in {'.py','.js','.mjs','.css'}:
            assets[str(Path('code/study2')/p.relative_to(code/'study2'))]=p
    for name in ['dashboard.py','local_update_entry.py','requirements.lock.txt','pyproject.toml']:
        if (code/name).is_file():assets['code/'+name]=code/name
    if (code/'study2/assets/review_template.xlsx').is_file():
        assets['code/study2/assets/review_template.xlsx']=code/'study2/assets/review_template.xlsx'
    for p in Path(cfg.get('mapping_dir',code/'mappings')).glob('*.py'):assets['code/mappings/'+p.name]=p
    for name in ['school_dictionary.xlsx','review_rule_compatibility.json']:
        if (state/name).is_file():assets[name]=state/name
    from .adapters import source_root
    if cfg.get('project_root'):
        for entry in cfg.get('sources',[]):
            sources=list(source_root(cfg).glob(entry['pattern']))
            if not sources:raise PipelineError('Checkpoint source asset is missing')
            for p in sources:
                assets[str(Path('source_project')/cfg.get('source_folder','1.1_raw_file')/p.name)]=p
    if release and (Path(release['path'])/'checksums.json').is_file():
        release_path=Path(release['path'])
        for p in release_path.rglob('*'):
            # Recovery regenerates this checkpoint-relative retention marker.
            # Including its old checkpoint path would invalidate every reuse.
            if p.is_file() and not p.is_symlink() and p.name not in {'backup.sqlite','backup.sqlite.gz','backup.retention.json'}:
                relative=Path('releases')/release['release_id']/p.relative_to(release_path)
                assets[str(relative)]=p
    compatibility=cfg.get('compatibility')
    if compatibility is not None:
        if not isinstance(compatibility,dict) or set(compatibility)!={'profile_path','profile_sha256'}:
            raise PipelineError('Checkpoint compatibility requires a pinned local profile')
        profile=Path(compatibility['profile_path'])
        if (not profile.is_absolute() or any(p.is_symlink() for p in (profile,*profile.parents))
            or not profile.is_file() or file_hash(profile)!=compatibility['profile_sha256']):
            raise PipelineError('Checkpoint compatibility profile checksum or path mismatch')
        assets['dependencies/compatibility/trust.json']=profile
    from .lean_recovery import enabled, recovery_assets
    if enabled(cfg):
        for name,p in recovery_assets(cfg).items():
            if name in assets and assets[name]!=p:raise PipelineError('Recovery asset destination collision')
            assets[name]=p
    return release,dict(sorted(assets.items()))


def reuse_tracking(source, archive, saved, logical):
    """Only share authenticated immutable gzip bytes, never a live file."""
    from .artifacts import logical_hash
    if source.is_symlink() or saved.get('tracking_logical_sha256') != logical:
        raise PipelineError('Tracking archive binding changed')
    _reuse_asset(source, archive)
    if (archive.is_symlink() or file_hash(archive) != saved['files'][archive.name]
            or logical_hash(archive.with_suffix('')) != logical):
        raise PipelineError('Tracking archive differs from the frozen database')


def _capture_tracking(main, archive, cfg, saved, detached):
    """Use an immutable bundle only if it encodes this exact transaction."""
    from .dyad_operator import tracking_digests, tracking_archive
    from .lean_recovery import compact_archives
    if not compact_archives(cfg):
        return tracking_archive(main, archive, level=9)
    if not detached and saved and 'tracking.json.gz' in saved['files']:
        revision, logical = tracking_digests(main)
        if revision == saved['tracking_hash']:
            pointer = json.loads((Path(cfg['state_dir'])/'DYAD_LEDGER.json').read_text())
            if pointer['hash'] != saved['tracking_hash']:
                raise PipelineError('Tracking archive binding changed')
            reuse_tracking(Path(pointer['bundle'])/'tracking.json.gz', archive, saved, logical)
            return revision, logical
    # A valid older ledger can lag new administrative history.
    return tracking_archive(main, archive)


def _capture_assets(folder,manifest,cfg,main,assets,asset_hashes,previous=None,old_manifest=None,*,detached=False,saved_ledger=None):
    from .store import current
    release=current(main)
    if release and (Path(release['path'])/'checksums.json').is_file():
        from .artifacts import logical_hash
        release_path=Path(release['path'])
        for name,h in json.loads((release_path/'checksums.json').read_text()).items():
            if logical_hash(release_path/name)!=h:raise PipelineError('Checkpoint source release failed verification')
    atomic_json(folder/'checkpoint_config.json',cfg)
    manifest['files']['checkpoint_config.json']={'sha256':file_hash(folder/'checkpoint_config.json')}
    from .lean_recovery import enabled, recovery_bindings
    lean=enabled(cfg)
    object_root=Path(cfg['state_dir'])/'artifact_objects' if lean and not detached else None
    if lean or cfg.get('runtime_environment'):
        from .lean_recovery import ENVIRONMENT_PATHS
        bindings=recovery_bindings(cfg,assets) if lean else {
            'environment':{},'source_to_restore':{str(Path(p).resolve()):name for name,p in assets.items()},
            'external_dependencies':[]}
        configured=cfg.get('runtime_environment',{})
        if not isinstance(configured,dict) or not set(configured).issubset(ENVIRONMENT_PATHS):
            raise PipelineError('Checkpoint runtime environment contains unsupported names')
        for name,value in configured.items():
            if not isinstance(value,str):raise PipelineError('Checkpoint runtime environment requires string paths')
            value=os.environ.get(name,value)
            if not value:continue
            source=Path(value).expanduser().resolve()
            if name=='STUDY2_REVIEW_STATE_DIR':
                if source!=Path(cfg['state_dir']).resolve():
                    raise PipelineError('Checkpoint runtime environment uses a different state')
                bindings['environment'][name]='.'
            else:
                relative=bindings['source_to_restore'].get(str(source))
                if relative is None:raise PipelineError('Checkpoint runtime dependency is not captured: '+name)
                bindings['environment'][name]=relative
        manifest['recovery_bindings']=bindings
    for name,p in assets.items():
        relative=Path(name)
        archive_name=name+'.gz' if relative.parts[0]=='releases' and p.suffix=='.jsonl' else name
        old_entry=old_manifest.get('files',{}).get(archive_name) if lean and old_manifest else None
        if old_entry and old_manifest.get('input_assets',{}).get(name)==asset_hashes[name]:
            _reuse_asset(previous/archive_name,folder/archive_name)
            manifest['files'][archive_name]=dict(old_entry)
            continue
        if relative.parts[0]=='releases' and p.suffix=='.jsonl':
            target=folder/relative.with_name(relative.name+'.gz');secure_directory(target.parent)
            h=_gzip(p,target);manifest['files'][str(target.relative_to(folder))]={
                'sha256':file_hash(target),'gzip':True,'uncompressed_sha256':h,'restore_path':name}
        else:
            _add_asset(folder,manifest,p,relative,object_root)
            h=manifest['files'][name]['sha256']
        if h!=asset_hashes[name]:raise PipelineError('Checkpoint asset changed after freshness check')
    # Administrative overlay is rebuilt from the same frozen main snapshot.
    present=main.execute("SELECT 1 FROM sqlite_master WHERE name='dyad_registry'").fetchone()
    if present and not detached and lean and old_manifest and old_manifest['source_hashes'].get('study2.sqlite')==manifest['source_hashes'].get('study2.sqlite') and all('recovered_tracking/'+n in old_manifest['files'] for n in ('tracking.json.gz','manifest.json')):
        for name in ('tracking.json.gz','manifest.json'):
            relative='recovered_tracking/'+name
            _reuse_asset(previous/relative,folder/relative)
            manifest['files'][relative]=dict(old_manifest['files'][relative])
    elif present:
        from .dyads import SCHEMA_VERSION
        secure_directory(folder/'recovered_tracking')
        archive = folder/'recovered_tracking/tracking.json.gz'
        revision, logical = _capture_tracking(main, archive, cfg, saved_ledger, detached)
        atomic_json(folder/'recovered_tracking/manifest.json',{'schema_version':SCHEMA_VERSION,'tracking_hash':revision,
                    'files':{'tracking.json.gz':file_hash(archive)},'tracking_logical_sha256':logical})
        for name in ['tracking.json.gz','manifest.json']:
            manifest['files']['recovered_tracking/'+name]={'sha256':file_hash(folder/'recovered_tracking'/name)}

    # A single-master ledger carries its review snapshot inside the same
    # checkpoint. The second pathname shares the existing immutable gzip bytes.
    # Atomic manifest replacement must not mutate a reused prior hardlink.
    from .lean_recovery import single_master
    if present:
        tracking_path = folder/'recovered_tracking/manifest.json'
        tracking = json.loads(tracking_path.read_text())
        if single_master(cfg) and 'review.sqlite.gz' in manifest['files']:
            review = manifest['files']['review.sqlite.gz']
            relative = 'recovered_tracking/review.sqlite.gz'
            _reuse_asset(folder/'review.sqlite.gz', folder/relative)
            tracking['files']['review.sqlite.gz'] = review['sha256']
            tracking['review_logical_sha256'] = review['uncompressed_sha256']
            manifest['files'][relative] = {'sha256': review['sha256']}
        else:
            # Opting out can reuse tracking from a single master. Its review
            # alias was not copied, so do not leave a dangling manifest entry.
            tracking['files'].pop('review.sqlite.gz', None)
            tracking.pop('review_logical_sha256', None)
        atomic_json(tracking_path, tracking)
        manifest['files']['recovered_tracking/manifest.json'] = {'sha256': file_hash(tracking_path)}


def save_checkpoint(cfg,reason='operator',force=False,config_override=None,*,destination=None):
    """Build and prove a checkpoint; destination prepares it without activation."""
    from .store import writer_lock
    from .owned_locks import exclusive
    from .storage import records_v2
    state=Path(cfg['state_dir'])
    detached=destination is not None
    if detached:
        destination=Path(destination).absolute()
        if (destination.exists() or destination.resolve().is_relative_to(state.resolve())
            or any(p.is_symlink() for p in (destination,*destination.parents))):
            raise PipelineError('Detached checkpoint destination must be new and outside live state')
    root=destination.parent if detached else state/'checkpoints';secure_directory(root)
    pointer=state/'CURRENT_CHECKPOINT.json'
    with exclusive(state/'writer.lock') if detached else writer_lock(state):
        if detached:
            # Do not let a read-only capture repair an interrupted live switch.
            transition=state/'COORDINATED_UPDATE.json'
            if transition.exists() and json.loads(transition.read_text()).get('status') in {'draining','pending'}:
                raise PipelineError('Detached checkpoint requires coordinated transition recovery to finish first')
            activation=state/'STORAGE_ACTIVATION.json'
            if activation.exists() and json.loads(activation.read_text()).get('status')=='applying':
                raise PipelineError('Detached checkpoint requires activation recovery to finish first')
        sources={};connections=[]
        try:
            for name in ['study2.sqlite','review.sqlite']:
                p=state/name
                if not p.is_file():continue
                db=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
                connections.append(db)
                db.execute('BEGIN');db.execute('SELECT count(*) FROM sqlite_master').fetchone()
                # Reuse is keyed by main-file bytes, not WAL contents. The held
                # DELETE-mode read transaction keeps those bytes stable through
                # hashing and backup; never change the live journal mode here.
                mode=db.execute('PRAGMA journal_mode').fetchone()[0].lower()
                if mode!='delete':
                    raise PipelineError('Checkpoint requires DELETE journal mode: '+name+' uses '+mode.upper())
                sources[name]=db
            if not force and not records_v2(sources['study2.sqlite']):return {'legacy_storage':True}
            old=json.loads(pointer.read_text()) if pointer.exists() else None
            previous=Path(old['path']) if old else None
            old_manifest=checkpoint_manifest(previous) if previous else None
            from .lean_recovery import single_master, compact_archives
            saved_ledger = None
            if single_master(cfg):
                # Never let a checkpoint of stale/corruptly restored main data
                # replace the ledger that proves missing administrative work.
                # This also covers reuse and failed-operation checkpoints.
                from .dyad_operator import recovery_check, verify_bundle, _require_tracking_history, _review_snapshot_hash, _require_review_history
                live_review = sources.get('review.sqlite')
                saved_ledger = recovery_check(sources['study2.sqlite'], cfg, current_review=live_review)
                # The master can be newer than a deferred or restored ledger.
                # Reuse the same history validator; equal authenticated tracking
                # revisions need no second bundle verification.
                prior_tracking = old_manifest['files'].get('recovered_tracking/manifest.json') if old_manifest else None
                if prior_tracking:
                    tracking_path = previous/'recovered_tracking/manifest.json'
                    if file_hash(tracking_path) != prior_tracking['sha256']:
                        raise PipelineError('Previous checkpoint tracking manifest checksum mismatch')
                    tracking = json.loads(tracking_path.read_text())
                    if not saved_ledger or tracking['tracking_hash'] != saved_ledger['tracking_hash']:
                        _, data = verify_bundle(tracking_path.parent)
                        _require_tracking_history(sources['study2.sqlite'], data)
                        del data  # Release the previous ledger before building and proving its successor.
                # An absent workspace is loss, not an intentional empty review.
                # Either prior owner can prove that review recovery is required.
                if 'review.sqlite' not in sources and any(
                    {'review.sqlite', 'review.sqlite.gz'} & set(saved.get('files', {}))
                    for saved in (saved_ledger, old_manifest) if saved
                ):
                    raise PipelineError('Current review workspace is missing; restore it before replacing the recovery master')
                # A deferred/older ledger may not contain the master's latest
                # review events. Compare distinct snapshots once, before reuse.
                prior_review = old_manifest['files'].get('review.sqlite.gz') if old_manifest else None
                if live_review is not None and prior_review and (
                    not saved_ledger or _review_snapshot_hash(saved_ledger) != prior_review['uncompressed_sha256']
                ):
                    from .store import backup_path
                    with backup_path(previous/'review.sqlite', prior_review['uncompressed_sha256']) as saved:
                        review = sqlite3.connect(saved.resolve().as_uri()+'?mode=ro', uri=True)
                        try:
                            _require_review_history(review, live_review)
                        finally:
                            review.close()
            source_hashes={name:file_hash(state/name) for name in sources}
            from .common import digest
            from .store import current
            release=current(sources['study2.sqlite'])
            if release:
                from .publication_baseline import ensure_baseline, read_baseline
                if detached:
                    if not (Path(release['path'])/'checksums.json').is_file():
                        raise PipelineError('Detached checkpoint requires published release checksums')
                    if read_baseline(release['path'],release['release_id']) is None:
                        raise PipelineError('Detached checkpoint requires an existing valid publication baseline')
                elif (Path(release['path'])/'checksums.json').is_file():
                    ensure_baseline(release['path'],release['release_id'])
            release,assets=_asset_inventory(cfg,sources['study2.sqlite'])
            asset_hashes={name:file_hash(p) for name,p in assets.items()}
            settings={'config':config_override or cfg,'assets':asset_hashes}
            input_revision=digest(settings)
            if old:
                if any((previous/_safe_relative(name)).is_symlink() or not (previous/_safe_relative(name)).is_file() or file_hash(previous/_safe_relative(name))!=entry['sha256']
                       for name,entry in old_manifest['files'].items()):old_manifest=None
                if not detached and old_manifest and old_manifest['source_hashes']==source_hashes and old_manifest.get('input_revision')==input_revision:
                    _finish_retention(cfg,previous)
                    (state/'CHECKPOINT_PENDING.json').unlink(missing_ok=True)
                    return {'unchanged':True,'checkpoint_id':old_manifest['checkpoint_id'],'path':str(previous)}
            cid='CHECKPOINT_'+uuid.uuid4().hex;temporary=root/('.building_'+cid);secure_directory(temporary)
            manifest={'format_version':1,'checkpoint_id':cid,'created_at':utcnow(),'reason':reason,
                      'source_hashes':source_hashes,'input_revision':input_revision,'input_assets':asset_hashes,
                      'release_id':release['release_id'] if release else None,'files':{}}
            try:
                for name,source in sources.items():
                    previous_entry=old_manifest['files'].get(name+'.gz') if old_manifest else None
                    if previous_entry and old_manifest['source_hashes'].get(name)==source_hashes[name]:
                        saved=previous/(name+'.gz')
                        if file_hash(saved)!=previous_entry['sha256']:raise PipelineError('Previous checkpoint archive checksum mismatch')
                        _reuse_asset(saved,temporary/(name+'.gz'))
                        manifest['files'][name+'.gz']=dict(previous_entry)
                        continue
                    plain=temporary/name;target=sqlite3.connect(plain);source.backup(target);target.close();plain.chmod(0o600)
                    archive = temporary/(name+'.gz')
                    h = _gzip(plain, archive, level=5) if compact_archives(cfg) else _gzip(plain, archive)
                    plain.unlink()
                    manifest['files'][archive.name]={'sha256':file_hash(archive),'gzip':True,
                                'uncompressed_sha256':h,'restore_path':name}
                _capture_assets(temporary,manifest,cfg,sources['study2.sqlite'],assets,asset_hashes,previous,old_manifest,detached=detached,saved_ledger=saved_ledger)
                _,current_assets=_asset_inventory(cfg,sources['study2.sqlite'])
                if {name:file_hash(p) for name,p in current_assets.items()}!=asset_hashes:
                    raise PipelineError('Checkpoint asset inventory changed during capture')
                if config_override:
                    atomic_json(temporary/'checkpoint_config.json',config_override)
                    manifest['files']['checkpoint_config.json']['sha256']=file_hash(temporary/'checkpoint_config.json')
                from .lean_recovery import enabled, single_master
                if enabled(cfg) and old_manifest:
                    key = 'supersedes_checkpoint' if single_master(cfg) else 'previous_verified_checkpoint'
                    manifest[key]={'path':str(previous),'checkpoint_id':old_manifest['checkpoint_id'],
                        'manifest_sha256':file_hash(previous/'manifest.json')}
                atomic_json(temporary/'manifest.json',manifest)
                atomic_json(temporary/'manifest.sha256.json',{'manifest.json':file_hash(temporary/'manifest.json')})
                with tempfile.TemporaryDirectory(prefix='study2-checkpoint-proof-') as temp:
                    restore_checkpoint(temporary,Path(temp)/'restored',verify_only=True)
                final=destination if detached else root/cid
                if final.exists():raise PipelineError('Checkpoint destination already exists')
                os.replace(temporary,final)
                if detached:
                    return {'checkpoint_id':cid,'path':str(final),'verified_recovery':True,'detached':True}
                atomic_json(pointer,{'checkpoint_id':cid,'path':str(final),'manifest_sha256':file_hash(final/'manifest.json')})
                _finish_retention(cfg,final)
                (state/'CHECKPOINT_PENDING.json').unlink(missing_ok=True)
                return {'checkpoint_id':cid,'path':str(final),'verified_recovery':True}
            except BaseException:
                shutil.rmtree(temporary,ignore_errors=True);raise
        finally:
            for db in connections:db.close()


def _finish_retention(cfg,final):
    """Promote the ledger before pruning; retry unfinished cleanup on reuse."""
    from .lean_recovery import enabled, retention_plan, single_master
    if enabled(cfg):
        manifest=checkpoint_manifest(final)
        previous=manifest.get('previous_verified_checkpoint',{}).get('path')
        state = Path(cfg['state_dir'])
        tracking = Path(final)/'recovered_tracking/manifest.json'
        # A completed publication journal still owns its exact backup tuple.
        # Wait for native retirement; a later unchanged save can finish this.
        if single_master(cfg) and tracking.is_file() and not (state/'COORDINATED_UPDATE.json').exists():
            saved=json.loads(tracking.read_text())
            ledger={'bundle':str(tracking.parent),'hash':saved['tracking_hash']}
            pointer=state/'DYAD_LEDGER.json'
            if not pointer.is_file() or json.loads(pointer.read_text())!=ledger:
                atomic_json(pointer,ledger)
        atomic_json(state/'CHECKPOINT_RETENTION_PLAN.json',retention_plan(cfg,final,previous))
        return
    if not cfg.get('checkpoint_policy',{}).get('latest_complete_only'):
        return
    state=Path(cfg['state_dir']);final=Path(final)
    tracking=final/'recovered_tracking/manifest.json'
    pointer=state/'DYAD_LEDGER.json'
    if cfg.get('checkpoint_policy',{}).get('latest_complete_only') and tracking.is_file():
        saved=json.loads(tracking.read_text())
        ledger={'bundle':str(tracking.parent),'hash':saved['tracking_hash']}
        if not pointer.is_file() or json.loads(pointer.read_text())!=ledger:atomic_json(pointer,ledger)
    _prune_full_copies(cfg,final)
    # Legacy bundle pointers retain their original contract when the policy
    # is disabled. Keep any checkpoint they still reference across a change
    # of policy; never delete a ledger's recovery directory.
    bundle=Path(json.loads(pointer.read_text())['bundle']).resolve() if pointer.is_file() else None
    for p in (state/'checkpoints').glob('CHECKPOINT_*'):
        if p!=final and p.is_dir() and not p.is_symlink() and not (bundle and bundle.is_relative_to(p.resolve())):
            shutil.rmtree(p)


def _prune_full_copies(cfg,final):
    state=Path(cfg['state_dir']);final=Path(final)
    # Scientific outputs and baseline manifests stay in place;
    # the complete current checkpoint replaces release DB copies.
    release_root=Path(cfg.get('release_dir',state/'releases'))
    legacy_backups=release_root.glob('**/backup.sqlite*') if cfg.get('checkpoint_policy',{}).get('latest_complete_only') else []
    for p in legacy_backups:
        if p.name not in {'backup.sqlite','backup.sqlite.gz'} or p.is_symlink():continue
        atomic_json(p.parent/'backup.retention.json',{'full_restore_available':False,
                    'checkpoint':str(final),'reason':'Latest verified complete checkpoint only'})
        p.unlink()
    if cfg.get('checkpoint_policy',{}).get('latest_complete_only'):
        # These are full review recovery copies, not review rows
        # or administrative tracking histories. The portable pair
        # includes all newer answers and administrative events.
        pruned_snapshots=set()
        for directory,pattern in [('review_backups','*.sqlite'),('dyad_backups','*/review.sqlite')]:
            for p in (state/directory).glob(pattern):
                if not p.is_file() or p.is_symlink():continue
                atomic_json(p.with_name(p.name+'.retention.json'),{'full_restore_available':False,
                            'checkpoint':str(final),'reason':'Latest verified complete checkpoint only'})
                sidecar=p.with_suffix('.sha256.json')
                if sidecar.is_file():pruned_snapshots.add(json.loads(sidecar.read_text())['snapshot_sha256'])
                p.unlink();sidecar.unlink(missing_ok=True)
        # A tracking manifest still proves its original small
        # history after its optional review copy was pruned.
        for p in (state/'dyad_backups').glob('*/manifest.json'):
            data=json.loads(p.read_text())
            if 'review.sqlite' in data.get('files',{}) and not (p.parent/'review.sqlite').exists():
                data['pruned_review_sha256']=data['files'].pop('review.sqlite')
                data['recovery_checkpoint']=str(final);atomic_json(p,data)
        tracking=final/'recovered_tracking/manifest.json'
        if tracking.is_file():
            for p in (state/'dyad_backups').glob('*/tracking.json'):
                if not p.is_file() or p.is_symlink():continue
                atomic_json(p.with_name('tracking.retention.json'),{'full_restore_available':False,
                            'checkpoint':str(final),'reason':'Complete administrative history retained in latest checkpoint and main database'})
                p.unlink()
        from .artifacts import _object_path
        for h in pruned_snapshots:
            obj=_object_path(state/'artifact_objects',h)
            if obj.is_file() and not obj.is_symlink() and obj.stat().st_nlink==1:obj.unlink()


def protect_mutation(function):
    """Checkpoint only after the public operation releases its transactions."""
    @functools.wraps(function)
    def wrapped(cfg,*args,**kwargs):
        try:
            result=function(cfg,*args,**kwargs)
        except Exception:
            try:save_checkpoint(cfg,function.__name__+'_failed')
            except Exception as error:
                atomic_json(Path(cfg['state_dir'])/'CHECKPOINT_PENDING.json',{'reason':str(error),'operation':function.__name__})
            raise
        return checkpoint_committed_result(cfg,result,function.__name__)
    return wrapped


def checkpoint_committed_result(cfg,result,operation):
    try:save_checkpoint(cfg,operation)
    except Exception as error:
        atomic_json(Path(cfg['state_dir'])/'CHECKPOINT_PENDING.json',{'reason':str(error),'operation':operation})
        if isinstance(result,dict):result={**result,'checkpoint_warning':'Operation saved; checkpoint needs retry: '+str(error)}
    return result
