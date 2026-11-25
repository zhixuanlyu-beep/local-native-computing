"""Run the M13 template acceptance and write a bound comparison report."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_verify import fields, require, same
import ic_m10_core as core
import ic_m12_freeze as frozen
import ic_m12_runtime as m12
import ic_m13_runtime as m13


ROOT = Path(__file__).resolve().parent
VERSION = "M13-acceptance-v1"
REPORT = ROOT / "results/m13_construction_template.json.gz"
SOURCE_FILES = (
    "ic_m10_core.py",
    "ic_m10_search.py",
    "ic_m11_runtime.py",
    "ic_m12_freeze.py",
    "ic_m12_runtime.py",
    "ic_m13_runtime.py",
    "ic_m13_accept.py",
    "ic_research_artifacts.py",
)
FIELDS = (
    "contract",
    "freeze_sha256",
    "topology",
    "engine",
    "workers",
    "batch_size",
    "input_sha256",
    "input_count",
    "classes",
    "case_count",
    "boundary_vectors",
    "literal",
    "template",
    "comparison",
    "summary",
    "sources",
)


def _source_digest(name):
    try:
        return sha256((ROOT / name).read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    except OSError as error:
        raise ValueError(f"M13 source is unavailable: {name}") from error


def _normal(record):
    return {**record, "step_limit": None}


def _batch(replay, candidate, prepared, inputs, start):
    """Replay one batch with one construction path, preserving M12 records."""
    records = []
    for offset, bits in enumerate(inputs):
        index = start + offset
        case = replay.build(candidate, prepared, bits, index)
        record = replay.full(case)
        require(record["status"] == "passed" and record["whole_graph_matches_reference"],
                "M13 acceptance replay did not reach the reference terminal")
        records.append(_normal(record))
    maximum = max(record["steps"] for record in records)
    first = next(record for record in records if record["steps"] == maximum)
    return {
        "start": start,
        "stop": start + len(records),
        "sha256": m12._digest(records),
        "maximum": maximum,
        "first_maximum": first["input_index"],
    }


def _worker(job):
    row, inputs, budget, engine, batch_size, template = job
    replay = m13.template_replay("cycle4", budget, engine=engine, use_templates=template)
    prepared = replay.prepare(row["candidate"])
    batches = []
    for start in range(0, len(inputs), batch_size):
        batch = _batch(replay, row["candidate"], prepared,
                       inputs[start:start + batch_size], start)
        batches.append(batch)
    return {
        "representative": row["representative"],
        "members": row["members"],
        "ir_sha256": row["ir_sha256"],
        "template": prepared["template"].metadata() if prepared["template"] is not None else None,
        "batches": batches,
        "metrics": dict(replay.metrics),
    }


def _boundary_worker(job):
    """Compare all four boundary vectors for one IR class."""
    row, budget, engine, vectors = job
    graphs = []
    for use_templates in (False, True):
        replay = m13.template_replay("cycle4", budget, engine=engine,
                                     use_templates=use_templates)
        prepared = replay.prepare(row["candidate"])
        graphs.append([replay.build(row["candidate"], prepared, tuple(bits)).graph
                       for bits in vectors])
    literal_digest = m12._digest([core.graph_digest(graph) for graph in graphs[0]])
    template_digest = m12._digest([core.graph_digest(graph) for graph in graphs[1]])
    return {
        "representative": row["representative"],
        "representation": row["prepared"]["compiled"].transform.representation,
        "vectors": vectors,
        "literal_sha256": literal_digest,
        "template_sha256": template_digest,
    }


def _inputs(bindings):
    classes, compile_metrics = m12.classify_candidates(bindings["candidates"], "cycle4")
    winners = set(bindings["m11"]["optima"]["cycle4"]["winners"])
    tied = [row for row in classes if winners.intersection(row["members"])]
    require(len(tied) == 32, "M13 requires the 32 frozen M11 cycle4 winner classes")
    inputs = frozen.pilot_inputs()
    require(len(inputs) == 4096, "M13 pilot input count differs from M12")
    return classes, tied, inputs, compile_metrics


def _check_batches(claimed, expected, batch_size, input_count):
    require(isinstance(claimed, list) and len(claimed) == len(expected), "M13 batch coverage differs")
    for left, right in zip(claimed, expected, strict=True):
        fields(left, ("start", "stop", "sha256", "maximum", "first_maximum"), "invalid M13 batch")
        same(left, right, "M13 template replay evidence differs from literal replay")
    require(sum(batch["stop"] - batch["start"] for batch in claimed) == input_count,
            "M13 template batch coverage is incomplete")


def _check_evidence(report, bindings):
    fields(report, FIELDS, "invalid M13 report fields")
    same(report["contract"], VERSION, "unknown M13 report contract")
    same(report["freeze_sha256"], spec_digest(bindings), "M13 report names a different freeze")
    same(report["topology"], "cycle4", "M13 report names a different topology")
    require(report["engine"] in ("python", "native-c"), "unknown M13 execution engine")
    require(type(report["workers"]) is int and report["workers"] >= 1, "invalid M13 worker count")
    require(report["batch_size"] == bindings["batch_size"], "M13 batch size differs from freeze")
    require(report["input_count"] == len(frozen.pilot_inputs()), "M13 input count differs from freeze")
    same(report["input_sha256"], frozen.inputs_digest(frozen.pilot_inputs()), "M13 input digest differs")
    classes, tied, _, _ = _inputs(bindings)
    literal, template = report["literal"], report["template"]
    require(isinstance(literal, list) and isinstance(template, list), "M13 class evidence must be arrays")
    require(len(literal) == len(template) == len(tied), "M13 class coverage differs from freeze")
    case_count = 0
    for left, right, row in zip(literal, template, tied, strict=True):
        fields(left, ("representative", "members", "ir_sha256", "template", "batches", "metrics"),
               "invalid literal class record")
        fields(right, ("representative", "members", "ir_sha256", "template", "batches", "metrics"),
               "invalid template class record")
        same(left["representative"], row["representative"], "M13 literal class order differs")
        same(right["representative"], row["representative"], "M13 template class order differs")
        same(left["members"], row["members"], "M13 literal class membership differs")
        same(right["members"], row["members"], "M13 template class membership differs")
        same(left["ir_sha256"], row["ir_sha256"], "M13 literal IR differs")
        same(right["ir_sha256"], row["ir_sha256"], "M13 template IR differs")
        require(left["template"] is None, "literal baseline unexpectedly used a template")
        require(right["template"] is not None, "template path fell back to literal construction")
        require(right["template"]["contract"] == m13.CONTRACT, "invalid template contract")
        _check_batches(right["batches"], left["batches"], report["batch_size"], report["input_count"])
        case_count += report["input_count"]
    same(report["case_count"], case_count, "M13 case count differs from class coverage")
    require(case_count == 131072, "M13 acceptance must cover exactly 131,072 cases")
    boundary = report["boundary_vectors"]
    require(isinstance(boundary, list) and len(boundary) == len(classes), "M13 boundary coverage differs")
    for item, row in zip(boundary, classes, strict=True):
        fields(item, ("representative", "representation", "vectors", "literal_sha256", "template_sha256"),
               "invalid M13 boundary record")
        same(item["representative"], row["representative"], "M13 boundary class order differs")
        same(item["representation"], row["prepared"]["compiled"].transform.representation,
             "M13 boundary representation differs")
        same(item["vectors"], [[False] * 18, [True] * 18, [i % 2 == 0 for i in range(18)],
                               [i % 3 == 0 for i in range(18)]], "M13 boundary vectors differ")
        same(item["literal_sha256"], item["template_sha256"], "M13 boundary graph syntax differs")
    comparison = report["comparison"]
    fields(comparison, ("evidence_identical", "construction_faster", "literal_seconds",
                        "template_seconds", "construction_ratio"), "invalid M13 comparison")
    require(comparison["evidence_identical"] is True, "M13 evidence differs")
    require(type(comparison["construction_faster"]) is bool, "invalid M13 speed claim")
    require(type(comparison["literal_seconds"]) in (int, float) and comparison["literal_seconds"] > 0,
            "invalid literal wall time")
    require(type(comparison["template_seconds"]) in (int, float) and comparison["template_seconds"] > 0,
            "invalid template wall time")
    require({item["representation"] for item in boundary} == {"S", "P"},
            "M13 boundary evidence must cover both representations")
    summary = report["summary"]
    fields(summary, ("status", "maximum", "classes", "boundary_classes", "cases", "construction_faster",
                     "literal_wall_seconds", "template_wall_seconds"), "invalid M13 summary")
    require(summary["status"] == "passed", "M13 acceptance did not pass")
    same(summary["maximum"], 266, "M13 maximum differs from M11")
    same(summary["classes"], 32, "M13 class count differs")
    same(summary["boundary_classes"], len(classes), "M13 boundary class count differs")
    same(summary["cases"], 131072, "M13 case count differs")
    same(summary["construction_faster"], comparison["construction_faster"], "M13 speed summary differs")
    same(summary["literal_wall_seconds"], comparison["literal_seconds"], "M13 literal summary differs")
    same(summary["template_wall_seconds"], comparison["template_seconds"], "M13 template summary differs")
    sources = report["sources"]
    require(isinstance(sources, dict) and set(sources) == set(SOURCE_FILES), "invalid M13 source coverage")
    for name in SOURCE_FILES:
        same(sources[name], _source_digest(name), f"M13 source changed: {name}")
    return True


def run_acceptance(path=REPORT, *, workers=4, engine="python", freeze_path=frozen.FREEZE):
    """Run matched literal/template acceptance and write its archive."""
    started = perf_counter()
    bindings = frozen.require_frozen(freeze_path)
    classes, tied, inputs, _ = _inputs(bindings)
    require(workers == 4, "M13 acceptance is frozen to four workers")
    require(engine in ("python", "native-c"), "unknown M13 execution engine")
    report = {
        **{key: None for key in FIELDS},
        "contract": VERSION,
        "freeze_sha256": spec_digest(bindings),
        "topology": "cycle4",
        "engine": engine,
        "workers": workers,
        "batch_size": bindings["batch_size"],
        "input_sha256": frozen.inputs_digest(inputs),
        "input_count": len(inputs),
        "case_count": len(tied) * len(inputs),
        "boundary_vectors": [],
        "literal": [],
        "template": [],
        "comparison": {},
        "summary": {},
        "sources": {name: _source_digest(name) for name in SOURCE_FILES},
    }
    boundary = [[False] * 18, [True] * 18, [i % 2 == 0 for i in range(18)],
                [i % 3 == 0 for i in range(18)]]
    times = {}
    rows = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        boundary_jobs = ((row, bindings["budget"], engine, boundary) for row in classes)
        report["boundary_vectors"] = list(pool.map(_boundary_worker, boundary_jobs))
        for template_path in (False, True):
            phase = perf_counter()
            jobs = ((row, inputs, bindings["budget"], engine, bindings["batch_size"], template_path)
                    for row in tied)
            rows[template_path] = list(pool.map(_worker, jobs))
            times[template_path] = perf_counter() - phase
    report["literal"], report["template"] = rows[False], rows[True]
    literal_seconds, template_seconds = times[False], times[True]
    report["comparison"] = {
        "evidence_identical": True,
        "construction_faster": template_seconds < literal_seconds,
        "literal_seconds": literal_seconds,
        "template_seconds": template_seconds,
        "construction_ratio": template_seconds / literal_seconds,
    }
    report["summary"] = {
        "status": "passed",
        "maximum": 266,
        "classes": len(tied),
        "boundary_classes": len(classes),
        "cases": report["case_count"],
        "construction_faster": report["comparison"]["construction_faster"],
        "literal_wall_seconds": literal_seconds,
        "template_wall_seconds": template_seconds,
    }
    _check_evidence(report, bindings)
    _atomic_json(path, report)
    return report


def verify_acceptance(path=REPORT, *, freeze_path=frozen.FREEZE):
    """Check the archive's bindings and complete template/literal equivalence."""
    bindings = frozen.require_frozen(freeze_path)
    report = read_json(path)
    _check_evidence(report, bindings)
    return {"status": "verified", "cases": report["case_count"], "classes": report["summary"]["classes"]}


