"""Native prefix observation using the M21 request and reply protocol."""

from functools import cache

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_model import RULES as M21_RULES, expected_record
from ic_m21_runtime import (
    _atom, _erase, _frame, build_case as build_m21, build_component,
    build_expected_terminal, completion_gate, decode_terminal,
)
from ic_primitive_port_verifier import Net
from ic_program_suspension import append_spec
from ic_research_artifacts import GraphSpec
from ic_safe_program_activation import gate_port, loop, take
from lafont_ic_macro_builder import build_M, build_M_star, build_menu, build_selector, macro_connect

from .storage import digest


M21_COST = {('01', 'adaptive'): (96, 71, 96), ('11', 'adaptive'): (96, 72, 96),
            ('00', 'fixed_q1q2'): (88, 60, 88), ('10', 'fixed_q1q2'): (88, 62, 88)}


def prefix_index(prefix):
    return int('1' + prefix, 2) - 1


@cache
def prefixes(depth):
    return tuple(bin(index + 1)[3:] for index in range(2**depth - 1))


def answer(hidden, prefix):
    return int(hidden[len(prefix)]) if hidden.startswith(prefix) else 0


@cache
def analytical_check(depth):
    questions = prefixes(depth)
    for prefix in questions:
        left, right = ((prefix + bit).ljust(depth, '0') for bit in '01')
        distinct = [probe for probe in questions if answer(left, probe) != answer(right, probe)]
        if distinct != [prefix]:
            raise ValueError('fixed-probe lower-bound witness differs')
    if depth == 2:
        for rule, bits in M21_RULES.items():
            if tuple(answer(rule[1:], q) for q in questions) != bits:
                raise ValueError('depth-two component differs from the M21 rule table')
    return {'adaptive_probes': depth, 'complete_fixed_probes': len(questions)}


def oracle(hidden, strategy):
    depth = len(hidden)
    if strategy == 'adaptive':
        queries = [hidden[:index] for index in range(depth)]
    else:
        count = {'passive': 0, 'fixed-d': depth, 'fixed-all': 2**depth - 1}[strategy]
        queries = prefixes(depth)[:count]
    return [[prefix_index(query), answer(hidden, query)] for query in queries]


def _tag(net, query, depth):
    return _frame(net, [loop(net) if bit == '1' else (net.cell('e'), 0)
                        for bit in f'{query:0{depth}b}'])


def _record_frame(net, query, result, depth):
    return _frame(net, [_tag(net, query, depth), loop(net) if result else (net.cell('e'), 0)])


def _build_observer(depth, strategy, count, reverse_branch):
    net, anchors = Net(), {}

    def complete(ready):
        output, cell = gate_port(net, completion_gate(), ready, loop(net))
        macro_connect(net, output, net.boundary('DONE'))
        anchors[cell] = {'role': 'completion'}

    if count == 0:
        complete(net.boundary('READY'))
        return net, anchors, []

    adaptive = strategy == 'adaptive'
    launch = [build_M_star(net, 4) for _ in range(count)]

    def request(query, serial, prefix=None):
        selector = build_selector(net, len(prefixes(depth)), query + 1)
        anchors[selector.principal[0]] = {'role': 'request', 'q': query, 'serial': serial}
        if prefix is not None and serial + 1 < count:
            order = '01' if reverse_branch else '10'
            children = [prefix + bit for bit in order]
            menu = build_menu(net, [request(prefix_index(child), serial + 1, child)
                                    for child in children]).principal
        else:
            menu = (net.cell('e'), 0)
        return _frame(net, [selector.principal, selector.auxiliaries[0], _tag(net, query, depth), menu])

    macro_connect(net, request(0, 0, '' if adaptive else None), launch[0].principal)
    record = build_M(net, count)
    macro_connect(net, record.principal, net.boundary('RECORD'))
    readers = []
    for serial, (launch_frame, slot) in enumerate(zip(launch, record.auxiliaries)):
        selector_in, selector_out, tag, child_menu = launch_frame.auxiliaries
        macro_connect(net, _frame(net, [selector_in, selector_out]), net.boundary(f'REQ_{serial}'))
        incoming = build_M_star(net, 2)
        readers.append(incoming.principal[0])
        macro_connect(net, incoming.principal, net.boundary(f'RESP_{serial}'))
        ready, packet = incoming.auxiliaries
        control = build_M_star(net, 3)
        macro_connect(net, control.principal, packet)
        bit, selector, selected = control.auxiliaries
        macro_connect(net, _frame(net, [tag, bit]), slot)
        if adaptive and serial + 1 < count:
            macro_connect(net, selector, child_menu)
            macro_connect(net, selected, launch[serial + 1].principal)
            _erase(net, ready)
        else:
            for port in (selector, selected, child_menu):
                _erase(net, port)
            if serial + 1 == count:
                complete(ready)
            else:
                next_request = request(serial + 1, serial + 1)
                next_output, _ = gate_port(net, completion_gate(), ready, next_request)
                macro_connect(net, next_output, launch[serial + 1].principal)
    net.check()
    return net, anchors, readers


