"""Prepare a pinned 1.1 intake for the existing four-workbook 2.1.2 boundary."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing, redirect_stdout
import csv
from dataclasses import dataclass
import errno
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .adapters import load_mapping_source, normalize_records
from .common import PipelineError, file_hash, text
from .grades import parse_grade


FORMAT = 'study2_raw_intake_v1'
FUTURE_FORMAT = 'study2_raw_intake_future_swd_v1'
MAPPING_DIR = Path(__file__).resolve().parents[1] / 'mappings'
MAPPING_FILES = ('2.1.1_produce_ABCD.py', '1.3.1_standardise_paperform_data.py',
                 '1.3.2_standardise_separate_school_data.py')
ROUTES = {'A': ('student', 'T0'), 'B': ('parent', 'T0'),
          'C': ('student', 'T1'), 'D': ('parent', 'T1')}
LETTERS = {route: letter for letter, route in ROUTES.items()}
OUTPUT_NAMES = {letter: f'{letter}_{wave}-{role}_merged.xlsx' for letter, (role, wave) in ROUTES.items()}
ROLES = ('student', 'parent')
SCHOOLS = {'caritas': ('明愛馬鞍山中學', '2025-06-01'),
           'tungwah': ('東華三院李潤田紀念中學', '2025-06-01'),
           'loksin': ('樂善堂劉德學校', '2026-05-01')}
PAPER_FLAG = 'complete_T0_(Y/N)'
SCHOOL_QUESTION_SIGNATURE_HEADERS = frozenset({'Y of sign', 'M of sign', 'D of sign'})
SCHOOL_FIELDS = ['school_from_student', 'school_from_parent']
SWD_COLLECTOR = 'Social Work Dream'
# The collector is physically in C for all four layouts. Positions below are one-based.
SWD_LAYOUTS = {
    'swd_student_original': ('SCHOOL1', 8, 'student_demographics_01'),
    'swd_student_log2': ('SCHOOL1', 8, 'student_demographics_01'),
    'swd_parent_original': ('SCHOOL(X)', 4, 'SCHOOL'),
    'swd_parent_log2': ('SCHOOL', 4, 'SCHOOL'),
}
# Header-only checks with the legacy SWD mapper found the same consumed fields
# in original and log2 within each role. A file pin cannot change this contract.
SWD_SCALE_LENGTHS = {'PHQ': 4, 'TBV': 7, 'TBP': 7, 'CBV': 6, 'CBP': 6, 'FQOL': 21, 'SEC': 22}
SWD_NON_SCALE_HEADERS = {
    'student': {'sign_date', 'contact_from_student', *(
        f'student_demographics_{i:02d}' for i in range(1, 12) if i != 9
    ), *(f'student_demographics_{suffix}' for suffix in ('07.1', '08.1', '09.1', '09.2', '09.3', '09.4'))},
    'parent': {'SCHOOL', 'Class', 'sign_date_1', 'contact_from_parent_01', 'contact_from_parent_02',
               'contact_from_parent_03', *(f'parent_demographics_{i:02d}' for i in range(3, 15)),
               *(f'parent_demographics_{suffix}' for suffix in ('06.1', '07.1', '14.1'))},
}
SWD_REQUIRED_HEADERS = {
    role: fields | {f'{role}_{scale}_{i:02d}' for scale, size in SWD_SCALE_LENGTHS.items() for i in range(1, size + 1)}
    for role, fields in SWD_NON_SCALE_HEADERS.items()
}
# These columns participate in sparsity even though the mapper omits them.
# Each slot also has one collector header, which repeats SCHOOL in parent log2.
SWD_ADMIN_HEADERS = {
    'student': ('respondent_id', 'BATCH', 'ref_no_student', 'consent_(Y/N)', PAPER_FLAG),
    'parent': ('respondent_id', 'BATCH', 'ref_no_parent', 'consent_(Y/N)', 'student_consent_(Y/N)', 'sign_date_2'),
}
FUTURE_DUPLICATES = {
    'swd_parent_log2': ('SCHOOL', (3, 4)),
    # These exact administrative pairs are not consumed by the separate-school mappers.
    'school_tungwah_parent': ('Do before', (7, 12)),
    'school_loksin_student': ('ref_no_student', (1, 2)),
    'school_loksin_parent': ('ref_no_parent', (1, 2)),
}
DICTIONARY_COLUMNS = {'raw_name', 'normalized_key', 'canonical_school_name', 'action',
                      'school_type', 'school_sex', 'school_district', 'school_religion'}


@dataclass(frozen=True)
class Slot:
    mapping: str
    role: str
    wave: str
    sheet: int | str | None
    filename: str
    file_group: str


def source_slots():
    slots = {}
    for role in ROLES:
        slots[f'legacy_{role}'] = Slot('legacy_system', role, 'survey', 0,
                                      rf'{role}_panel_responses_[0-9]+\.xlsx', f'legacy_{role}')
        for wave in ('T0', 'T1'):
            key = f'qualtrics_{role}_{wave.lower()}'
            slots[key] = Slot('qualtrics', role, wave, None,
                              rf'Study 2 {role.title()} Survey {wave}(?:_[^/\\]+)?\.csv', key)
        for batch, suffix in [('original', ''), ('log2', '_log2')]:
            key = f'paper_{role}_{batch}'
            slots[key] = Slot('paperform', role, 'flag', 0,
                              re.escape(f'HKU_2026_{role.title()}_final{suffix}.xlsx'), key)
            key = f'swd_{role}_{batch}'
            slots[key] = Slot('socialworkdream', role, 'unassigned', 0,
                              re.escape(f'HKU_2026_{role.title()} (Social Work Dream){suffix}.xlsx'), key)
        for code, (school, _) in SCHOOLS.items():
            key = f'school_{code}_{role}'
            if code == 'loksin':
                slots[key] = Slot('school_direct', role, 'T0', 0,
                                  re.escape(f'樂善堂劉德{role}.xlsx'), key)
            else:
                slots[key] = Slot('school_question', role, 'T0', f'{role}_sheet',
                                  re.escape(f'(T0){school}.xlsx'), f'school_{code}')
    return slots


SLOTS = source_slots()
NEW_T0 = {f'qualtrics_{role}_t0_new':
          Slot('qualtrics', role, 'T0', None, rf'New Study 2 {role.title()} T0_[^/\\]+\.csv',
               f'qualtrics_{role}_t0_new') for role in ROLES}
T0_V2_FORMAT = 'study2_raw_intake_qualtrics_t0_v2'
RELATIVES = '親戚'
CONSENT = {'QID2': '我同意參與是項研究。', 'QID48': '我同意我的子女參與是項研究。'}
NEW_FIELDS = {role: {number, *(f'QID{time}_{i}' for i in range(1, 5)),
                    *(f'QID{frequency}_{i}' for i in range(1, 15))}
              for role, number, time, frequency in [('student', 'QID49_TEXT', 50, 51),
                                                     ('parent', 'QID71_TEXT', 72, 73)]}
# These profiles describe the reviewed questionnaires, not fields inferred from
# a caller's file. Missing columns are schema drift; blank cells are valid input.
QUALTRICS_SCALE_FIELDS = frozenset(f'QID{qid}_{i}' for qid, count in
    [(29, 22), (30, 4), (32, 7), (33, 7), (34, 6), (35, 6), (37, 21)] for i in range(1, count + 1))
QUALTRICS_DEMOGRAPHICS = {
    'student': frozenset({'QID3_1', 'QID4_TEXT', 'QID6', 'QID7_TEXT', 'QID8_TEXT', 'QID9_1',
        'QID10', 'QID11_TEXT', 'QID12', 'QID13_TEXT', 'QID14_1_1', 'QID14_2_1',
        'QID14_3_1', 'QID14_4_1', 'QID15', 'QID16', 'QID39_TEXT', 'QID40_TEXT',
        'QID44_TEXT', 'QID47_TEXT'}),
    'parent': frozenset({'QID3_1', 'QID4_TEXT', 'QID42_TEXT', 'QID51_1', 'QID52', 'QID53_TEXT',
        'QID54', 'QID55_TEXT', 'QID56', 'QID57_TEXT', 'QID58', 'QID59', 'QID60',
        'QID61', 'QID62', 'QID63', 'QID64', 'QID65_TEXT', 'QID66_TEXT', 'QID67_TEXT'}),
}
QUALTRICS_METADATA = frozenset({'_recordId', 'finished', 'progress', 'startDate', 'recordedDate', 'endDate'})
QUALTRICS_RAW_ONLY = {
    'student': {'QID1', 'QID2', 'QID38', 'QID41'},
    'parent': {'QID1', 'QID2', 'QID38', 'QID48', *(f'QID49_FILE_{x}' for x in ('ID', 'NAME', 'SIZE', 'TYPE'))},
}
for _role in ROLES:
    QUALTRICS_RAW_ONLY[_role].update(f'QID17_FILE_{x}' for x in ('ID', 'NAME', 'SIZE', 'TYPE'))
QUALTRICS_PROFILES = {
    key: (slot.role, QUALTRICS_METADATA | QUALTRICS_SCALE_FIELDS | QUALTRICS_DEMOGRAPHICS[slot.role])
    for key, slot in {**SLOTS, **NEW_T0}.items() if slot.mapping == 'qualtrics'
}
QUALTRICS_PROFILES['historical_student_t1'] = QUALTRICS_PROFILES['qualtrics_student_t1']


def require(condition, reason):
    if not condition:
        raise PipelineError(reason)


def sha256(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, 'Manifest contains a repeated JSON key')
        value[key] = item
    return value


def manifest_document(raw):
    try:
        return json.loads(raw, object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError):
        raise PipelineError('Manifest is not valid JSON') from None


def parse_manifest(raw):
    doc = manifest_document(raw)
    require(isinstance(doc, dict) and set(doc) == {'format', 'mappings', 'sources'}
            and doc['format'] == FORMAT, 'Unsupported raw intake manifest')
    return manifest_sources(doc)


def manifest_sources(doc, slots=SLOTS):
    mappings = doc['mappings']
    require(isinstance(mappings, dict) and set(mappings) == set(MAPPING_FILES)
            and all(sha256(v) for v in mappings.values()), 'Manifest must pin the three tracked mapping scripts')
    require(isinstance(doc['sources'], list), 'Manifest sources must be a list')
    entries = {}
    file_groups = {}
    owners = {}
    for entry in doc['sources']:
        require(isinstance(entry, dict) and set(entry) == {'source_id', 'mapping', 'role', 'wave', 'sheet', 'file', 'sha256'},
                'Unsupported raw intake source entry')
        key = entry['source_id']
        require(isinstance(key, str) and key in slots, 'Unregistered raw intake source')
        require(key not in entries, f'Repeated source slot: {key}')
        slot = slots[key]
        require(type(entry['sheet']) is type(slot.sheet) and
                (entry['mapping'], entry['role'], entry['wave'], entry['sheet']) ==
                (slot.mapping, slot.role, slot.wave, slot.sheet), f'Wrong mapping, role, wave or sheet for {key}')
        name, digest = entry['file'], entry['sha256']
        filename_flags = re.IGNORECASE if slot.mapping == 'qualtrics' else 0
        require(isinstance(name, str) and re.fullmatch(slot.filename, name, filename_flags) is not None,
                f'Wrong filename for {key}')
        require(sha256(digest), f'Invalid source checksum for {key}')
        require(file_groups.setdefault(slot.file_group, (name, digest)) == (name, digest),
                f'Conflicting workbook pins for {key}')
        for identity in (name.casefold(), digest):
            require(owners.setdefault(identity, slot.file_group) == slot.file_group,
                    f'A file is pinned to more than one source: {key}')
        entries[key] = entry
    missing = sorted(set(slots) - set(entries))
    require(not missing, 'Missing required sources: ' + ', '.join(missing))
    return mappings, entries


def preparation_manifest(raw):
    doc = manifest_document(raw)
    if isinstance(doc, dict) and doc.get('format') == T0_V2_FORMAT:
        require(set(doc) == {'format', 'mappings', 'sources', 'school_dictionary', 'historical_student_t1'},
                'New T0 profiles require both new inputs and a pinned prior student T1 export')
        historical = doc['historical_student_t1']
        require(isinstance(historical, dict) and set(historical) == {'file', 'sha256'}
                and isinstance(historical['file'], str)
                and re.fullmatch(SLOTS['qualtrics_student_t1'].filename, historical['file'], re.IGNORECASE)
                and sha256(historical['sha256']), 'Invalid archived student T1 pin')
        prior_format_doc = {k: v for k, v in doc.items() if k != 'historical_student_t1'}
        return future_manifest(prior_format_doc, {**SLOTS, **NEW_T0}), historical
    return future_manifest(doc), None


def future_manifest(doc, slots=SLOTS):
    if not isinstance(doc, dict) or doc.get('format') not in (FUTURE_FORMAT, T0_V2_FORMAT):
        require(isinstance(doc, dict) and set(doc) == {'format', 'mappings', 'sources'}
                and doc['format'] == FORMAT, 'Unsupported raw intake manifest')
        mappings, entries = manifest_sources(doc)
        return mappings, entries, None
    require(set(doc) == {'format', 'mappings', 'sources', 'school_dictionary'},
            'Future intake manifest requires a pinned school dictionary')
    pin = doc['school_dictionary']
    require(isinstance(pin, dict) and set(pin) == {'file', 'sha256'}
            and isinstance(pin['file'], str) and re.fullmatch(r'[^/\\]+\.xlsx', pin['file']) is not None
            and sha256(pin['sha256']), 'Invalid future school dictionary pin')
    mappings, entries = manifest_sources(doc, slots)
    return mappings, entries, pin


def read_pinned(path, expected, label):
    try:
        before = path.lstat()
        require(stat.S_ISREG(before.st_mode) and not getattr(before, 'st_flags', 0) & 0x40000000,
                f'Source must be a resident regular file: {label}')
        data = path.read_bytes()
        after = path.lstat()
    except OSError:
        raise PipelineError(f'Source unavailable: {label}') from None
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            and hashlib.sha256(data).hexdigest() == expected, f'Source checksum mismatch: {label}')
    return data


def historical_approval(path, expected_sha256):
    """Read the existing private replay authority, independently of intake pins.

    The operator supplies this digest from the separately accepted handoff.
    Neither this path nor its trust digest may come from the intake manifest.
    No participant identifiers are embedded in source or emitted in diagnostics.
    """
    require(path is not None and sha256(expected_sha256),
            'Historical household compatibility requires an independently pinned private approval')
    require(path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents)),
            'Historical approval must be an absolute regular private path')
    handoff = manifest_document(read_pinned(path, expected_sha256, 'historical_approval'))
    qid12 = handoff.get('qid12', {}) if isinstance(handoff, dict) else {}
    require(isinstance(qid12, dict) and qid12.get('approved_completed_count') == 7
            and qid12.get('legacy_code_for_replay') == 5
            and sha256(qid12.get('approved_exact_set_sha256'))
            and isinstance(handoff.get('authorization_scope'), str) and bool(handoff['authorization_scope']),
            'Historical approval does not bind the approved seven-response scope')
    pins = handoff.get('sha256', {})
    manifest_name = 'REAL_REHEARSAL_MANIFEST.private.json'
    evidence_name = 'QID12_HISTORICAL_CODE_EVIDENCE.private.json'
    require(isinstance(pins, dict) and all(sha256(pins.get(name)) for name in (manifest_name, evidence_name)),
            'Historical approval is missing its original evidence pins')
    mappings, sources = parse_manifest(read_pinned(path.parent / manifest_name, pins[manifest_name],
                                                  'approved_historical_manifest'))
    evidence = manifest_document(read_pinned(path.parent / evidence_name, pins[evidence_name],
                                             'approved_historical_evidence'))
    comparison = evidence.get('comparison', {}) if isinstance(evidence, dict) else {}
    require(all(comparison.get(key) == 7 for key in ('completed_qid12_affected', 'one_exact_historical_match',
                                                    'same_qid12_payload', 'same_qualtrics_student_t1_route'))
            and all(comparison.get(key) == 0 for key in ('missing', 'duplicate_matches', 'missing_known_codes')),
            'Historical evidence does not corroborate the seven-response scope')
    source = sources['qualtrics_student_t1']
    return {'archive': {key: source[key] for key in ('file', 'sha256')},
            'mapping_sha256': mappings[MAPPING_FILES[0]],
            'id_set_sha256': qid12['approved_exact_set_sha256'],
            'approval_sha256': expected_sha256}


def require_approved_households(prior, approval):
    ids = sorted(str(rid) for rid, row in prior.iterrows()
                 if RELATIVES in {part.strip() for part in row.get('QID12', '').split(',')})
    actual = hashlib.sha256(json.dumps(ids, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()
    require(len(ids) == 7 and actual == approval['id_set_sha256'],
            'Historical household response scope differs from the independent approval')


def validate_paper_markers(data, sheet, key):
    # Only inspect the wave control cells with formulas visible. Mapping still
    # uses the unchanged legacy dataframe reader. No temporary workbook is made.
    with closing(load_workbook(BytesIO(data), read_only=True, data_only=False)) as workbook:
        worksheet = workbook.worksheets[sheet] if isinstance(sheet, int) else workbook[sheet]
        headings = list(next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True), ()))
        require(headings.count(PAPER_FLAG) == 1, f'Missing or ambiguous paper wave marker field: {key}')
        column = headings.index(PAPER_FLAG) + 1
        unknown = 0
        for row in worksheet.iter_rows(min_row=2, min_col=column, max_col=column):
            cell = row[0]
            marker = '' if cell.value is None else str(cell.value).strip().upper()
            unknown += cell.data_type == 'f' or marker not in {'', 'Y', 'N'}
        require(not unknown, f'Paper wave marker requires review: {key}, rows={unknown}')


def read_xlsx(excel, sheet, key, *, future=False):
    header = excel.parse(sheet_name=sheet, header=None, nrows=1)
    require(not header.empty, f'Missing worksheet headers: {key}')
    headings = header.iloc[0].fillna('').astype(str).tolist()
    names = [name for name in headings if name.strip()]
    counts = Counter(name.strip() for name in names)
    duplicates = {name for name, count in counts.items() if count > 1}
    if duplicates and SLOTS[key].mapping == 'school_question':
        # The question-column school mapper assigns the batch date and ignores these fields.
        # Leave all columns and pandas' duplicate-name suffixes as in the legacy reader.
        exact_counts = Counter(names)
        duplicates -= {name for name in SCHOOL_QUESTION_SIGNATURE_HEADERS if exact_counts[name] == counts[name]}
    if future and key in FUTURE_DUPLICATES:
        name, expected = FUTURE_DUPLICATES[key]
        positions = tuple(i for i, heading in enumerate(headings, 1) if heading.strip() == name)
        if positions == expected and all(headings[i - 1] == name for i in positions):
            duplicates.discard(name)
    require(not duplicates, f'Duplicate worksheet headers: {key} ({len(duplicates)} fields)')
    if not future or key not in SWD_LAYOUTS:
        return excel.parse(sheet_name=sheet)

    collector_header, school_position, school_header = SWD_LAYOUTS[key]
    for position, name, field in [(3, collector_header, 'collector'), (school_position, school_header, 'respondent_school')]:
        require(headings[position - 1:position] == [name],
                f'Unexpected SWD layout: {key}, {field}, expected 1 field at column {position}')
    if key == 'swd_parent_log2':
        require(counts['SCHOOL'] == 2 and 'SCHOOL.1' not in counts,
                f'Unexpected SWD layout: {key}, respondent_school, expected 2 SCHOOL fields at columns 3 and 4')
    role = SLOTS[key].role
    expected = Counter(SWD_REQUIRED_HEADERS[role])
    expected.update((*SWD_ADMIN_HEADERS[role], collector_header))
    observed = Counter(headings)
    missing, unexpected = expected - observed, observed - expected
    if missing:
        fields = ', '.join(sorted(missing)[:4])
        raise PipelineError(f'Missing required SWD headers: {key}, fields={missing.total()} ({fields})')
    require(not unexpected, f'Unexpected SWD headers: {key}, fields={unexpected.total()}')
    frame = excel.parse(sheet_name=sheet)
    require(len(frame.columns) == expected.total(),
            f'Unexpected SWD worksheet width: {key}, columns={len(frame.columns)}, expected={expected.total()}')
    native_school = 'SCHOOL.1' if key == 'swd_parent_log2' else school_header
    require(frame.columns[school_position - 1:school_position].tolist() == [native_school],
            f'Unexpected parsed SWD layout: {key}, respondent_school, expected 1 field at column {school_position}')
    # Pandas normally treats literal school text such as "NA" as missing. Read only
    # the bound school column without that coercion and keep all other legacy cells.
    school = excel.parse(sheet_name=sheet, usecols=[school_position - 1],
                         keep_default_na=False, dtype=object)[native_school]
    require(len(school) == len(frame), f'Cannot align SWD field: {key}, respondent_school, {len(school)} rows')
    frame[native_school] = school
    nonblank = frame.apply(lambda column: column.map(text)).ne('').any(axis=1)
    wrong_collector = int((nonblank & frame.iloc[:, 2].ne(SWD_COLLECTOR)).sum())
    require(not wrong_collector, f'Unexpected SWD collector: {key}, collector, rows={wrong_collector}')
    alias_collector = int(school.map(lambda value: text(value).casefold()).eq(SWD_COLLECTOR.casefold()).sum())
    require(not alias_collector,
            f'Ambiguous SWD values: {key}, respondent_school contains collector, rows={alias_collector}')
    return frame


def read_qualtrics(data, key, role):
    """Use the stable third-row ImportIds, including legacy unnamed positions."""
    try:
        reader = csv.reader(StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
        display, question, metadata = next(reader), next(reader), next(reader)
        require(len(display) == len(question) == len(metadata), f'Mismatched Qualtrics headers: {key}')
        columns = []
        for i, cell in enumerate(metadata):
            try:
                value = json.loads(cell).get('ImportId')
            except (ValueError, AttributeError):
                value = None
            columns.append((value.strip() if isinstance(value, str) else '') or f'unnamed_{i}')
        require(len(columns) == len(set(columns)), f'Duplicate Qualtrics ImportIds: {key}')
        records = [row for row in reader if row]
    except (UnicodeError, csv.Error, StopIteration):
        raise PipelineError(f'Invalid Qualtrics CSV: {key}') from None
    require(all(len(row) == len(columns) for row in records), f'Inconsistent Qualtrics row width: {key}')
    required = {'_recordId', 'finished', 'progress', 'startDate'}
    anchors = {'student': {'QID9_1', 'QID39_TEXT', 'QID40_TEXT'},
               'parent': {'QID51_1', 'QID66_TEXT', 'QID67_TEXT'}}
    own = anchors[role]
    opposite = anchors['parent' if role == 'student' else 'student']
    require(required | own <= set(columns) and not opposite <= set(columns),
            f'Qualtrics metadata or role does not match {key}')
    profile = QUALTRICS_PROFILES.get(key)
    require(profile is not None and profile[0] == role, 'Unregistered Qualtrics schema profile')
    expected = profile[1] | (NEW_FIELDS[role] | {'SchoolName'} if key in NEW_T0 else set())
    if key in NEW_T0:
        expected |= {'QID2'} if role == 'student' else set(CONSENT)
    missing = expected - set(columns)
    allowed_questions = expected | QUALTRICS_RAW_ONLY[role]
    unknown = {name for name in columns if name.startswith('QID')} - allowed_questions
    require(not missing and not unknown,
            f'Qualtrics schema requires review: {key}, missing_fields={len(missing)}, unknown_question_fields={len(unknown)}')
    if key in NEW_T0:
        consent = {'QID2'} if role == 'student' else set(CONSENT)
        expected_grade_label = '班別' if role == 'student' else '年級'
        require(NEW_FIELDS[role] | consent | {'QID4_TEXT', 'SchoolName'} <= set(columns)
                and expected_grade_label in question[columns.index('QID4_TEXT')],
                f'Unsupported revised T0 questionnaire layout: {key}')
    return pd.DataFrame(records, columns=columns)


def read_sources(raw_dir, entries, *, future=False):
    frames = {}
    grouped = {}
    for key in entries:
        slot = SLOTS[key] if key in SLOTS else NEW_T0[key]
        grouped.setdefault(slot.file_group, []).append(key)
    for keys in grouped.values():
        key = keys[0]
        entry = entries[key]
        data = read_pinned(raw_dir / entry['file'], entry['sha256'], key)
        if entry['mapping'] == 'qualtrics':
            frames[key] = read_qualtrics(data, key, entry['role'])
        else:
            try:
                if entry['mapping'] == 'paperform':
                    validate_paper_markers(data, entry['sheet'], key)
                with pd.ExcelFile(BytesIO(data), engine='openpyxl') as excel:
                    options = {'future': True} if future else {}
                    for role_key in keys:
                        sheet = entries[role_key]['sheet']
                        frames[role_key] = read_xlsx(excel, sheet, role_key, **options)
            except (OSError, ValueError, BadZipFile, InvalidFileException):
                raise PipelineError(f'Invalid workbook or required worksheet missing: {key}') from None
    return frames


def workbook_values(frame):
    """Reproduce the XLSX write/read between legacy upstream stages in memory."""
    buffer = BytesIO()
    frame.to_excel(buffer, index=False, engine='openpyxl')
    buffer.seek(0)
    return pd.read_excel(buffer, engine='openpyxl')


def revised_t0_records(complete, key):
    consent = ['QID2'] if NEW_T0[key].role == 'student' else list(CONSENT)
    mask = pd.Series(True, index=complete.index)
    for field in consent:
        mask &= complete[field].str.strip().eq(CONSENT[field])
    return complete.loc[mask]


def map_qualtrics_export(rows, mapper, wave, online, *, revised=False,
                         historical=None, classify_relatives=False):
    known = online.STUDENT_HOUSEHOLD_MAP
    unmapped = set()
    out = []
    verified_old = set()
    for _, row in rows.iterrows():
        source = row
        # The new items and pupil numbers stay in the pinned raw input; the
        # existing analytical projection does not yet use them.
        if revised:
            role = 'student' if wave == 'T0' and 'QID49_TEXT' in row.index else 'parent'
            prefix = ('QID49_TEXT', 'QID50_', 'QID51_') if role == 'student' else (
                      'QID71_TEXT', 'QID72_', 'QID73_')
            source = row.drop([field for field in row.index if field.startswith(prefix)])
        if classify_relatives:
            pinned = historical is not None and row['_recordId'] in historical.index
            if pinned and RELATIVES in {x.strip() for x in row.get('QID12', '').split(',')}:
                require(row.to_dict() == historical.loc[row['_recordId']].to_dict(),
                        'Historical student T1 row changed; preserve the approved version')
                verified_old.add(row['_recordId'])
                known[RELATIVES] = 5
            else:
                known[RELATIVES] = 6
        try:
            item = mapper(source, wave, unmapped)
        finally:
            if classify_relatives:
                known.pop(RELATIVES)
        if revised:
            field = 'student_demographics_01' if role == 'student' else 'adult_demographics_01'
            item[field] = parse_grade(row['QID4_TEXT']).number or ''
        out.append(item)
    return out, unmapped, verified_old


def build_online(frames, online, tally, *, historical_t1=None):
    rows = {letter: [] for letter in ROUTES}
    expected_ids = {}
    for file_role in ROLES:
        key = f'legacy_{file_role}'
        raw = online.normalize_system_columns(frames[key])
        require({'Survey', 'School', 'Answers', '建立時間', '更新時間'} <= set(raw.columns),
                f'Unsupported old-system worksheet headers: {key}')
        counts = Counter()
        for _, row in raw.iterrows():
            role, wave = online.detect_role_and_wave(row['Survey'])
            if (role, wave) not in LETTERS or (file_role == 'parent' and role != 'parent'):
                continue
            letter = LETTERS[role, wave]
            rows[letter].append(getattr(online, f'process_{role}_row')(row, wave))
            counts[letter] += 1
        require(any(counts[letter] for letter, (role, _) in ROUTES.items() if role == file_role),
                f'Old-system worksheet does not contain its declared role: {key}')
        tally[key]['routed'] = dict(counts)
    for letter, (role, wave) in ROUTES.items():
        base = f'qualtrics_{role}_{wave.lower()}'
        expected_ids[letter] = []
        for key in (base, base + '_new'):
            if key not in frames:
                continue
            finished = online.complete_qualtrics_rows(frames[key])
            revised = key in NEW_T0
            complete = revised_t0_records(finished, key) if revised else finished
            ids = complete['_recordId'].map(online.normalise_text).tolist()
            require(all(ids) and len(set(ids)) == len(ids), f'Missing or repeated completed ResponseId: {key}')
            expected_ids[letter].extend(ids)
            mapper = getattr(online, f'process_qualtrics_{role}')
            historical = historical_t1 if letter == 'C' else None
            additions, unknowns, verified_old = map_qualtrics_export(
                complete, mapper, wave, online, revised=revised, historical=historical,
                classify_relatives=(revised and role == 'student') or historical is not None)
            if historical is not None:
                expected_old = {idx for idx, row in historical.iterrows()
                                if RELATIVES in {x.strip() for x in row.get('QID12', '').split(',')}}
                require(verified_old == expected_old, 'Archived student T1 household exceptions do not reconcile')
            rows[letter].extend(additions)
            if unknowns:
                fields = Counter(item.split(':', 1)[0] for item in unknowns)
                details = ', '.join(f'{field} (distinct_choices={fields[field]})' for field in sorted(fields))
                raise PipelineError(f'Unmapped Qualtrics choices in {key}: {details}')
            tally[key]['routed'] = {letter: len(ids)}
            if revised:
                tally[key]['finished_without_recorded_consent'] = len(finished) - len(complete)
            if historical is not None:
                tally[key]['historical_household_codes_preserved'] = len(verified_old)
    all_ids = [key for ids in expected_ids.values() for key in ids]
    require(len(all_ids) == len(set(all_ids)), 'Completed ResponseId occurs in multiple Qualtrics routes')
    output = {}
    for letter, (role, _) in ROUTES.items():
        frame = pd.DataFrame(rows[letter], columns=getattr(online, role.upper() + '_COLUMNS'))
        frame = online.clean_output_contacts_and_dobs(frame, role)
        online.shift_fqol_cols(frame, role)
        output[letter] = workbook_values(frame.drop(columns=['school-name_01', 'school-name_02']))
    return output, expected_ids


def paper_blocks(frames, entries, paper, tally, *, future=False):
    results = {}
    for kind in ('paper', 'swd'):
        for role in ROLES:
            sources = []
            preserve_school = future and kind == 'swd'
            for batch in ('original', 'log2'):
                key = f'{kind}_{role}_{batch}'
                frame = frames[key]
                contact = 'contact_from_student' if role == 'student' else 'contact_from_parent_01'
                required = {contact, f'{role}_demographics_06', f'{role}_FQOL_01'}
                if role == 'parent':
                    required.add('school_from_parent' if kind == 'paper' else 'SCHOOL')
                if kind == 'paper':
                    required.add(PAPER_FLAG)
                require(required <= set(frame.columns), f'Paper worksheet does not match its declared role or mapping: {key}')
                if kind == 'paper':
                    # Original worksheet cells were validated before NA coercion.
                    # Keep the legacy dataframe and Y -> T1, N/blank -> T0 rule.
                    flags = frame[PAPER_FLAG].fillna('').astype(str).str.strip().str.upper()
                    tally[key]['blank_wave_marker_legacy_t0'] = int(flags.eq('').sum())
                sources.append(frame.assign(__source_file__=entries[key]['file']))
            raw = paper.drop_invalid_rows(pd.concat(sources, ignore_index=True))
            if preserve_school and role == 'parent':
                # Both physical columns participated in the same raw sparsity
                # filter. Only the log2 respondent-school projection changes.
                log2 = raw['__source_file__'].eq(entries['swd_parent_log2']['file'])
                raw.loc[log2, 'SCHOOL'] = raw.loc[log2, 'SCHOOL.1']
            mapping = getattr(paper, role.upper() + ('_MAP_NORMAL' if kind == 'paper' else '_MAP_SWD'))
            columns = [str(column).strip() for column in raw.columns]
            mapped_columns = [mapping.get(column, column) for column in columns]
            require(len(set(mapped_columns)) == len(mapped_columns), f'Ambiguous mapped paper columns: {kind}_{role}')
            routed = zip(('T0', 'T1'), paper.split_t0_t1(raw, PAPER_FLAG)) if kind == 'paper' else [('T0', raw)]
            for wave, part in routed:
                options = {'contact_raw_col': 'contact_from_student'} if role == 'student' else {}
                standardized = getattr(paper, f'standardise_{role}')(part, mapping, '', **options)
                if preserve_school:
                    source_field = 'student_demographics_01' if role == 'student' else 'SCHOOL'
                    for field in SCHOOL_FIELDS:
                        standardized[field] = part[source_field].to_numpy()
                kept = paper.drop_invalid_rows(standardized).reset_index(drop=True)
                block = workbook_values(kept)
                if preserve_school:
                    block[SCHOOL_FIELDS] = kept[SCHOOL_FIELDS]
                block['Survey'] = f'paperform_{role}_{wave.lower()}' if kind == 'paper' else f'socialworkdream_{role}'
                results[kind, role, wave] = block
                tally[f'{kind}_{role}']['routed'][LETTERS[role, wave]] = len(block)
    return results


def school_blocks(frames, school, templates, tally):
    blocks = {role: [] for role in ROLES}
    for code, (name, date) in SCHOOLS.items():
        for role in ROLES:
            key = f'school_{code}_{role}'
            source = frames[key]
            direct = code == 'loksin'
            if direct:
                required = {f'{role}_demographics_03', f'{role}_FQOL_01'}
            elif role == 'student':
                required = {'18(1)', '18(2)'}
            else:
                required = {'Student phone no.', 'Parent phone no.', 'Parent email'}
            require(required <= {school.norm_col(c) for c in source.columns},
                    f'School worksheet does not match its declared role or mapping: {key}')
            mapper = getattr(school, f'standardise_{"direct_" if direct else ""}{role}_df')
            mapped = mapper(school.replace_999_with_nan(source), name, f'separate_data_{role}_{name}_t0', templates[role])
            mapped = school.clean_output_dobs(school.assign_creation_time(mapped, date))
            scales = getattr(school, role.upper() + '_SCALE_COLS')
            with redirect_stdout(StringIO()):
                mapped = school.drop_sparse_scale_rows(mapped, scales, school.SCALE_BLANK_THRESHOLD, key)
            blocks[role].append(workbook_values(mapped))
            tally[key]['routed'] = {LETTERS[role, 'T0']: len(mapped)}
    return blocks


def append_blocks(frame, blocks):
    for block in blocks:
        if not block.empty:
            frame = pd.concat([frame, block.reindex(columns=frame.columns)], ignore_index=True)
    return frame


def verify_qualtrics(frames, expected_ids, online):
    for letter, (role, _) in ROUTES.items():
        actual = online.extract_qualtrics_response_ids(frames[letter], f'{role}_answer')
        require(Counter(actual) == Counter(expected_ids[letter]), f'Qualtrics ResponseId reconciliation failed for {letter}')


def load_school_dictionary(manifest_dir, pin):
    data = read_pinned(manifest_dir / pin['file'], pin['sha256'], 'school_dictionary')
    try:
        with pd.ExcelFile(BytesIO(data), engine='openpyxl') as excel:
            require(len(excel.sheet_names) == 1, 'Future school dictionary must have exactly one worksheet')
            header = excel.parse(header=None, nrows=1)
            counts = Counter(header.iloc[0].dropna()) if not header.empty else Counter()
            duplicate = sum(counts[name] > 1 for name in DICTIONARY_COLUMNS)
            require(not duplicate, f'Ambiguous future school dictionary: school_dictionary, {duplicate} fields')
            dictionary = excel.parse()
    except (OSError, ValueError, BadZipFile, InvalidFileException):
        raise PipelineError('Invalid future school dictionary workbook: school_dictionary') from None
    require(DICTIONARY_COLUMNS <= set(dictionary.columns) and not dictionary.empty,
            'Incomplete future school dictionary: required school_dictionary columns or entries')
    keys = dictionary['normalized_key'].map(text)
    keys = keys.where(keys.ne(''), dictionary['raw_name'].map(text))
    actions = dictionary['action'].map(text).str.lower()
    bad = keys.eq('') | ~actions.isin({'map', 'delete'}) | (
        actions.eq('map') & dictionary['canonical_school_name'].map(text).eq(''))
    require(not bad.any(), f'Invalid future school dictionary: school_dictionary, {int(bad.sum())} entries')
    return dictionary


def future_swd_receipt(paper_data, dictionary, pin):
    records = []
    for role in ROLES:
        field = f'school_from_{role}'
        records.extend({'role': role, 'answer': {field: value}, 'status': 'eligible', 'issues': []}
                       for value in paper_data['swd', role, 'T0'][field])
    # Use the same lookup and MAP/DELETE semantics as 2.1.3. Apply them only to
    # disposable records so canonical workbooks keep the respondent's words.
    normalized, _ = normalize_records(records, dictionary)
    counts = {role: dict.fromkeys(('mapped', 'unmapped', 'missing', 'dictionary_delete'), 0) for role in ROLES}
    for record in normalized:
        if record['status'] == 'excluded_school':
            result = 'dictionary_delete'
        elif 'school_unmapped' in record['issues']:
            result = 'unmapped'
        else:
            result = 'mapped' if record['school'] else 'missing'
        counts[record['role']][result] += 1
    return {'school_dictionary': pin,
            'sources': {key: {'survey_mode': 'paper_form', 'collecting_organisation': SWD_COLLECTOR,
                              'collector_column': 3, 'respondent_school_column': school_position,
                              'route': LETTERS[SLOTS[key].role, 'T0'],
                              'survey_label': 'socialworkdream_' + SLOTS[key].role}
                        for key, (_, school_position, _) in SWD_LAYOUTS.items()},
            'retained_school_lookup': counts}


def write_output(path, frame, role, *, future):
    swd = frame['Survey'].eq('socialworkdream_' + role) if future else None
    if swd is None or not swd.any():
        frame.to_excel(path, index=False, engine='openpyxl')
        return pd.read_excel(path, engine='openpyxl')
    start = int(swd[swd].index[0])
    require(swd.iloc[start:].all(), f'SWD rows are not contiguous in the {role} workbook')
    school = frame.loc[swd, SCHOOL_FIELDS]
    columns = [frame.columns.get_loc(field) + 1 for field in SCHOOL_FIELDS]
    with pd.ExcelWriter(path, engine='openpyxl') as writer:
        frame.to_excel(writer, index=False)
        sheet = writer.sheets['Sheet1']
        for row, answers in enumerate(school.itertuples(index=False, name=None), start + 2):
            for column, answer in zip(columns, answers):
                if isinstance(answer, str):
                    sheet.cell(row, column).data_type = 's'
    with pd.ExcelFile(path, engine='openpyxl') as excel:
        actual = excel.parse()
        kept = excel.parse(usecols=SCHOOL_FIELDS, keep_default_na=False, dtype=object).iloc[start:]
        expected_values = [tuple('' if pd.isna(value) else value for value in row)
                           for row in school.itertuples(index=False, name=None)]
        require(list(kept[SCHOOL_FIELDS].itertuples(index=False, name=None)) == expected_values,
                f'Written workbook changed SWD respondent school values: {role}')
    return actual


def install_outputs(stage, output_dir):
    from .journal_retirement import RetirementError, exclusive_rename

    try:
        fd = os.open(output_dir.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            exclusive_rename(fd, stage.relative_to(output_dir.parent), output_dir.name)
        finally:
            os.close(fd)
    except FileExistsError:
        raise PipelineError('Output directory already exists; select a fresh directory') from None
    except (RetirementError, AttributeError):
        raise PipelineError('Atomic output installation is unavailable on this platform') from None
    except OSError as error:
        if error.errno not in {errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL}:
            raise
        raise PipelineError('Atomic output installation is unsupported for this directory') from None


def prepare(manifest_path, raw_dir, output_dir, *, approval_path=None, approval_sha256=None):
    manifest_raw = manifest_path.read_bytes()
    (mappings, entries, dictionary_pin), historical_pin = preparation_manifest(manifest_raw)
    approval = None
    if historical_pin is not None:
        approval = historical_approval(approval_path, approval_sha256)
        require(historical_pin == approval['archive'] and mappings[MAPPING_FILES[0]] == approval['mapping_sha256'],
                'Historical archive or mapping differs from the independent approval')
    else:
        require(approval_path is None and approval_sha256 is None,
                'Historical approval is supported only by the revised T0 profile')
    future = dictionary_pin is not None
    online, paper, school = [load_mapping_source(name, read_pinned(MAPPING_DIR / name, mappings[name], name).decode())
                             for name in MAPPING_FILES]
    raw_dir = raw_dir.resolve(strict=True)
    require(raw_dir.is_dir(), 'Raw intake source must be a directory')
    if output_dir is not None:
        output_dir = output_dir.parent.resolve(strict=True) / output_dir.name
        require(output_dir != raw_dir and raw_dir not in output_dir.parents,
                'Output directory must be outside the raw source folder')
        if future:
            require(not os.path.lexists(output_dir), 'Output directory already exists; select a fresh directory')
    dictionary = load_school_dictionary(manifest_path.parent, dictionary_pin) if future else None
    frames = read_sources(raw_dir, entries, future=True) if future else read_sources(raw_dir, entries)
    tally = {key: {'input_rows': len(frame)} for key, frame in frames.items()}
    for kind in ('paper', 'swd'):
        for role in ROLES:
            tally[f'{kind}_{role}'] = {'routed': {}}
    historical_t1 = None
    if historical_pin is not None:
        prior = read_qualtrics(read_pinned(raw_dir / '_archive' / historical_pin['file'],
                                         historical_pin['sha256'], 'historical_student_t1'),
                              'historical_student_t1', 'student')
        current = frames['qualtrics_student_t1']
        require(list(prior.columns) == list(current.columns), 'Archived student T1 schema differs from current T1')
        historical_t1 = online.complete_qualtrics_rows(prior).set_index('_recordId', drop=False, verify_integrity=True)
        require_approved_households(historical_t1, approval)
    options = {'historical_t1': historical_t1} if historical_t1 is not None else {}
    merged, expected_ids = build_online(frames, online, tally, **options)
    paper_data = paper_blocks(frames, entries, paper, tally, future=future)
    templates = {role: list(paper_data['paper', role, 'T0'].columns) for role in ROLES}
    separate = school_blocks(frames, school, templates, tally)
    for letter, (role, wave) in ROUTES.items():
        blocks = [paper_data['paper', role, wave]]
        if wave == 'T0':
            blocks.extend([*separate[role], paper_data['swd', role, wave]])
        merged[letter] = append_blocks(merged[letter], blocks)
    verify_qualtrics(merged, expected_ids, online)

    receipt = {'format': 'study2_raw_intake_receipt_v1', 'manifest_sha256': hashlib.sha256(manifest_raw).hexdigest(),
               'mapping_sha256': mappings, 'sources': list(entries.values()), 'tally': tally}
    if historical_pin is not None:
        receipt['historical_student_t1'] = historical_pin
        receipt['historical_approval_sha256'] = approval['approval_sha256']
    if future:
        receipt.update(intake_format=T0_V2_FORMAT if historical_pin is not None else FUTURE_FORMAT, future_swd=future_swd_receipt(paper_data, dictionary, dictionary_pin))
    if output_dir is None:
        preview = {'manifest_sha256': receipt['manifest_sha256'], 'tally': tally,
                   'rows': {letter: len(frame) for letter, frame in merged.items()}}
        if future:
            preview['future_swd'] = receipt['future_swd']
        return preview

    require(not os.path.lexists(output_dir), 'Output directory already exists; select a fresh directory')
    with TemporaryDirectory(prefix='.study2-intake-', dir=output_dir.parent) as temporary:
        stage = Path(temporary) / 'complete'
        stage.mkdir(mode=0o700)
        output_pins = {}
        for letter, filename in OUTPUT_NAMES.items():
            path = stage / filename
            expected = merged[letter]
            role, _ = ROUTES[letter]
            actual = write_output(path, expected, role, future=future)
            require(list(actual.columns) == list(expected.columns) and len(actual) == len(expected),
                    f'Written workbook failed schema or row count verification: {letter}')
            actual_ids = online.extract_qualtrics_response_ids(actual, f'{role}_answer')
            require(Counter(actual_ids) == Counter(expected_ids[letter]), f'Written workbook lost ResponseIds: {letter}')
            output_pins[letter] = {'file': filename, 'sha256': file_hash(path), 'rows': len(actual),
                                   'completed_qualtrics_rows': len(actual_ids)}
        receipt['outputs'] = output_pins
        (stage / 'raw-intake-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
        install_outputs(stage, output_dir)
    return output_pins


def main(argv=None):
    parser = argparse.ArgumentParser(prog='study2 prepare-raw-intake', description=__doc__, allow_abbrev=False)
    parser.add_argument('--manifest', type=Path, required=True, help='Local JSON manifest with exact files and mapping hashes')
    parser.add_argument('--raw-dir', type=Path, required=True, help='Existing 1.1 raw intake folder')
    parser.add_argument('--historical-approval', type=Path,
                        help='Existing private replay handoff, selected independently of the intake manifest')
    parser.add_argument('--historical-approval-sha256',
                        help='Independently accepted SHA-256 of that handoff; never derive trust from intake files')
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument('--output-dir', type=Path, help='New directory for A/B/C/D and the local receipt')
    operation.add_argument('--preview', action='store_true', help='Check pinned inputs and show aggregate results without writing')
    args = parser.parse_args(argv)
    try:
        outputs = prepare(args.manifest, args.raw_dir, args.output_dir,
                          approval_path=args.historical_approval,
                          approval_sha256=args.historical_approval_sha256)
    except PipelineError as error:
        parser.exit(1, f'Raw intake stopped: {error}\n')
    except Exception:
        # Parser/runtime details can embed raw survey values. Keep diagnostics free of them.
        parser.exit(1, 'Raw intake stopped: a local input, mapping or workbook operation failed\n')
    result = {'status': 'preview', **outputs} if args.preview else {'status': 'prepared', 'outputs': outputs}
    print(json.dumps(result, indent=2))
    return 0
