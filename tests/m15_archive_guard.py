"""Serialize temporary exposure of the accepted M15 flat trace."""

from contextlib import contextmanager
import errno
import hashlib
import os
from pathlib import Path
import tempfile
import time

import ic_m15_baseline as baseline


def _lock_path(trace_path):
    key = hashlib.sha256(os.path.normcase(str(trace_path.resolve())).encode("utf-8")).hexdigest()
    return Path(tempfile.gettempdir()) / f"m15-archive-{key}.lock"


@contextmanager
def _exclusive(path):
    """Hold an exclusive byte-range lock for the lifetime of the context."""
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            while True:
                stream.seek(0)
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as error:
                    if error.errno not in (errno.EACCES, errno.EAGAIN):
                        raise
                    time.sleep(0.1)
        else:
            import fcntl

            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextmanager
def restored_accepted_trace():
    """Expose verified shards at the canonical path without owning a user trace."""
    with _exclusive(_lock_path(baseline.TRACE)):
        with baseline._restore_for_existing_verifier() as target:
            yield target


if __name__ == "__main__":
    from ic_coherent_feedback import read_json
    from ic_m15_evidence import verify_report

    with restored_accepted_trace() as target:
        count = verify_report(read_json(baseline.REPORT), trace=target, replay=True)
    print("PASS: M15", count, "cases replayed from restored raw-byte shards")
