import pytest

from study2 import manual_exclusion_export
from study2.analysis_eligibility import EligibilityError, sha
from study2.presentation import streaming_hash
from study2.presentation.streaming_hash import streaming_sha


@pytest.mark.parametrize('value', [
    None,
    [],
    (),
    {},
    [True, False, None, 0.0, -0.0, 1, 1.0, 2**53 + 1, 5e-324, 1.7976931348623157e308],
    {'\ue000': '<&/', '\U00010000': '合成\u0085\u2028\u2029\t\n\\"', 'nested': {}},
    list(range(257)),
    [*range(255), {'nested': ['x' * 2048, (None, {})]}, *range(260)],
    {'many_rows': [(index, [True, {'group': str(index)}]) for index in range(300)]},
])
def test_streamed_digest_is_identical(value):
    assert streaming_sha(value) == sha(value)


@pytest.mark.parametrize(('value', 'error'), [
    ({1: 'invalid key'}, 'invalid_revision_type'),
    ({'nested': [False, float('inf')]}, 'nonfinite_revision_value'),
    ([*range(257), float('nan')], 'nonfinite_revision_value'),
    ({'nested': ('\ud800',)}, 'invalid_unicode_revision_value'),
])
def test_streaming_keeps_native_refusals(value, error):
    for method in (sha, streaming_sha):
        with pytest.raises(EligibilityError, match=f'^{error}$'):
            method(value)


def test_export_cache_miss_uses_streaming_and_rechecks_changed_content(monkeypatch):
    value = {'views': [{'samples': list(range(600))}], 'control': 'before'}
    before = sha(value)
    lengths = []
    original = streaming_hash._typed_json

    def track(value):
        result = original(value)
        lengths.append(len(result))
        return result

    monkeypatch.setattr(streaming_hash, '_typed_json', track)
    with manual_exclusion_export.export_typed_hashes():
        assert manual_exclusion_export.aggregate_sha('off_snapshot', value) == before
        chunks = len(lengths)
        assert chunks > 2 and max(lengths) < 32_000
        assert manual_exclusion_export.aggregate_sha('off_snapshot', value) == before
        assert len(lengths) == chunks
        value['control'] = 'after'
        assert manual_exclusion_export.aggregate_sha('off_snapshot', value) != before
        assert len(lengths) > chunks
