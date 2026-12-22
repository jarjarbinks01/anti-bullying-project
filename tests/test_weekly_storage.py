"""Weekly route contracts using invented sources and private temporary state."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from study2 import checkpoints, dyad_operator, entrypoint, lean_recovery, review_core, runner
from study2.common import PipelineError, file_hash
from study2.store import connect, current
from test_lean_recovery import lean
from test_pipeline_integration import project
from test_single_master_recovery import compact, single, ledger

GUARD = '--require-compact-archives'


def change_review(cfg):
    with closing(review_core.workspace(cfg)) as db, db:
        review_core.event(db, 'synthetic', 'review-only', {'accepted': True})


def test_review_only_keeps_distinct_review_but_reuses_tracking(compact, tmp_path):
    state = Path(compact['state_dir'])
    first = Path(checkpoints.save_checkpoint(compact, force=True)['path'])/'recovered_tracking'
    saved = (first/'manifest.json').read_bytes()
    change_review(compact)
    with closing(connect(state)) as db:
        with patch.object(dyad_operator, 'tracking_archive', side_effect=AssertionError('encoded twice')):
            second = Path(dyad_operator.backup_tracking(db, compact))
            assert second != first
            assert (second/'tracking.json.gz').samefile(first/'tracking.json.gz')
            assert not (second/'tracking.json').exists()
            assert dyad_operator.backup_tracking(db, compact) == str(second)
        assert (first/'manifest.json').read_bytes() == saved
        old, _ = dyad_operator.verify_bundle(first)
        new, _ = dyad_operator.verify_bundle(second)
        assert old['review_logical_sha256'] != new['files']['review.sqlite']
        assert old['tracking_logical_sha256'] == new['tracking_logical_sha256']
        assert not (state/'review.sqlite').samefile(second/'review.sqlite')
        with db:
            db.execute('INSERT INTO dyad_events VALUES (?,?,?,?,?,?,?)',
                       ('new', 'now', 'example', None, 'synthetic', 'change', '{}'))
        third = Path(dyad_operator.backup_tracking(db, compact))
        assert not (second/'tracking.json.gz').samefile(third/'tracking.json.gz')
        assert len(dyad_operator.verify_bundle(third)[1]['dyad_events']) == 1
    proof = Path(checkpoints.save_checkpoint(compact, force=True)['path'])
    assert (third/'tracking.json.gz').samefile(proof/'recovered_tracking/tracking.json.gz')
    assert checkpoints.restore_checkpoint(proof, tmp_path/'restored')['verified']
    assert len(dyad_operator.verify_bundle(tmp_path/'restored/recovered_tracking')[1]['dyad_events']) == 1


def test_reuse_without_links_is_verified(compact):
    with closing(connect(Path(compact['state_dir']))) as db:
        old = Path(dyad_operator.backup_tracking(db, compact))
        change_review(compact)
        with patch('os.link', side_effect=OSError('unsupported')), patch.object(
                dyad_operator, 'tracking_archive', side_effect=AssertionError('encoded twice')):
            new = Path(dyad_operator.backup_tracking(db, compact))
        assert not (old/'tracking.json.gz').samefile(new/'tracking.json.gz')
        assert file_hash(old/'tracking.json.gz') == file_hash(new/'tracking.json.gz')
        dyad_operator.verify_bundle(new)


def test_corrupt_review_only_reuse_never_promoted(compact, monkeypatch):
    with closing(connect(Path(compact['state_dir']))) as db:
        dyad_operator.backup_tracking(db, compact)
        prior = ledger(compact)
        change_review(compact)
        monkeypatch.setattr(checkpoints, '_reuse_asset', lambda src, dst: dst.write_bytes(b'changed'))
        with pytest.raises(PipelineError, match='Tracking archive differs'):
            dyad_operator.backup_tracking(db, compact)
        assert prior == ledger(compact)
        dyad_operator.verify_bundle(prior['bundle'])


def selected(project, root, monkeypatch, **override):
    cfg, manifest, rows, mapping = project
    for key in entrypoint.ENVIRONMENT_PATHS:
        monkeypatch.delenv(key, raising=False)
    selector = root/'selection.json'
    config = root/'selected.json'
    trusted = root/'trusted'
    trusted.mkdir()
    cfg.update(inbox_dir=str(root/'inbox'), checkpoint_policy={'latest_complete_only': False},
               coordinated_update={'review_root': str(trusted), 'reviewers': ['SYNTHETIC REVIEWER'],
                                   'selection_path': str(selector)},
               recovery_policy={'mode': 'lean', 'provenance': lean_recovery.PROVENANCE_V2,
                                'checkpoint_retention': 'single_master', 'compact_archives': True,
                                'required_assets': [], **override})
    config.write_text(json.dumps(cfg))
    selector.write_text(json.dumps({'enabled': True, 'entry': str(entrypoint.ENTRY), 'state_dir': cfg['state_dir'],
                        'config': str(config), 'canonical_config': str(config),
                        'canonical_config_sha256': file_hash(config), 'environment': {}}))
    submitted = root/'manifest.json'
    submitted.write_text(json.dumps(manifest))
    monkeypatch.setattr(runner, 'input_records', lambda *_: deepcopy(rows))
    monkeypatch.setattr(runner, 'modules', lambda *_: (mapping, None, None))
    return [GUARD, '--activation', str(selector)], ['run', '--no-publish', '--manifest', str(submitted)]


@pytest.mark.parametrize('option', [False, 'true', 1, None])
def test_disabled_or_invalid_compact_refuses_before_housekeeping(project, tmp_path, monkeypatch, option):
    from study2 import journal_retirement
    args, run = selected(project, tmp_path, monkeypatch, compact_archives=option)
    monkeypatch.setattr(journal_retirement, 'retire_if_complete', lambda *_: pytest.fail('unexpected housekeeping'))
    for command in (run, ['manifest'], ['checkpoint'], ['reviewed-publish-and-retire'], ['--runtime-info']):
        with pytest.raises(SystemExit, match='[Cc]ompact archives'):
            entrypoint.main(args + command)


def test_selected_python_bridge_rejects_missing_controls_and_force(project, tmp_path, monkeypatch):
    args, run = selected(project, tmp_path, monkeypatch)
    info = subprocess.run([sys.executable, '-I', '-B', str(entrypoint.ENTRY), *args, '--runtime-info'],
                           text=True, capture_output=True)
    assert info.returncode and 'explicit managed controls' in info.stderr
    from study2 import journal_retirement
    monkeypatch.setattr(journal_retirement, 'retire_if_complete', lambda *_: pytest.fail('unexpected housekeeping'))
    for command in (run, ['manifest'], ['checkpoint'], ['reviewed-publish-and-retire']):
        with pytest.raises(SystemExit, match='explicit managed controls'):
            entrypoint.main(args+command)
    for bad in (run+['--force'], run+['--for'], ['run'], ['watch'], ['publish'], ['storage-gc']):
        with pytest.raises(SystemExit):
            entrypoint.main(args+bad)


def simulated_controls(args, tmp_path, monkeypatch):
    # The tiny first-ingest fixture has no published OLD. Supply explicit
    # stand-ins here. The reviewed cutover fixture uses real native admission.
    from study2 import flag_binding
    path = Path(args[2])
    active = json.loads(path.read_text())
    folder = tmp_path/'synthetic_controls'
    folder.mkdir()
    for name in entrypoint.ENVIRONMENT_PATHS:
        if name == 'STUDY2_REVIEW_STATE_DIR':
            active['environment'][name] = active['state_dir']
            continue
        (folder/name).write_text('{}')
        active['environment'][name] = str(folder/name)
    config = Path(active['config'])
    cfg = json.loads(config.read_text())
    cfg['recovery_policy']['required_assets'] = [
        {'kind': 'directory', 'path': str(folder), 'restore_path': 'dependencies/controls'}]
    config.write_text(json.dumps(cfg))
    active['canonical_config_sha256'] = file_hash(config)
    path.write_text(json.dumps(active))
    monkeypatch.setattr(flag_binding, 'resolve_current', lambda cfg: folder/flag_binding.MANIFEST_ENV)


@pytest.mark.parametrize('failure', ['unbound', 'wrong', 'uncovered'])
def test_missing_resolution_or_coverage_stops_before_housekeeping(project, tmp_path, monkeypatch, failure):
    from study2 import flag_binding, journal_retirement
    args, run = selected(project, tmp_path, monkeypatch)
    simulated_controls(args, tmp_path, monkeypatch)
    monkeypatch.setattr(journal_retirement, 'retire_if_complete', lambda *_: pytest.fail('unexpected housekeeping'))
    if failure == 'uncovered':
        (tmp_path/'synthetic_controls'/flag_binding.POLICY_ENV).unlink()
    else:
        monkeypatch.setattr(flag_binding, 'resolve_current', lambda cfg: None if failure=='unbound' else tmp_path)
    with pytest.raises(SystemExit, match='selected manifest|not covered'):
        entrypoint.main(args+run)


def test_config_drift_before_cli_cannot_write_manifest(project, tmp_path, monkeypatch):
    from study2 import cli
    args, _ = selected(project, tmp_path, monkeypatch)
    simulated_controls(args, tmp_path, monkeypatch)
    output = tmp_path/'NOT_WRITTEN'
    original = cli.load_config
    def changed(path):
        cfg = original(path)
        cfg['recovery_policy']['compact_archives'] = False
        return cfg
    monkeypatch.setattr(cli, 'load_config', changed)
    with pytest.raises(SystemExit):
        entrypoint.main(args+['manifest', '--output', str(output)])
    assert not output.exists()


def test_weekly_retry_does_not_generate_another_image(project, tmp_path, monkeypatch):
    args, run = selected(project, tmp_path, monkeypatch)
    state = Path(project[0]['state_dir'])
    simulated_controls(args, tmp_path, monkeypatch)
    releases = Path(project[0]['release_dir'])
    entrypoint.main(args+run)
    images = list(releases.glob('RUN_*/backup.sqlite.gz'))
    assert len(images)==1 and not list(releases.glob('RUN_*/backup.sqlite'))
    bodies = list((state/'dyad_backups').glob('bundle_*/tracking.json.gz'))
    assert len(bodies)==1 and not list((state/'dyad_backups').glob('bundle_*/tracking.json'))
    assert bodies[0].samefile(Path(ledger(project[0])['bundle'])/'tracking.json.gz')
    checkpoint = (state/'CURRENT_CHECKPOINT.json').read_bytes()
    with closing(connect(state, readonly=True)) as db:
        assert current(db) is None
        runner.verify_release(db, images[0].parent.name)
    monkeypatch.setattr(runner, 'input_records', lambda *_: pytest.fail('unexpected second ingest'))
    with pytest.raises(SystemExit):
        entrypoint.main(args+run)
    assert (state/'CURRENT_CHECKPOINT.json').read_bytes()==checkpoint
    assert not (state/'last_failure.json').exists()
    assert not (state/'CHECKPOINT_PENDING.json').exists()
    assert list(releases.glob('RUN_*/backup.sqlite.gz'))==images
    assert len(list((state/'checkpoints').glob('CHECKPOINT_*')))==1
    assert len(list((state/'dyad_backups').glob('bundle_*')))==1
    with closing(connect(state, readonly=True)) as db:
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0]==1


@pytest.mark.parametrize('marker', ['COORDINATED_UPDATE.json', 'CHECKPOINT_PENDING.json'])
def test_existing_recovery_blocks_new_weekly_run(project, tmp_path, monkeypatch, marker):
    args, run = selected(project, tmp_path, monkeypatch)
    path = Path(project[0]['state_dir'])/marker
    path.write_text('{}')
    with pytest.raises(SystemExit, match='journal|pending checkpoint'):
        entrypoint.main(args+run)
    assert path.read_text() == '{}'


def test_guard_rejects_automatic_pruning_and_unselected_entry(project, tmp_path, monkeypatch):
    args, _ = selected(project, tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match='explicit local activation'):
        entrypoint.main([GUARD, '--config', str(tmp_path/'selected.json'), 'checkpoint'])
    project[0]['checkpoint_policy']['latest_complete_only'] = True
    with pytest.raises(PipelineError, match='pruning'):
        entrypoint._require_compact_update(project[0], ['checkpoint'])
