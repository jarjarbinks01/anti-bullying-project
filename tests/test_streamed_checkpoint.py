"""Synthetic native checkpoint proofs. No clinical data or pipeline run."""
import gzip
import hashlib
import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from study2 import checkpoints as cp, dyad_operator as op, dyads, review_core
from study2.common import PipelineError, atomic_json, file_hash
from study2.lean_recovery import PROVENANCE_V2
from study2.store import connect


@pytest.fixture
def compact(tmp_path, monkeypatch):
    for name in ('STUDY2_MANUAL_EXCLUSION_MANIFEST', 'STUDY2_CURRENT_REVIEW_WORKLOAD',
                 'STUDY2_REVIEW_STATE_DIR'):
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / 'state'
    (tmp_path / 'mappings').mkdir()
    cfg = {'state_dir': str(state), 'mapping_dir': str(tmp_path / 'mappings'),
           'recovery_policy': {'mode': 'lean', 'checkpoint_retention': 'single_master',
                               'compact_archives': True, 'provenance': PROVENANCE_V2,
                               'required_assets': [], 'protected_paths': []}}
    db = connect(state)
    dyads.migrate(db)
    with db:
        db.executemany('INSERT INTO dyad_events VALUES(?,?,?,?,?,?,?)',
                       [(str(i), 'time', 'test', None, 'test', 'é😀測試', json.dumps({'i': i}))
                        for i in range(4)])
    db.close()
    review_core.workspace(cfg).close()
    return cfg


def load(p):
    return json.loads(p.read_bytes())


def test_compact_proof_and_normal_restore_stream(compact, tmp_path):
    state = Path(compact['state_dir'])
    with patch.object(op, '_saved_tracking_revision', side_effect=AssertionError('materialized tracking')), \
         patch.object(op, 'backup_path', side_effect=AssertionError('duplicate review expansion')):
        result = cp.save_checkpoint(compact, force=True)
        assert result['verified_recovery']
        root = Path(result['path'])
        fresh = tmp_path / 'fresh'
        assert cp.restore_checkpoint(root, fresh)['verified']
    manifest = cp.checkpoint_manifest(root)
    for name in ['study2.sqlite', 'review.sqlite']:
        assert file_hash(fresh / name) == manifest['files'][name+'.gz']['uncompressed_sha256']
    assert load(fresh/'DYAD_LEDGER.json')['hash'] == load(state/'DYAD_LEDGER.json')['hash']
    assert op.verify_bundle(fresh/'recovered_tracking')[1] == op.verify_bundle(root/'recovered_tracking')[1]
    assert len(op.verify_bundle(root/'recovered_tracking')[1]['dyad_events']) == 4


def test_legacy_proof_keeps_original_reader(compact, tmp_path):
    compact['recovery_policy']['compact_archives'] = False
    result = cp.save_checkpoint(compact, force=True)
    with patch.object(op, 'verify_bundle', wraps=op.verify_bundle) as called:
        assert cp.restore_checkpoint(Path(result['path']), tmp_path/'traditional')['verified']
        assert called.call_count == 1


def isolated_replace(path, content):
    # Test mutations always break any link to another sealed member first.
    temp = path.with_name(path.name+'.test')
    temp.write_bytes(content)
    temp.replace(path)


def reseal(root, files):
    manifest = load(root/'manifest.json')
    for rel in files:
        manifest['files'][rel]['sha256'] = file_hash(root/rel)
    atomic_json(root/'manifest.json', manifest)
    atomic_json(root/'manifest.sha256.json', {'manifest.json': file_hash(root/'manifest.json')})


@pytest.mark.parametrize('damage', ['revision', 'tracking logical', 'review logical', 'schema', 'truncated',
                                    'appended', 'corrupt', 'mismatched tables', 'review substitution',
                                    'physical checksum', 'missing tracking pin', 'wrong envelope',
                                    'extra encoding', 'missing bundle'])
