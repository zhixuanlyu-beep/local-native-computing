"""Validate M20 compiled-first evidence against the M18 direct-first baseline.

The M20 candidate reuses the M18 native protocol and acceptance matrix.  This
module owns the frozen baseline, per-record semantic checks, and the cost
summary shared by the campaign runner and report verifier.  It deliberately
does not construct or execute a candidate graph.
"""

from __future__ import annotations

from copy import deepcopy
from ic_coherent_feedback import read_json, spec_digest
from ic_m15 import BUDGET, cases
from ic_m18 import (
    REPORT as M18_REPORT,
    TRACE as M18_TRACE,
    baselines as m18_baselines,
    identity as m18_identity,
    require,
    validate_record as validate_m18_record,
    verify_report as verify_m18_report,
)


FORMAT = "M20-COMPILED-FIRST-v1"
VARIANT = "compiled-first"
METRICS = ("primitive_interactions", "total_symbolic_cells_allocated", "peak_live_cells")
THRESHOLDS = {
    "primitive_interactions": 34_632_117,
    "total_symbolic_cells_allocated": 70_716_426,
    "peak_live_cells": 123_580,
}
SMOKES = (
    "native-0-len1-fifo",
    "native-0-len3-fifo",
    "native-2-len3-fifo",
    "native-9-len3-fifo",
    "native-9-len3-lifo",
)


def _costs(records):
    return {
        "primitive_interactions": sum(row["primitive_interactions"] for row in records),
        "total_symbolic_cells_allocated": sum(
            row["total_symbolic_cells_allocated"] for row in records
        ),
        "peak_live_cells": max((row["peak_live_cells"] for row in records), default=0),
    }


def _delta(actual, baseline):
    return {metric: actual[metric] - baseline[metric] for metric in METRICS}


def _reference(row):
    case = row["case"]
    execution = row.get("execution")
    replay = row.get("replay")
    require(row.get("variant") == "direct-first"
            and isinstance(execution, dict) and execution.get("status") == "passed"
            and isinstance(replay, dict) and replay.get("status") == "passed",
            f"M18 direct-first reference is incomplete for {case.get('name', '?')}")
    record = execution.get("record")
    require(isinstance(record, dict), "M18 direct-first reference has no record")
    resources = record.get("resources")
    require(isinstance(resources, dict), "M18 direct-first reference has no resources")
    proof = replay.get("replay")
    require(isinstance(proof, dict) and proof.get("record_sha256") == spec_digest(record)
            and proof.get("steps") == resources.get("primitive_interactions"),
            f"M18 direct-first replay differs for {case['name']}")
    require(record.get("status") == "passed"
            and record.get("same_complete_terminal") is True
            and record.get("observables", {}).get("results") is not None,
            f"M18 direct-first record is incomplete for {case['name']}")
    return {
        "case": deepcopy(case),
        "matrix_case_sha256": spec_digest(case),
        "initial_graph_sha256": record["initial_graph_sha256"],
        "final_graph_sha256": record["final_graph_sha256"],
        "terminal_reference_sha256": record["terminal_reference_sha256"],
        "results": deepcopy(record["observables"]["results"]),
        "handoff_values": [entry["value"] for entry in record["handoffs"]],
        "trace": deepcopy(record["trace"]),
        "record_sha256": spec_digest(record),
        "replay": deepcopy(replay["replay"]),
        **{metric: resources[metric] for metric in METRICS},
    }


def load_baseline():
    """Load the complete accepted M18 direct-first report and trace archive."""
    matrix = cases()
    names = {case["name"] for case in matrix}
    report = read_json(M18_REPORT)
    require(report.get("format") == "M18-NATIVE-COST-v1"
            and report.get("bindings", {}).get("matrix_sha256") == spec_digest(matrix)
            and report.get("bindings", {}).get("budget") == BUDGET
            and "direct-first" in report.get("variants", ()),
            "M18 archive does not bind the accepted M20 matrix and budget")
    frozen_cases = {case["name"]: case for case in matrix}
    archive = read_json(M18_TRACE)
    require(archive.get("format") == "M18-NATIVE-COST-v1-TRACE"
            and archive.get("bindings_sha256") == spec_digest(report["bindings"])
            and archive.get("report_sha256") == spec_digest(
                {key: value for key, value in report.items() if key != "trace_sha256"})
            and report.get("trace_sha256") == spec_digest(archive),
            "M18 compact trace archive binding differs")
    rows = report.get("cases")
    require(isinstance(rows, list), "M18 report has no case rows")
    selected = [row for row in rows if row.get("variant") == "direct-first"]
    require(len(selected) == len(matrix)
            and {row.get("case", {}).get("name") for row in selected} == names,
            "M18 direct-first baseline omits or duplicates a case")
    require(all(row.get("case") == frozen_cases[row["case"]["name"]] for row in selected),
            "M18 direct-first baseline case differs from the frozen matrix")
    trace_rows = [row for row in archive.get("cases", ())
                  if row.get("variant") == "direct-first"]
    require(len(trace_rows) == len(matrix)
            and {row.get("case") for row in trace_rows} == names,
            "M18 direct-first trace omits or duplicates a case")
    trace_by_name = {row["case"]: row for row in trace_rows}
    references = {}
    for row in selected:
        name = row["case"]["name"]
        reference = _reference(row)
        trace_row = trace_by_name[name]
        for key in ("initial_graph_sha256", "final_graph_sha256", "trace", "native_events",
                    "handoffs", "stage_boundaries"):
            require(trace_row.get(key) == row["execution"]["record"][key],
                    f"M18 compact trace {key} differs for {name}")
        require(trace_row.get("replay") == row["replay"],
                f"M18 compact replay differs for {name}")
        references[name] = reference
    require({name: reference["matrix_case_sha256"] for name, reference in references.items()}
            == {name: spec_digest(case) for name, case in frozen_cases.items()},
            "M18 direct-first baseline case digests differ")
    totals = _costs(list(references.values()))
    require(totals == {"primitive_interactions": 34_632_117,
                       "total_symbolic_cells_allocated": 70_716_426,
                       "peak_live_cells": 123_580},
            "M18 direct-first baseline totals differ from the accepted archive")
    verify_m18_report(report, archive, m18_identity(), m18_baselines())
    return {
        "cases": references,
        "costs": totals,
        "source_report_sha256": spec_digest(report),
        "source_trace_sha256": spec_digest(archive),
    }


