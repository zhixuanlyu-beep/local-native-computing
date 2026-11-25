"""M15 public native-result dataflow interface.

Only the first natural number is installed. Later feedback programs are
dormant and receive the actual SQ result numeral through a natively
constructed mirror of the recognized unary result. The runtime in
ic_m15_runtime performs primitive IC reduction. This module fixes the
54-case matrix and presents a stable execution/evidence interface for M16.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isqrt
from pathlib import Path

from ic_coherent_feedback import spec_digest
from ic_coherent_output_decoder import decode_feedback
from ic_research_artifacts import GraphSpec
from ic_schedule_audit import Schedule
from source_ic_coherent_compiler import CoherentICCompiler

from ic_m15_runtime import (
    BuiltDataflow as RuntimeBuiltDataflow,
    build_dataflow as _build_dataflow,
    run_dataflow as _run_dataflow,
)


ROOT = Path(__file__).resolve().parent
INITIAL_VALUES = (0, 1, 2, 3, 4, 9)
LENGTHS = (1, 2, 3)
STRATEGIES = (("fifo", None), ("lifo", None), ("seeded", 17))
READER_DEPTH = 5
BUDGET = {"max_steps": 2_000_000, "max_cells": 250_000}
FORMAT = "M15-NATIVE-DATAFLOW-v1"


def cases() -> list[dict]:
    """Return the frozen 6 x 3 x 3 acceptance matrix.

    numbers identifies the sole installed external numeral. length describes
    the prewired chain. Later stage inputs are results, never additional
    external numbers.
    """
    rows = []
    for initial in INITIAL_VALUES:
        for length in LENGTHS:
            for policy, seed in STRATEGIES:
                rows.append({
                    "name": f"native-{initial}-len{length}-{policy}",
                    "numbers": [initial],
                    "length": length,
                    "strategy": policy,
                    "seed": seed,
                })
    return rows


MATRIX = tuple(cases())


def _require_case(case) -> tuple[int, int, Schedule]:
    if not isinstance(case, dict):
        raise ValueError("an M15 case must be a mapping")
    numbers = case.get("numbers")
    if (not isinstance(numbers, list) or len(numbers) != 1
            or type(numbers[0]) is not int or numbers[0] < 0):
        raise ValueError("an M15 case installs exactly one natural number")
    length = case.get("length")
    if type(length) is not int or length not in LENGTHS:
        raise ValueError("M15 chain length must be one, two or three")
    strategy = case.get("strategy")
    seed = case.get("seed")
    if strategy not in ("fifo", "lifo", "seeded"):
        raise ValueError("unknown M15 schedule strategy")
    if strategy == "seeded":
        if seed != 17:
            raise ValueError("the M15 seeded strategy is frozen at seed 17")
    elif seed is not None:
        raise ValueError("only the seeded M15 strategy accepts a seed")
    name = case.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("an M15 case needs a nonempty name")
    return numbers[0], length, Schedule(strategy, seed)


def schedule_for(case) -> Schedule:
    """Return the exact primitive active-pair policy bound to a case."""
    return _require_case(case)[2]


def _integer_reference(initial: int, length: int) -> list[list | None]:
    """Independent arithmetic recurrence, with no compiler or IC execution."""
    number = initial
    rows = []
    for _ in range(length):
        if number is None:
            rows.append(None)
            continue
        root = isqrt(number)
        if root * root == number:
            rows.append(["SQ", root])
            number = root
        else:
            rows.append(["BR", root, root + 1])
            number = None
    return rows


def expected_sequence(compiler, numbers, library=None):
    """Return independent results for a chain shape.

    The first entry is the only installed numeral. Additional entries are
    accepted only as historical shape labels and are not used as inputs.
    """
    if not isinstance(compiler, CoherentICCompiler):
        raise TypeError("expected_sequence requires the coherent compiler")
    if not isinstance(numbers, (list, tuple)) or not 1 <= len(numbers) <= 3:
        raise ValueError("an M15 chain has one to three stages")
    if any(type(number) is not int or number < 0 for number in numbers):
        raise ValueError("M15 inputs are natural numbers")
    return _integer_reference(numbers[0], len(numbers))


@dataclass
class BuiltResultDataflow:
    """Stable build record; every stage is prewired before execution."""

    net: object
    stages: list
    stage_cells: list
    numbers: tuple
    initial_categories: dict
    program_ids: set
    initial: int
    length: int
    construction_seconds: float
    runtime: RuntimeBuiltDataflow
    compiler: CoherentICCompiler
    case_name: str | None = None


def _stage_identity(index: int, initial: int, length: int) -> dict:
    handoff = ("F", f"HANDOFF_{index}") if index + 1 < length else None
    return {
        "index": index,
        "number": initial if index == 0 else None,
        "result": None,
        "decoded": None,
        "enabled": None,
        "sq_argument": handoff,
        "mirror_out": handoff,
    }


def build_case(case, library, compiler=None):
    """Prewire one case and install exactly its first external numeral."""
    initial, length, _ = _require_case(case)
    compiler = compiler or CoherentICCompiler()
    if not isinstance(compiler, CoherentICCompiler):
        raise TypeError("compiler must be a CoherentICCompiler")
    runtime = _build_dataflow(initial, length, compiler=compiler, library=library,
                              reader_depth=READER_DEPTH)
    stages = []
    for index, stage in enumerate(runtime.stages):
        stages.append({**stage, **_stage_identity(index, initial, length)})
    return BuiltResultDataflow(
        net=runtime.net,
        stages=stages,
        stage_cells=runtime.stage_cells,
        numbers=(initial,),
        initial_categories=runtime.initial_categories,
        program_ids=runtime.program_ids,
        initial=initial,
        length=length,
        construction_seconds=runtime.construction_seconds,
        runtime=runtime,
        compiler=compiler,
        case_name=case["name"],
    )


def _normalize_budget(budget):
    limits = dict(BUDGET)
    if budget is not None:
        if not isinstance(budget, dict):
            raise ValueError("M15 budget must be a mapping")
        limits.update(budget)
    if set(limits) != {"max_steps", "max_cells"}:
        raise ValueError("M15 budget accepts only max_steps and max_cells")
    if any(type(value) is not int or value < 0 for value in limits.values()):
        raise ValueError("M15 budget bounds must be non-negative integers")
    return limits


def _normalize_expected(expected, built):
    if expected is None:
        return _integer_reference(built.initial, built.length)
    if not isinstance(expected, (list, tuple)) or len(expected) != built.length:
        raise ValueError("expected sequence length differs from the prewired chain")
    rows = [None if row is None else list(row) for row in expected]
    if rows != _integer_reference(built.initial, built.length):
        raise ValueError("supplied expected sequence differs from the independent recurrence")
    return rows


def _event_index(events):
    result = {}
    for event in events:
        result.setdefault((event["stage"], event["kind"]), []).append(event)
    return result


def _stage_rows(built, record, expected, decoded):
    events = record.get("native_events", [])
    indexed = _event_index(events)
    rows = []
    for index, metadata in enumerate(built.stages):
        activation = indexed.get((index, "activation"), [])
        completion = indexed.get((index, "completion"), [])
        advance = indexed.get((index, "advance"), [])
        wanted = expected[index]
        if wanted is None:
            status = "skipped" if not activation and not completion else "protocol-violation"
            if not advance:
                status = "cleanup-incomplete"
        elif len(activation) == len(completion) == len(advance) == 1:
            status = ("passed" if decoded[index] == wanted
                      else "wrong-result")
        else:
            status = "incomplete"
        row = {**metadata, "status": status}
        row.update({
            "expected_result": wanted,
            "result": decoded[index],
            "decoded": decoded[index],
            "enabled": wanted is not None,
            "activation_step": activation[0]["step"] if len(activation) == 1 else None,
            "completion_step": completion[0]["step"] if len(completion) == 1 else None,
            "advance_step": advance[0]["step"] if len(advance) == 1 else None,
            "completion_symbol": completion[0]["symbol"] if len(completion) == 1 else None,
            "grant_gate": metadata.get("activation"),
            "advance_gate": metadata.get("advance"),
            "completion_gates": metadata.get("completion"),
            "stage_cells_count": len(built.stage_cells[index]),
        })
        if "stage_boundaries" in record:
            row["stage_boundaries"] = record["stage_boundaries"].get(str(index))
        rows.append(row)
    previous_stop = 0
    for row in rows:
        stop = row["advance_step"]
        row["trace_start"] = previous_stop
        row["trace_stop"] = stop
        if stop is not None:
            previous_stop = stop
    return rows


def _final_net(record):
    final_graph = record.get("final_graph")
    if final_graph is None:
        return None
    return GraphSpec.from_dict(final_graph).instantiate()


def _task_components(net, length, compiler):
    """Decode each task output from its exact terminal graph component."""
    from ic_research_artifacts import _root_component_spec

    result = {}
    for index in range(length):
        boundary = ("F", f"TASK_{index}_OUT")
        neighbor = net.adj.get(boundary)
        if neighbor is None:
            result[index] = None
            continue
        if neighbor[0] == "F":
            result[index] = None
            continue
        if net.nodes[neighbor[0]] == "e" and neighbor[1] == 0:
            result[index] = None
            continue
        component, _ = _root_component_spec(net, boundary,
                                             require_gamma_epsilon=False)
        result[index] = list(decode_feedback(component.instantiate(), compiler))
    return result


def run_case(built, schedule, trace, budget=None, expected_sequence=None):
    """Execute a prewired dataflow and return stable stage/event evidence."""
    if not isinstance(built, BuiltResultDataflow):
        raise TypeError("run_case requires an M15 BuiltResultDataflow")
    if not isinstance(schedule, Schedule) or schedule.policy == "witness":
        raise ValueError("M15 execution requires fifo, lifo or seeded scheduling")
    limits = _normalize_budget(budget)
    expected = _normalize_expected(expected_sequence, built)
    record = _run_dataflow(built.runtime, schedule, compiler=built.compiler,
                           budget=limits, trace=trace)
    events = [{"stage": event["stage"], "kind": event["kind"],
               "symbol": event.get("symbol"), "step": event["step"]}
              for event in record.get("native_events", [])]
    normalized = {**record, "events": events, "native_events": events,
                  "expected_results": expected,
                  "schedule": schedule.to_dict(),
                  "case": built.case_name,
                  "terminal": bool(record.get("status") == "passed"
                                    and record.get("same_complete_terminal")),
                  "primitive_interactions": record["resources"]["primitive_interactions"],
                  "initial_cells": record["resources"]["initial_cells"],
                  "budget": limits, "trace_start": 0,
                  "trace_stop": record["resources"]["primitive_interactions"]}
    final_net = _final_net(normalized)
    complete = (record.get("status") == "passed"
                and record.get("same_complete_terminal") is True)
    decoded = ({index: None for index in range(built.length)}
               if not complete
               else _task_components(final_net, built.length, built.compiler))
    normalized["stages"] = _stage_rows(built, normalized, expected, decoded)
    normalized["decoded_results"] = [decoded[index] for index in range(built.length)]
    if record.get("status") != "passed":
        normalized["status"] = record.get("status", "failed")
    elif all(row["status"] in ("passed", "skipped")
             for row in normalized["stages"]):
        normalized["status"] = "passed"
    else:
        normalized["status"] = "wrong-stage-result"
    normalized["final"] = final_net
    return normalized


__all__ = [
    "BUDGET", "BuiltResultDataflow", "FORMAT", "INITIAL_VALUES", "LENGTHS",
    "MATRIX", "READER_DEPTH", "STRATEGIES", "build_case", "cases",
    "expected_sequence", "run_case", "schedule_for",
]


if __name__ == "__main__":
    from ic_m15_evidence import main

    main()

