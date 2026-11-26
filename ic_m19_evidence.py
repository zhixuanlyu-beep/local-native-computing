"""Validate M19 executions and compare the four single-stage constructions.

The M19 matrix isolates two changes to one-stage result dataflows.  A is the
accepted M16 host construction with a passive result port.  B replaces its
ordinary compile with bare compiler extensions and one shared initial
``!Gamma``.  C adds the existing native result reader to A, and D adds the
reader to B.  The M16 host archive is the exact reference for A and the M18
``direct-first`` archive supplies the accepted protocol baseline.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from ic_coherent_feedback import read_json, spec_digest
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m15 import BUDGET, cases, expected_sequence, schedule_for
from ic_m19_runtime import terminal_reference
from ic_m16 import (
    HOST_REPORT as M16_HOST_REPORT,
    TRACE_ARCHIVE as M16_TRACE,
    expected_observables,
    validate_interaction_digest,
)
from ic_m18 import REPORT as M18_REPORT, TRACE as M18_TRACE
from ic_primitive_port_verifier import RULES
from ic_research_artifacts import GraphSpec
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
MATRIX = tuple(case for case in cases() if case["length"] == 1)
VARIANTS = ("A", "B", "C", "D")
METRICS = ("primitive_interactions", "total_symbolic_cells_allocated", "peak_live_cells")
DELTA_NAMES = ("B-A", "D-B", "D-C", "C-A", "M18-D")
COMPARISON_FIELDS = (
    "case", "A", "B", "C", "D", "deltas", "readout_ready",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _costs(record):
    resources = record["resources"]
    return {metric: resources[metric] for metric in METRICS}


def _delta(actual, baseline):
    return {metric: actual[metric] - baseline[metric] for metric in METRICS}


def _m16_stage(row, case):
    require(row.get("case") == case["name"] and row.get("status") == "passed"
            and row.get("length") == 1 and row.get("schedule") == schedule_for(case).to_dict(),
            f"M16 host row differs for {case['name']}")
    stages = row.get("stages")
    require(isinstance(stages, list) and len(stages) == 1
            and stages[0].get("index") == 0 and stages[0].get("status") == "passed",
            f"M16 host stage differs for {case['name']}")
    return stages[0]


def _m16_reference(row, case, trace_row):
    """Return the exact M16 host stage evidence that M19 A must reproduce."""
    stage = _m16_stage(row, case)
    expected = expected_observables(case)
    require(row.get("expected_results") == expected
            and row.get("observed_results") == expected
            and row.get("decoded_results") == [value for value in expected if value is not None],
            f"M16 host results differ for {case['name']}")
    digest = stage.get("interaction_digest")
    validate_interaction_digest(digest, steps=stage.get("primitive_interactions"))
    require(trace_row.get("case") == case["name"]
            and trace_row.get("matrix_case_sha256") == spec_digest(case)
            and trace_row.get("host_stages") == [{
                "index": stage["index"], "status": stage["status"],
                "interaction_digest": digest,
            }], f"M16 host trace differs for {case['name']}")
    require(stage.get("decoded_result") == expected[0]
            and stage.get("total_symbolic_cells_allocated")
            == stage.get("initial_cells") + stage.get("runtime_cells_allocated")
            and stage.get("peak_live_cells") <= BUDGET["max_cells"],
            f"M16 host resource evidence differs for {case['name']}")
    return {
        **{metric: stage[metric] for metric in METRICS},
        "initial_cells": stage["initial_cells"],
        "terminal_cells": stage["terminal_cells"],
        "runtime_cells_allocated": stage["runtime_cells_allocated"],
        "initial_graph_sha256": stage["initial_graph_sha256"],
        "final_graph_sha256": stage["terminal_graph_sha256"],
        "trace": deepcopy(digest),
        "results": expected,
        "schedule": deepcopy(row["schedule"]),
    }


def _m18_reference(row):
    require(row.get("variant") == "direct-first"
            and row.get("execution", {}).get("status") == "passed"
            and row.get("replay", {}).get("status") == "passed",
            f"M18 reference is incomplete for {row.get('case', {}).get('name', '?')}")
    record = row["execution"]["record"]
    resources = record["resources"]
    return {
        **{metric: resources[metric] for metric in METRICS},
        "record_sha256": spec_digest(record),
        "trace": deepcopy(record["trace"]),
        "results": deepcopy(record["observables"]["results"]),
        "schedule": deepcopy(resources["schedule"]),
        "final_graph_sha256": record["final_graph_sha256"],
        "terminal_reference_sha256": record["terminal_reference_sha256"],
        "replay": deepcopy(row["replay"]),
    }


def load_references():
    """Load and validate the five frozen archive inputs used by M19."""
    matrix = list(MATRIX)
    frozen_matrix = cases()
    host = read_json(M16_HOST_REPORT)
    require(host.get("status") == "passed" and host.get("format") == "M16-v3"
            and host.get("mode") == "host-only"
            and host.get("bindings", {}).get("matrix") == frozen_matrix
            and host.get("bindings", {}).get("matrix_sha256") == spec_digest(frozen_matrix)
            and host.get("bindings", {}).get("budget") == BUDGET,
            "M16 host archive does not bind the frozen 54-case matrix")
    host_rows = host.get("host")
    require(isinstance(host_rows, list) and len(host_rows) == len(frozen_matrix)
            and {row.get("case") for row in host_rows} == {case["name"] for case in frozen_matrix},
            "M16 host archive omits or duplicates a frozen case")

    trace_archive = read_json(M16_TRACE)
    require(trace_archive.get("format") == "M16-REPLAY-TRACE-ARCHIVE-v2"
            and trace_archive.get("matrix_sha256") == spec_digest(frozen_matrix),
            "M16 trace archive does not bind the frozen 54-case matrix")
    trace_rows = trace_archive.get("cases")
    require(isinstance(trace_rows, list) and len(trace_rows) == len(frozen_matrix)
            and {row.get("case") for row in trace_rows} == {case["name"] for case in frozen_matrix},
            "M16 trace archive omits or duplicates a frozen case")
    trace_by_name = {row["case"]: row for row in trace_rows}
    host_by_name = {row["case"]: row for row in host_rows}
    m16 = {case["name"]: _m16_reference(host_by_name[case["name"]], case,
                                         trace_by_name[case["name"]])
           for case in matrix}

    m18 = read_json(M18_REPORT)
    require(m18.get("format") == "M18-NATIVE-COST-v1"
            and m18.get("bindings", {}).get("matrix_sha256") == spec_digest(frozen_matrix)
            and "direct-first" in m18.get("variants", ()),
            "M18 archive does not bind the accepted matrix")
    m18_rows = m18.get("cases")
    require(isinstance(m18_rows, list), "M18 archive has no case rows")
    selected = [row for row in m18_rows if row.get("variant") == "direct-first"
                and row.get("case", {}).get("length") == 1]
    require(len(selected) == len(matrix)
            and {row["case"]["name"] for row in selected} == {case["name"] for case in matrix},
            "M18 archive omits or duplicates a single-stage direct-first case")
    direct = {row["case"]["name"]: _m18_reference(row) for row in selected}
    archive = read_json(M18_TRACE)
    require(archive.get("format") == "M18-NATIVE-COST-v1-TRACE"
            and archive.get("bindings_sha256") == spec_digest(m18["bindings"])
            and archive.get("report_sha256") == spec_digest(
                {key: value for key, value in m18.items() if key != "trace_sha256"})
            and m18.get("trace_sha256") == spec_digest(archive),
            "M18 compact trace archive binding differs")
    trace_cases = [row for row in archive.get("cases", ())
                   if row.get("variant") == "direct-first"
                   and row.get("case") in direct]
    require(len(trace_cases) == len(matrix)
            and {row["case"] for row in trace_cases} == set(direct),
            "M18 compact trace omits a single-stage direct-first case")
    for row in trace_cases:
        reference = direct[row["case"]]
        require(row.get("final_graph_sha256") == reference["final_graph_sha256"]
                and row.get("trace") == reference["trace"]
                and row.get("replay") == reference["replay"],
                f"M18 compact trace differs for {row['case']}")

    return {
        "matrix": matrix,
        "A": m16,
        "M18": direct,
    }


def _validate_trace(record, interactions):
    trace = record.get("trace")
    validate_interaction_digest(trace, steps=interactions)
    require(trace.get("record_stream_sha256")
            == record.get("trace_record_stream_sha256", trace.get("record_stream_sha256")),
            "M19 pair stream digest is inconsistent")


def _validate_resources(record, case):
    resources = record.get("resources")
    require(isinstance(resources, dict), "M19 record has no resource ledger")
    rules = resources.get("rule_census")
    widths = {"".join(pair): len(rule[0]) for pair, rule in RULES.items()}
    require(isinstance(rules, dict) and set(rules) == set(widths)
            and all(type(count) is int and count >= 0 for count in rules.values()),
            "M19 primitive rule census is invalid")
    interactions = resources.get("primitive_interactions")
    allocated = sum(rules[rule] * width for rule, width in widths.items())
    final_spec = GraphSpec.from_dict(record["final_graph"])
    start, end = resources.get("initial_cells"), resources.get("final_cells")
    require(type(interactions) is int and interactions >= 0
            and sum(rules.values()) == interactions <= BUDGET["max_steps"],
            "M19 interaction census differs from its resource total")
    require(type(start) is int and type(end) is int
            and end == len(final_spec.kinds)
            and allocated == resources.get("runtime_cells_allocated")
            and start + allocated == resources.get("total_symbolic_cells_allocated")
            and end == start + allocated - 2 * interactions
            and max(start, end) <= resources.get("peak_live_cells", -1) <= BUDGET["max_cells"]
            and resources.get("schedule") == schedule_for(case).to_dict(),
            "M19 resource ledger differs from its graph, census, or budget")
    require(resources.get("cyclic_wires") == final_spec.cycles,
            "M19 cyclic-wire count differs from the terminal graph")
    return final_spec, interactions


def _validate_reader(record, variant):
    evidence = record.get("readout_evidence")
    if variant in ("A", "B"):
        require(evidence is None or evidence.get("mode") == "passive",
                f"passive variant {variant} claims native readout")
        return False
    require(isinstance(evidence, dict) and evidence.get("mode") == "native",
            f"native-readout variant {variant} has no readout evidence")
    ready = evidence.get("ready")
    require(ready is True, f"native-readout variant {variant} did not produce READY")
    decoded = evidence.get("decoded_results")
    require(decoded == [record["observables"]["results"][0]],
            f"native-readout variant {variant} decoded a different result")
    ready_steps = evidence.get("ready_steps")
    require(isinstance(ready_steps, list) and len(ready_steps) == 1
            and all(type(step) is int and 1 <= step <= record["trace"]["steps"]
                    for step in ready_steps),
            f"native-readout variant {variant} has invalid READY timing")
    return True


def _check_a_exact(record, reference):
    require(record["m16_initial_graph_sha256"] == reference["initial_graph_sha256"],
            "A initial graph differs from the M16 host archive")
    require(record["m16_final_graph_sha256"] == reference["final_graph_sha256"],
            "A terminal graph differs from the M16 host archive")
    require(_costs(record) == {metric: reference[metric] for metric in METRICS},
            "A resource totals differ from the M16 host archive")
    require(record["trace"] == reference["trace"],
            "A ordered pair batches differ from the M16 host archive")
    require(record["observables"]["results"] == reference["results"],
            "A results differ from the M16 host archive")
    require(record["resources"]["initial_cells"] == reference["initial_cells"]
            and record["resources"]["final_cells"] == reference["terminal_cells"],
            "A cell counts differ from the M16 host archive")


def validate_record(case, variant, record, references):
    """Validate one execution and all archive or protocol obligations."""
    require(variant in VARIANTS and case in references["matrix"],
            "unknown M19 variant or case")
    require(record.get("case") == case["name"]
            and record.get("variant") == variant
            and record.get("matrix_case_sha256") == spec_digest(case)
            and record.get("status") == "passed"
            and record.get("same_complete_terminal") is True,
            f"M19 {variant} record identity or terminal status differs for {case['name']}")
    supply = "compiled" if variant in ("A", "C") else "shared"
    readout = "passive" if variant in ("A", "B") else "native"
    require(record.get("supply") == supply and record.get("readout") == readout,
            f"M19 {variant} construction labels differ")
    final, interactions = _validate_resources(record, case)
    require(record.get("final_graph_sha256") == spec_digest(record["final_graph"]),
            "M19 terminal graph digest differs from the retained graph")
    if "initial_graph" in record:
        require(record.get("initial_graph_sha256") == spec_digest(record["initial_graph"]),
                "M19 initial graph digest differs from the retained graph")
    _validate_trace(record, interactions)

    expected = expected_sequence(CoherentICCompiler(), case["numbers"])
    observables = record.get("observables")
    termination = next((index for index, result in enumerate(expected)
                        if result is not None and result[0] == "BR"), None)
    require(record.get("expected_results") == expected
            and observables == {"results": expected, "termination_stage": termination},
            f"M19 results differ from the independent recurrence for {case['name']}")
    require(not any(key in record for key in
                    ("native_events", "handoffs", "stage_boundaries")),
            "M19 construction factor retained protocol evidence")

    compiler = CoherentICCompiler()
    target = terminal_reference(compiler, expected[0], variant in ("C", "D"))
    target_spec = GraphSpec.from_net(target)
    require(record.get("terminal_reference_sha256") == spec_digest(target_spec.to_dict())
            and port_graph_isomorphic(final.instantiate(), target),
            f"M19 terminal differs from its independent reference for {case['name']}")
    _validate_reader(record, variant)
    require(record.get("readout_evidence", {}).get("decoded_results") == expected,
            f"M19 decoded result differs for {case['name']}")
    if variant == "A":
        _check_a_exact(record, references["A"][case["name"]])
    return True


def _group_rows(rows, references):
    """Group supplied rows by case, accepting incomplete and smoke subsets."""
    matrix = references["matrix"]
    by_key = {(row.get("case", {}).get("name"), row.get("variant")): row
              for row in rows}
    require(len(by_key) == len(rows), "M19 comparison rows duplicate a case or variant")
    selected = []
    for case in matrix:
        records = {}
        for variant in VARIANTS:
            row = by_key.get((case["name"], variant))
            if row is None or row.get("execution", {}).get("status") != "passed":
                continue
            record = row["execution"].get("record")
            require(isinstance(record, dict), f"M19 comparison lacks a record for {case['name']} {variant}")
            records[variant] = record
        if records:
            selected.append((case, records))
    return selected


def comparisons(rows, references):
    """Return the per-case A/B/C/D costs and the four paired differences."""
    result = []
    for case, records in _group_rows(rows, references):
        costs = {variant: _costs(records[variant]) if variant in records else None
                 for variant in VARIANTS}
        deltas = {
            "B-A": _delta(costs["B"], costs["A"]) if costs["A"] and costs["B"] else None,
            "D-B": _delta(costs["D"], costs["B"]) if costs["B"] and costs["D"] else None,
            "D-C": _delta(costs["D"], costs["C"]) if costs["C"] and costs["D"] else None,
            "C-A": _delta(costs["C"], costs["A"]) if costs["A"] and costs["C"] else None,
            "M18-D": _delta(references["M18"][case["name"]], costs["D"])
            if costs["D"] else None,
        }
        result.append({
            "case": case["name"],
            **costs,
            "deltas": deltas,
            "readout_ready": (records["D"]["readout_evidence"]["ready"]
                              if "D" in records else None),
        })
    require(all(set(row) == set(COMPARISON_FIELDS) for row in result),
            "M19 comparison fields differ")
    return result


def _totals(records):
    return {
        "primitive_interactions": sum(row["primitive_interactions"] for row in records),
        "total_symbolic_cells_allocated": sum(row["total_symbolic_cells_allocated"]
                                              for row in records),
        "peak_live_cells": max((row["peak_live_cells"] for row in records), default=0),
    }


def _delta_totals(actual, baseline):
    if actual is None or baseline is None:
        return None
    return _delta(actual, baseline)


def _schedule_maxima(groups, references):
    result = {}
    for policy in ("fifo", "lifo", "seeded"):
        selected = [(case, records) for case, records in groups
                    if case["strategy"] == policy]
        if not selected:
            continue
        result[policy] = {
            variant: max((records[variant]["resources"]["peak_live_cells"]
                          for _, records in selected if variant in records), default=None)
            for variant in VARIANTS
        }
        result[policy]["M18"] = max(
            references["M18"][case["name"]]["peak_live_cells"] for case, _ in selected)
    return result


def _positive_delta(value):
    return value["primitive_interactions"] > 0


def _select_candidate(totals, replay_complete):
    """Rank positive interaction contrasts after all replay and sign guards."""
    candidates = {
        "program-supply": totals["B-A"],
        "native-readout": totals["D-B"],
        "stage-protocol": totals["M18-D"],
    }
    contrasts = {
        "B-A": totals["B-A"], "D-C": totals["D-C"],
        "D-B": totals["D-B"], "C-A": totals["C-A"],
    }
    reversal = [
        list(pair) for pair in (("B-A", "D-C"), ("D-B", "C-A"))
        if all(contrasts[name] is not None for name in pair)
        and (contrasts[pair[0]]["primitive_interactions"]
             * contrasts[pair[1]]["primitive_interactions"] < 0)
    ]
    positive = ([name for name, delta in candidates.items()
                 if delta is not None and _positive_delta(delta)]
                if replay_complete else [])
    ranked = sorted(positive, key=lambda name: candidates[name]["primitive_interactions"],
                    reverse=True)
    unique = (len(ranked) == 1 or (len(ranked) > 1
              and candidates[ranked[0]]["primitive_interactions"]
              > candidates[ranked[1]]["primitive_interactions"]))
    return {
        "candidate_deltas": candidates,
        "contrast_sign_reversal": reversal,
        "optimization_priority": ranked,
        "m20_candidate": (ranked[0] if replay_complete and unique and not reversal
                          else None),
    }


def summarize(rows, references):
    """Aggregate costs, schedule peaks, and the one M20 optimization choice."""
    groups = _group_rows(rows, references)
    complete = [(case, records) for case, records in groups
                if all(variant in records for variant in VARIANTS)]
    replay_complete = bool(complete) and len(complete) == len(references["matrix"])
    if replay_complete:
        by_key = {(row.get("case", {}).get("name"), row.get("variant")): row
                  for row in rows}
        replay_complete = all(
            by_key.get((case["name"], variant), {}).get("replay", {}).get("status") == "passed"
            for case in references["matrix"] for variant in VARIANTS)
    costs = {
        variant: (_totals([records[variant]["resources"] for _, records in complete])
                  if complete else None)
        for variant in VARIANTS
    }
    m18 = (_totals([references["M18"][case["name"]] for case, _ in complete])
           if complete else None)
    totals = {**costs, "M18": m18}
    for name, actual, baseline in (("B-A", "B", "A"), ("D-B", "D", "B"),
                                   ("D-C", "D", "C"), ("C-A", "C", "A"),
                                   ("M18-D", "M18", "D")):
        totals[name] = _delta_totals(totals[actual], totals[baseline])
    maxima = _schedule_maxima(groups, references)
    peak_groups = [(case, records) for case, records in groups if "A" in records]
    maximum_delta = {
        variant: max((_delta(records[variant]["resources"], records["A"]["resources"])
                      ["peak_live_cells"] for _, records in peak_groups
                      if variant in records), default=None)
        for variant in VARIANTS
    }
    selection = _select_candidate(totals, replay_complete)
    return {
        "status": ("matrix-complete" if replay_complete else
                   "smoke" if len(complete) == 3 and len(groups) == 3 else
                   "incomplete"),
        "cases_compared": len(complete),
        "costs": totals,
        "schedule_peak_maxima": maxima,
        "maximum_single_case_peak_delta": maximum_delta,
        **selection,
        "selection_rule": ("largest positive aggregate primitive-interaction difference; "
                           "require all 72 replayed rows, a unique maximum, and no "
                           "reversed contrast effect"),
        "m18_comparison": "direct-first",
        "m18_excess_over_d": totals["M18-D"],
    }


__all__ = [
    "MATRIX", "METRICS", "VARIANTS", "comparisons", "load_references",
    "summarize", "validate_record",
]
