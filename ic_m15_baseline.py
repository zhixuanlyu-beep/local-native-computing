"""Verify and preserve the accepted M15 trajectory as raw-byte shards."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Iterator


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
REPORT = RESULTS / "m15_native_dataflow.json.gz"
TRACE = RESULTS / "m15_native_dataflow.ictrace.gz"
PACK_FORMAT = "M15-RAW-TRACE-SHARDS-v1"
MANIFEST = RESULTS / "m15_native_dataflow.ictrace.baseline.json"
MAX_SHARD_BYTES = 48 * 1024 * 1024


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _json_bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _write_atomic(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(_json_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _report_trace_identity(report_path: Path = REPORT):
    from ic_coherent_feedback import read_json

    report = read_json(report_path)
    if report.get("status") != "passed":
        raise ValueError("M15 report is not accepted")
    binding = report.get("trace_bindings")
    if not isinstance(binding, dict) or not isinstance(binding.get("summary"), dict):
        raise ValueError("M15 report lacks a trace binding")
    summary = binding["summary"]
    if (summary.get("format") != "IC-PAIR-U32LE-1"
            or type(summary.get("steps")) is not int
            or summary["steps"] <= 0
            or not isinstance(summary.get("sha256_of_pair_records"), str)
            or len(summary["sha256_of_pair_records"]) != 64):
        raise ValueError("M15 report trace summary differs")
    return report, binding


def _manifest_parts(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {
            "format", "source", "shard_limit_bytes", "shards"}:
        raise ValueError("M15 baseline manifest fields differ")
    if manifest["format"] != PACK_FORMAT:
        raise ValueError("unknown M15 baseline pack format")
    source = manifest["source"]
    if (not isinstance(source, dict)
            or set(source) != {"path", "size", "sha256"}
            or source["path"] != TRACE.name
            or type(source["size"]) is not int
            or source["size"] <= 0
            or not isinstance(source["sha256"], str)
            or len(source["sha256"]) != 64):
        raise ValueError("M15 baseline source identity differs")
    limit = manifest["shard_limit_bytes"]
    if type(limit) is not int or limit <= 0 or limit > MAX_SHARD_BYTES:
        raise ValueError("M15 baseline shard limit exceeds 48 MiB")
    parts = manifest["shards"]
    if not isinstance(parts, list) or not parts:
        raise ValueError("M15 baseline pack has no shards")
    names = []
    total = 0
    for part in parts:
        if (not isinstance(part, dict)
                or set(part) != {"path", "offset", "size", "sha256"}):
            raise ValueError("M15 baseline shard fields differ")
        name = part["path"]
        if (not isinstance(name, str)
                or Path(name).name != name
                or re.fullmatch(r"m15_native_dataflow\.ictrace\.part-\d{4}\.bin", name) is None):
            raise ValueError("M15 baseline shard path is not a local part name")
        if (type(part["offset"]) is not int or part["offset"] != total
                or type(part["size"]) is not int
                or part["size"] <= 0
                or part["size"] > limit
                or not isinstance(part["sha256"], str)
                or len(part["sha256"]) != 64):
            raise ValueError("M15 baseline shard extent or digest differs")
        names.append(name)
        total += part["size"]
    if len(names) != len(set(names)) or total != source["size"]:
        raise ValueError("M15 baseline shard extents do not cover the trace")
    return source, parts


def _scan_pack(base: Path, manifest) -> str:
    source, parts = _manifest_parts(manifest)
    whole = hashlib.sha256()
    total = 0
    for part in parts:
        digest = hashlib.sha256()
        size = 0
        with (base / part["path"]).open("rb") as stream:
            while block := stream.read(1024 * 1024):
                digest.update(block)
                whole.update(block)
                size += len(block)
        if size != part["size"] or digest.hexdigest() != part["sha256"]:
            raise ValueError("M15 baseline shard size or digest differs: " + part["path"])
        total += size
    actual = whole.hexdigest()
    if total != source["size"] or actual != source["sha256"]:
        raise ValueError("M15 baseline pack does not reproduce the original trace")
    return actual


@contextmanager
def _restore_for_existing_verifier(*, manifest_path: Path = MANIFEST):
    """Temporarily expose the pack at the report's canonical trace path."""
    manifest_path = Path(manifest_path)
    source, parts = verify_pack(manifest_path=manifest_path)
    canonical = RESULTS / source["path"]
    if canonical.exists():
        if (not canonical.is_file() or canonical.stat().st_size != source["size"]
                or _sha256(canonical) != source["sha256"]):
            raise ValueError("existing M15 flat trace differs from the accepted bytes")
        yield canonical
        return
    for part in parts:
        source_part = manifest_path.parent / part["path"]
        if source_part.resolve().parent != canonical.parent.resolve():
            raise ValueError("M15 baseline shards must sit beside the canonical trace")
    # Existing verification opens this exact path.  A verified byte stream is
    # materialized only for the duration of that call and removed afterwards.
    with restored_trace(manifest_path=manifest_path, destination=canonical) as target:
        try:
            yield target
        finally:
            canonical.unlink(missing_ok=True)


