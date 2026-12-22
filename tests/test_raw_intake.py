import ast
import csv
import errno
from io import BytesIO
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from contextlib import closing

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from study2 import common, entrypoint, journal_retirement
from study2.adapters import input_records, make_manifest, mapping_module
from study2.common import PipelineError, file_hash
from study2.raw_intake import FORMAT, FUTURE_FORMAT, MAPPING_DIR, MAPPING_FILES, OUTPUT_NAMES, ROUTES, SCHOOLS, prepare, read_xlsx
from study2.raw_intake import QUALTRICS_PROFILES
from study2.store import connect


def write_csv(path, role, wave, *, complete_id=None, household='Father, Mother'):
    role_keys = {'student': ['QID9_1', 'QID39_TEXT', 'QID40_TEXT', 'QID12'],
                 'parent': ['QID51_1', 'QID66_TEXT', 'QID67_TEXT', 'QID54']}[role]
    columns = ['_recordId', 'finished', 'progress', 'startDate', 'recordedDate', 'endDate',
               'QID3_1', 'QID37_1', 'QID30_1', 'source', *role_keys]
    rid = complete_id or f'synthetic-{role}-{wave}-complete'
    row = [' TRUE ', ' 100.0 ', '2026-10-12 08:30:00', '', '2026-10-12 09:00:00',
           'Synthetic online school', 'Strongly agree', 'Several days', 'fixture-origin',
           '2014-06-10 16:00:00', '852 1234 5678', 'test007@example.org',
           household if role == 'student' else 'Mother']
    # All reviewed consumed columns exist, even where this tiny response is blank.
    extra = sorted(QUALTRICS_PROFILES[f'qualtrics_{role}_{wave.lower()}'][1] - set(columns))
    split = len(columns) - len(role_keys)
    columns[split:split] = extra
    row[split - 1:split - 1] = [''] * len(extra)
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['Renamed display label'] * len(columns))
        writer.writerow([f'Fixture question {wave}'] * len(columns))
        writer.writerow([json.dumps({'ImportId': col}) for col in columns])
        writer.writerow([rid, *row])
        writer.writerow([f'{rid}-not-finished', 'False', *row[1:]])
        writer.writerow([f'{rid}-short', row[0], '99', *row[2:]])
    return rid


def build_inputs(root):
    """Create 18 synthetic raw files and a complete local manifest for CLI tests."""
    raw = root / '1.1_raw_file'
    raw.mkdir(parents=True)
    sources = []

    def pin(key, path, role, wave, mapping, sheet=0):
        sources.append({'source_id': key, 'file': path.name, 'sha256': file_hash(path),
                        'mapping': mapping, 'role': role, 'wave': wave, 'sheet': sheet})

    for role in ('student', 'parent'):
        legacy = raw / f'{role}_panel_responses_1.xlsx'
        surveys = [f'panel_{"student" if role == "student" else "parents"}_{wave.lower()}_synthetic (Wave {index})'
                   for index, wave in enumerate(('T0', 'T1'))]
        if role == 'student':
            surveys += ['panel_parents_t1_synthetic (Wave 1)', 'unrelated survey']
        pd.DataFrame([{'問卷': survey, '學校': 'Synthetic legacy school', 'Created on': '2025-01-03T09:15:00',
                       'Updated on': '2025-01-04T09:15:00', '答案': repr({
                           'panel_student_family_quality_of_life_01': 2, 'mh_2023_05_01_01': 3})}
                      for survey in surveys]).to_excel(legacy, index=False)
        pin(f'legacy_{role}', legacy, role, 'survey', 'legacy_system')
        for wave in ('T0', 'T1'):
            file = raw / f'Study 2 {role.title()} Survey {wave}_old.csv'
            write_csv(file, role, wave)
            pin(f'qualtrics_{role}_{wave.lower()}', file, role, wave, 'qualtrics', None)
        for kind, (family, wave) in {'paper': ('paperform', 'flag'), 'swd': ('socialworkdream', 'unassigned')}.items():
            for batch, suffix in [('original', ''), ('log2', '_log2')]:
                stem = '_final' if kind == 'paper' else ' (Social Work Dream)'
                file = raw / f'HKU_2026_{role.title()}{stem}{suffix}.xlsx'
                row = {f'{role}_FQOL_{i:02d}': 3 for i in range(1, 22)}
                row.update({f'{role}_PHQ_01': 2, 'complete_T0_(Y/N)': ' y ' if batch == 'log2' or kind == 'swd' else 'N'})
                signature_date = f'2020-0{2 if kind == "paper" else 3}-0{1 if batch == "original" else 2}'
                if role == 'student':
                    row.update(student_demographics_01='Synthetic paper school', student_demographics_02=3,
                               student_demographics_06='2014-06-11', contact_from_student='12345678 / 23456789',
                               sign_date=signature_date)
                else:
                    row.update(parent_demographics_06=1, parent_demographics_03='1990-02-12',
                               sign_date_1=signature_date, contact_from_parent_01='12345678')
                    row['school_from_parent' if kind == 'paper' else 'SCHOOL'] = 'Synthetic paper school'
                rows = [row]
                if kind == 'paper' and batch == 'original':
                    rows += [row.copy(), {'ignored_fixture_column': 'sparse'}]
                pd.DataFrame(rows).to_excel(file, index=False)
                pin(f'{kind}_{role}_{batch}', file, role, wave, family)

    for code, (school, _) in SCHOOLS.items():
        if code == 'loksin':
            for role in ('student', 'parent'):
                file = raw / f'樂善堂劉德{role}.xlsx'
                row = {f'{role}_FQOL_{i:02d}': 5 for i in range(1, 22)}
                row[f'{role}_demographics_03'] = 1
                pd.DataFrame([row]).to_excel(file, index=False)
                pin(f'school_{code}_{role}', file, role, 'T0', 'school_direct')
        else:
            file = raw / f'(T0){school}.xlsx'
            student = {'School Name': f'Synthetic batch {code}', '18(1)': '12345678', '18(2)': '23456789',
                       '12(1)': 2, '12(2)': 999}
            student.update({f'17({i})': 4 for i in range(1, 22)})
            parent = {'School Name': f'Synthetic batch {code}', 'Student phone no.': '12345678', 'Parent phone no.': '23456789',
                      'Parent email': 'school@example.org', '15(1)': 3}
            parent.update({f'20({i})': 4 for i in range(1, 22)})
            with pd.ExcelWriter(file, engine='openpyxl') as writer:
                pd.DataFrame([student, {'18(1)': '12345678', '12(2)': 999}]).to_excel(writer, sheet_name='student_sheet', index=False)
                pd.DataFrame([parent]).to_excel(writer, sheet_name='parent_sheet', index=False)
            for role in ('student', 'parent'):
                pin(f'school_{code}_{role}', file, role, 'T0', 'school_question', f'{role}_sheet')
    manifest = root / 'raw-manifest.json'
    write_manifest(manifest, {'format': FORMAT,
                              'mappings': {n: file_hash(MAPPING_DIR / n) for n in MAPPING_FILES}, 'sources': sources})
    return raw, manifest


