"""Measure construction, graph digest, execution, and summary costs."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_verify import fields, require, same
import ic_m10_core as core
import ic_m10_search as search
import ic_m12_freeze as frozen
import ic_m12_runtime as m12
import ic_m13_runtime as m13


ROOT = Path(__file__).resolve().parent
VERSION = "M13-cost-v2"
REPORT = ROOT / "results/m13_cost_breakdown.json.gz"
SAMPLE_INPUTS = 32
REPEATS = 3
SOURCE_FILES = (
    "ic_m10_core.py",
    "ic_m10_search.py",
    "ic_m12_runtime.py",
    "ic_m13_runtime.py",
    "ic_m13_cost.py",
)
FIELDS = ("contract", "freeze_sha256", "topology", "sample_input_count", "repeats",
          "representative", "literal", "template", "comparison", "sources")
TIME_FIELDS = ("construction", "digest", "execution", "summary")


def _source_digest(name):
    try:
        return sha256((ROOT / name).read_text(encoding="utf-8").encode("utf-8")).hexdigest()
    except OSError as error:
        raise ValueError(f"M13 cost source is unavailable: {name}") from error


def _times(replay, candidate, prepared, inputs):
    """Separate construction, graph digest, FIFO execution, and summarization.

    TemplateReplay.build includes the graph digest in its construction
    metric.  This benchmark mirrors that method's construction steps and
    times the digest separately.  The resulting case is checked against the
    public method before it is executed, so the timing split cannot silently
    change the evidence.
    """
    totals = dict.fromkeys(TIME_FIELDS, 0.0)
    records = []
    for index, bits in enumerate(inputs):
        template = prepared.get("template") if isinstance(prepared, dict) else None
        require(template is None or isinstance(template, m13.OrderedTemplate),
                "prepared candidate has an invalid M13 template")
        values = tuple(bits)
        started = perf_counter()
        if template is None:
            graph = core.build_network(candidate["transform"], values, topology=replay.topology,
                                       compiled=prepared["compiled"])
        else:
            graph = template.build(values)
        reference = core.reference(values, replay.topology)
        expected = search._expected(reference)
        totals["construction"] += perf_counter() - started
        started = perf_counter()
        graph_sha256 = core.graph_digest(graph)
        totals["digest"] += perf_counter() - started
        case = m12.Case(replay.topology, candidate["id"], values, index, graph, graph_sha256,
                        reference, expected)
        same(case, replay.build(candidate, prepared, bits, index),
             "M13 split build differs from TemplateReplay.build")
        started = perf_counter()
        record = replay.full(case)
        totals["execution"] += perf_counter() - started
        started = perf_counter()
        normalized = m12._normal_record(record)
        digest = m12._digest([normalized])
        maximum = max([normalized["steps"]])
        totals["summary"] += perf_counter() - started
        require(record["status"] == "passed" and record["whole_graph_matches_reference"],
                "M13 cost replay did not reach the reference terminal")
        records.append((digest, maximum, normalized))
    return totals, records


def _median_rows(rows):
    return {key: median(row[key] for row in rows) for key in TIME_FIELDS}


def run_benchmark(path=REPORT, *, freeze_path=frozen.FREEZE):
    """Run a repeated representative sample with independent phase timing."""
    bindings = frozen.require_frozen(freeze_path)
    classes, _ = m12.classify_candidates(bindings["candidates"], "cycle4")
    row = next(row for row in classes if row["representative"] == "Q178")
    inputs = [tuple(bits) for bits in frozen.pilot_inputs()[:SAMPLE_INPUTS]]
    evidence = {}
    times = {False: [], True: []}
    for use_templates in (False, True):
        for _ in range(REPEATS):
            replay = m13.template_replay("cycle4", bindings["budget"], engine="python",
                                         use_templates=use_templates)
            prepared = replay.prepare(row["candidate"])
            measured, records = _times(replay, row["candidate"], prepared, inputs)
            times[use_templates].append(measured)
            evidence.setdefault(use_templates, records)
            same(records, evidence[False], "M13 cost paths produced different evidence")
    literal = _median_rows(times[False])
    template = _median_rows(times[True])
    report = {
        "contract": VERSION,
        "freeze_sha256": spec_digest(bindings),
        "topology": "cycle4",
        "sample_input_count": len(inputs),
        "repeats": REPEATS,
        "representative": row["representative"],
        "literal": literal,
        "template": template,
        "comparison": {
            "evidence_identical": True,
            "construction_ratio": template["construction"] / literal["construction"],
            "digest_ratio": template["digest"] / literal["digest"],
            "execution_ratio": template["execution"] / literal["execution"],
            "summary_ratio": template["summary"] / literal["summary"],
        },
        "sources": {name: _source_digest(name) for name in SOURCE_FILES},
    }
    _check(report, bindings)
    _atomic_json(path, report)
    return report


def _check(report, bindings):
    fields(report, FIELDS, "invalid M13 cost fields")
    same(report["contract"], VERSION, "unknown M13 cost contract")
    same(report["freeze_sha256"], spec_digest(bindings), "M13 cost names a different freeze")
    same(report["topology"], "cycle4", "M13 cost names a different topology")
    same(report["sample_input_count"], SAMPLE_INPUTS, "M13 cost sample count differs")
    same(report["repeats"], REPEATS, "M13 cost repeat count differs")
    same(report["representative"], "Q178", "M13 cost representative differs")
    for name in ("literal", "template"):
        fields(report[name], TIME_FIELDS, "invalid M13 cost phase")
        require(all(type(value) in (int, float) and value >= 0 for value in report[name].values()),
                "invalid M13 phase time")
    fields(report["comparison"], ("evidence_identical", "construction_ratio", "digest_ratio",
                                  "execution_ratio", "summary_ratio"),
           "invalid M13 cost comparison")
    require(report["comparison"]["evidence_identical"] is True, "M13 cost evidence differs")
    require(isinstance(report["sources"], dict) and set(report["sources"]) == set(SOURCE_FILES),
            "invalid M13 cost sources")
    for name in SOURCE_FILES:
        same(report["sources"][name], _source_digest(name), f"M13 cost source changed: {name}")
    return True


def verify_benchmark(path=REPORT, *, freeze_path=frozen.FREEZE):
    bindings = frozen.require_frozen(freeze_path)
    report = read_json(path)
    _check(report, bindings)
    return {"status": "verified", **report["comparison"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", nargs="?", const=REPORT, metavar="PATH")
    mode.add_argument("--verify", nargs="?", const=REPORT, metavar="PATH")
    parser.add_argument("--freeze-path", default=frozen.FREEZE)
    args = parser.parse_args()
    try:
        result = run_benchmark(args.run, freeze_path=args.freeze_path) if args.run else \
            verify_benchmark(args.verify, freeze_path=args.freeze_path)
    except (EOFError, OSError, ValueError) as error:
        parser.exit(1, f"M13 cost evidence rejected: {error}\n")
    print(json.dumps(result["comparison"] if "comparison" in result else result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
