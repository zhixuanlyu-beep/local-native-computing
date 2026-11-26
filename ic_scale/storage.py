"""Strict, canonical JSON and atomic compressed case archives."""

import gzip
from hashlib import sha256, file_digest
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from ic_evidence_json import loads


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def hash_file(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read(path):
    path = Path(path)
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rb') as stream:
        return loads(stream.read())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        with temp_path.open('wb') as stream:
            if path.suffix == '.gz':
                with gzip.GzipFile(filename='', fileobj=stream, mode='wb', mtime=0,
                                   compresslevel=3) as compressed:
                    compressed.write(canonical(value))
            else:
                stream.write(canonical(value) + b'\n')
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
