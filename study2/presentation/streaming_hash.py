"""Streaming implementation of the approved dashboard typed digest.

The reference encoder belongs to the frozen administrative policy. Keep
equivalence and rejection tests against that independent implementation.
"""
import hashlib
from itertools import islice
import json
import math
import struct

from ..analysis_eligibility import _need


def _typed_keys(value):
    _need(isinstance(value, dict) and all(isinstance(k, str) for k in value), 'invalid_revision_type')
    return sorted(value, key=lambda k: k.encode('utf-16-be'))


def _typed(value):
    if value is None:
        return ['null']
    if type(value) is bool:
        return ['bool', value]
    if isinstance(value, (int, float)):
        _need(math.isfinite(float(value)), 'nonfinite_revision_value')
        return ['f64', struct.pack('>d', float(value)).hex()]
    if isinstance(value, str):
        _need(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), 'invalid_unicode_revision_value')
        return ['str', value]
    if isinstance(value, (list, tuple)):
        return ['array', [_typed(item) for item in value]]
    return ['object', [[_typed(key), _typed(value[key])] for key in _typed_keys(value)]]


def _typed_json(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def streaming_sha(value):
    """Hash the same typed bytes without materializing the full tagged tree."""
    digest = hashlib.sha256()
    emit = digest.update

    def write(item):
        if isinstance(item, dict):
            keys = _typed_keys(item)
            emit(b'["object",[')
            for index, key in enumerate(keys):
                emit(b',[' if index else b'[')
                emit(_typed_json(_typed(key)))
                emit(b',')
                write(item[key])
                emit(b']')
            emit(b']]')
        elif isinstance(item, (list, tuple)):
            emit(b'["array",[')
            children = iter(item)
            separator = b''
            while batch := list(islice(children, 256)):
                # Batch short scalars for the C JSON encoder. Large strings
                # and nested values use their own chunks to bound buffering.
                if all(type(child) in (type(None), bool, int, float) or
                       type(child) is str and len(child) <= 1024 for child in batch):
                    encoded = _typed_json([_typed(child) for child in batch])
                    emit(separator)
                    emit(memoryview(encoded)[1:-1])
                    separator = b','
                else:
                    for child in batch:
                        emit(separator)
                        write(child)
                        separator = b','
            emit(b']]')
        else:
            emit(_typed_json(_typed(item)))

    write(value)
    return digest.hexdigest()
