"""M16 host, M18 direct-first, and M20 compiled-first dataflow adapters."""

from collections import Counter
from functools import cache
from time import perf_counter

from ic_coherent_output_decoder import decode_feedback, port_graph_isomorphic
from ic_m15_runtime import reference_results, terminal_reference
from ic_m16 import _validate_native_events
from ic_m18_runtime import (
    BuiltDataflow, _build_direct_first_stage, _build_standard_stage, _event_map,
    build_dataflow as build_m18,
)
from ic_m20_runtime import _build_compiled_first_stage, build_dataflow as build_m20
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net, RULES
from ic_research_artifacts import _root_component_spec
from ic_result_controlled_execution import finish, frame
from ic_result_controlled_library import load_control_library
from ic_safe_program_activation import loop
from source_feedback_audit import make_sim
from source_ic_coherent_compiler import CoherentICCompiler

from .fixtures import ROOT


LEGACY_COST = {
    'host': {0: (22551, 65736, 7597), 2: (14865, 450840, 49697), 9: (59122, 1224724, 73871)},
    'direct-first': {0: (13360, 180796, 25788), 2: (13484, 560223, 62812), 9: (13918, 1486462, 88052)},
    'compiled-first': {0: (20754, 160236, 25766), 2: (28102, 518933, 62812), 9: (53820, 1372617, 88052)},
}
RIGHT_SIZE = {pair: len(rule[0]) for pair, rule in RULES.items()}
RIGHT_SIZE.update({pair[::-1]: size for pair, size in tuple(RIGHT_SIZE.items())})


@cache
def _library():
    return load_control_library(ROOT / 'results' / 'structure_library.json.gz')


class _MeasuredCompiler(CoherentICCompiler):
    def __init__(self, audit):
        self.audit = audit
        super().__init__()

    def compile(self, *args, **kwargs):
        with self.audit.timed('compile'):
            return super().compile(*args, **kwargs)


def _build_native(initial, length, strategy, compiler):
    library = _library()
    direct = strategy == 'direct-first'
    if length <= 3:
        build = build_m18 if direct else build_m20
        return build(initial, length, compiler=compiler, library=library)
    started = perf_counter()
    net = Net()
    program = compiler.code_spec.open_root(net)
    program_cells = set(net.nodes)
    incoming = frame(net, [program, loop(net), control_packet(True).open_root(net)])
    stages, stage_cells = [], []
    first = _build_direct_first_stage if direct else _build_compiled_first_stage
    before = net.next
    incoming, argument, stage = first(net, compiler, library.gate, 0, length, initial, incoming, 5)
    stages.append(stage)
    stage_cells.append([f'c{i}' for i in range(before, net.next)])
    for index in range(1, length):
        before = net.next
        incoming, argument, stage = _build_standard_stage(
            net, compiler, library.gate, index, length, initial, incoming, argument, 5)
        stages.append(stage)
        stage_cells.append([f'c{i}' for i in range(before, net.next)])
    finish(net, incoming)
    net.check()
    return BuiltDataflow(net, stages, stage_cells, initial, length, {}, program_cells,
                         perf_counter() - started, strategy, [])


def _host(initial, length, compiler, audit):
    values, events = [None] * length, []
    number = initial
    for index in range(length):
        with audit.timed('encode'):
            source = make_sim(number)
        graph = compiler.compile(*source)
        terminal = audit.reduce(graph, label=f'host-stage-{index}',
                                initial_categories={'compiled_program': len(graph.nodes)})
        with audit.timed('readout'):
            values[index] = list(decode_feedback(terminal, compiler))
        events.append({'stage': index, 'kind': 'readout', 'step': audit.work, 'value': values[index]})
        del graph, terminal
        if values[index][0] == 'BR':
            break
        number = values[index][1]
    return values, events, {'executed_only_W': audit.work, 'cleanup_only_W': 0, 'shared_or_wiring_W': 0}


def _native(initial, length, strategy, expected, compiler, audit):
    with audit.timed('construction'):
        built = _build_native(initial, length, strategy, compiler)
        anchors = _event_map(built)
        names = {cell: f'c{index}' for index, cell in enumerate(built.net.nodes)}
        owners = {names[cell]: 1 if expected[i] is not None else 2
                  for i, cells in enumerate(built.stage_cells) for cell in cells}
        initial_counts = Counter(owners.values())
        compiled = len(built.stages[0].get('compiled_cells', ()))
        categories = {'executed_stage_wiring': initial_counts[1] - compiled,
                      'skipped_stage_wiring': initial_counts[2], 'precompiled_first_program': compiled,
                      'shared_program': len(built.program_ids),
                      'continuation': len(built.net.nodes) - len(owners) - len(built.program_ids)}
    work = [0] * 8
    events = []

    def on_pair(step, pair, net):
        if step == 1 and built.stages[0].get('initial_activation'):
            events.append({'stage': 0, 'kind': 'activation', 'symbol': None, 'step': step})
        left, right = pair
        kinds = net.nodes[left], net.nodes[right]
        owner = owners.pop(left, 4) | owners.pop(right, 4)
        work[owner] += 1
        if owner != 4:
            for cell in range(net.next, net.next + RIGHT_SIZE[kinds]):
                owners[f'c{cell}'] = owner
        if kinds == ('g', 'g'):
            for cell in pair:
                anchor = anchors.get(cell)
                if anchor is not None:
                    index, kind, symbol = anchor
                    events.append({'stage': index, 'kind': kind, 'symbol': symbol, 'step': step})

    terminal = audit.reduce(built.net, label='native-dataflow', on_pair=on_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        # The independent reference builds the full output, retained code, enable
        # and completion contracts. Its compilation is verification overhead.
        target = terminal_reference(CoherentICCompiler(), expected)
        if not port_graph_isomorphic(terminal, target):
            raise ValueError('native dataflow normal form differs from the full terminal reference')
        _validate_native_events(events, expected)
        values = []
        for index in range(length):
            spec, _ = _root_component_spec(terminal, ('F', f'TASK_{index}_OUT'), False)
            value = None if spec.kinds == ('e',) else list(decode_feedback(spec.instantiate(), compiler))
            values.append(value)
    if sum(work) != audit.work:
        raise ValueError('dataflow lineage does not cover every primitive interaction')
    return values, events, {'executed_only_W': work[1], 'cleanup_only_W': work[2],
                            'shared_or_wiring_W': sum(work) - work[1] - work[2]}


def run(case, audit):
    initial, length, strategy = (case[key] for key in ('initial', 'length', 'strategy'))
    with audit.timed('compile'):
        compiler = _MeasuredCompiler(audit)
    expected = reference_results(initial, length)
    if strategy == 'host':
        values, events, lineage = _host(initial, length, compiler, audit)
    else:
        values, events, lineage = _native(initial, length, strategy, expected, compiler, audit)
    if values != expected:
        raise ValueError('decoded dataflow values differ from the independent SQ/BR recurrence')
    termination = next((index for index, row in enumerate(values) if row and row[0] == 'BR'), None)
    totals = audit.totals()
    if case.get('legacy') and tuple(totals[key] for key in ('I', 'W', 'P')) != LEGACY_COST[strategy][initial]:
        raise ValueError('dataflow smoke counters differ from the archived baseline')
    return {'output': {'results': values, 'termination_stage': termination}, 'events': events,
            'probe_count': 0, 'details': {'stage_interactions': lineage}}
