"""M18 native graph variants for the frozen M15 result dataflow.

The two variants keep the same observable result contract and the same
later-stage result handoff.  direct-first assembles the first feedback
program from compiler extensions without the first suspension codec.
prewired-code supplies each stage from one initial program-code fanout and
removes the program token from continuation packets.
"""

from dataclasses import dataclass
from hashlib import sha256
from struct import Struct
from time import perf_counter

from ic_coherent_feedback import spec_digest
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m15_runtime import PAIR, TRACE_BATCH, audit_events, reference_results, terminal_reference
from ic_native_control_packets import control_packet
from ic_native_result_reader import build_reader
from ic_primitive_port_verifier import Net
from ic_program_suspension import (
    _wire_source_edges,
    append_spec,
    build_activation,
    suspend_feedback,
    suspend_feedback_input,
)
from ic_research_artifacts import GraphSpec
from ic_result_controlled_execution import finish as finish_standard, frame
from ic_safe_program_activation import gate_port, loop, take
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import build_C_n, build_M_star, build_menu, macro_connect
from source_feedback_audit import make_sim


VARIANTS = ("direct-first", "prewired-code")
DEFAULT_VARIANT = "direct-first"


@dataclass
class BuiltDataflow:
    """A prewired M18 graph with construction and stage evidence."""

    net: Net
    stages: list
    stage_cells: list
    initial: int
    length: int
    initial_categories: dict
    program_ids: set
    construction_seconds: float
    variant: str
    code_leaves: list


def _require_variant(variant):
    if variant not in VARIANTS:
        raise ValueError(f"unknown M18 variant: {variant!r}")
    return variant


def _completion_progress(net, gate, index, completion_gates):
    """Return a callback that records the symbol-specific completion gate."""
    def progress(symbol, output):
        packet = frame(net, [loop(net), control_packet(symbol == "SQ").open_root(net)])
        ready = net.boundary(f"ready-{index}-{symbol}")
        before = net.next
        append_spec(gate, net, {
            "CTRL": ready,
            "DATA": packet,
            "OUT": take(net, output),
        })
        completion_gates[symbol] = f"c{before}"
        return ready
    return progress


def _build_standard_stage(net, compiler, gate, index, length, number,
                          incoming, argument, reader_depth):
    """The M15 package activation path for a later continuation stage."""
    unpack = build_M_star(net, 3)
    macro_connect(net, incoming, unpack.principal)
    program_fan, go_fan = net.cell("d"), net.cell("d")
    macro_connect(net, unpack.auxiliaries[0], (program_fan, 0))
    macro_connect(net, unpack.auxiliaries[1], (go_fan, 0))
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[2], control.principal)

    suspension = (
        suspend_feedback(compiler, number)
        if argument is None
        else suspend_feedback_input(compiler)
    )
    flagged, activation = gate_port(
        net, gate, control.auxiliaries[0], suspension.code.open_root(net),
    )
    delivered, _ = gate_port(net, gate, (go_fan, 1), flagged)
    completion_gates = {}
    progress = _completion_progress(net, gate, index, completion_gates)
    readiness = net.boundary(f"PROGRESS_{index}")
    next_argument = net.boundary(f"HANDOFF_{index}") if index + 1 < length else None
    observer = build_reader(
        net, compiler, gate, reader_depth,
        value_out=net.boundary(f"TASK_{index}_OUT"),
        ready_out=readiness,
        result_progress=progress,
        mirror_out=next_argument,
    )
    if argument is None:
        build_activation(net, suspension.width, delivered, (program_fan, 1), observer.principal)
    else:
        build_activation(
            net, suspension.width, delivered, (program_fan, 1), observer.principal,
            argument, input_slot=0, input_is_principal=True,
        )

    skip = frame(net, [loop(net), control_packet(False).open_root(net)])
    menu = build_menu(net, [take(net, readiness), skip])
    macro_connect(net, control.auxiliaries[1], menu.principal)
    selected, _ = gate_port(net, gate, (go_fan, 2), control.auxiliaries[2])
    result = build_M_star(net, 2)
    macro_connect(net, selected, result.principal)
    outgoing = frame(net, [(program_fan, 2), loop(net), result.auxiliaries[1]])
    next_incoming, advance = gate_port(net, gate, result.auxiliaries[0], outgoing)
    return next_incoming, next_argument, {
        "activation": activation,
        "initial_activation": False,
        "delivered": delivered,
        "suspension_width": suspension.width,
        "program_fan": program_fan,
        "go_fan": go_fan,
        "control": control.principal[0],
        "completion": completion_gates,
        "advance": advance,
        "mirror_frames": observer.metadata.get("mirror_frames", {}),
        "reader": observer.metadata,
    }