def pack(*, trace_path: Path = TRACE, manifest_path: Path = MANIFEST,
         shard_bytes: int = MAX_SHARD_BYTES, replace: bool = False):
    """Publish a verified lossless raw-byte pack, then optionally remove the trace."""
    trace_path, manifest_path = Path(trace_path), Path(manifest_path)
    if (type(shard_bytes) is not int or shard_bytes <= 0
            or shard_bytes > MAX_SHARD_BYTES):
        raise ValueError("M15 baseline shard limit exceeds 48 MiB")
    if not trace_path.is_file():
        raise ValueError("M15 flat trace is absent")
    report, binding = _report_trace_identity(REPORT)
    if binding.get("path") != trace_path.name:
        raise ValueError("M15 report names a different trace")
    source_size = trace_path.stat().st_size
    source_sha = _sha256(trace_path)
    expected_summary = binding["summary"]
    from ic_m15_evidence import _scan_trace

    checked = _scan_trace(trace_path, binding["metadata"], expected_summary["steps"])
    if checked != expected_summary:
        raise ValueError("M15 flat trace differs from its report binding")
    staging = Path(tempfile.mkdtemp(prefix=".m15-baseline-", dir=manifest_path.parent))
    published = []
    try:
        parts = []
        with trace_path.open("rb") as source:
            index, offset = 1, 0
            while piece := source.read(shard_bytes):
                name = f"m15_native_dataflow.ictrace.part-{index:04d}.bin"
                (staging / name).write_bytes(piece)
                parts.append({"path": name, "offset": offset,
                              "size": len(piece),
                              "sha256": hashlib.sha256(piece).hexdigest()})
                offset += len(piece)
                index += 1
        manifest = {
            "format": PACK_FORMAT,
            "source": {"path": trace_path.name, "size": source_size,
                       "sha256": source_sha},
            "shard_limit_bytes": shard_bytes,
            "shards": parts,
        }
        if _scan_pack(staging, manifest) != source_sha:
            raise ValueError("M15 baseline staging pack differs")
        for part in parts:
            destination = manifest_path.parent / part["path"]
            if destination.exists():
                raise ValueError("M15 baseline shard already exists: " + part["path"])
        for part in parts:
            os.replace(staging / part["path"], manifest_path.parent / part["path"])
            published.append(manifest_path.parent / part["path"])
        _write_atomic(manifest_path, manifest)
        if replace:
            trace_path.unlink()
        return manifest
    except BaseException:
        for destination in published:
            destination.unlink(missing_ok=True)
        for child in staging.iterdir():
            child.unlink(missing_ok=True)
        staging.rmdir()
        raise
    finally:
        if staging.exists():
            for child in staging.iterdir():
                child.unlink(missing_ok=True)
            staging.rmdir()


def verify_pack(*, manifest_path: Path = MANIFEST):
    manifest_path = Path(manifest_path)
    with manifest_path.open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    source, parts = _manifest_parts(manifest)
    if _scan_pack(manifest_path.parent, manifest) != source["sha256"]:
        raise ValueError("M15 baseline pack differs")
    report, binding = _report_trace_identity(REPORT)
    if binding.get("path") != source["path"]:
        raise ValueError("M15 report names a different trace")
    return source, parts


@contextmanager
def restored_trace(*, manifest_path: Path = MANIFEST,
                   destination: Path | None = None) -> Iterator[Path]:
    """Yield a verified byte-identical flat trace and remove it on exit."""
    manifest_path = Path(manifest_path)
    source, parts = verify_pack(manifest_path=manifest_path)
    with tempfile.TemporaryDirectory(prefix="m15-restored-") as directory:
        target = Path(destination) if destination is not None else Path(directory) / source["path"]
        if target.exists():
            raise ValueError("M15 restore destination already exists")
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        output = target.open("xb")
        try:
            with output:
                for part in parts:
                    with (manifest_path.parent / part["path"]).open("rb") as stream:
                        while block := stream.read(1024 * 1024):
                            output.write(block)
                            digest.update(block)
            if target.stat().st_size != source["size"] or digest.hexdigest() != source["sha256"]:
                raise ValueError("M15 restored trace differs from the original bytes")
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        try:
            yield target
        finally:
            if destination is None:
                target.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", action="store_true",
                        help="create a verified raw-byte shard pack")
    parser.add_argument("--replace", action="store_true",
                        help="remove the flat trace after a successful pack")
    parser.add_argument("--verify", action="store_true",
                        help="check every shard and the whole-file digest")
    parser.add_argument("--restore", type=Path,
                        help="restore the exact flat trace at this new path")
    parser.add_argument("--replay", action="store_true",
                        help="run the existing M15 trace replay after verification")
    parser.add_argument("--trace", type=Path, default=TRACE)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--shard-bytes", type=int, default=MAX_SHARD_BYTES)
    args = parser.parse_args()
    if sum((args.pack, args.verify, args.restore is not None, args.replay)) != 1:
        parser.error("choose exactly one of --pack, --verify, --restore, or --replay")
    if args.replace and not args.pack:
        parser.error("--replace requires --pack")
    if args.pack:
        shard_bytes = args.shard_bytes
        manifest = pack(trace_path=args.trace, manifest_path=args.manifest,
                        shard_bytes=shard_bytes, replace=args.replace)
        print("PASS: packed", len(manifest["shards"]), "shards,",
              manifest["source"]["size"], "bytes", manifest["source"]["sha256"])
        return
    if args.verify:
        source, parts = verify_pack(manifest_path=args.manifest)
        print("PASS: verified", len(parts), "shards,", source["size"],
              "bytes", source["sha256"])
        return
    if args.restore is not None:
        with restored_trace(manifest_path=args.manifest, destination=args.restore) as target:
            print("PASS: restored", target)
        return
    from ic_coherent_feedback import read_json
    from ic_m15_evidence import verify_report
    with _restore_for_existing_verifier(manifest_path=args.manifest) as target:
        count = verify_report(read_json(REPORT), trace=target, replay=True)
    print("PASS: M15", count, "cases replayed from restored raw-byte shards")


if __name__ == "__main__":
    main()