def _build(depth, strategy, hidden, reverse_branch, audit):
    count = {'passive': 0, 'fixed-d': depth, 'fixed-all': 2**depth - 1,
             'adaptive': depth}[strategy]
    with audit.timed('encode'):
        table = tuple(answer(hidden, prefix) for prefix in prefixes(depth))
    with audit.timed('construction'):
        observer, anchors, readers = _build_observer(depth, strategy, count, reverse_branch)
        observer_count = len(observer.nodes)
        component, replies, menus = build_component(table, count)
        spec = GraphSpec.from_net(component)
        bindings = {label: take(observer, ('F', label)) for label in spec.boundaries}
        names = dict(zip(component.nodes, append_spec(spec, observer, bindings), strict=True))
        for cell, event in anchors.items():
            if event['role'] == 'request':
                event['partner'] = names[menus[event['serial']]]
        for cell, event in replies.items():
            anchors[names[cell]] = {**event, 'partner': readers[event['serial']]}
    return observer, anchors, {'observer': observer_count, 'hidden_component': len(spec.kinds)}


def _decode(net, count, depth):
    def unpack(root, width):
        if width == 1:
            return [root]
        cell, port = root
        if port != 0 or net.nodes[cell] != 'g':
            raise ValueError('native record frame differs')
        return unpack(net.adj[(cell, 1)], width - 1) + [net.adj[(cell, 2)]]

    if _atom(net, net.adj[('F', 'DONE')]) != 1:
        raise ValueError('native observer did not complete')
    if not count:
        return []
    record = []
    for item in unpack(net.adj[('F', 'RECORD')], count):
        tag, bit = unpack(item, 2)
        query = int(''.join(str(_atom(net, entry)) for entry in unpack(tag, depth)), 2)
        record.append([query, _atom(net, bit)])
    return record


def _target(record, depth):
    net = Net()
    macro_connect(net, loop(net), net.boundary('DONE'))
    if record:
        root = _frame(net, [_record_frame(net, query, bit, depth) for query, bit in record])
        macro_connect(net, root, net.boundary('RECORD'))
    net.check()
    return net


def run(case, audit, *, reverse_branch=False):
    depth, hidden, strategy = (case[key] for key in ('depth', 'hidden', 'strategy'))
    legacy = case.get('legacy_strategy')
    proof = analytical_check(depth)
    if legacy:
        rule = f'H{hidden}'
        with audit.timed('construction'):
            built = build_m21(rule, legacy, reverse_branch=reverse_branch)
        graph, anchors = built.net, built.event_map
        count = len(built.observer_summary.kinds)
        categories = {'observer': count, 'hidden_component': len(graph.nodes) - count}
        reference = expected_record({'name': f'{rule}-{legacy}-fifo', 'rule': rule,
                                     'strategy': legacy, 'schedule': 'fifo', 'seed': None})
        expected = reference['terminal_record']
        candidates = [entry[1:] for entry in reference['partition']]
    else:
        graph, anchors, categories = _build(depth, strategy, hidden, reverse_branch, audit)
        expected = oracle(hidden, strategy)
        domain = (f'{index:0{depth}b}' for index in range(2**depth))
        candidates = [other for other in domain if oracle(other, strategy) == expected]
        if strategy in ('adaptive', 'fixed-all') and candidates != [hidden]:
            raise ValueError('a complete observation strategy fails to identify the hidden behavior')
    # GraphSpec assigns dense IDs in the same insertion order as these anchors.
    rename = {cell: f'c{index}' for index, cell in enumerate(graph.nodes)}
    anchors = {rename[cell]: {**anchor, 'partner': rename.get(anchor.get('partner'))}
               for cell, anchor in anchors.items()}
    events = []

    def on_pair(step, pair, net):
        if net.nodes[pair[0]] != 'g' or net.nodes[pair[1]] != 'g':
            return
        for cell, partner in zip(pair, reversed(pair)):
            event = anchors.get(cell)
            if event is not None and event['partner'] in (None, partner):
                events.append({**event, 'partner': partner, 'step': step, 'cell': cell})

    terminal = audit.reduce(graph, label='observation', on_pair=on_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        observed = decode_terminal(terminal) if legacy else _decode(terminal, len(expected), depth)
        target = build_expected_terminal(expected) if legacy else _target(expected, depth)
        if observed != expected or not port_graph_isomorphic(terminal, target):
            raise ValueError('native observer terminal differs from the prefix oracle')
        expected_events = [(role, serial, query) for serial, (query, _) in enumerate(expected)
                           for role in ('request', 'response')]
        actual_events = [(event['role'], event.get('serial'), event.get('q')) for event in events]
        if actual_events != expected_events + [('completion', None, None)]:
            raise ValueError('native observer events differ from the prefix oracle')
        if observed != [[event['q'], event['bit']] for event in events if event['role'] == 'response']:
            raise ValueError('native observer reply events differ from the terminal record')
    totals = audit.totals()
    if legacy and tuple(totals[key] for key in ('I', 'W', 'P')) != M21_COST[(hidden, legacy)]:
        raise ValueError('legacy observer cost differs from the M21 FIFO archive')
    return {'output': {'done': True, 'record': observed, 'candidates': candidates},
            'comparison_output': {'done': True, 'candidates': candidates},
            'events': events, 'probe_count': len(observed), 'details': {'analytic': proof}}
