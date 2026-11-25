"""Persist all-class M13 boundary FIFO equivalence without changing its bindings."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_verify import fields, require, same
import ic_m12_freeze as frozen
import ic_m12_runtime as m12
import ic_m13_runtime as m13


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests"))
from m13_boundary_fifo import VECTORS, _worker


VERSION = "M13-boundary-fifo-v1"
REPORT = ROOT / "results/m13_boundary_fifo.json.gz"
SOURCE_FILES = (
    "ic_m12_runtime.py",
    "ic_m13_runtime.py",
    "tests/m13_boundary_fifo.py",
)
FIELDS = ("contract", "freeze_sha256", "topology", "vectors", "classes", "case_count",
          "summary", "sources")


def _digest(name):
    try:
        return sha256((ROOT / name).read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    except OSError as error:
        raise ValueError(f"M13 boundary source is unavailable: {name}") from error


def run_report(path=REPORT, *, freeze_path=frozen.FREEZE):
    """Replay every class boundary through both paths and record the result."""
    bindings = frozen.require_frozen(freeze_path)
    classes, _ = m12.classify_candidates(bindings["candidates"], "cycle4")
    require(len(classes) == 242, "M13 boundary FIFO requires all 242 cycle4 classes")
    jobs = ((row, bindings["budget"], "python") for row in classes)
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(_worker, jobs))
    report = {
        "contract": VERSION,
        "freeze_sha256": spec_digest(bindings),
        "topology": "cycle4",
        "vectors": [list(bits) for bits in VECTORS],
        "classes": rows,
        "case_count": len(rows) * len(VECTORS),
        "summary": {"status": "passed", "classes": len(rows), "cases": len(rows) * len(VECTORS),
                    "representations": ["S", "P"]},
        "sources": {name: _digest(name) for name in SOURCE_FILES},
    }
    _check(report, bindings)
    _atomic_json(path, report)
    return report


def _check(report, bindings):
    fields(report, FIELDS, "invalid M13 boundary report fields")
    same(report["contract"], VERSION, "unknown M13 boundary contract")
    same(report["freeze_sha256"], spec_digest(bindings), "M13 boundary names a different freeze")
    same(report["topology"], "cycle4", "M13 boundary names a different topology")
    same(report["vectors"], [list(bits) for bits in VECTORS], "M13 boundary vectors differ")
    classes, _ = m12.classify_candidates(bindings["candidates"], "cycle4")
    rows = report["classes"]
    require(isinstance(rows, list) and len(rows) == len(classes), "M13 boundary class coverage differs")
    for item, row in zip(rows, classes, strict=True):
        fields(item, ("representative", "representation", "vectors", "record_sha256", "maximum", "status"),
               "invalid M13 boundary class record")
        same(item["representative"], row["representative"], "M13 boundary class order differs")
        same(item["representation"], row["prepared"]["compiled"].transform.representation,
             "M13 boundary representation differs")
        same(item["vectors"], report["vectors"], "M13 boundary class vectors differ")
        require(item["status"] == "passed", "M13 boundary FIFO did not pass")
        require(isinstance(item["record_sha256"], str) and len(item["record_sha256"]) == 64,
                "invalid M13 boundary record digest")
        require(type(item["maximum"]) is int and item["maximum"] >= 0, "invalid M13 boundary maximum")
    require({item["representation"] for item in rows} == {"S", "P"},
            "M13 boundary evidence must cover both representations")
    same(report["case_count"], len(rows) * len(VECTORS), "M13 boundary case count differs")
    fields(report["summary"], ("status", "classes", "cases", "representations"),
           "invalid M13 boundary summary")
    same(report["summary"], {"status": "passed", "classes": len(rows), "cases": len(rows) * len(VECTORS),
                             "representations": ["S", "P"]}, "M13 boundary summary differs")
    require(isinstance(report["sources"], dict) and set(report["sources"]) == set(SOURCE_FILES),
            "invalid M13 boundary sources")
    for name in SOURCE_FILES:
        same(report["sources"][name], _digest(name), f"M13 boundary source changed: {name}")
    return True


def verify_report(path=REPORT, *, freeze_path=frozen.FREEZE):
    bindings = frozen.require_frozen(freeze_path)
    report = read_json(path)
    _check(report, bindings)
    return report["summary"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", nargs="?", const=REPORT, metavar="PATH")
    mode.add_argument("--verify", nargs="?", const=REPORT, metavar="PATH")
    parser.add_argument("--freeze-path", default=frozen.FREEZE)
    args = parser.parse_args()
    try:
        result = run_report(args.run, freeze_path=args.freeze_path) if args.run else \
            verify_report(args.verify, freeze_path=args.freeze_path)
    except (EOFError, OSError, ValueError) as error:
        parser.exit(1, f"M13 boundary evidence rejected: {error}\n")
    print(json.dumps(result["summary"] if "summary" in result else result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
