"""Small invented inputs for versioned recovery and native publication."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path

import pytest

from study2 import coordinated_update as update, entrypoint, journal_retirement as retirement
from study2.analysis_eligibility import sha
from study2 import lean_recovery, recovery_verifier, runner
from study2.common import PipelineError, file_hash
from study2.publication_review_handoff import COMPONENTS, draft_review
from study2.reviewed_switch_entry import publish_and_retire
from study2.store import connect, current
from test_coordinated_update import environment, NEW, OLD, proof, save
from test_owned_journal_integration import owned, publication
from test_pipeline_integration import project
from test_scoped_empty_fence import empty, prepare

OPERATOR = 'SYNTHETIC PREPARER'


def test_reviewed_leaf_changes_dont_invalidate_science(tmp_path, monkeypatch):
    verifier = tmp_path/'recovery_verifier.py'
    verifier.write_text('implementation = 1\n')
    science = tmp_path/'matching.py'
    science.write_text('implementation = 1\n')
    actual_identity = lean_recovery.code_identity
    monkeypatch.setattr(lean_recovery, 'code_identity', lambda: actual_identity(tmp_path))
    cfg = {'recovery_policy': {'mode': 'lean', 'provenance': lean_recovery.PROVENANCE_V2}}
    original = actual_identity(tmp_path)
    original_science = runner.calculation_hash(cfg)
    components = dict.fromkeys(COMPONENTS)
    components.update(old_release_id=OLD, target_release_id=NEW,
                      old_selection={}, target_selection={})
    previous = draft_review(components, cfg=cfg)['plan']
    verifier.write_text('implementation = 2\n')
    assert actual_identity(tmp_path)['runtime_sha256'] != original['runtime_sha256']
    assert runner.calculation_hash(cfg) == original_science
    with pytest.raises(PipelineError, match='independent_runtime_readmission_required'):
        update._require_runtime_contract(cfg, previous)
    refreshed = draft_review(components, cfg=cfg)
    assert refreshed['plan']['revision'] != previous['revision']
    assert refreshed['independent_review_template']['accepted'] is False
    update._require_runtime_contract(cfg, refreshed['plan'])
    with pytest.raises(PipelineError, match='versioned_runtime_configuration_required'):
        update._require_runtime_contract({}, refreshed['plan'])

    (tmp_path/'descriptive_dashboard.py').write_text('new_display = True\n')
    assert runner.calculation_hash(cfg) == original_science
    assert actual_identity(tmp_path) != refreshed['plan']['runtime_contract']
    science.write_text('implementation = 2\n')
    assert runner.calculation_hash(cfg) != original_science
    changed_science = runner.calculation_hash(cfg)
    nested = tmp_path/'nested'
    nested.mkdir()
    (nested/verifier.name).write_text('unexpected_new_module = True\n')
    assert runner.calculation_hash(cfg) != changed_science
    (nested/'alias').symlink_to(science)
    with pytest.raises(PipelineError, match='regular package files'):
        actual_identity(tmp_path)


@pytest.mark.parametrize('policy', [None, 'study2_science_recovery_v3', {}, 2])
def test_unknown_provenance_refuses(policy):
    with pytest.raises(PipelineError, match='unsupported recovery provenance'):
        runner.calculation_hash({'recovery_policy': {'mode': 'lean', 'provenance': policy}})


def test_legacy_fingerprint_keeps_original_scheme():
    root = Path(runner.__file__).parent
    assert runner.calculation_hash({}) == runner.program_hash()
    assert runner.calculation_hash({'recovery_policy': {'mode': 'lean'}}) == lean_recovery.scientific_program_hash(root)


@pytest.mark.parametrize('compact', [False, True])
def test_managed_no_publish_run_records_native_provenance(project, tmp_path, monkeypatch, compact):
    cfg, manifest, rows, mapping = project
    state = Path(cfg['state_dir'])
    review = tmp_path/'independent-review'
    review.mkdir()
    selector = tmp_path/'selection.json'
    config = tmp_path/'selected-config.json'
    cfg.update(inbox_dir=str(tmp_path/'inbox'),
               coordinated_update={'review_root': str(review), 'reviewers': ['SYNTHETIC REVIEWER'],
                                   'selection_path': str(selector)},
               recovery_policy={'mode': 'lean', 'provenance': lean_recovery.PROVENANCE_V2,
                                'required_assets': []})
    if compact:
        cfg['recovery_policy'].update(checkpoint_retention='single_master', compact_archives=True)
    config_pin = save(config, cfg)
    save(selector, {'enabled': True, 'entry': str(entrypoint.ENTRY), 'state_dir': str(state),
                    'config': str(config), 'canonical_config': str(config),
                    'canonical_config_sha256': config_pin['sha256'], 'environment': {}})
    submitted = tmp_path/'manifest.json'
    submitted_pin = save(submitted, manifest)
    source = tmp_path/'1.1_raw_file'/manifest['sources'][0]['file']
    for name in entrypoint.ENVIRONMENT_PATHS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runner, 'input_records', lambda *_: deepcopy(rows))
    monkeypatch.setattr(runner, 'modules', lambda *_: (mapping, None, None))

    entrypoint.main(['--activation', str(selector), 'run', '--manifest', str(submitted), '--no-publish'])

    release_root = Path(cfg['release_dir'])
    with closing(connect(state, readonly=True)) as db:
        calculated, = db.execute('SELECT run_id,status,fingerprint,manifest_json,stats_json FROM runs').fetchall()
        assert calculated['status'] == 'validated' and current(db) is None
        release = runner.verify_release(db, calculated['run_id'])
        folder = Path(release['path'])
        recorded = json.loads((folder/'run_manifest.json').read_text())
        contract = lean_recovery.code_identity()
        assert release['status'] == 'validated' and folder.parent == release_root
        assert json.loads(calculated['stats_json'])['recovery_contract'] == contract
        assert json.loads(release['stats_json'])['recovery_contract'] == contract
        assert recorded['recovery_contract'] == contract
        assert recorded['inputs'] == json.loads(calculated['manifest_json']) == manifest
        assert recorded['fingerprint'] == calculated['fingerprint'] == runner.fingerprint(cfg, manifest, db)
    if compact:
        from study2.publication_baseline import read_baseline
        from study2.checkpoints import restore_checkpoint
        from study2.dyad_operator import verify_bundle
        assert not (folder/'backup.sqlite').exists() and (folder/'backup.sqlite.gz').is_file()
        original = json.loads((folder/'backup.sha256.json').read_text())['backup.sqlite']
        assert read_baseline(folder, calculated['run_id'])['source_backup_sha256'] == original
        with recovery_verifier.backup_path(folder/'backup.sqlite', original) as restored:
            assert file_hash(restored) == original
        proof = Path(json.loads((state/'CURRENT_CHECKPOINT.json').read_text())['path'])
        assert restore_checkpoint(proof, tmp_path/'fresh_state')['verified']
        verify_bundle(tmp_path/'fresh_state/recovered_tracking')
    assert file_hash(source) == manifest['sources'][0]['sha256']
    assert file_hash(submitted) == submitted_pin['sha256']
    assert file_hash(folder/'reproduce/sources'/source.name) == file_hash(source)
    assert not (release_root/'CURRENT.json').exists() and not (state/update.JOURNAL).exists()
    assert not (state/'CHECKPOINT_PENDING.json').exists()


@pytest.fixture
def versioned(empty, request):
    env = empty
    cfg = env['cfg']
    cfg['recovery_policy']['provenance'] = lean_recovery.PROVENANCE_V2
    if getattr(request, 'param', None) == 'weekly':
        cfg['recovery_policy'].update(compact_archives=True, checkpoint_retention='single_master')
        cfg['checkpoint_policy'] = {'latest_complete_only': False}
    cfg.update(mapping_hashes={}, sources=[])
    (env['state']/'school_dictionary.xlsx').write_bytes(b'synthetic dictionary fingerprint only')
    identity = lean_recovery.code_identity()
    summary = {'program_hash': runner.program_hash(), 'recovery_contract': identity}
    inputs = {'sources': []}
    target = env['new']
    fp = runner.fingerprint(cfg, inputs, env['db'])
    manifest = {'inputs': inputs, 'fingerprint': fp, **summary}
    save(target/'run_manifest.json', manifest)
    checksums = json.loads((target/'checksums.json').read_text())
    checksums['run_manifest.json'] = file_hash(target/'run_manifest.json')
    save(target/'checksums.json', checksums)
    with env['db']:
        env['db'].execute('UPDATE runs SET fingerprint=?,stats_json=?,manifest_json=? WHERE run_id=?',
                          (fp, json.dumps(summary), json.dumps(inputs), NEW))
        env['db'].execute('UPDATE releases SET stats_json=? WHERE release_id=?', (json.dumps(summary), NEW))
    inbox = Path(cfg['inbox_dir'])
    selected_cfg = {**cfg, 'inbox_dir': str(inbox/'..'/inbox.name)}
    for side in ('old', 'target'):
        selected = env['plan'][side+'_selection']
        pin = save(Path(selected['config']), selected_cfg)
        selected['canonical_config_sha256'] = pin['sha256']
    env['plan']['input_pins'] = [p for p in env['plan']['input_pins'] if p['path'] != pin['path']] + [pin]
    for release in (env['old'], env['new']):
        for name in ('checksums.json', 'backup.sha256.json'):
            path = release/name
            env['plan']['input_pins'].append({'path': str(path), 'sha256': file_hash(path)})
    env['plan']['gate_selection'] = {**env['plan']['old_selection'], 'coordinated_update_gate': True}
    save(env['selection'], env['plan']['old_selection'])
    envelope = draft_review({key: env['plan'][key] for key in COMPONENTS}, cfg=cfg)['plan']
    env['plan'] = envelope
    owner, plan, plan_pin, accepted = prepare(env)
    archive = env['trusted']/retirement.HISTORY
    archive.mkdir(mode=0o700)
    env.update(plan=plan, planpin=plan_pin, accepted=accepted, owner=owner, archive=archive)
    return env


def combine(env, **kwargs):
    return publish_and_retire(env['cfg'], env['planpin'], env['accepted'], OPERATOR, **kwargs)


def test_unreviewed_effective_configuration_refuses_before_journal(versioned):
    env = versioned
    cfg = deepcopy(env['cfg'])
    cfg['recovery_policy']['checkpoint_retention'] = 'single_master'
    with pytest.raises(PipelineError, match='reviewed_effective_configuration_changed'):
        publish_and_retire(cfg, env['planpin'], env['accepted'], OPERATOR)
    with pytest.raises(PipelineError, match='reviewed_effective_configuration_changed'):
        update.publish(cfg, env['planpin'], env['accepted'], operator=OPERATOR, owner_fence=env['owner'])
    assert publication(env) == OLD
    assert not (env['state']/update.JOURNAL).exists() and not list(env['archive'].iterdir())


@pytest.mark.parametrize('malformed', [False, True])
def test_different_reviewed_target_configuration_refuses_before_journal(versioned, malformed):
    env = versioned
    plan = deepcopy(env['plan'])
    different = deepcopy(env['cfg'])
    if malformed:
        different = list(different.items())
        expected = 'Configuration must be a JSON object'
    else:
        different['recovery_policy']['checkpoint_retention'] = 'single_master'
        expected = 'reviewed_effective_configuration_changed'
    config_pin = save(env['trusted']/'target-config.json', different)
    plan['target_selection']['config'] = config_pin['path']
    plan['input_pins'].append(config_pin)
    plan['revision'] = sha({key: value for key, value in plan.items() if key != 'revision'})
    pin = save(env['trusted']/'separate-target-plan.json', plan)
    accepted = proof(env['trusted'], 'separate-target-acceptance.json', 'publication_tuple', plan['revision'])
    with pytest.raises(PipelineError, match=expected):
        publish_and_retire(env['cfg'], pin, accepted, OPERATOR)
    assert publication(env) == OLD and not (env['state']/update.JOURNAL).exists()


def test_actual_publish_and_retire_share_only_authenticated_checks(versioned, monkeypatch, capsys):
    env = versioned
    hashes, checks, completed = [], [], []
    hash_file, integrity, recover = recovery_verifier.file_hash, recovery_verifier._check_backup_integrity, update.recover

    def count_hash(path):
        if path.parent in {env['old'], env['new']} and path.name == 'backup.sqlite':
            hashes.append(path)
        return hash_file(path)

    def count_integrity(path):
        checks.append(path)
        return integrity(path)

    def count_recovery(*args, **kwargs):
        completed.append(len(hashes))
        return recover(*args, **kwargs)

    monkeypatch.setattr(recovery_verifier, 'file_hash', count_hash)
    monkeypatch.setattr(recovery_verifier, '_check_backup_integrity', count_integrity)
    monkeypatch.setattr(update, 'recover', count_recovery)
    plan_descriptor = save(env['trusted']/'plan-pin.json', env['planpin'])
    acceptance_descriptor = save(env['trusted']/'acceptance-pin.json', env['accepted'])
    args = ['--activation', str(env['selection']), 'reviewed-publish-and-retire',
            plan_descriptor['path'], acceptance_descriptor['path'], OPERATOR]
    with pytest.raises(SystemExit, match='runtime-info cannot be combined'):
        entrypoint.main([*args[:2], '--runtime-info', *args[2:]])
    assert publication(env) == OLD
    entrypoint.main(args)
    result = json.loads(capsys.readouterr().out)
    assert result['publication']['release_id'] == NEW == publication(env)
    assert result['retirement']['status'] == 'retired'
    assert result['retirement']['verified_side'] == 'target'
    assert result['final_checkpoint_required'] is True
    assert not (env['state']/update.JOURNAL).exists()
    assert json.loads(Path(result['retirement']['archive_path']).read_text())['plan_revision'] == env['plan']['revision']
    assert len(completed) == 2 and completed[0] < completed[1] < len(hashes)
    assert len(checks) == 2 and set(hashes) == {env['old']/'backup.sqlite', env['new']/'backup.sqlite'}
    with pytest.raises(PipelineError, match='no longer current'):
        combine(env)
    assert len(checks) == 2


def test_saved_scheme_needed_on_both_sides_and_cannot_be_selected_at_publish(versioned):
    env = versioned
    with pytest.raises(PipelineError, match='different provenance contract'):
        runner.publish_release(env['db'], env['cfg'], OLD)
    legacy_cfg = {**env['cfg'], 'recovery_policy': {'mode': 'lean'}}
    with pytest.raises(PipelineError, match='different provenance contract'):
        runner.publish_release(env['db'], legacy_cfg, NEW)
    with pytest.raises(PipelineError, match='reviewed coordinated publication'):
        runner.publish_release(env['db'], env['cfg'], NEW)
    with pytest.raises(PipelineError, match='previously published'):
        runner.publish_release(env['db'], env['cfg'], NEW, rollback=True)
    with env['db']:
        env['db'].execute('UPDATE runs SET stats_json=? WHERE run_id=?', ('{}', NEW))
    with pytest.raises(PipelineError, match='provenance is invalid'):
        runner.verify_release(env['db'], NEW)


def test_verifier_repair_requires_a_new_independent_plan(versioned, monkeypatch):
    env = versioned
    old_identity = lean_recovery.code_identity()
    before = runner.calculation_hash(env['cfg'])
    patched = {**old_identity, 'runtime_sha256': 'a'*64}
    monkeypatch.setattr(lean_recovery, 'code_identity', lambda: patched)
    assert runner.calculation_hash(env['cfg']) == before
    with pytest.raises(PipelineError, match='independent_runtime_readmission_required'):
        combine(env)
    assert publication(env) == OLD and not (env['state']/update.JOURNAL).exists()

    plan = {**env['plan'], 'runtime_contract': patched}
    plan['revision'] = sha({key: value for key, value in plan.items() if key != 'revision'})
    pin = save(env['trusted']/'updated-runtime-plan.json', plan)
    with pytest.raises(PipelineError, match='independent_update_review_required'):
        publish_and_retire(env['cfg'], pin, env['accepted'], OPERATOR)
    accepted = proof(env['trusted'], 'updated-runtime-acceptance.json', 'publication_tuple', plan['revision'])
    result = publish_and_retire(env['cfg'], pin, accepted, OPERATOR)
    assert result['publication']['release_id'] == NEW
    assert json.loads((env['new']/'run_manifest.json').read_text())['recovery_contract'] == old_identity


@pytest.mark.parametrize('name,diagnostic', [('backup.sqlite', 'checksum mismatch'),
                                             ('backup.sha256.json', 'input_pin_changed')])
def test_changed_backup_bytes_or_reviewed_checksum_stop_retirement(versioned, monkeypatch, name, diagnostic):
    env = versioned
    path = env['new']/name
    original = path.read_bytes()
    actual_retire = retirement.retire_completed

    def change(phase):
        if phase == 'retirement:before_unlink':
            path.write_bytes(original + b'changed')

    monkeypatch.setattr(retirement, 'retire_completed',
                        lambda *args, **kwargs: actual_retire(*args, **kwargs, fault=change))
    with pytest.raises(PipelineError, match=diagnostic):
        combine(env)
    assert publication(env) == NEW and (env['state']/update.JOURNAL).is_file()


@pytest.mark.parametrize('boundary', ['after_gate', 'retirement:before_unlink', 'retirement:after_unlink'])
def test_interruption_never_reexecutes_publication(versioned, monkeypatch, boundary):
    env = versioned
    def stop(phase):
        if phase == boundary:
            raise OSError('synthetic interruption')

    actual_retire = retirement.retire_completed
    with monkeypatch.context() as injected:
        injected.setattr(retirement, 'retire_completed',
                         lambda *args, **kwargs: actual_retire(*args, **kwargs, fault=stop))
        with pytest.raises((OSError, PipelineError), match='synthetic interruption'):
            combine(env, fault=stop)
    journal = env['state']/update.JOURNAL
    if boundary == 'after_gate':
        assert publication(env) == OLD
        with pytest.raises(PipelineError, match='Existing transition journal'):
            combine(env)
        assert update.recover(env['cfg'], owner_fence=env['owner'])['recovered_to'] == 'old'
        assert retirement.retire_if_complete(env['cfg'])['verified_side'] == 'old'
    else:
        assert publication(env) == NEW
        if journal.exists():
            with pytest.raises(PipelineError, match='Existing transition journal'):
                combine(env)
            with pytest.raises(retirement.RetirementError, match='does_not_match_publication'):
                retirement.retire_if_complete(env['cfg'], expected_plan={'plan_revision': 'f'*64})
            assert retirement.retire_if_complete(env['cfg'])['verified_side'] == 'target'
        with pytest.raises(PipelineError, match='no longer current'):
            combine(env)
    assert not journal.exists() and len(list(env['archive'].glob('*.json'))) == 1


def test_combined_operation_authenticates_compressed_target_and_plain_fallback(versioned, monkeypatch):
    from study2.artifacts import compress_existing
    env = versioned
    image = env['new']/'backup.sqlite'
    expected = json.loads((env['new']/'backup.sha256.json').read_text())['backup.sqlite']
    compressed = compress_existing(image, expected, level=5)
    checked = []
    original = recovery_verifier._check_backup_integrity
    def check(path):
        original(path)
        checked.append(file_hash(path))
    monkeypatch.setattr(recovery_verifier, '_check_backup_integrity', check)
    result = combine(env)
    assert publication(env) == NEW and result['retirement']['verified_side'] == 'target'
    assert result['final_checkpoint_required'] and not (env['state']/update.JOURNAL).exists()
    assert compressed.is_file() and not image.exists()
    assert sorted(checked) == sorted([expected, file_hash(env['old']/'backup.sqlite')])


@pytest.mark.parametrize('versioned', ['weekly'], indirect=True)
def test_weekly_combined_switch_uses_compact_archives(versioned, capsys):
    from study2.artifacts import compress_existing
    from study2.dyad_operator import verify_bundle
    env = versioned
    before = file_hash(env['old']/'backup.sqlite')
    image = env['new']/'backup.sqlite'
    compact = compress_existing(image, file_hash(image), level=5)
    plan = save(env['trusted']/'weekly-plan-pin.json', env['planpin'])
    accepted = save(env['trusted']/'weekly-acceptance-pin.json', env['accepted'])
    cli = ['--require-compact-archives', '--activation', str(env['selection'])]
    import subprocess
    import sys
    info = subprocess.run([sys.executable, '-I', '-B', str(entrypoint.ENTRY), *cli, '--runtime-info'],
                          text=True, capture_output=True)
    assert info.returncode == 0, info.stderr
    report = json.loads(info.stdout)
    assert report['compact_archives'] is True and report['update_executed'] is False
    assert report['checkpoint_executed'] is False and report['runtime']==str(entrypoint.ROOT)
    assert report['recovery_provenance'] == lean_recovery.PROVENANCE_V2
    entrypoint.main([*cli, 'reviewed-publish-and-retire', plan['path'], accepted['path'], OPERATOR])
    result = json.loads(capsys.readouterr().out)
    assert publication(env) == NEW and result['retirement']['verified_side'] == 'target'
    assert result['final_checkpoint_required'] and not (env['state']/update.JOURNAL).exists()
    hint = json.loads((env['state']/'DYAD_LEDGER.json').read_text())
    bundle = Path(hint['bundle'])
    assert (bundle/'tracking.json.gz').is_file() and not (bundle/'tracking.json').exists()
    assert verify_bundle(bundle)[0]['tracking_hash']==hint['hash']
    assert before==file_hash(env['old']/'backup.sqlite') and compact.is_file() and not image.exists()
    entrypoint.main([*cli, 'checkpoint'])
    proof = json.loads(capsys.readouterr().out)
    assert proof['verified_recovery'] is True
    promoted = Path(json.loads((env['state']/'DYAD_LEDGER.json').read_text())['bundle'])
    assert promoted == Path(proof['path'])/'recovered_tracking'
    assert (bundle/'tracking.json.gz').samefile(promoted/'tracking.json.gz')
    assert verify_bundle(promoted)[0]['tracking_hash'] == hint['hash']
    assert not (env['state']/'CHECKPOINT_PENDING.json').exists()
    entrypoint.main([*cli, 'checkpoint'])
    repeated = json.loads(capsys.readouterr().out)
    assert repeated['unchanged'] and repeated['checkpoint_id'] == proof['checkpoint_id']
