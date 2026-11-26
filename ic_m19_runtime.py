"""Build and reduce the four single-stage graph comparisons."""

from ic_coherent_feedback import graph_digest, source_result_graph, spec_digest
from ic_coherent_output_decoder import decode_feedback, port_graph_isomorphic
from ic_m15 import BUDGET, READER_DEPTH, schedule_for
from ic_m15_evidence import LIBRARY
from ic_m16 import _compile, _construct, expected_observables
from ic_native_result_reader import build_reader
from ic_primitive_port_verifier import Net
from ic_program_suspension import _wire_source_edges
from ic_research_artifacts import GraphSpec
from ic_result_controlled_library import load_control_library
from ic_safe_program_activation import loop, take
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import build_C_n, macro_connect
from source_feedback_audit import make_sim
from source_ic_coherent_compiler import CoherentICCompiler


VARIANTS = ("A", "B", "C", "D")
READY = ("F", "READY")


def _shared_program(number, compiler):
    net = Net()
    code = compiler.code_spec.open_root(net)
    types, adjacency = make_sim(number)
    cells = {name: compiler._extension(net, kind) for name, kind in types.items()}
    init = next(name for name, kind in types.items() if kind == "INIT")
    cut_a, cut_b, output = _wire_source_edges(net, cells, adjacency, init)
    macro_connect(net, cut_a, cut_b)
    fanout = build_C_n(net, [cell.code_port for cell in cells.values()])
    macro_connect(net, code, fanout.principal)
    macro_connect(net, output, net.boundary("OUT"))
    return net


def build_case(case, variant, compiler):
    if variant not in VARIANTS or case["length"] != 1:
        raise ValueError("M19 requires one stage and a variant from A, B, C, D")
    schedule = schedule_for(case)
    number = case["numbers"][0]
    if variant == "A":
        net, _, _, _ = _construct(number, schedule, compiler)
        return net
    built = _compile(number, compiler) if variant == "C" else _shared_program(number, compiler)
    if variant in ("C", "D"):
        output = take(built, ("F", "OUT"))
        library = load_control_library(LIBRARY)
        reader = build_reader(built, compiler, library.gate, READER_DEPTH,
                              value_out=built.boundary("OUT"), ready_out=built.boundary("READY"))
        macro_connect(built, output, reader.principal)
    return GraphSpec.from_net(built).instantiate(ScheduledNet(schedule))


def terminal_reference(compiler, result, native):
    """Construct the full terminal directly from the integer result."""
    terminal = compiler.compile(*source_result_graph(tuple(result)))
    if native:
        terminal.link(loop(terminal), terminal.boundary("READY"))
    terminal.check()
    return terminal


def _ready(net):
    endpoint = net.adj.get(READY)
    if endpoint is None:
        return False
    cell, port = endpoint
    return (port == 0 and net.nodes.get(cell) == "g"
            and net.adj.get((cell, 1)) == (cell, 2))


def run_case(case, variant, *, trace, budget=BUDGET):
    compiler = CoherentICCompiler()
    net = build_case(case, variant, compiler)
    native = variant in ("C", "D")
    initial = GraphSpec.from_net(net).to_dict()
    legacy_initial = graph_digest(net) if variant == "A" else None
    net.begin_audit()
    ready_step = 0
    status = "passed"
    while net.active():
        if trace.steps >= budget["max_steps"] or len(net.nodes) > budget["max_cells"]:
            status = "resource-cutoff"
            break
        pair = net.next_active()
        trace.record(pair)
        net.reduce(*pair)
        if native and not ready_step and _ready(net):
            ready_step = trace.steps
    resources = net.statistics()
    if resources["peak_live_cells"] > budget["max_cells"]:
        status = "resource-cutoff"
    final = GraphSpec.from_net(net).to_dict()
    expected = expected_observables(case)
    target = terminal_reference(compiler, expected[0], native)
    agrees = status == "passed" and port_graph_isomorphic(net, target)
    if agrees and native:
        agrees = bool(ready_step and _ready(net))
    if agrees and not native:
        agrees = list(decode_feedback(net, compiler)) == expected[0]
    if status == "passed" and not agrees:
        status = "wrong-normal-form"
    return {
        "format": "M19-SINGLE-STAGE-CASE-v1",
        "case": case["name"],
        "variant": variant,
        "matrix_case_sha256": spec_digest(case),
        "supply": "compiled" if variant in ("A", "C") else "shared",
        "readout": "native" if native else "passive",
        "status": status,
        "expected_results": expected,
        "observables": {"results": expected if agrees else None,
                        "termination_stage": 0 if agrees and expected[0][0] == "BR" else None},
        "same_complete_terminal": agrees,
        "resources": resources,
        "trace": trace.finish(),
        "initial_graph": initial,
        "initial_graph_sha256": spec_digest(initial),
        "final_graph": final,
        "final_graph_sha256": spec_digest(final),
        "terminal_reference_sha256": spec_digest(GraphSpec.from_net(target).to_dict()),
        "readout_evidence": {"mode": "native" if native else "passive",
                             "ready": native and _ready(net),
                             "ready_steps": [ready_step] if ready_step else [],
                             "decoded_results": expected if agrees else None},
        **({"m16_initial_graph_sha256": legacy_initial, "m16_final_graph_sha256": graph_digest(net)}
           if variant == "A" else {}),
    }
