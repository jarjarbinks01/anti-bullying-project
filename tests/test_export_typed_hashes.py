from copy import deepcopy
import json

import pytest

from study2 import manual_exclusion_export as export
from study2.analysis_eligibility import EligibilityError, sha
from study2.common import file_hash


@pytest.fixture
def native_calls(monkeypatch):
    calls = []

    def count(value):
        calls.append(None)
        return sha(value)

    monkeypatch.setattr(export, 'sha', count)
    return calls


def test_reuses_equal_content_but_rehashes_mutated_values(native_calls):
    payload = {'data': [0.0, '研究', '😀']}
    original = sha(payload)
    with export.export_typed_hashes():
        assert export.aggregate_sha('off_snapshot', payload) == original
        assert export.aggregate_sha('off_snapshot', deepcopy(payload)) == original
        assert len(native_calls) == 1

        payload['data'][0] = -0.0
        assert export.aggregate_sha('off_snapshot', payload) == sha(payload) != original
        assert len(native_calls) == 2


@pytest.mark.parametrize(('valid', 'invalid', 'code'), [
    ({'1': 'value'}, {1: 'value'}, 'invalid_revision_type'),
    ({'value': '😀'}, {'value': '\ud83d\ude00'}, 'invalid_unicode_revision_value'),
    ({'value': None}, {'value': float('nan')}, 'nonfinite_revision_value'),
])
def test_invalid_data_still_reaches_native_refusal(native_calls, valid, invalid, code):
    with export.export_typed_hashes():
        assert export.aggregate_sha('on_bundle', valid) == sha(valid)
        with pytest.raises(EligibilityError, match=code):
            export.aggregate_sha('on_bundle', invalid)
    assert len(native_calls) == 2


def test_native_support_for_uncached_types_and_oversized_keys(native_calls):
    cache = export._ExportTypedHashes(max_bytes=24)
    small = {'values': [1, 2]}
    assert cache('off_scope', small) == cache('off_scope', small) == sha(small)
    for payload in ({'values': (1, 2)}, {'values': ['large' * 20]}):
        assert cache('off_scope', payload) == cache('off_scope', payload) == sha(payload)
    assert len(native_calls) == 5


def test_failed_and_independent_exports_discard_their_cache(native_calls):
    payload = {'data': ['same']}
    with pytest.raises(RuntimeError, match='interrupted'):
        with export.export_typed_hashes():
            export.aggregate_sha('on_bundle', payload)
            export.aggregate_sha('on_bundle', payload)
            raise RuntimeError('interrupted')
    export.aggregate_sha('on_bundle', payload)
    with export.export_typed_hashes():
        export.aggregate_sha('on_bundle', payload)
        export.aggregate_sha('on_bundle', payload)
    assert len(native_calls) == 3


def test_draft_entry_scopes_hashes_to_one_export(tmp_path, monkeypatch, native_calls):
    from study2 import candidate_export

    manifest = tmp_path / 'draft.json'
    manifest.write_text(json.dumps(dict(format='study2_candidate_exclusion_manifest_v1',
                                        status='draft_unapplied', revision='b' * 64)))
    spec = {'manual_manifest': {'path': str(manifest), 'sha256': file_hash(manifest)}}
    payload = {'draft': True}

    def draft_export(*args, **kwargs):
        return export.aggregate_sha('on_bundle', payload), export.aggregate_sha('on_bundle', payload)

    monkeypatch.setattr(candidate_export, '_export_candidate', draft_export)
    for attempt in range(2):
        assert candidate_export.export_candidate(spec, tmp_path / 'output') == (sha(payload), sha(payload))
        assert len(native_calls) == attempt + 1


def test_release_exact_keys_before_emission(tmp_path, native_calls, monkeypatch):
    from study2 import static_export
    from test_static_export import snapshot
    payload = {'data': ['same']}
    original = static_export.pack_snapshot
    emissions = []

    def observe(snap):
        cache = export._EXPORT_TYPED_HASHES.get()
        emissions.append(cache._key_bytes)
        return original(snap)

    monkeypatch.setattr(static_export, 'pack_snapshot', observe)
    with export.export_typed_hashes():
        expected = export.aggregate_sha('off_snapshot', payload)
        assert export._EXPORT_TYPED_HASHES.get()._key_bytes > 0
        static_export.write_site(snapshot(), tmp_path/'site')
        assert emissions and emissions[-1] == 0
        assert export._EXPORT_TYPED_HASHES.get()._key_bytes == 0
        before = len(native_calls)
        assert export.aggregate_sha('off_snapshot', payload) == expected
        assert len(native_calls) == before + 1
