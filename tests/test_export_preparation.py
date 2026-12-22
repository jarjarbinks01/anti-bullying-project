"""Hand checks for grade selection and final browser payload preparation."""
from datetime import date
import json

import numpy as np
import pandas as pd
import pytest

from study2 import static_export as export, static_grade as grade
from study2.common import plain
from test_static_grade import example, payload


def test_delivery_values_are_detached_and_only_special_types_need_plain(monkeypatch):
    class Label(str):
        pass

    data = {1: [None, True, 2, -0., 0.5, 'NaT', '<NA>', '家長<\u2028', float('nan'),
                float('-inf'), (2, 3), {'x': '0'}]}
    expected = plain(data)
    with monkeypatch.context() as mp:
        def unexpected(value):
            pytest.fail('Ordinary delivery values should use the direct path')
        mp.setattr(export, 'plain', unexpected)
        actual = export._delivery_values(data)
    assert json.dumps(actual, allow_nan=False) == json.dumps(expected, allow_nan=False)
    data[1][-1]['x'] = 'changed'
    assert actual == expected and export._delivery_values(data) == plain(data) != expected
    special = [date(2026, 1, 1), np.int64(7), np.float32(1.5), pd.NA, pd.NaT,
               Label('NaT'), {3}, {1: 'a', '1': 'b'}]
    assert export._delivery_values(special) == plain(special)


def test_grade_filters_preserve_positions_and_refuse_stale_results(monkeypatch):
    rows = example((1., 10., None, 4.), (4., 5., 6., 7.))
    rows.index = [7, 7, 2, 2, 7, 7, 3, 3]
    rows['height__status'] = ['outside_report_range'] + ['valid'] * 7
    before = rows.copy(deep=True)
    calls = []
    prepare = grade._grade_selector

    def counted(values, status):
        selector = prepare(values, status)
        def select(mask):
            calls.append(len(mask))
            return selector(mask)
        return select

    with monkeypatch.context() as mp:
        mp.setattr(grade, '_grade_selector', counted)
        first = payload(rows, mode='abcd')['views'][0]['grade']
    unique = {(m['wave'], m['variable_id']) for m in first['statistics_schema']}
    assert len(calls) == len(unique) * 2  # P3 and P4, regardless of category count
    assert first == payload(rows.reset_index(drop=True), mode='abcd')['views'][0]['grade']
    pd.testing.assert_frame_equal(rows, before, check_exact=True)
    rows.iloc[0, rows.columns.get_loc('PHQ_total')] = 9.
    assert first != payload(rows, mode='abcd')['views'][0]['grade']


@pytest.mark.parametrize('extension', [False, True])
def test_selector_counts_missing_and_outside_independently(extension):
    index = [5, 2, 5, 5]
    values = pd.Series([9., None, 2., 4.], index=index, dtype='Float64' if extension else float)
    status = pd.Series(['valid', 'outside_report_range', 'valid', 'valid'], index=index,
                       dtype='category' if extension else object)
    mask = pd.Series([False, True, True, True], index=index, dtype='boolean' if extension else bool)
    selected, outside = grade._grade_selector(values, status)(mask)
    assert list(selected) == [2., 4.] and outside == 1
    if extension:
        assert isinstance(selected, pd.Series)


def test_selector_keeps_pandas_alignment_for_a_reordered_index():
    values = pd.Series([4., 3., 2.], index=[2, 1, 0])
    status = pd.Series(['valid', 'valid', 'valid'], index=values.index)
    selected, outside = grade._grade_selector(values, status)(pd.Series([True, False, False]))
    assert list(selected) == [2.] and outside == 0


def test_changed_inputs_after_delivery_restore_entire_previous_site(tmp_path):
    from test_static_export import snapshot
    site = tmp_path / 'synthetic'
    export.write_site(snapshot(), site)

    def content():
        return {path.relative_to(site): path.read_bytes() for path in site.rglob('*') if path.is_file()}

    before = content()
    calls = []

    def verify():
        calls.append(site.is_dir())
        if len(calls) == 3:
            assert content() != before
            raise export.PipelineError('synthetic control changed')

    with pytest.raises(export.PipelineError, match='synthetic control changed'):
        export.write_site({**snapshot(), 'release_id': 'synthetic-new'}, site, verify_inputs=verify)
    assert calls == [True, False, True]
    assert content() == before and list(tmp_path.iterdir()) == [site]
