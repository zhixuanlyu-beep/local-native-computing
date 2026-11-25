"""Primitive-IC result-number handoff with native BR cleanup."""

from dataclasses import dataclass
from hashlib import sha256
from math import isqrt
from struct import Struct
from time import perf_counter

from ic_coherent_feedback import source_result_graph, spec_digest
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_native_control_packets import control_packet
from ic_native_result_reader import build_reader
from ic_observation_contracts import value_spec
from ic_primitive_port_verifier import Net
from ic_program_suspension import append_spec, build_activation, suspend_feedback, suspend_feedback_input
from ic_research_artifacts import GraphSpec
from ic_result_controlled_execution import finish, frame
from ic_safe_program_activation import gate_port, loop, take
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import build_M_star, build_menu, macro_connect


PAIR = Struct("<II")
TRACE_BATCH = 16_384


@dataclass
class BuiltDataflow:
    net: Net
    stages: list
    stage_cells: list
    initial: int
    length: int
    initial_categories: dict
    program_ids: set
    construction_seconds: float


def _add_stage(net, compiler, gate, index, length, number, incoming, argument, reader_depth):
    unpack = build_M_star(net, 3)
    macro_connect(net, incoming, unpack.principal)
    program_fan, go_fan = net.cell("d"), net.cell("d")
    macro_connect(net, unpack.auxiliaries[0], (program_fan, 0))
    macro_connect(net, unpack.auxiliaries[1], (go_fan, 0))
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[2], control.principal)

    suspension = (suspend_feedback(compiler, number) if argument is None else suspend_feedback_input(compiler))
    flagged, activation = gate_port(net, gate, control.auxiliaries[0], suspension.code.open_root(net))
    delivered, _ = gate_port(net, gate, (go_fan, 1), flagged)
    completion_gates = {}

    def progress(symbol, output):
        packet = frame(net, [loop(net), control_packet(symbol == "SQ").open_root(net)])
        ready = net.boundary(f"ready-{index}-{symbol}")
        before = net.next
        append_spec(gate, net, {"CTRL": ready, "DATA": packet, "OUT": take(net, output)})
        completion_gates[symbol] = f"c{before}"
        return ready

    readiness = net.boundary(f"PROGRESS_{index}")
    next_argument = net.boundary(f"HANDOFF_{index}") if index + 1 < length else None
    observer = build_reader(net, compiler, gate, reader_depth,
                            value_out=net.boundary(f"TASK_{index}_OUT"), ready_out=readiness,
                            result_progress=progress, mirror_out=next_argument)
    if argument is None:
        build_activation(net, suspension.width, delivered, (program_fan, 1), observer.principal)
    else:
        build_activation(net, suspension.width, delivered, (program_fan, 1), observer.principal,
                         argument, input_slot=0, input_is_principal=True)

    skip = frame(net, [loop(net), control_packet(False).open_root(net)])
    menu = build_menu(net, [take(net, readiness), skip])
    macro_connect(net, control.auxiliaries[1], menu.principal)
    selected, _ = gate_port(net, gate, (go_fan, 2), control.auxiliaries[2])
    result = build_M_star(net, 2)
    macro_connect(net, selected, result.principal)
    outgoing = frame(net, [(program_fan, 2), loop(net), result.auxiliaries[1]])
    next_incoming, advance = gate_port(net, gate, result.auxiliaries[0], outgoing)
    return next_incoming, next_argument, {
        "activation": activation, "completion": completion_gates, "advance": advance,
        "mirror_frames": observer.metadata.get("mirror_frames", {}),
    }


def build_dataflow(initial, length, *, compiler, library, reader_depth=5):
    """Prewire open INIT stages and install exactly the first external numeral."""
    if type(initial) is not int or initial < 0 or type(length) is not int or not 1 <= length <= 3:
        raise ValueError("native dataflow requires a natural number and one to three stages")
    started = perf_counter()
    net = Net()
    program = compiler.code_spec.open_root(net)
    program_ids = set(net.nodes)
    incoming = frame(net, [program, loop(net), control_packet(True).open_root(net)])
    argument = None
    stages, stage_cells = [], []
    for index in range(length):
        before = net.next
        incoming, argument, stage = _add_stage(
            net, compiler, library.gate, index, length, initial, incoming, argument, reader_depth)
        stages.append(stage)
        stage_cells.append([f"c{cell}" for cell in range(before, net.next)])
    finish(net, incoming)
    net.check()
    return BuiltDataflow(net, stages, stage_cells, initial, length, {
        "literal_program_cells": len(program_ids),
        "stage_cells": sum(map(len, stage_cells)),
        "continuation_cells": len(net.nodes) - len(program_ids) - sum(map(len, stage_cells)),
    }, program_ids, perf_counter() - started)


