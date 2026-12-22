"""Authenticate, reconstruct and check release backup images.

Reuse is local to the caller's operation. This module does not access live
SQLite state or authorize scientific or administrative changes.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zlib
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from .common import PipelineError, file_hash


@contextmanager
def backup_path(path: Path, expected_hash: str | None = None):
    """Read a plain or gzip backup through a private temporary SQLite file."""
    path = Path(path)
    logical_name = path.name.removesuffix('.gz')
    checksum_file = path.parent / 'backup.sha256.json'
    if expected_hash is None and checksum_file.exists():
        expected_hash = json.loads(checksum_file.read_text()).get(logical_name)
    if path.suffix != '.gz' and path.is_file():
        if expected_hash and file_hash(path) != expected_hash:
            raise PipelineError('Release backup checksum mismatch')
        yield path
        return
    archive = path if path.suffix == '.gz' else path.with_name(path.name + '.gz')
    if not archive.is_file():
        raise PipelineError('Full recovery backup is unavailable; it may have been removed by retention')
    with tempfile.TemporaryDirectory(prefix='study2-backup-') as folder:
        restored = Path(folder) / 'backup.sqlite'
        h = hashlib.sha256()
        try:
            with gzip.open(archive, 'rb') as origin, restored.open('xb') as target:
                restored.chmod(0o600)
                for chunk in iter(lambda: origin.read(1024 * 1024), b''):
                    h.update(chunk)
                    target.write(chunk)
        except (OSError, EOFError, zlib.error) as error:
            raise PipelineError('Compressed backup could not be read or verified') from error
        if expected_hash and h.hexdigest() != expected_hash:
            raise PipelineError('Release backup checksum mismatch')
        yield restored


_release_verification = ContextVar('study2_release_verification', default=None)


@contextmanager
def release_verification_cache(*, fresh=False):
    """Reuse successful backup checks within one operation, never file metadata.

    Nested calls share the operation unless the caller starts a fresh scope.
    Exiting the owning scope discards its results, including on exceptions.
    Every caller must still authenticate current bytes.
    """
    if not fresh and _release_verification.get() is not None:
        yield
        return
    token = _release_verification.set({'logical': set(), 'compressed': set()})
    try:
        yield
    finally:
        _release_verification.reset(token)


def _check_backup_integrity(path):
    # Only the private image, isolated from the original path/sidecars, is opened.
    snapshot = sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    try:
        if snapshot.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise PipelineError("Release backup failed integrity check")
    finally:
        snapshot.close()


def verify_backup_integrity(path: Path, expected_hash: str):
    """Authenticate current backup bytes and reuse only successful integrity checks.

    A gzip hash authenticates a previously checked encoding and logical checksum.
    Plain and newly encountered gzip encodings share integrity results only after
    their logical bytes have been authenticated. Owner-writable paths and mtimes
    never establish identity; no temporary snapshot survives this call.
    """
    path = Path(path)
    source = path
    if path.suffix != '.gz' and not path.is_file():
        source = path.with_name(path.name + '.gz')
    compressed = source.suffix == '.gz'
    if not source.is_file():
        raise PipelineError('Full recovery backup is unavailable; it may have been removed by retention')
    physical_hash = file_hash(source)
    cache = _release_verification.get()
    encoded_key = (physical_hash, expected_hash)
    if not compressed:
        if expected_hash and physical_hash != expected_hash:
            raise PipelineError('Release backup checksum mismatch')
        if cache is not None and physical_hash in cache['logical']:
            return
    elif cache is not None and encoded_key in cache['compressed']:
        return

    # Check the exact authenticated bytes, not an owner-writable original path
    # that SQLite could reopen after hashing. Copying is needed only on misses.
    with tempfile.TemporaryDirectory(prefix='study2-verify-backup-') as folder:
        frozen = Path(folder) / ('backup.sqlite.gz' if compressed else 'backup.sqlite')
        with source.open('rb') as origin, frozen.open('xb') as target:
            frozen.chmod(0o600)
            shutil.copyfileobj(origin, target)
        if file_hash(frozen) != physical_hash:
            raise PipelineError('Release backup changed during verification')
        if compressed:
            with backup_path(frozen, expected_hash) as restored:
                logical_hash = file_hash(restored)
                if cache is None or logical_hash not in cache['logical']:
                    _check_backup_integrity(restored)
        else:
            # Physical and logical bytes coincide for a plain image. The
            # private copy just matched the freshly authenticated source.
            logical_hash = physical_hash
            _check_backup_integrity(frozen)
        if cache is not None:
            cache['logical'].add(logical_hash)
            if compressed:
                cache['compressed'].add(encoded_key)
