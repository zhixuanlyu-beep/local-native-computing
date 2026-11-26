"""Independent table, port-graph, and primitive-ledger checks for M21."""

from collections import Counter, defaultdict

from ic_coherent_feedback import spec_digest
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_model import (
    MATRIX_CASES, SCHEDULES, STRATEGIES, all_partitions, expected_record,
    observation_key, verify_two_probe_claim,
)
from ic_m21_runtime import build_expected_terminal
from ic_primitive_port_verifier import RULES as PRIMITIVE_RULES
from ic_research_artifacts import GraphSpec
from ic_schedule_audit import Schedule


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _wires(spec):
    return {frozenset(wire) for wire in spec.wires}


def _validate_observer(record, initial):
    observer = GraphSpec.from_dict(record["observer_graph"])
    cell_count = len(observer.kinds)
    require(record["observer_digest"] == spec_digest(record["observer_graph"])
            and observer.kinds == initial.kinds[:cell_count], "observer construction digest or cells differ")
    visible = set(initial.boundaries)
    require(visible <= set(observer.boundaries), "full graph exposes a boundary outside the observer")
    connections = {a: b for wire in initial.wires for a, b in (wire, wire[::-1])}
    for a, b in observer.wires:
        if b[0] == "F":
            a, b = b, a
        if a[0] == "F" and a[1] not in visible:
            target = connections.get(b)
            require(target is not None and type(target[0]) is int and target[0] >= cell_count,
                    "observer interface is not joined to the component")
        else:
            require(connections.get(a) == b, "composed graph changes an observer wire")


def _replay_primitive_trace(record, trace):
    """Follow the archived pairs on the literal reducer and audit every allocation."""
    initial = GraphSpec.from_dict(record["initial_graph"])
    require(spec_digest(record["initial_graph"]) == record["initial_graph_sha256"] == record["graph_digest"],
            "initial graph digest differs")
    _validate_observer(record, initial)
    net = initial.instantiate()
    initial_cells = peak = len(net.nodes)
    census = dict.fromkeys(("".join(pair) for pair in PRIMITIVE_RULES), 0)
    anchors = {anchor["cell"]: anchor for anchor in record["event_anchors"]}
    require(len(anchors) == len(record["event_anchors"])
            and all(type(cell) is int and 0 <= cell < initial_cells
                    and initial.kinds[cell] == anchor["kind"] for cell, anchor in anchors.items()),
            "invalid native event anchors")
    events = []
    for step, pair in enumerate(trace, 1):
        require(isinstance(pair, list) and len(pair) == 2
                and all(type(cell) is int and cell >= 0 for cell in pair),
                f"invalid primitive pair at step {step}")
        a, b = (f"c{cell}" for cell in pair)
        require(a < b and a in net.nodes and b in net.nodes and net.adj[a, 0] == (b, 0),
                f"archived primitive pair is not active at step {step}")
        kinds = net.nodes[a], net.nodes[b]
        for index, cell in enumerate(pair):
            anchor = anchors.get(cell)
            other = pair[1 - index]
            if anchor is not None and kinds[1 - index] == anchor["partner_kind"]:
                require(anchor["partner"] is None or anchor["partner"] == other,
                        f"native event partner differs at step {step}")
                events.append({**anchor, "step": step, "cell_kind": kinds[index], "partner": other})
        rule = kinds if kinds in PRIMITIVE_RULES else kinds[::-1]
        census["".join(rule)] += 1
        net.reduce(a, b)
        peak = max(peak, len(net.nodes))

    rules_allocated = sum(census["".join(pair)] * len(rhs[0]) for pair, rhs in PRIMITIVE_RULES.items())
    audited_resources = {
        "initial_cells": initial_cells, "primitive_interactions": len(trace),
        "peak_live_cells": peak, "final_cells": len(net.nodes), "cyclic_wires": net.cycles,
        "rule_census": census, "runtime_cells_allocated": rules_allocated,
        "total_symbolic_cells_allocated": initial_cells + rules_allocated,
        "census_predicted_final_cells": initial_cells + rules_allocated - 2 * len(trace),
        "positive_delta_peak_bound": initial_cells + 2 * census["gd"],
        "components": {"network": {"initial_cells": initial_cells, "final_cells": len(net.nodes),
                                   "projected_peak": peak, "primitive_interactions": len(trace)}},
        "sum_projected_peaks_bound": peak,
    }
    require(net.next == initial_cells + rules_allocated
            and all(spec_digest(record["resources"][key]) == spec_digest(value)
                    for key, value in audited_resources.items()), "primitive resource ledger differs")
    require(record["initial_cell_count"] == initial_cells
            and record["initial_cell_kinds"] == {f"c{i}": kind for i, kind in enumerate(initial.kinds)},
            "initial cells differ from the initial graph")
    require(record["native_events"] == events, "native events differ from the ordered primitive replay")
    snapshot = GraphSpec.from_dict(record["terminal_graph"])
    actual = GraphSpec.from_net(net)
    require(spec_digest(record["terminal_graph"]) == record["terminal_graph_sha256"]
            and snapshot.kinds == actual.kinds and snapshot.boundaries == actual.boundaries
            and snapshot.cycles == actual.cycles and _wires(snapshot) == _wires(actual),
            "complete terminal or partial graph differs from the primitive replay")
    return net, anchors