def validate_record(case, record, compiler):
    """Validate a compiled-first execution and its native protocol evidence."""
    require(record.get("case") == case["name"]
            and record.get("matrix_case_sha256") == spec_digest(case)
            and record.get("variant") == VARIANT,
            f"compiled-first record identity differs for {case['name']}")
    validate_m18_record(case, record, compiler)
    resources = record["resources"]
    categories = record["initial_categories"]
    initial = resources["initial_cells"]
    require(categories["literal_program_cells"] == len(compiler.code_spec.kinds)
            and 0 < categories["compiled_first_cells"] <= categories["stage_cells"]
            and categories["continuation_cells"] >= 0
            and initial == sum(categories[key] for key in ("literal_program_cells", "stage_cells",
                                                           "continuation_cells")),
            "compiled-first initial cell ledger differs from the graph")
    require(max(initial, *record["trace"]["peak_live_cells_per_batch"]) == resources["peak_live_cells"],
            "live-cell peak differs from the initial graph and measured batches")


def comparisons(rows, baseline):
    """Return measured costs and direct-first deltas for executed rows."""
    references = baseline["cases"]
    result = []
    seen = set()
    for row in rows:
        case = row.get("case")
        name = case.get("name") if isinstance(case, dict) else None
        require(name in references and name not in seen,
                "M20 comparison omits, duplicates, or invents a case")
        seen.add(name)
        execution = row.get("execution", {})
        if execution.get("status") != "passed":
            result.append({"case": name, "costs": None, "deltas": None})
            continue
        record = execution.get("record")
        require(isinstance(record, dict) and isinstance(record.get("resources"), dict),
                f"M20 comparison lacks a record for {name}")
        costs = {metric: record["resources"][metric] for metric in METRICS}
        result.append({"case": name, "costs": costs,
                       "deltas": {"M18_direct_first": _delta(costs, references[name])}})
    return result


def _passed_rows(rows):
    return [row for row in rows
            if row.get("execution", {}).get("status") == "passed"
            and row.get("replay", {}).get("status") == "passed"]


def summarize(rows, baseline):
    """Aggregate costs and coverage for a complete or partial campaign."""
    matrix = cases()
    names = [case["name"] for case in matrix]
    by_name = {}
    for row in rows:
        case = row.get("case")
        name = case.get("name") if isinstance(case, dict) else None
        require(name in names and name not in by_name,
                "M20 summary omits, duplicates, or invents a case")
        by_name[name] = row
    executed = [row for row in by_name.values()
                if row.get("execution", {}).get("status") == "passed"]
    replayed = _passed_rows(list(by_name.values()))
    records = [row["execution"]["record"]["resources"] for row in executed]
    costs = _costs(records) if records else None
    complete = len(executed) == len(replayed) == len(by_name) == len(matrix)
    exceeded = []
    if complete:
        for metric in METRICS:
            limit = THRESHOLDS[metric]
            if costs[metric] > limit or (metric == "primitive_interactions" and costs[metric] == limit):
                exceeded.append(metric)

    def grouped(selected):
        selected_costs = (_costs([row["execution"]["record"]["resources"] for row in selected])
                          if selected else None)
        selected_baseline = (_costs([baseline["cases"][row["case"]["name"]] for row in selected])
                             if selected else None)
        return {
            "cases": len(selected),
            "costs": selected_costs,
            "baseline_costs": selected_baseline,
            "deltas": ({"M18_direct_first": _delta(selected_costs, selected_baseline)}
                       if selected else None),
        }

    by_chain = {}
    for length in sorted({case["length"] for case in matrix}):
        selected = [row for row in executed if row["case"]["length"] == length]
        by_chain[str(length)] = grouped(selected)
    by_schedule = {}
    for policy in sorted({case["strategy"] for case in matrix}):
        selected = [row for row in executed if row["case"]["strategy"] == policy]
        by_schedule[policy] = grouped(selected)
    return {
        **grouped(executed),
        "coverage": {
            "reported": len(by_name),
            "expected": len(rows),
            "executed": len(executed),
            "independently_replayed": len(replayed),
        },
        "thresholds": dict(THRESHOLDS),
        "exceeded": exceeded,
        "by_chain_length": by_chain,
        "by_schedule": by_schedule,
        "comparisons": comparisons(rows, baseline),
        "smoke_cases": list(SMOKES),
    }


__all__ = [
    "FORMAT",
    "METRICS",
    "SMOKES",
    "THRESHOLDS",
    "VARIANT",
    "comparisons",
    "load_baseline",
    "summarize",
    "validate_record",
]