def write_manifest(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def change_pin(manifest, source_id, **changes):
    value = json.loads(manifest.read_text())
    entry = next(row for row in value['sources'] if row['source_id'] == source_id)
    entry.update(changes)
    write_manifest(manifest, value)
    return entry


@pytest.fixture
def inputs(tmp_path):
    return build_inputs(tmp_path)


def command(raw, manifest, out):
    return [sys.executable, '-B', '-m', 'study2', 'prepare-raw-intake', '--manifest', str(manifest),
            '--raw-dir', str(raw), '--output-dir', str(out)]


def frames(path):
    return {letter: pd.read_excel(path / name) for letter, name in OUTPUT_NAMES.items()}


@pytest.fixture
def future_inputs(inputs):
    raw, manifest = inputs
    paper = mapping_module(MAPPING_DIR / '1.3.1_standardise_paperform_data.py')
    for role in ('student', 'parent'):
        raw_fields = list(getattr(paper, role.upper() + '_MAP_SWD'))
        scales = [name for name in getattr(paper, role.upper() + '_COLUMNS')
                  if name.startswith(tuple(f'{role}_{scale}_' for scale in ('PHQ', 'TBV', 'TBP', 'CBV', 'CBP', 'FQOL', 'SEC')))]
        for batch in ('original', 'log2'):
            key = f'swd_{role}_{batch}'
            entry = change_pin(manifest, key)
            path = raw / entry['file']
            source = pd.read_excel(path).iloc[0].to_dict()
            source.pop('student_demographics_01' if role == 'student' else 'SCHOOL')
            collector = 'SCHOOL1' if role == 'student' else 'SCHOOL(X)' if batch == 'original' else 'SCHOOL'
            school = 'student_demographics_01' if role == 'student' else 'SCHOOL'
            for name in [*raw_fields, *scales]:
                if name != school:
                    source.setdefault(name, None)
            source.update(respondent_id='synthetic-paper-1', BATCH=batch)
            source['consent_(Y/N)'] = 'Y'
            source[f'ref_no_{role}'] = 'synthetic-reference'
            if role == 'student':
                prefix = ['respondent_id', 'BATCH', collector, 'ref_no_student', 'consent_(Y/N)',
                          'sign_date', 'complete_T0_(Y/N)', school]
                school_column = 8
            else:
                prefix = ['respondent_id', 'BATCH', collector, school, 'Class', 'ref_no_parent',
                          'consent_(Y/N)', 'sign_date_1']
                school_column = 4
                source.pop('complete_T0_(Y/N)')
                source['student_consent_(Y/N)'] = 'Y'
                source['sign_date_2'] = '2020-03-02'
            headers = prefix + [name for name in source if name not in prefix]
            answers = ['  Fixture SWD alias  ']
            if role == 'parent' and batch == 'log2':
                answers += ['NA', None]
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(headers)
            for answer in answers:
                row = [source.get(name) for name in headers]
                row[2] = 'Social Work Dream'
                row[school_column - 1] = answer
                sheet.append(row)
            workbook.save(path)
            change_pin(manifest, key, sha256=file_hash(path))
    for slot, title, heading, positions in [
        ('school_tungwah_parent', 'parent_sheet', 'Do before', (7, 12)),
        ('school_loksin_student', 'Sheet1', 'ref_no_student', (1, 2)),
        ('school_loksin_parent', 'Sheet1', 'ref_no_parent', (1, 2)),
    ]:
        entry = change_pin(manifest, slot)
        path = raw / entry['file']
        with closing(load_workbook(path)) as workbook:
            worksheet = workbook[title]
            for col in positions:
                worksheet.insert_cols(col)
                worksheet.cell(1, col, heading)
            workbook.save(path)
        new_hash = file_hash(path)
        change_pin(manifest, slot, sha256=new_hash)
        if slot == 'school_tungwah_parent':
            change_pin(manifest, 'school_tungwah_student', sha256=new_hash)
    dictionary = manifest.with_name('fixture-school-dictionary.xlsx')
    row = {'raw_name': 'Fixture SWD alias', 'normalized_key': 'fixture swd alias',
           'canonical_school_name': 'Fixture canonical school', 'action': 'map',
           'school_type': 'primary', 'school_sex': 'CO-ED', 'school_district': 'Fixture district', 'school_religion': ''}
    pd.DataFrame([row, {**row, 'raw_name': 'Social Work Dream', 'normalized_key': 'social work dream',
                        'canonical_school_name': '', 'action': 'delete'}]).to_excel(dictionary, index=False)
    value = json.loads(manifest.read_text())
    value.update(format=FUTURE_FORMAT, school_dictionary={'file': dictionary.name, 'sha256': file_hash(dictionary)})
    write_manifest(manifest, value)
    return raw, manifest, dictionary


def test_future_swd_cli_keeps_pinned_inputs_and_school_values(tmp_path, future_inputs):
    raw, manifest, dictionary = future_inputs
    newer_id = write_csv(raw / 'Study 2 Student Survey T0_new.csv', 'student', 'T0',
                         complete_id='synthetic-unpinned-newer-export')
    output = tmp_path / 'future-prepared'
    cli = command(raw, manifest, output)
    preview = subprocess.run([*cli[:-2], '--preview'], capture_output=True, text=True, check=True)
    summary = json.loads(preview.stdout)
    assert summary['status'] == 'preview'
    assert not output.exists() and not list(tmp_path.glob('.study2-intake-*'))
    run = subprocess.run(cli, capture_output=True, text=True, check=True)
    assert json.loads(run.stdout)['status'] == 'prepared'
    receipt = json.loads((output / 'raw-intake-receipt.json').read_text())
    swd = receipt['future_swd']
    assert receipt['intake_format'] == FUTURE_FORMAT and swd == summary['future_swd']
    assert swd['school_dictionary']['sha256'] == file_hash(dictionary)
    assert swd['retained_school_lookup'] == {
        'student': {'mapped': 2, 'unmapped': 0, 'missing': 0, 'dictionary_delete': 0},
        'parent': {'mapped': 2, 'unmapped': 1, 'missing': 1, 'dictionary_delete': 0},
    }
    for slot, source in swd['sources'].items():
        role = slot.split('_')[1]
        assert source['respondent_school_column'] == (8 if role == 'student' else 4)
        assert source['route'] == ('A' if role == 'student' else 'B')
        assert source['survey_mode'] == 'paper_form' and source['collecting_organisation'] == 'Social Work Dream'
    for letter, role in [('A', 'student'), ('B', 'parent')]:
        frame = pd.read_excel(output / OUTPUT_NAMES[letter], keep_default_na=False)
        schools = frame.loc[frame['Survey'].eq(f'socialworkdream_{role}')]
        expected = ['  Fixture SWD alias  '] * 2 + (['NA', ''] if role == 'parent' else [])
        assert schools['school_from_student'].tolist() == schools['school_from_parent'].tolist() == expected
        assert schools[f'{role}_FQOL_02'].tolist() == [4] * len(expected)
        assert not {'survey_mode', 'collecting_organisation'} & set(frame.columns)
        if role == 'student':
            assert 'synthetic-student-T0-complete' in ' '.join(frame['student_answer'])
            assert newer_id not in ' '.join(frame['student_answer'])
    assert not any(pd.read_excel(output / OUTPUT_NAMES[letter], usecols=['Survey'])['Survey']
                   .str.startswith('socialworkdream_').any() for letter in ('C', 'D'))


@pytest.mark.parametrize(('case', 'message'), [
    ('layout', 'Unexpected SWD layout: swd_parent_log2, respondent_school, expected 1 field at column 4'),
    ('missing_consumed', 'Missing required SWD headers: swd_parent_log2, fields=1 (parent_FQOL_02)'),
    ('renamed_consumed', 'Missing required SWD headers: swd_parent_log2, fields=1 (parent_FQOL_02)'),
    ('added_column', 'Unexpected SWD headers: swd_parent_log2, fields=1'),
    ('added_unnamed', 'Unexpected SWD headers: swd_parent_log2'),
    ('swapped', 'Unexpected SWD collector: swd_parent_log2, collector, rows=1'),
    ('copied_collector', 'Ambiguous SWD values: swd_parent_log2, respondent_school contains collector, rows=1'),
    ('household', 'Unmapped Qualtrics choices in qualtrics_student_t1: QID12 (distinct_choices=1)'),
    ('dictionary', 'Source checksum mismatch: school_dictionary'),
    ('existing', 'Output directory already exists'),
])
def test_future_swd_cli_refuses_unsafe_inputs(tmp_path, future_inputs, case, message):
    raw, manifest, dictionary = future_inputs
    output = tmp_path / 'future-prepared'
    if case == 'existing':
        output.mkdir()
        (output / 'sentinel').write_bytes(b'accepted fixture output')
    elif case == 'dictionary':
        with dictionary.open('ab') as file:
            file.write(b'changed after manifest')
    elif case == 'household':
        export = raw / 'Study 2 Student Survey T1_old.csv'
        write_csv(export, 'student', 'T1', household='親戚')
        change_pin(manifest, 'qualtrics_student_t1', sha256=file_hash(export))
    else:
        entry = change_pin(manifest, 'swd_parent_log2')
        path = raw / entry['file']
        with closing(load_workbook(path)) as workbook:
            worksheet = workbook.active
            if case == 'layout':
                worksheet['D1'] = 'fixture unexpected heading'
            elif case in {'missing_consumed', 'renamed_consumed'}:
                header = next(cell for cell in worksheet[1] if cell.value == 'parent_FQOL_02')
                if case == 'missing_consumed':
                    worksheet.delete_cols(header.column)
                else:
                    header.value = 'fixture unregistered raw field'
            elif case in {'added_column', 'added_unnamed'}:
                column = worksheet.max_column + 1
                if case == 'added_column':
                    worksheet.cell(1, column, 'fixture unregistered raw field')
                worksheet.cell(2, column, 'fixture unregistered source value')
            elif case == 'swapped':
                worksheet['C2'], worksheet['D2'] = worksheet['D2'].value, worksheet['C2'].value
            else:
                worksheet['D2'] = worksheet['C2'].value
            workbook.save(path)
        change_pin(manifest, 'swd_parent_log2', sha256=file_hash(path))
    run = subprocess.run(command(raw, manifest, output), capture_output=True, text=True)
    assert run.returncode == 1 and message in run.stderr
    for sensitive in ('Fixture SWD alias', 'fixture unexpected heading', 'fixture unregistered raw field',
                      'fixture unregistered source value', '親戚'):
        assert sensitive not in run.stderr
    if case == 'existing':
        assert {file.name: file.read_bytes() for file in output.iterdir()} == {'sentinel': b'accepted fixture output'}
    else:
        assert not output.exists()
    assert not list(tmp_path.glob('.study2-intake-*'))


def worksheet_bytes(headings):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'parent_sheet'
    sheet.append(headings)
    sheet.append(list(range(1, len(headings) + 1)))
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_question_school_ignores_exact_duplicate_signature_headers_like_legacy():
    data = worksheet_bytes(['Y of sign', 'Y of sign', 'M of sign', 'M of sign',
                            'D of sign', 'D of sign', 'D of sign', '14(1)'])
    with pd.ExcelFile(BytesIO(data), engine='openpyxl') as excel:
        actual = read_xlsx(excel, 'parent_sheet', 'school_caritas_parent')
    legacy = pd.read_excel(BytesIO(data), sheet_name='parent_sheet', engine='openpyxl')
    pd.testing.assert_frame_equal(actual, legacy, check_exact=True)
    assert list(actual.columns) == ['Y of sign', 'Y of sign.1', 'M of sign', 'M of sign.1',
                                    'D of sign', 'D of sign.1', 'D of sign.2', '14(1)']


@pytest.mark.parametrize('names, slot', [
    (['14(1)', '14(1)'], 'school_caritas_parent'),
    (['sign_date', 'sign_date'], 'school_caritas_parent'),
    (['sign_date_1', 'sign_date_1'], 'school_caritas_parent'),
    (['Y of sign', 'Y of sign '], 'school_caritas_parent'),
    (['Y of sign', 'Y of sign'], 'school_loksin_parent'),
    (['Fixture A', 'Fixture B', 'SCHOOL', 'SCHOOL'], 'swd_parent_log2'),
])
def test_duplicate_school_headers_outside_exact_signature_scope_refuse(names, slot):
    with pd.ExcelFile(BytesIO(worksheet_bytes(names)), engine='openpyxl') as excel:
        with pytest.raises(PipelineError, match=f'Duplicate worksheet headers: {slot}'):
            read_xlsx(excel, 'parent_sheet', slot)


@pytest.mark.parametrize('prefix', [
    ['--activation', 'selector.json'],
    ['--activation', 'selector.json', '--runtime-info'],
    ['--require-compact-archives'],
    ['--require-compact-archives', '--runtime-info'],
    ['--require-compact-archives', '--activation', 'selector.json'],
    ['--require-compact-archives', '--activation', 'selector.json', '--runtime-info'],
    ['--require-compact-archives', '--activation', 'selector.json', '--runtime-info', '--runtime-info'],
    ['--activation', 'selector.json', '--config', 'config.json', '--runtime-info'],
    ['--config', 'config.json'],
    ['--runtime-info', '--config', 'config.json'],
    ['--config=config.json', '--runtime-info'],
])
def test_runtime_options_refuse_intake_before_access(monkeypatch, prefix):
    def forbidden(*args, **kwargs):
        pytest.fail('Raw intake must not read runtime state or dispatch a runtime command')

    monkeypatch.setattr(entrypoint, 'prepare_activation', forbidden)
    monkeypatch.setattr(common, 'load_config', forbidden)
    monkeypatch.setattr(entrypoint, 'dispatch', forbidden)
    with pytest.raises(SystemExit, match='Use prepare-raw-intake without runtime options'):
        entrypoint.main([*prefix, 'prepare-raw-intake', '--manifest', 'fixture.json'])


def test_output_race_preserves_new_empty_destination(tmp_path, inputs, monkeypatch):
    raw, manifest = inputs
    out = tmp_path / 'prepared'
    real_rename = journal_retirement.exclusive_rename
    created = []

    def create_competing_directory(fd, source, destination):
        assert not Path(source).is_absolute() and destination == out.name
        os.mkdir(destination, dir_fd=fd)
        created.append(os.stat(destination, dir_fd=fd).st_ino)
        real_rename(fd, source, destination)

    monkeypatch.setattr(journal_retirement, 'exclusive_rename', create_competing_directory)
    with pytest.raises(PipelineError, match='Output directory already exists'):
        prepare(manifest, raw, out)
    assert created == [out.stat().st_ino]
    assert list(out.iterdir()) == []
    assert not list(tmp_path.glob('.study2-intake-*'))


@pytest.mark.parametrize('failure, reason', [
    (journal_retirement.RetirementError('unsupported_platform'), 'unavailable on this platform'),
    (OSError(errno.ENOTSUP, 'unsupported'), 'unsupported for this directory'),
])
def test_unsupported_exclusive_install_refuses_output(tmp_path, inputs, monkeypatch, failure, reason):
    raw, manifest = inputs
    out = tmp_path / 'prepared'

    def unavailable(*args):
        raise failure

    monkeypatch.setattr(journal_retirement, 'exclusive_rename', unavailable)
    with pytest.raises(PipelineError, match=reason):
        prepare(manifest, raw, out)
    assert not out.exists()
    assert not list(tmp_path.glob('.study2-intake-*'))


def test_raw_preparation_routes_and_serializes_to_canonical_workbooks(tmp_path, inputs):
    raw, manifest = inputs
    write_csv(raw / 'Study 2 Student Survey T0_newer.csv', 'student', 'T0', complete_id='synthetic-competing')
    (raw / 'student_panel_responses_9999.xlsx').write_text('synthetic competing legacy file')
    out = tmp_path / 'prepared'
    run = subprocess.run(command(raw, manifest, out), capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['status'] == 'prepared'
    final = frames(out)
    receipt = json.loads((out / 'raw-intake-receipt.json').read_text())
    assert len(receipt['sources']) == 20
    assert len({s['file'] for s in receipt['sources']}) == 18
    for key, (role, wave) in ROUTES.items():
        frame = final[key]
        online = frame[frame.Survey.str.contains('qualtrics')].iloc[0]
        payload = ast.literal_eval(online[f'{role}_answer'])
        assert payload['qualtrics_response_id'] == f'synthetic-{role}-{wave}-complete'
        assert payload['QID37_1'] == 'Strongly agree' and payload['source'] == 'fixture-origin'
        assert online['建立時間'] == '2026-10-12T14:30:00+00:00' and pd.isna(online['更新時間'])
        assert online[f'{role}_FQOL_01'] == 5 and online[f'{role}_PHQ_01'] == 1
        assert online.contact_01 == 12345678
        assert list(frame.columns).count(f'{role}_answer') == 1
        assert 'school-name_01' not in frame and 'source_id' not in frame
        date_column = 'student_demographics_06' if role == 'student' else 'adult_demographics_03'
        assert online[date_column] == '2014-06-11'
        assert receipt['outputs'][key]['sha256'] == file_hash(out / OUTPUT_NAMES[key])
        assert receipt['outputs'][key]['completed_qualtrics_rows'] == 1
        assert receipt['tally'][f'qualtrics_{role}_{wave.lower()}']['input_rows'] == 3
        paper = frame[frame.Survey.eq(f'paperform_{role}_{wave.lower()}')]
        assert len(paper) == (2 if wave == 'T0' else 1)
        assert paper[f'{role}_FQOL_01'].tolist() == [4] * len(paper)
        assert paper['建立時間'].tolist() == [f'2026-0{2 if wave == "T0" else 3}-01'] * len(paper)
        if wave == 'T0':
            expected_labels = [f'separate_data_{role}_{name}_t0' for name, _ in SCHOOLS.values()]
            assert frame.Survey.tail(5).tolist() == expected_labels + [f'socialworkdream_{role}'] * 2
            assert frame['建立時間'].tail(5).tolist() == ['2025-06-01', '2025-06-01', '2026-05-01', '2026-02-01', '2026-03-01']
            assert frame[f'{role}_FQOL_01'].tail(5).tolist() == [4, 4, 5, 4, 4]
        else:
            assert not frame.Survey.str.startswith(('socialworkdream', 'separate_data')).any()
    assert final['A'].iloc[0]['student_FQOL_01'] == 3
    assert final['A'].iloc[0]['建立時間'] == '2025-01-03T09:15:00'
    assert pd.isna(final['A'][final['A'].Survey.str.startswith('separate_data')].iloc[0]['student_PHQ_02'])
    assert final['D'].Survey.tolist()[:2] == ['panel_parents_t1_synthetic (Wave 1)'] * 2


@pytest.mark.parametrize('case, expected', [
    ('missing', 'Source unavailable: qualtrics_student_t0'),
    ('wrong_wave', 'Wrong mapping, role, wave or sheet for qualtrics_student_t0'),
    ('wrong_role', 'Qualtrics metadata or role does not match qualtrics_student_t0'),
    ('changed', 'Source checksum mismatch: qualtrics_student_t0'),
    ('unmapped', 'Unmapped Qualtrics choices in qualtrics_student_t0: QID12'),
    ('repeated', 'Repeated source slot: qualtrics_student_t0'),
])
def test_invalid_pin_or_shape_leaves_previous_outputs_untouched(tmp_path, inputs, case, expected):
    raw, manifest = inputs
    out = tmp_path / 'prepared'
    out.mkdir()
    before = {name: f'prior fixture bytes for {name}'.encode() for name in OUTPUT_NAMES.values()}
    for name, body in before.items():
        (out / name).write_bytes(body)
    file = raw / 'Study 2 Student Survey T0_old.csv'
    if case == 'missing':
        file.unlink()
    elif case == 'wrong_wave':
        change_pin(manifest, 'qualtrics_student_t0', wave='T1')
    elif case == 'wrong_role':
        write_csv(file, 'parent', 'T0', complete_id='synthetic-mislabelled')
        change_pin(manifest, 'qualtrics_student_t0', sha256=file_hash(file))
    elif case == 'changed':
        write_csv(file, 'student', 'T0', complete_id='synthetic-edited')
    elif case == 'unmapped':
        write_csv(file, 'student', 'T0', household='Relative fixture option')
        change_pin(manifest, 'qualtrics_student_t0', sha256=file_hash(file))
    else:
        value = json.loads(manifest.read_text())
        value['sources'].append(next(row for row in value['sources'] if row['source_id'] == 'qualtrics_student_t0'))
        write_manifest(manifest, value)
    run = subprocess.run(command(raw, manifest, out), capture_output=True, text=True)
    assert run.returncode == 1 and expected in run.stderr
    assert 'Relative fixture option' not in run.stderr and 'synthetic-mislabelled' not in run.stderr
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before
    assert not list(tmp_path.glob('.study2-intake-*'))


def test_merged_adapter_preserves_existing_identity_occurrences_and_refuses_edits(tmp_path, inputs):
    raw, manifest = inputs
    out, extended = tmp_path / 'prepared', tmp_path / 'extended'
    prepare(manifest, raw, out)
    original = frames(out)
    cfg = {'project_root': str(tmp_path), 'source_folder': out.name, 'mapping_dir': str(MAPPING_DIR),
           'mapping_hashes': {name: file_hash(MAPPING_DIR / name) for name in MAPPING_FILES},
           'sources': [dict(source_id=f'merged_{role}_{wave}', kind='merged', role=role, wave=wave,
                            pattern=OUTPUT_NAMES[key], columns=list(original[key].columns))
                       for key, (role, wave) in ROUTES.items()]}
    with closing(connect(tmp_path / 'synthetic-state')) as db:
        first = input_records(cfg, make_manifest(cfg), db)
        db.commit()
        stable = {r['submission_id']: r['version_id'] for r in first}
        a = [r for r in first if r['source_label'] == 'paperform_student_t0']
        assert len(a) == 2 and a[0]['raw_hash'] == a[1]['raw_hash'] and a[0]['submission_id'] != a[1]['submission_id']
        assert a[0]['date_basis'] == 'batch_assigned_creation' and a[0]['time_confidence'] == 'accepted_creation_time'
        assert a[0]['answer']['student_FQOL_01'] == 4

        # Add a distinct online row before the previous Qualtrics/paper blocks.
        file = raw / 'student_panel_responses_1.xlsx'
        old = pd.read_excel(file)
        extra = old.iloc[[0]].assign(**{'Created on': '2025-01-10T09:15:00'})
        pd.concat([extra, old], ignore_index=True).to_excel(file, index=False)
        change_pin(manifest, 'legacy_student', sha256=file_hash(file))
        prepare(manifest, raw, extended)
        cfg['source_folder'] = extended.name
        second = input_records(cfg, make_manifest(cfg), db)
        db.commit()
        actual = {r['submission_id']: r['version_id'] for r in second}
        assert len(actual) == len(stable) + 1 and stable.items() <= actual.items()

        # Reordering all canonical rows preserves registry identity and duplicates.
        path = extended / OUTPUT_NAMES['A']
        pd.read_excel(path).iloc[::-1].to_excel(path, index=False)
        third = input_records(cfg, make_manifest(cfg), db)
        assert actual == {r['submission_id']: r['version_id'] for r in third}

        edited = pd.read_excel(path)
        index = edited.index[edited.Survey.eq('paperform_student_t0')][0]
        edited.loc[index, 'student_FQOL_01'] = 1
        edited.to_excel(path, index=False)
        with pytest.raises(PipelineError, match='edited/deleted'):
            input_records(cfg, make_manifest(cfg), db)


@pytest.fixture
def revised_inputs(tmp_path, future_inputs):
    import hashlib
    from study2.raw_intake import CONSENT, T0_V2_FORMAT, NEW_FIELDS
    raw, manifest, dictionary = future_inputs
    doc = json.loads(manifest.read_text())
    doc['format'] = T0_V2_FORMAT
    def read(path):
        with path.open(encoding='utf-8-sig', newline='') as handle:
            return list(csv.reader(handle))
    def write(path, rows):
        with path.open('w', encoding='utf-8-sig', newline='') as handle:
            csv.writer(handle).writerows(rows)
    for role in ('student', 'parent'):
        slot = next(e for e in doc['sources'] if e['source_id'] == f'qualtrics_{role}_t0')
        rows = read(raw / slot['file'])
        ids = [json.loads(x)['ImportId'] for x in rows[2]]
        consent = ['QID2'] if role == 'student' else list(CONSENT)
        fields = sorted((NEW_FIELDS[role] | {'SchoolName', *consent}) - set(ids))
        rows[0] += fields
        rows[1] += fields
        rows[2] += [json.dumps({'ImportId': name}) for name in fields]
        ids += fields
        rows[1][ids.index('QID4_TEXT')] = '1.2 班別' if role == 'student' else '1.2 年級'
        eligible = [*rows[3], *[''] * len(fields)]
        eligible[0] = f'new-{role}-t0'
        eligible[ids.index('QID4_TEXT')] = '1A'
        eligible[ids.index('SchoolName')] = 'fictional embedded school'
        for field in consent:
            eligible[ids.index(field)] = CONSENT[field]
        for field in NEW_FIELDS[role]:
            eligible[ids.index(field)] = 'omit-new-source-only-value'
        ambiguous = eligible.copy()
        ambiguous[0] += '-ambiguous'
        ambiguous[ids.index('QID4_TEXT')] = 'unparseable'
        no_consent = eligible.copy()
        no_consent[0] += '-held'
        no_consent[ids.index('QID2')] = ''
        new = raw / f'New Study 2 {role.title()} T0_fixture.csv'
        write(new, [*rows[:3], eligible, ambiguous, no_consent])
        doc['sources'].append({**slot, 'source_id': slot['source_id'] + '_new', 'file': new.name,
                               'sha256': file_hash(new)})
    t1 = next(e for e in doc['sources'] if e['source_id'] == 'qualtrics_student_t1')
    data = read(raw / t1['file'])
    ids = [json.loads(x)['ImportId'] for x in data[2]]
    archived = []
    for index in range(7):
        row = data[3].copy()
        row[0] = f'synthetic-approved-t1-{index}'
        row[ids.index('QID12')] = 'Father, 親戚'
        archived.append(row)
    prior = raw / '_archive' / 'Study 2 Student Survey T1_prior.csv'
    prior.parent.mkdir()
    write(prior, [*data[:3], *archived])
    doc['historical_student_t1'] = {'file': prior.name, 'sha256': file_hash(prior)}
    new = archived[0].copy()
    new[0] = 'genuinely-new-student-t1'
    write(raw / t1['file'], [*data[:3], *archived, new])
    t1['sha256'] = file_hash(raw / t1['file'])
    write_manifest(manifest, doc)
    authority = tmp_path / 'independent-approval'
    authority.mkdir()
    historical_manifest = {'format': FORMAT, 'mappings': doc['mappings'],
                           'sources': [e.copy() for e in doc['sources'] if not e['source_id'].endswith('_new')]}
    historical_slot = next(e for e in historical_manifest['sources'] if e['source_id'] == 'qualtrics_student_t1')
    historical_slot.update(doc['historical_student_t1'])
    manifest_name = 'REAL_REHEARSAL_MANIFEST.private.json'
    evidence_name = 'QID12_HISTORICAL_CODE_EVIDENCE.private.json'
    write_manifest(authority / manifest_name, historical_manifest)
    write_manifest(authority / evidence_name, {'comparison': {
        'completed_qid12_affected': 7, 'one_exact_historical_match': 7, 'same_qid12_payload': 7,
        'same_qualtrics_student_t1_route': 7, 'missing': 0, 'duplicate_matches': 0, 'missing_known_codes': 0}})
    approval = authority / 'synthetic-approved-handoff.json'
    write_manifest(approval, {'authorization_scope': 'Invented test authority only',
        'sha256': {name: file_hash(authority / name) for name in (manifest_name, evidence_name)},
        'qid12': {'approved_completed_count': 7, 'legacy_code_for_replay': 5,
                  'approved_exact_set_sha256': hashlib.sha256(json.dumps(sorted(r[0] for r in archived),
                      ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()}})
    return raw, manifest, ['--historical-approval', str(approval),
                           '--historical-approval-sha256', file_hash(approval)]


def test_revised_t0_and_archived_t1_share_the_existing_adapter(tmp_path, revised_inputs):
    from study2.raw_intake import T0_V2_FORMAT
    raw, manifest, authority = revised_inputs
    out = tmp_path / 'v2'
    proc = subprocess.run(command(raw, manifest, out) + authority, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    receipt = json.loads((out / 'raw-intake-receipt.json').read_text())
    assert receipt['intake_format'] == T0_V2_FORMAT
    assert receipt['historical_approval_sha256'] == authority[-1]
    assert receipt['tally']['qualtrics_student_t0_new']['finished_without_recorded_consent'] == 1
    assert receipt['tally']['qualtrics_parent_t0_new']['finished_without_recorded_consent'] == 1
    assert receipt['tally']['qualtrics_student_t1']['historical_household_codes_preserved'] == 7
    for letter, role in [('A', 'student'), ('B', 'parent')]:
        x = pd.read_excel(out / OUTPUT_NAMES[letter])
        payload = x[f'{role}_answer'].fillna('').astype(str)
        for suffix, grade in [('', 1), ('-ambiguous', None)]:
            row = x.loc[payload.str.contains(re.escape(f"new-{role}-t0{suffix}'"), regex=True)].iloc[0]
            field = 'student_demographics_01' if role == 'student' else 'adult_demographics_01'
            assert pd.isna(row[field]) if grade is None else int(row[field]) == grade
        assert not payload.str.contains('omit-new-source-only-value|-held').any()
    c = pd.read_excel(out / OUTPUT_NAMES['C'])
    rows = c.loc[c['student_answer'].fillna('').str.contains('親戚')]
    assert rows['student_demographics_08'].tolist() == ['0,5'] * 7 + ['0,6']


def edit_csv(path, edit):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.reader(handle))
    edit(rows)
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        csv.writer(handle).writerows(rows)


def refuse_cli(raw, manifest, out, message, authority=()):
    result = subprocess.run(command(raw, manifest, out) + list(authority), capture_output=True, text=True)
    assert result.returncode == 1 and message in result.stderr, result.stderr
    assert not out.exists() and not list(out.parent.glob('.study2-intake-*'))
    assert 'synthetic-approved' not in result.stderr and 'genuinely-new' not in result.stderr


@pytest.mark.parametrize('role,wave,field,operation', [
    (role, wave, field, operation)
    for role, identity in [('student', 'QID6'), ('parent', 'QID54')]
    for wave in ('T0', 'T1')
    for field, operation in [(identity, 'remove'), ('QID30_1', 'rename')]
])
def test_cli_refuses_consumed_schema_drift(tmp_path, inputs, role, wave, field, operation):
    raw, manifest = inputs
    slot = f'qualtrics_{role}_{wave.lower()}'
    entry = change_pin(manifest, slot)
    file = raw / entry['file']
    def drift(rows):
        index = next(i for i, value in enumerate(rows[2]) if json.loads(value)['ImportId'] == field)
        if operation == 'rename':
            rows[2][index] = json.dumps({'ImportId': field + '_UNREVIEWED'})
        else:
            for row in rows:
                row.pop(index)
    edit_csv(file, drift)
    change_pin(manifest, slot, sha256=file_hash(file))
    refuse_cli(raw, manifest, tmp_path / 'refused', 'Qualtrics schema requires review')


@pytest.mark.parametrize('role,field', [('student', 'QID51_14'), ('parent', 'QID73_14')])
def test_revised_cli_requires_entire_new_blocks(tmp_path, revised_inputs, role, field):
    raw, manifest, authority = revised_inputs
    slot = f'qualtrics_{role}_t0_new'
    file = raw / change_pin(manifest, slot)['file']
    def drift(rows):
        index = next(i for i, value in enumerate(rows[2]) if json.loads(value)['ImportId'] == field)
        for row in rows:
            row.pop(index)
    edit_csv(file, drift)
    change_pin(manifest, slot, sha256=file_hash(file))
    refuse_cli(raw, manifest, tmp_path / 'refused', 'Qualtrics schema requires review', authority)


@pytest.mark.parametrize('marker', ['T1', 'yes', '0', 'NA', 'NULL', 'N/A', '#N/A', '=\"Y\"', '=\"\"'])
def test_unknown_paper_wave_refuses_without_guessing(tmp_path, inputs, marker):
    raw, manifest = inputs
    slot = 'paper_student_log2'
    file = raw / change_pin(manifest, slot)['file']
    frame = pd.read_excel(file)
    frame['complete_T0_(Y/N)'] = marker
    frame.to_excel(file, index=False)
    change_pin(manifest, slot, sha256=file_hash(file))
    refuse_cli(raw, manifest, tmp_path / 'refused', 'Paper wave marker requires review')


def test_blank_paper_marker_retains_historical_t0_and_reports_it(tmp_path, inputs):
    raw, manifest = inputs
    slot = 'paper_student_log2'
    file = raw / change_pin(manifest, slot)['file']
    frame = pd.read_excel(file)
    frame['complete_T0_(Y/N)'] = None
    frame.to_excel(file, index=False)
    change_pin(manifest, slot, sha256=file_hash(file))
    out = tmp_path / 'prepared'
    result = subprocess.run(command(raw, manifest, out), capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    receipt = json.loads((out / 'raw-intake-receipt.json').read_text())
    assert receipt['tally'][slot]['blank_wave_marker_legacy_t0'] == len(frame)
    assert receipt['tally']['paper_student']['routed'] == {'A': 3, 'C': 0}


@pytest.mark.parametrize('case,message', [
    ('missing', 'independently pinned private approval'),
    ('wrong_digest', 'Source checksum mismatch: historical_approval'),
    ('edited_approval', 'Source checksum mismatch: historical_approval'),
    ('expanded_archive', 'Historical archive or mapping differs from the independent approval'),
    ('changed_current_version', 'Historical student T1 row changed'),
    ('missing_approved_response', 'Archived student T1 household exceptions do not reconcile'),
])
def test_cli_historical_approval_cannot_be_expanded_by_input(tmp_path, revised_inputs, case, message):
    raw, manifest, authority = revised_inputs
    authority = authority.copy()
    doc = json.loads(manifest.read_text())
    slot = next(e for e in doc['sources'] if e['source_id'] == 'qualtrics_student_t1')
    current = raw / slot['file']
    if case == 'missing':
        authority = []
    elif case == 'wrong_digest':
        authority[-1] = '0' * 64
    elif case == 'edited_approval':
        approval = Path(authority[1])
        value = json.loads(approval.read_text())
        value['qid12']['approved_exact_set_sha256'] = '0' * 64
        write_manifest(approval, value)
    elif case == 'expanded_archive':
        prior = raw / '_archive' / doc['historical_student_t1']['file']
        with current.open(encoding='utf-8-sig', newline='') as handle:
            extra = list(csv.reader(handle))[-1]
        edit_csv(prior, lambda rows: rows.append(extra))
        doc['historical_student_t1']['sha256'] = file_hash(prior)
        write_manifest(manifest, doc)
    else:
        def edit(rows):
            if case == 'missing_approved_response':
                rows.pop(3)
            else:
                index = next(i for i, value in enumerate(rows[2]) if json.loads(value)['ImportId'] == 'QID30_1')
                rows[3][index] = 'Nearly every day'
        edit_csv(current, edit)
        change_pin(manifest, slot['source_id'], sha256=file_hash(current))
    refuse_cli(raw, manifest, tmp_path / 'refused', message, authority)