def reference_results(initial, length):
    """Calculate the expected values using integer arithmetic only."""
    number = initial
    results = []
    for _ in range(length):
        if number is None:
            results.append(None)
            continue
        root = isqrt(number)
        if root * root == number:
            results.append(["SQ", root])
            number = root
        else:
            results.append(["BR", root, root + 1])
            number = None
    return results


def terminal_reference(compiler, results):
    terminal = Net()
    for index, result in enumerate(results):
        graph = (value_spec("A", False) if result is None
                 else GraphSpec.from_net(compiler.compile(*source_result_graph(tuple(result)))))
        graph.instantiate(terminal, {graph.boundaries[0]: terminal.boundary(f"TASK_{index}_OUT")})
    compiler.code_spec.instantiate(terminal, {"ROOT": terminal.boundary("LIBRARY")})
    value_spec("A", results[-1] is not None and results[-1][0] == "SQ").instantiate(
        terminal, {"ROOT": terminal.boundary("NEXT_ENABLE")})
    terminal.link(loop(terminal), terminal.boundary("DONE"))
    terminal.check()
    return terminal


def _event_map(built):
    identifiers = {name: f"c{index}" for index, name in enumerate(built.net.nodes)}
    events = {}
    for index, stage in enumerate(built.stages):
        events[identifiers[stage["activation"]]] = (index, "activation", None)
        events[identifiers[stage["advance"]]] = (index, "advance", None)
        for symbol, name in stage["completion"].items():
            events[identifiers[name]] = (index, "completion", symbol)
        for name, symbol in stage["mirror_frames"].items():
            events[identifiers[name]] = (index, "mirror-constructor", symbol)
    return events


def audit_events(events, results):
    began, completed, advanced, handoffs = {}, {}, {}, []
    mirrored = [[] for _ in results]
    for event in events:
        index = event["stage"]
        kind = event["kind"]
        if kind == "activation":
            if index in began or results[index] is None:
                raise ValueError("native activity started a stage after BR")
            if index:
                previous = completed.get(index - 1)
                if previous is None or previous["symbol"] != "SQ" or previous["step"] >= event["step"]:
                    raise ValueError("native handoff occurred before SQ completion")
                value = len(mirrored[index - 1]) - 1
                handoffs.append({"from": index - 1, "to": index, "value": value,
                                 "complete_step": previous["step"], "activation_step": event["step"]})
            began[index] = event
        elif kind == "mirror-constructor":
            if index not in began or index in completed:
                raise ValueError("mirrored numeral constructor outside native result reading")
            mirrored[index].append(event["symbol"])
        elif kind == "completion":
            if index not in began or index in completed or results[index][0] != event["symbol"]:
                raise ValueError("unexpected native result completion")
            if index + 1 < len(results) and event["symbol"] == "SQ":
                if mirrored[index] != ["S"] * results[index][1] + ["Z"]:
                    raise ValueError("native handoff read the wrong unary numeral")
            elif mirrored[index]:
                raise ValueError("native reader mirrored a numeral without a later SQ stage")
            completed[index] = event
        elif kind == "advance":
            if index in advanced or index and index - 1 not in advanced:
                raise ValueError("unexpected native continuation")
            if results[index] is not None and index not in completed:
                raise ValueError("native continuation occurred before result completion")
            advanced[index] = event
        else:
            raise ValueError("unknown native event")
    expected = {index for index, value in enumerate(results) if value is not None}
    if set(began) != expected or set(completed) != expected:
        raise ValueError("missing native stage activation or completed result")
    if set(advanced) != set(range(len(results))):
        raise ValueError("native handoff continuation did not resolve every prewired stage")
    return handoffs


def run_dataflow(built, schedule, *, compiler, budget, trace=None):
    """Run primitive interactions and verify events and the whole terminal graph."""
    started = perf_counter()
    initial = GraphSpec.from_net(built.net)
    net = initial.instantiate(ScheduledNet(schedule))
    native_events = _event_map(built)
    net.begin_audit()
    input_graph_sha256 = spec_digest(initial.to_dict())
    setup_seconds = perf_counter() - started
    events, batches, peak_batches = [], [], []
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
        if net.nodes[pair[0]] == net.nodes[pair[1]] == "g":
            for name in pair:
                if name in native_events:
                    index, role, symbol = native_events[name]
                    events.append({"stage": index, "kind": role, "symbol": symbol, "step": steps})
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
        "observables": {"results": results if agrees else None,
                        "termination_stage": next((i for i, value in enumerate(results)
                                                   if value is not None and value[0] == "BR"), None)},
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
        "trace": {"format": "ordered-u32-le-active-pair-batches-v1", "batches": batches,
                  "peak_live_cells_per_batch": peak_batches, "interactions": steps},
        "host_seconds": {"construction": built.construction_seconds, "setup": setup_seconds,
                         "execution": execution_seconds, "readout_and_validation": perf_counter() - checking},
    }