def _validate_protocol(record, expected, anchors, terminal):
    events = record["native_events"]
    requests = [event for event in events if event["role"] == "request"]
    responses = [event for event in events if event["role"] == "response"]
    done = [event for event in events if event["role"] == "completion"]
    require([event["q"] for event in requests] == expected["probes"]
            and record["request_sequence"] == expected["probes"],
            "native probe requests differ from the frozen strategy")
    require([[event["q"], event["bit"]] for event in responses] == expected["terminal_record"]
            and record["response_sequence"] == expected["responses"]
            and record["event_terminal_record"] == expected["terminal_record"],
            "native response events differ from the frozen rule table")
    require([event["serial"] for event in requests] == [event["serial"] for event in responses]
            == list(range(len(requests))), "native probe or response belongs to an unexpected round")
    require(all(request["step"] < response["step"] for request, response in zip(requests, responses)),
            "a response was consumed before its probe")
    require(all(response["step"] < request["step"] for response, request in zip(responses, requests[1:])),
            "a subsequent probe was consumed before the preceding response")
    require(len(done) == 1 and (not responses or responses[-1]["step"] < done[0]["step"]),
            "DONE did not follow the final response")
    require(all(f"c{cell}" not in terminal.nodes for cell in anchors), "terminal retains an event anchor")
    require(record["structural_cleanup"] == {"complete": True, "active_pairs": 0,
                                            "request_anchors_remaining": [], "unselected_probe_events": []},
            "terminal cleanup ledger differs")


def validate_execution(case, budget, record, trace):
    """Require one candidate to meet the frozen observation and resource contract."""
    require(record["case"] == case and record["matrix_case_sha256"] == spec_digest(case),
            "execution case identity differs")
    require(record["initial_graph"] is not None, record.get("reason") or "initial graph was not captured")
    require(record["resources"]["schedule"] == Schedule(case["schedule"], case["seed"]).to_dict(),
            "execution schedule differs")
    terminal, anchors = _replay_primitive_trace(record, trace)
    resources = record["resources"]
    require(resources["primitive_interactions"] <= budget["primitive_interactions"]
            and resources["peak_live_cells"] <= budget["live_cells"],
            "per-case resource budget exceeded")
    require(record["status"] == "passed" and not terminal.active(),
            record.get("reason") or "execution did not complete within the per-case budget")
    expected = expected_record(case)
    require(spec_digest(record["terminal_record"]) == spec_digest(expected["terminal_record"]),
            "native terminal record differs from the frozen rule table and strategy")
    require(port_graph_isomorphic(terminal, build_expected_terminal(expected["terminal_record"])),
            "complete terminal graph differs from the expected record and DONE")
    _validate_protocol(record, expected, anchors, terminal)
    return observation_key(case["strategy"], record["terminal_record"])


def _counts(rows):
    return {name: sum(row[name]["status"] == "passed" for row in rows)
            for name in ("execution", "replay")}


def summarize(smoke, matrix):
    expected = all_partitions()
    observed = {policy: defaultdict(lambda: defaultdict(list)) for policy, _ in SCHEDULES}
    observer_digests = defaultdict(set)
    totals = Counter({"primitive_interactions": 0, "total_symbolic_cells_allocated": 0, "peak_live_cells": 0})

    for row in smoke + matrix:
        if row["execution"]["status"] == "passed":
            observer_digests[row["case"]["strategy"]].add(row["execution"]["record"]["observer_digest"])
    for row in matrix:
        if row["execution"]["status"] != "passed":
            continue
        case, record = row["case"], row["execution"]["record"]
        strategy = case["strategy"]
        observed[case["schedule"]][strategy][row["execution"]["observation"]].append(case["rule"])
        resources = record["resources"]
        totals["primitive_interactions"] += resources["primitive_interactions"]
        totals["total_symbolic_cells_allocated"] += resources["total_symbolic_cells_allocated"]
        totals["peak_live_cells"] = max(totals["peak_live_cells"], resources["peak_live_cells"])

    counts = _counts(matrix)
    complete = counts["execution"] == counts["replay"] == len(MATRIX_CASES)
    observers_match = set(observer_digests) == set(STRATEGIES) and all(
        len(digests) == 1 for digests in observer_digests.values()
    )
    return {
        "smoke_counts": _counts(smoke),
        "matrix_counts": counts,
        "matrix_resources": dict(totals),
        "point_of_observation": ["DONE", "ordered (probe, reply) record"],
        "expected_partitions": expected,
        "observed_partitions": {policy: {strategy: dict(groups) for strategy, groups in by_strategy.items()}
                                for policy, by_strategy in observed.items()},
        "observer_digests": {strategy: sorted(digests) for strategy, digests in observer_digests.items()},
        "same_observer_across_rules": observers_match,
        "two_probe_claim": verify_two_probe_claim(),
        "accepted": complete and observers_match and all(by_strategy == expected for by_strategy in observed.values()),
    }