def _build_direct_first_stage(net, compiler, gate, index, length, number,
                              incoming, reader_depth):
    """Assemble the enabled first program without its suspension codec."""
    unpack = build_M_star(net, 3)
    macro_connect(net, incoming, unpack.principal)
    program_fan = net.cell("d")
    macro_connect(net, unpack.auxiliaries[0], (program_fan, 0))
    go_control = unpack.auxiliaries[1]
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[2], control.principal)

    # The initial continuation authorizes this enabled program directly.
    macro_connect(net, control.auxiliaries[0], (net.cell("e"), 0))

    source_types, adjacency = make_sim(number)
    init_names = [name for name, kind in source_types.items() if kind == "INIT"]
    if len(init_names) != 1:
        raise ValueError("the direct first program must contain one INIT")
    cells = {name: compiler._extension(net, kind)
             for name, kind in source_types.items()}
    cut_a, cut_b, output = _wire_source_edges(net, cells, adjacency, init_names[0])
    macro_connect(net, cut_a, cut_b)
    code_fan = build_C_n(net, [cell.code_port for cell in cells.values()])
    macro_connect(net, (program_fan, 1), code_fan.principal)

    completion_gates = {}
    progress = _completion_progress(net, gate, index, completion_gates)
    readiness = net.boundary(f"PROGRESS_{index}")
    next_argument = net.boundary(f"HANDOFF_{index}") if index + 1 < length else None
    observer = build_reader(
        net, compiler, gate, reader_depth,
        value_out=net.boundary(f"TASK_{index}_OUT"),
        ready_out=readiness,
        result_progress=progress,
        mirror_out=next_argument,
    )
    macro_connect(net, output, observer.principal)

    skip = frame(net, [loop(net), control_packet(False).open_root(net)])
    menu = build_menu(net, [take(net, readiness), skip])
    macro_connect(net, control.auxiliaries[1], menu.principal)
    selected, _ = gate_port(net, gate, go_control, control.auxiliaries[2])
    result = build_M_star(net, 2)
    macro_connect(net, selected, result.principal)
    outgoing = frame(net, [(program_fan, 2), loop(net), result.auxiliaries[1]])
    next_incoming, advance = gate_port(net, gate, result.auxiliaries[0], outgoing)
    return next_incoming, next_argument, {
        "activation": None,
        "initial_activation": True,
        "direct_program": True,
        "program_fan": program_fan,
        "control": control.principal[0],
        "code_fan": code_fan.principal[0],
        "completion": completion_gates,
        "advance": advance,
        "mirror_frames": observer.metadata.get("mirror_frames", {}),
        "reader": observer.metadata,
    }


def _build_prewired_stage(net, compiler, gate, index, length, number,
                          incoming, argument, reader_depth, program_source):
    """Activate a stage from a prewired program-code leaf."""
    unpack = build_M_star(net, 2)
    macro_connect(net, incoming, unpack.principal)
    go_fan = net.cell("d")
    macro_connect(net, unpack.auxiliaries[0], (go_fan, 0))
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[1], control.principal)

    suspension = (
        suspend_feedback(compiler, number)
        if argument is None
        else suspend_feedback_input(compiler)
    )
    payload = frame(net, [suspension.code.open_root(net), program_source])
    flagged, activation = gate_port(net, gate, control.auxiliaries[0], payload)
    delivered, _ = gate_port(net, gate, (go_fan, 1), flagged)
    payload_reader = build_M_star(net, 2)
    macro_connect(net, delivered, payload_reader.principal)
    suspension_code = payload_reader.auxiliaries[0]
    program_code = payload_reader.auxiliaries[1]

    completion_gates = {}
    progress = _completion_progress(net, gate, index, completion_gates)
    readiness = net.boundary(f"PROGRESS_{index}")
    next_argument = net.boundary(f"HANDOFF_{index}") if index + 1 < length else None
    observer = build_reader(
        net, compiler, gate, reader_depth,
        value_out=net.boundary(f"TASK_{index}_OUT"),
        ready_out=readiness,
        result_progress=progress,
        mirror_out=next_argument,
    )
    if argument is None:
        build_activation(
            net, suspension.width, suspension_code, program_code, observer.principal,
        )
    else:
        build_activation(
            net, suspension.width, suspension_code, program_code, observer.principal,
            argument, input_slot=0, input_is_principal=True,
        )

    skip = frame(net, [loop(net), control_packet(False).open_root(net)])
    menu = build_menu(net, [take(net, readiness), skip])
    macro_connect(net, control.auxiliaries[1], menu.principal)
    selected, _ = gate_port(net, gate, (go_fan, 2), control.auxiliaries[2])
    result = build_M_star(net, 2)
    macro_connect(net, selected, result.principal)
    outgoing = frame(net, [loop(net), result.auxiliaries[1]])
    next_incoming, advance = gate_port(net, gate, result.auxiliaries[0], outgoing)
    return next_incoming, next_argument, {
        "activation": activation,
        "initial_activation": False,
        "program_supply": "prewired",
        "suspension_width": suspension.width,
        "delivered": delivered,
        "go_fan": go_fan,
        "control": control.principal[0],
        "payload_reader": payload_reader.principal[0],
        "completion": completion_gates,
        "advance": advance,
        "mirror_frames": observer.metadata.get("mirror_frames", {}),
        "reader": observer.metadata,
    }