def test_refuse_damaged_proof(compact, tmp_path, damage):
    root = Path(cp.save_checkpoint(compact, force=True)['path'])
    track = root/'recovered_tracking'
    path = track/'manifest.json'
    saved = load(path)
    modified = ['recovered_tracking/manifest.json']
    if damage in ('truncated', 'appended', 'corrupt', 'mismatched tables', 'wrong envelope'):
        archive = track/'tracking.json.gz'
        raw = archive.read_bytes()
        payload = json.loads(gzip.decompress(raw))
        if damage == 'truncated':
            raw = raw[:-3]
        elif damage == 'appended':
            raw += gzip.compress(b'extra')
        elif damage == 'corrupt':
            raw = raw[:12]+bytes([raw[12] ^ 1])+raw[13:]
        else:
            if damage == 'mismatched tables':
                payload['tables']['dyad_events'][0]['reason'] = 'other history'
                saved['tracking_hash'] = op._saved_tracking_revision(payload['tables'])
            else:
                payload['schema_version'] += 1
            logical = op.dumps(payload).encode()
            saved['tracking_logical_sha256'] = hashlib.sha256(logical).hexdigest()
            raw = gzip.compress(logical)
        isolated_replace(archive, raw)
        saved['files'][archive.name] = file_hash(archive)
        modified.append('recovered_tracking/'+archive.name)
    elif damage == 'review substitution':
        other = tmp_path/'other.sqlite'
        db = sqlite3.connect(other)
        db.execute('CREATE TABLE other(value)')
        db.close()
        item = track/'review.sqlite.gz'
        isolated_replace(item, gzip.compress(other.read_bytes()))
        saved['files'][item.name] = file_hash(item)
        saved['review_logical_sha256'] = file_hash(other)
        modified.append('recovered_tracking/'+item.name)
    elif damage == 'schema':
        saved['schema_version'] += 1
    elif damage == 'physical checksum':
        saved['files']['tracking.json.gz'] = '0'*64
    elif damage == 'missing tracking pin':
        del saved['tracking_logical_sha256']
    elif damage in ('missing bundle','extra encoding'):
        manifest = load(root/'manifest.json')
        if damage == 'missing bundle':
            del manifest['files']['recovered_tracking/manifest.json']
            modified.clear()
        else:
            (track/'tracking.json').write_text('{}')
            manifest['files']['recovered_tracking/tracking.json'] = {'sha256': file_hash(track/'tracking.json')}
        atomic_json(root/'manifest.json',manifest)
    else:
        saved[{'revision': 'tracking_hash', 'tracking logical': 'tracking_logical_sha256',
               'review logical': 'review_logical_sha256'}[damage]] = '0'*64
    atomic_json(path,saved)
    reseal(root,modified)
    with pytest.raises(PipelineError):
        cp.restore_checkpoint(root, tmp_path/'bad', verify_only=True)
    assert not (tmp_path/'bad').exists()


@pytest.mark.parametrize('change', ['before main', 'before review', 'during compare', 'sidecar', 'alias', 'extra bytes'])
def test_restore_refuses_changed_destination(compact, tmp_path, monkeypatch, change):
    root = Path(cp.save_checkpoint(compact, force=True)['path'])
    original = op._verify_compact_restore
    stream = op._tracking_bytes

    def intercept(dest, files):
        main = dest/'study2.sqlite'
        review = dest/'review.sqlite'
        if change in ('before main', 'before review'):
            with (main if change == 'before main' else review).open('ab') as out:
                out.write(b'altered')
        elif change == 'sidecar':
            (dest/'review.sqlite-wal').write_bytes(b'changed')
        elif change == 'alias':
            (dest/'alias').hardlink_to(main)
        else:
            def during(db, revision):
                yield from stream(db, revision)
                if change == 'during compare':
                    with review.open('ab') as out:
                        out.write(b'changed')
                else:
                    (dest/'recovered_tracking'/'tracking.json').write_bytes(b'{}')
            monkeypatch.setattr(op, '_tracking_bytes', during)
        return original(dest, files)

    monkeypatch.setattr(op, '_verify_compact_restore', intercept)
    with pytest.raises(PipelineError):
        cp.restore_checkpoint(root, tmp_path/'changed')
    assert not (tmp_path/'changed').exists()


def test_interrupted_proof_preserves_pointers_and_can_retry(compact, tmp_path):
    import errno
    state = Path(compact['state_dir'])
    old = Path(cp.save_checkpoint(compact, force=True)['path'])
    db = connect(state)
    with db:
        db.execute("INSERT INTO dyad_events VALUES ('new','now','kind',NULL,'test','reason','{}')")
    db.close()
    pointers = [state/n for n in ('CURRENT_CHECKPOINT.json', 'DYAD_LEDGER.json')]
    saved = {p: p.read_bytes() for p in pointers}
    original = op._tracking_bytes

    def broken(db, revision):
        yield next(original(db, revision))
        raise OSError(errno.ENOSPC, 'synthetic proof interruption')

    check = op._verify_compact_restore
    def stop(dest, files):
        with patch.object(op, '_tracking_bytes', broken):
            return check(dest, files)

    with patch.object(op, '_verify_compact_restore', stop):
        with pytest.raises(PipelineError) as exc:
            cp.save_checkpoint(compact, force=True)
        assert exc.value.__cause__.errno == errno.ENOSPC
    assert all(p.read_bytes() == saved[p] for p in pointers)
    assert not list(old.parent.glob('.building_*'))
    assert cp.restore_checkpoint(old, tmp_path/'old')['verified']
    fresh = cp.save_checkpoint(compact, force=True)
    assert fresh['verified_recovery'] and fresh['path'] != str(old)
    assert all(p.read_bytes() != saved[p] for p in pointers)