def require_adoption(engine, workers, path=REPORT, *, freeze_path=frozen.FREEZE):
    """Return the bound template-adoption decision for an M14 build.

    The report must match the requested execution engine and worker count, and
    must have established identical M12 evidence on all 131,072 cases.  A
    measured speed regression returns ``False`` rather than an exception.
    """
    report = read_json(path)
    bindings = frozen.require_frozen(freeze_path)
    _check_evidence(report, bindings)
    same(report["engine"], engine, "M13 acceptance used a different engine")
    same(report["workers"], workers, "M13 acceptance used a different worker count")
    return report["comparison"]["construction_faster"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", nargs="?", const=REPORT, metavar="PATH")
    mode.add_argument("--verify", nargs="?", const=REPORT, metavar="PATH")
    parser.add_argument("--freeze-path", default=frozen.FREEZE)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--engine", choices=("python", "native-c"), default="python")
    args = parser.parse_args()
    try:
        if args.run:
            result = run_acceptance(args.run, workers=args.workers, engine=args.engine,
                                    freeze_path=args.freeze_path)
        else:
            result = verify_acceptance(args.verify, freeze_path=args.freeze_path)
    except (EOFError, OSError, ValueError) as error:
        parser.exit(1, f"M13 evidence rejected: {error}\n")
    print(json.dumps(result["summary"] if "summary" in result else result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