def _finish_prewired(net, incoming, library_code):
    """Consume a code-free continuation and retain the prewired library copy."""
    unpack = build_M_star(net, 2)
    macro_connect(net, incoming, unpack.principal)
    macro_connect(net, unpack.auxiliaries[0], net.boundary("DONE"))
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[1], control.principal)
    macro_connect(net, control.auxiliaries[0], net.boundary("NEXT_ENABLE"))
    for endpoint in control.auxiliaries[1:]:
        macro_connect(net, endpoint, (net.cell("e"), 0))
    macro_connect(net, library_code, net.boundary("LIBRARY"))


def build_dataflow(initial, length, *, compiler, library, variant=DEFAULT_VARIANT,
                   reader_depth=5):
    """Build one of the two frozen M18 graph variants."""
    variant = _require_variant(variant)
    if type(initial) is not int or initial < 0:
        raise ValueError("native dataflow requires a natural number")
    if type(length) is not int or not 1 <= length <= 3:
        raise ValueError("native dataflow requires one to three stages")
    if type(reader_depth) is not int or reader_depth < 0:
        raise ValueError("reader depth must be non-negative")
    started = perf_counter()
    net = Net()
    program = compiler.code_spec.open_root(net)
    program_ids = set(net.nodes)
    code_leaves = []
    stages, stage_cells = [], []

    if variant == "direct-first":
        incoming = frame(net, [program, loop(net), control_packet(True).open_root(net)])
        argument = None
        before = net.next
        incoming, argument, stage = _build_direct_first_stage(
            net, compiler, library.gate, 0, length, initial, incoming, reader_depth,
        )
        stages.append(stage)
        stage_cells.append([f"c{cell}" for cell in range(before, net.next)])
        for index in range(1, length):
            before = net.next
            incoming, argument, stage = _build_standard_stage(
                net, compiler, library.gate, index, length, initial,
                incoming, argument, reader_depth,
            )
            stages.append(stage)
            stage_cells.append([f"c{cell}" for cell in range(before, net.next)])
        finish_standard(net, incoming)
    else:
        code_leaves = [net.boundary(f"prewired-code-{index}")
                       for index in range(length + 1)]
        code_fan = build_C_n(net, code_leaves)
        macro_connect(net, code_fan.principal, program)
        incoming = frame(net, [loop(net), control_packet(True).open_root(net)])
        argument = None
        for index in range(length):
            before = net.next
            incoming, argument, stage = _build_prewired_stage(
                net, compiler, library.gate, index, length, initial,
                incoming, argument, reader_depth, code_leaves[index],
            )
            stages.append(stage)
            stage_cells.append([f"c{cell}" for cell in range(before, net.next)])
        _finish_prewired(net, incoming, code_leaves[-1])

    net.check()
    stage_count = sum(map(len, stage_cells))
    return BuiltDataflow(
        net=net,
        stages=stages,
        stage_cells=stage_cells,
        initial=initial,
        length=length,
        initial_categories={
            "literal_program_cells": len(program_ids),
            "stage_cells": stage_count,
            "continuation_cells": len(net.nodes) - len(program_ids) - stage_count,
        },
        program_ids=program_ids,
        construction_seconds=perf_counter() - started,
        variant=variant,
        code_leaves=code_leaves,
    )


