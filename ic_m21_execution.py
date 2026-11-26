"""Execute one M21 observer/component case with exact primitive evidence.

The host constructs the graph, selects active primitive pairs, and records
evidence.  Probe and response choices are represented by the native graph and
are observed only through the runtime event anchors supplied by
``ic_m21_runtime``.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import traceback

from ic_coherent_feedback import spec_digest
from ic_m21_model import validate_budget, validate_case
from ic_primitive_port_verifier import RULES as PRIMITIVE_RULES
from ic_research_artifacts import GraphSpec
from ic_schedule_audit import Schedule, ScheduledNet


FORMAT = "M21-COMPONENT-RULE-OBSERVER-v1"


def _cell_number(cell):
    if not isinstance(cell, str) or not cell.startswith("c"):
        raise ValueError(f"invalid native cell identifier: {cell!r}")
    try:
        number = int(cell[1:])
    except ValueError as error:
        raise ValueError(f"invalid native cell identifier: {cell!r}") from error
    if number < 0:
        raise ValueError(f"invalid native cell identifier: {cell!r}")
    return number


def _schedule(case):
    return Schedule(case["schedule"], case["seed"])


def _normalise_role(role):
    if role not in ("request", "response", "completion"):
        raise ValueError(f"unknown native M21 event role: {role!r}")
    return role


def _anchor_fields(descriptor):
    """Normalise a runtime anchor without inferring any hidden response."""
    if not isinstance(descriptor, Mapping):
        raise ValueError(f"invalid native M21 event anchor: {descriptor!r}")
    data = dict(descriptor)
    role = data.get("role")
    q = data.get("q")
    bit = data.get("bit")
    kind = data.get("kind")
    partner_kind = data.get("partner_kind")
    partner = data.get("partner")
    serial = data.get("serial")
    role = _normalise_role(role)
    if q is not None and (type(q) is not int or q not in (0, 1, 2)):
        raise ValueError("a native probe event must identify Q0, Q1, or Q2")
    if bit is not None and (type(bit) is not int or bit not in (0, 1)):
        raise ValueError("a native response event must carry a bit")
    if role in ("request", "response") and q is None:
        raise ValueError(f"a native {role} event must identify its probe")
    if role == "response" and bit is None:
        raise ValueError("a native response event must carry its answer")
    if kind not in ("g", "d", "e"):
        raise ValueError("a native event anchor has an unknown cell kind")
    if partner_kind not in ("g", "d", "e"):
        raise ValueError("a native event anchor has an unknown partner kind")
    if role in ("request", "response") and (type(serial) is not int or serial < 0):
        raise ValueError("a native event anchor has an invalid serial")
    if partner is not None:
        partner = _cell_number(partner) if isinstance(partner, str) else partner
        if type(partner) is not int or partner < 0:
            raise ValueError("a native event anchor has an invalid partner cell")
    return {"role": role, "q": q, "bit": bit, "serial": serial,
            "kind": kind, "partner_kind": partner_kind, "partner": partner}


def _event_anchors(event_map):
    if not isinstance(event_map, Mapping):
        raise TypeError("the native case must expose an event-anchor mapping")
    anchors = {}
    for cell, descriptor in event_map.items():
        number = _cell_number(cell)
        if number in anchors:
            raise ValueError("native event anchors contain a duplicate numeric cell")
        anchors[number] = _anchor_fields(descriptor)
    return anchors


def _anchor_records(anchors):
    return [
        {"cell": cell, **deepcopy(anchor)}
        for cell, anchor in sorted(anchors.items())
    ]


def _observer_graph(built):
    if not isinstance(built.observer_summary, GraphSpec):
        raise TypeError("the native observer summary must be an exact GraphSpec")
    return deepcopy(built.observer_summary.to_dict())


def _build_case(case, reverse_branch):
    from ic_m21_runtime import build_case

    return build_case(case["rule"], case["strategy"], reverse_branch=reverse_branch)


def _event(step, cell, anchor):
    event = {"step": step, "cell": cell, **anchor}
    return event


def _pair_metadata(pair, net):
    """Capture the kinds and partner cells immediately before reduction."""
    return {cell: (net.nodes[cell], other) for cell, other in zip(pair, pair[::-1])}


def _cleanup(net, anchors, events, status):
    request_cells = {cell for cell, anchor in anchors.items() if anchor["role"] == "request"}
    remaining = sorted(cell for cell in request_cells if f"c{cell}" in net.nodes)
    active = list(net.active())
    complete = (
        status == "passed"
        and not active
        and not remaining
    )
    return {
        "complete": complete,
        "active_pairs": len(active),
        "request_anchors_remaining": remaining,
        "unselected_probe_events": [],
    }


def _empty_resources(initial_spec, schedule):
    """Describe an unexecuted initial graph without allocating a reducer."""
    initial = len(initial_spec.kinds)
    census = {label: 0 for label in (
        "gg", "dd", "ee", "ge", "de", "gd",
    )}
    return {
        "schedule": schedule.to_dict(),
        "initial_cells": initial,
        "primitive_interactions": 0,
        "peak_live_cells": initial,
        "final_cells": initial,
        "cyclic_wires": initial_spec.cycles,
        "rule_census": census,
        "runtime_cells_allocated": 0,
        "total_symbolic_cells_allocated": initial,
        "census_predicted_final_cells": initial,
        "positive_delta_peak_bound": initial,
        "components": {"network": {
            "initial_cells": initial,
            "final_cells": initial,
            "projected_peak": initial,
            "primitive_interactions": 0,
        }},
        "sum_projected_peaks_bound": initial,
        "scope": "unexecuted initial graph retained at a resource cutoff",
    }


def _safe_statistics(net):
    try:
        return net.statistics(), None
    except Exception as error:
        return None, f"{type(error).__name__}: {error}"


def _safe_terminal(net):
    from ic_m21_runtime import decode_terminal

    try:
        return decode_terminal(net), None
    except Exception as error:
        return None, f"{type(error).__name__}: {error}"


def _failed_record(case, reason, details=None):
    """Keep a stable JSON record shape for a construction-level failure."""
    record = {
        "format": FORMAT,
        "case": case,
        "matrix_case_sha256": spec_digest(case),
        "status": "failed",
        "reason": reason,
        "observer_digest": None,
        "observer_graph": None,
        "graph_digest": None,
        "initial_graph": None,
        "initial_graph_sha256": None,
        "initial_cell_count": None,
        "initial_cell_kinds": None,
        "event_anchors": [],
        "native_events": [],
        "request_sequence": [],
        "response_sequence": [],
        "terminal_record": None,
        "event_terminal_record": [],
        "resources": None,
        "terminal_graph": None,
        "terminal_graph_sha256": None,
        "structural_cleanup": {
            "complete": False,
            "active_pairs": None,
            "request_anchors_remaining": [],
            "unselected_probe_events": [],
        },
        "traceback": details or traceback.format_exc(),
    }
    return record


def run_case(case, budget, *, reverse_branch=False):
    """Run one M21 case and return ``(record, ordered_primitive_pairs)``.

    The second return value is a JSON-safe list of ``[left, right]`` integer
    cell identifiers in primitive-reduction order.  It is kept outside the
    report record so a campaign archive can bind it without duplicating the
    complete trace in every report row.
    """
    case = validate_case(case)
    budget = validate_budget(budget)
    if type(reverse_branch) is not bool:
        raise TypeError("reverse_branch must be an exact Boolean")
    try:
        built = _build_case(case, reverse_branch)
        if getattr(built, "net", None) is None:
            raise ValueError("the native M21 builder returned no graph")
        initial_spec = GraphSpec.from_net(built.net)
        initial = initial_spec.to_dict()
        observer_graph = _observer_graph(built)
        observer_digest = spec_digest(observer_graph)
        anchors = _event_anchors(built.event_map)
    except Exception as error:
        return _failed_record(case, f"construction failed: {type(error).__name__}: {error}"), []

    schedule = _schedule(case)
    if len(initial_spec.kinds) > budget["live_cells"]:
        terminal_record, decode_error = _safe_terminal(built.net)
        record = {
            "format": FORMAT,
            "case": case,
            "matrix_case_sha256": spec_digest(case),
            "status": "resource-cutoff",
            "reason": "initial live-cell count exceeds the per-case budget",
            "observer_digest": observer_digest,
            "observer_graph": observer_graph,
            "graph_digest": spec_digest(initial),
            "initial_graph": initial,
            "initial_graph_sha256": spec_digest(initial),
            "initial_cell_count": len(initial_spec.kinds),
            "initial_cell_kinds": {
                f"c{index}": kind for index, kind in enumerate(initial_spec.kinds)
            },
            "event_anchors": _anchor_records(anchors),
            "native_events": [],
            "request_sequence": [],
            "response_sequence": [],
            "terminal_record": terminal_record,
            "event_terminal_record": [],
            "resources": _empty_resources(initial_spec, schedule),
            "terminal_graph": deepcopy(initial),
            "terminal_graph_sha256": spec_digest(initial),
            "structural_cleanup": {
                "complete": False,
                "active_pairs": len(list(built.net.active())),
                "request_anchors_remaining": sorted(
                    cell for cell, anchor in anchors.items()
                    if anchor["role"] == "request" and f"c{cell}" in built.net.nodes
                ),
                "unselected_probe_events": [],
            },
        }
        if decode_error:
            record["terminal_decode_error"] = decode_error
        return record, []

    net = initial_spec.instantiate(ScheduledNet(schedule))
    net.begin_audit()
    events, trace = [], []
    status, reason = "passed", None
    try:
        while status == "passed" and net.active():
            if len(trace) >= budget["primitive_interactions"]:
                status = "resource-cutoff"
                reason = "per-case primitive interaction or live-cell budget exceeded"
                break
            pair = net.next_active()
            if pair is None:
                raise AssertionError("nonempty M21 active index has no schedulable pair")
            kinds = tuple(net.nodes[cell] for cell in pair)
            rule = kinds if kinds in PRIMITIVE_RULES else kinds[::-1]
            projected_cells = len(net.nodes) + len(PRIMITIVE_RULES[rule][0]) - 2
            if projected_cells > budget["live_cells"]:
                status = "resource-cutoff"
                reason = "projected live-cell count exceeds the per-case budget"
                break
            numbers = [_cell_number(cell) for cell in pair]
            metadata = _pair_metadata(pair, net)
            step = len(trace) + 1
            pair_events = []
            for cell, number in zip(pair, numbers):
                anchor = anchors.get(number)
                if anchor is not None and metadata[cell][0] == anchor["kind"] \
                        and metadata[anchor_other := metadata[cell][1]][0] == anchor["partner_kind"]:
                    if anchor["partner"] is not None and anchor["partner"] != _cell_number(anchor_other):
                        raise ValueError("native event anchor partner differs from the primitive pair")
                    event = _event(step, number, deepcopy(anchor))
                    event["cell_kind"] = metadata[cell][0]
                    event["partner"] = _cell_number(metadata[cell][1])
                    event["partner_kind"] = metadata[anchor_other][0]
                    pair_events.append(event)
            net.reduce(*pair)
            trace.append(numbers)
            events.extend(pair_events)
    except Exception as error:
        status = "failed"
        reason = f"{type(error).__name__}: {error}"

    resources, statistics_error = _safe_statistics(net)
    if resources is None:
        status = "failed"
        reason = reason or statistics_error
    if (resources is not None
            and (resources["primitive_interactions"] > budget["primitive_interactions"]
                 or resources["peak_live_cells"] > budget["live_cells"])):
        status = "resource-cutoff"
        reason = reason or "per-case primitive interaction or live-cell budget exceeded"

    try:
        final = GraphSpec.from_net(net).to_dict()
    except Exception as error:
        final = initial
        status = "failed"
        reason = reason or f"terminal graph capture failed: {type(error).__name__}: {error}"

    terminal_record, decode_error = _safe_terminal(net)
    if decode_error:
        status = "incomplete" if status == "passed" else status
        reason = reason or f"native terminal decode failed: {decode_error}"
    cleanup = _cleanup(net, anchors, events, status)
    if status == "passed" and not cleanup["complete"]:
        status = "incomplete"
        reason = reason or "native probe cleanup is incomplete"

    requests = [event for event in events if event["role"] == "request"]
    responses = [event for event in events if event["role"] == "response"]
    event_terminal_record = [[event["q"], event["bit"]] for event in responses]
    if status == "passed" and terminal_record != event_terminal_record:
        status = "incomplete"
        reason = reason or "native event record differs from the decoded terminal record"
    record = {
        "format": FORMAT,
        "case": case,
        "matrix_case_sha256": spec_digest(case),
        "status": status,
        "reason": reason,
        "observer_digest": observer_digest,
        "observer_graph": observer_graph,
        "graph_digest": spec_digest(initial),
        "initial_graph": initial,
        "initial_graph_sha256": spec_digest(initial),
        "initial_cell_count": len(initial_spec.kinds),
        "initial_cell_kinds": {
            f"c{index}": kind for index, kind in enumerate(initial_spec.kinds)
        },
        "event_anchors": _anchor_records(anchors),
        "native_events": events,
        "request_sequence": [event["q"] for event in requests],
        "response_sequence": [event["bit"] for event in responses],
        "terminal_record": terminal_record,
        "event_terminal_record": event_terminal_record,
        "resources": resources,
        "terminal_graph": final,
        "terminal_graph_sha256": spec_digest(final),
        "structural_cleanup": cleanup,
    }
    if decode_error:
        record["terminal_decode_error"] = decode_error
    if statistics_error:
        record["statistics_error"] = statistics_error
    return record, trace


__all__ = ["FORMAT", "run_case"]