def test_prior_ledger_released_before_proof(compact, monkeypatch):
    import weakref
    old = Path(cp.save_checkpoint(compact, force=True)['path'])
    state = Path(compact['state_dir'])
    db = connect(state)
    with db:
        db.execute("INSERT INTO dyad_events VALUES ('new','now','kind',NULL,'test','reason','{}')")
    newer = op.backup_tracking(db, compact)
    db.close()
    assert Path(newer) != old/'recovered_tracking'
    saved = []
    read = op.verify_bundle
    restore = cp.restore_checkpoint

    class Tables(dict):
        pass

    def observe(path, **kwargs):
        manifest, data = read(path, **kwargs)
        if Path(path) == old/'recovered_tracking':
            data = Tables(data)
            saved.append(weakref.ref(data))
        return manifest, data

    def proof(*args, **kwargs):
        assert len(saved) == 1 and saved[0]() is None
        return restore(*args, **kwargs)
    monkeypatch.setattr(op, 'verify_bundle', observe)
    monkeypatch.setattr(cp, 'restore_checkpoint', proof)
    assert cp.save_checkpoint(compact, force=True)['verified_recovery']


@pytest.mark.parametrize('missing', ['registry', 'review'])
def test_compact_optional_inputs(compact, tmp_path, missing):
    state = Path(compact['state_dir'])
    if missing == 'registry':
        compact['state_dir'] = str(tmp_path/'before-migration')
        connect(Path(compact['state_dir'])).close()
        review_core.workspace(compact).close()
    else:
        (state/'review.sqlite').rename(state/'absent')
    cp_dir = Path(cp.save_checkpoint(compact, force=True)['path'])
    dest = tmp_path/'restored'
    assert cp.restore_checkpoint(cp_dir, dest)['verified']
    assert (dest/'review.sqlite').exists() == (missing != 'review')
    assert (dest/'DYAD_LEDGER.json').exists() == (missing != 'registry')


@pytest.mark.parametrize('damage', ['broken database', 'orphan row', 'bad archive pin'])
def test_outer_proof_integrity_remains_required(compact, tmp_path, damage):
    root = Path(cp.save_checkpoint(compact, force=True)['path'])
    manifest = load(root/'manifest.json')
    compressed = root/'study2.sqlite.gz'
    if damage == 'bad archive pin':
        manifest['files'][compressed.name]['sha256'] = '0'*64
    else:
        plain = tmp_path/'synthetic-only.db'
        plain.write_bytes(gzip.decompress(compressed.read_bytes()))
        if damage == 'broken database':
            plain.write_bytes(b'invalid sqlite contents')
        else:
            db = sqlite3.connect(plain)
            with db:
                db.execute('PRAGMA foreign_keys=OFF')
                db.execute('INSERT INTO dyad_lineage VALUES(?,?,?,?)',
                           ('missing','test','test',1))
            assert db.execute('PRAGMA foreign_key_check').fetchone()
            db.close()
        isolated_replace(compressed,gzip.compress(plain.read_bytes()))
        manifest['files'][compressed.name].update(sha256=file_hash(compressed),uncompressed_sha256=file_hash(plain))
    atomic_json(root/'manifest.json',manifest)
    reseal(root,[])
    with pytest.raises((PipelineError,sqlite3.DatabaseError)):
        cp.restore_checkpoint(root,tmp_path/'rejected')
    assert not (tmp_path/'rejected').exists()


@pytest.mark.parametrize('damage', ['omit both archives', 'omit review source', 'omit main source',
                                    'no source inventory', 'unexpected source'])
def test_source_inventory_must_match_database_archives(compact, tmp_path, damage):
    root = Path(cp.save_checkpoint(compact, force=True)['path'])
    manifest = load(root/'manifest.json')
    assert set(manifest['source_hashes']) == {'study2.sqlite', 'review.sqlite'}
    if damage == 'omit both archives':
        # Re-seal a consistent but incomplete checkpoint, omitting the review
        # image from the main inventory and the tracking bundle together.
        for rel in ('review.sqlite.gz', 'recovered_tracking/review.sqlite.gz'):
            del manifest['files'][rel]
            (root/rel).rename(tmp_path/rel.replace('/', '_'))
        path = root/'recovered_tracking/manifest.json'
        tracking = load(path)
        del tracking['files']['review.sqlite.gz']
        del tracking['review_logical_sha256']
        atomic_json(path, tracking)
        manifest['files']['recovered_tracking/manifest.json']['sha256'] = file_hash(path)
    elif damage == 'omit review source':
        del manifest['source_hashes']['review.sqlite']
    elif damage == 'omit main source':
        del manifest['source_hashes']['study2.sqlite']
    elif damage == 'no source inventory':
        del manifest['source_hashes']
    else:
        manifest['source_hashes']['unknown.sqlite'] = '0' * 64
    atomic_json(root/'manifest.json', manifest)
    reseal(root, [])
    dest = tmp_path/'incomplete'
    with pytest.raises(PipelineError, match='database inventory'):
        cp.restore_checkpoint(root, dest, verify_only=True)
    assert not dest.exists()