def _event_map(built):
    identifiers = {name: f"c{index}" for index, name in enumerate(built.net.nodes)}
    events = {}
    for index, stage in enumerate(built.stages):
        if stage.get("activation") is not None:
            events[identifiers[stage["activation"]]] = (index, "activation", None)
        events[identifiers[stage["advance"]]] = (index, "advance", None)
        for symbol, name in stage["completion"].items():
            events[identifiers[name]] = (index, "completion", symbol)
        for name, symbol in stage["mirror_frames"].items():
            events[identifiers[name]] = (index, "mirror-constructor", symbol)
    return events


def run_dataflow(built, schedule, *, compiler, budget, trace=None):
    """Run a variant with M15-compatible event, resource and trace evidence."""
    if not isinstance(built, BuiltDataflow):
        raise TypeError("run_dataflow requires an M18 BuiltDataflow")
    started = perf_counter()
    initial = GraphSpec.from_net(built.net)
    net = initial.instantiate(ScheduledNet(schedule))
    native_events = _event_map(built)
    net.begin_audit()
    input_graph_sha256 = spec_digest(initial.to_dict())
    setup_seconds = perf_counter() - started
    events = []
    pending_initial_activation = bool(
        built.stages and built.stages[0].get("initial_activation")
    )
    batches, peak_batches = [], []
    boundaries = {}
    digest = sha256()
    status = "passed"
    steps = start = peak = 0
    running = perf_counter()
    while net.active():
        if len(net.nodes) > budget["max_cells"] or steps >= budget["max_steps"]:
            status = "resource-cutoff"
            break
        pair = net.next_active()
        steps += 1
        digest.update(PAIR.pack(*(int(name[1:]) for name in pair)))
        if trace is not None:
            trace.record(pair)
        if pending_initial_activation:
            events.append({
                "stage": 0,
                "kind": "activation",
                "symbol": None,
                "step": steps,
            })
            pending_initial_activation = False
        if net.nodes[pair[0]] == net.nodes[pair[1]] == "g":
            for name in pair:
                if name in native_events:
                    index, role, symbol = native_events[name]
                    events.append({
                        "stage": index,
                        "kind": role,
                        "symbol": symbol,
                        "step": steps,
                    })
                    if role == "advance":
                        boundary = GraphSpec.from_net(net)
                        boundaries[str(index)] = {
                            "step": steps,
                            "graph_sha256": spec_digest(boundary.to_dict()),
                            "cells": len(net.nodes),
                            "cycles": net.cycles,
                        }
        net.reduce(*pair)
        peak = max(peak, len(net.nodes))
        if steps - start == TRACE_BATCH:
            batches.append({"start": start, "stop": steps, "sha256": digest.hexdigest()})
            peak_batches.append(peak)
            digest = sha256()
            start = steps
    if steps != start:
        batches.append({"start": start, "stop": steps, "sha256": digest.hexdigest()})
        peak_batches.append(peak)
    execution_seconds = perf_counter() - running
    checking = perf_counter()
    resources = net.statistics()
    if resources["peak_live_cells"] > budget["max_cells"]:
        status = "resource-cutoff"
    final = GraphSpec.from_net(net).to_dict()
    results = reference_results(built.initial, built.length)
    target = terminal_reference(compiler, results)
    agrees = status == "passed" and port_graph_isomorphic(net, target)
    handoffs = []
    if agrees:
        handoffs = audit_events(events, results)
    elif status == "passed":
        status = "wrong-normal-form"
    return {
        "status": status,
        "variant": built.variant,
        "observables": {
            "results": results if agrees else None,
            "termination_stage": next((i for i, value in enumerate(results)
                                       if value is not None and value[0] == "BR"), None),
        },
        "same_complete_terminal": agrees,
        "initial_graph_sha256": input_graph_sha256,
        "final_graph_sha256": spec_digest(final),
        "final_graph": final,
        "initial_graph": initial.to_dict(),
        "terminal_reference_sha256": spec_digest(GraphSpec.from_net(target).to_dict()),
        "native_events": events,
        "stage_boundaries": boundaries,
        "handoffs": handoffs,
        "initial_categories": built.initial_categories,
        "resources": resources,
        "trace": {
            "format": "ordered-u32-le-active-pair-batches-v1",
            "batches": batches,
            "peak_live_cells_per_batch": peak_batches,
            "interactions": steps,
        },
        "host_seconds": {
            "construction": built.construction_seconds,
            "setup": setup_seconds,
            "execution": execution_seconds,
            "readout_and_validation": perf_counter() - checking,
        },
    }


__all__ = [
    "BuiltDataflow",
    "DEFAULT_VARIANT",
    "VARIANTS",
    "build_dataflow",
    "run_dataflow",
]
