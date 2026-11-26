"""M20 compiled-first dataflow with one native continuation program copy.

The first source program is compiled directly with the existing compiler and
its OUT port feeds the bounded native result reader.  A single encoded
``!Gamma`` is carried by later-stage continuations and retained at LIBRARY.
The later stages and completion protocol use the M18 construction unchanged.
"""

from time import perf_counter

from ic_m18_runtime import (
    BuiltDataflow,
    _build_standard_stage,
    _completion_progress,
)
from ic_native_control_packets import control_packet
from ic_native_result_reader import build_reader
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_result_controlled_execution import finish as finish_standard, frame
from ic_safe_program_activation import gate_port, loop, take
from lafont_ic_macro_builder import build_M_star, build_menu, macro_connect
from source_feedback_audit import make_sim


VARIANTS = ("compiled-first",)
DEFAULT_VARIANT = "compiled-first"


def _require_variant(variant):
    if variant not in VARIANTS:
        raise ValueError(f"unknown M20 variant: {variant!r}")
    return variant


def _compiled_first_program(net, compiler, number):
    """Instantiate one compiled source program and expose its OUT port."""
    source_types, adjacency = make_sim(number)
    compiled = GraphSpec.from_net(compiler.compile(source_types, adjacency))
    output = "OUT"
    before = set(net.nodes)
    compiled.instantiate(net, {output: net.boundary("compiled-first-out")})
    return take(net, ("F", "compiled-first-out")), set(net.nodes) - before


def _build_compiled_first_stage(net, compiler, gate, index, length, number,
                                incoming, reader_depth):
    """Use a compiled source program and carry one shared continuation copy."""
    unpack = build_M_star(net, 3)
    macro_connect(net, incoming, unpack.principal)
    program_source = unpack.auxiliaries[0]
    go_control = unpack.auxiliaries[1]
    control = build_M_star(net, 3)
    macro_connect(net, unpack.auxiliaries[2], control.principal)
    macro_connect(net, control.auxiliaries[0], (net.cell("e"), 0))

    output, compiled_ids = _compiled_first_program(net, compiler, number)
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
    outgoing = frame(net, [program_source, loop(net), result.auxiliaries[1]])
    next_incoming, advance = gate_port(net, gate, result.auxiliaries[0], outgoing)
    return next_incoming, next_argument, {
        "activation": None,
        "initial_activation": True,
        "compiled_program": True,
        "compiled_cells": compiled_ids,
        "program_source": program_source[0],
        "control": control.principal[0],
        "completion": completion_gates,
        "advance": advance,
        "mirror_frames": observer.metadata.get("mirror_frames", {}),
        "reader": observer.metadata,
    }


def build_dataflow(initial, length, *, compiler, library,
                   variant=DEFAULT_VARIANT, reader_depth=5):
    """Build the compiled-first candidate with one initial continuation copy."""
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
    stages, stage_cells = [], []

    # The single continuation copy is introduced at the initial active frame.
    # It is carried through later stages and consumed by the final LIBRARY.
    incoming = frame(net, [program, loop(net), control_packet(True).open_root(net)])
    before = net.next
    incoming, argument, stage = _build_compiled_first_stage(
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
            "compiled_first_cells": len(stages[0]["compiled_cells"]),
            "stage_cells": stage_count,
            "continuation_cells": len(net.nodes) - len(program_ids) - stage_count,
        },
        program_ids=program_ids,
        construction_seconds=perf_counter() - started,
        variant=variant,
        code_leaves=[("F", "LIBRARY")],
    )


__all__ = [
    "BuiltDataflow",
    "DEFAULT_VARIANT",
    "VARIANTS",
    "build_dataflow",
]
