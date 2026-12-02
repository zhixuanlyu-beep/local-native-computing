"""Primitive prefix observer with path-sized request selectors."""

from itertools import accumulate

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_runtime import _erase, _frame, completion_gate
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_safe_program_activation import gate_port, loop
from ic_scale.observation import _decode, _tag, _target, answer, prefix_index, prefixes
from ic_scale.storage import digest
from lafont_ic_macro_builder import build_M, build_M_star, macro_connect

from .compact_selector import build_component, build_selector


def build_observer(depth, blocks):
    if not blocks or any(type(n) is not int or n < 1 for n in blocks) or sum(blocks) != depth:
        raise ValueError('positive block lengths must sum to depth')
    ends = tuple(accumulate(2**size - 1 for size in blocks))
    net = Net()
    launches = [build_M_star(net, 6) for _ in range(ends[-1])]
    record = build_M(net, ends[-1])
    macro_connect(net, record.principal, net.boundary('RECORD'))
    anchors = {}
    selector_cells = 0

    def unused():
        return net.cell('e'), 0

    def block_packet(prefix, block):
        nonlocal selector_cells
        width = blocks[block]
        start = ends[block - 1] if block else 0
        continues = block + 1 < len(blocks)
        tails = [tail for size in range(width) for tail in words(size)]
        rest = unused()
        for offset, tail in reversed(tuple(enumerate(tails))):
            query = prefix_index(prefix + tail)
            before = len(net.nodes)
            selector = build_selector(net, depth, query)
            cells = len(net.nodes) - before
            if cells != 2 * depth:
                raise ValueError('selector has a cell outside its addressed path and erasers')
            selector_cells += cells
            anchors[selector.principal[0]] = {'role': 'request', 'q': query, 'serial': start + offset}
            proposal = (block_packet(prefix + (tail + '1').ljust(width, '0'), block + 1)
                        if continues else unused())
            default = (block_packet(prefix + '0' * width, block + 1)
                       if continues and not offset else unused())
            rest = _frame(net, [selector.principal, selector.auxiliaries[0], _tag(net, query, depth),
                                rest, proposal, default])
        return rest

    macro_connect(net, block_packet('', 0), launches[0].principal)
    readers = []
    start = 0
    for end in ends:
        continues = end < ends[-1]
        accumulator = None
        for serial in range(start, end):
            address, returned, tag, rest, proposal, default = launches[serial].auxiliaries
            macro_connect(net, _frame(net, [address, returned]), net.boundary(f'REQ_{serial}'))
            incoming = build_M_star(net, 2)
            readers.append(incoming.principal[0])
            macro_connect(net, incoming.principal, net.boundary(f'RESP_{serial}'))
            ready, packet = incoming.auxiliaries
            control = build_M_star(net, 3)
            macro_connect(net, control.principal, packet)
            bit, select, selected = control.auxiliaries
            macro_connect(net, _frame(net, [tag, bit]), record.auxiliaries[serial])

            if continues:
                if accumulator is None:
                    accumulator = default
                else:
                    _erase(net, default)
                # A positive reply replaces the next-round candidate. The
                # fixed rest of the current block travels on its own wire.
                macro_connect(net, select, _frame(net, [proposal, accumulator]))
                accumulator = selected
            else:
                for port in (select, selected, proposal, default):
                    _erase(net, port)

            if serial + 1 < end:
                next_request, _ = gate_port(net, completion_gate(), ready, rest)
                macro_connect(net, next_request, launches[serial + 1].principal)
            else:
                _erase(net, rest)
                if continues:
                    _erase(net, ready)
                    macro_connect(net, accumulator, launches[serial + 1].principal)
                else:
                    done, gate = gate_port(net, completion_gate(), ready, loop(net))
                    macro_connect(net, done, net.boundary('DONE'))
                    anchors[gate] = {'role': 'completion'}
        start = end
    net.check()
    queries = sorted(event['q'] for event in anchors.values() if event['role'] == 'request')
    if queries != list(range(2**depth - 1)):
        raise ValueError('prewired requests omit or duplicate a prefix')
    return net, anchors, readers, selector_cells


def _attach(net, anchors, readers, replies, menus):
    for serial in range(len(readers)):
        for label in (f'REQ_{serial}', f'RESP_{serial}'):
            macro_connect(net, ('F', label), ('F', 'component-' + label))
    for event in anchors.values():
        if event['role'] == 'request':
            event['partner'] = menus[event['serial']]
    for cell, reply in replies.items():
        anchors[cell] = {**reply, 'partner': readers[reply['serial']]}
    dense = {cell: f'c{index}' for index, cell in enumerate(net.nodes)}
    return {dense[cell]: {**event, 'partner': dense.get(event.get('partner'))}
            for cell, event in anchors.items()}


def run(case, audit):
    depth, hidden, blocks = (case[key] for key in ('depth', 'hidden', 'blocks'))
    if len(hidden) != depth or set(hidden) - {'0', '1'}:
        raise ValueError('hidden input must be a binary word at the declared depth')
    with audit.timed('construction'):
        net, anchors, readers, selector_cells = build_observer(depth, blocks)
        observer_cells = len(net.nodes)
        signature = digest(GraphSpec.from_net(net).to_dict())
    questions = prefixes(depth)
    with audit.timed('encode'):
        table = tuple(answer(hidden, p) for p in questions)
    with audit.timed('construction'):
        _, replies, menus = build_component(table, len(readers), net=net, boundary_prefix='component-')
        anchors = _attach(net, anchors, readers, replies, menus)
        categories = {'observer': observer_cells, 'hidden_component': len(net.nodes) - observer_cells}
    del replies, menus
    events = []

    def observe_pair(step, pair, graph):
        if all(graph.nodes[cell] == 'g' for cell in pair):
            for cell, partner in zip(pair, reversed(pair)):
                event = anchors.get(cell)
                if event is not None and event['partner'] in (None, partner):
                    events.append({**event, 'cell': cell, 'partner': partner, 'step': step})

    terminal = audit.reduce(net, label='observation', on_pair=observe_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        record = _decode(terminal, len(readers), depth)
        if not port_graph_isomorphic(terminal, _target(record, depth)):
            raise ValueError('terminal contains a graph outside the completed record')
        candidates = [word for word in words(depth)
                      if all(answer(word, questions[query]) == reply for query, reply in record)]
    return {'output': {'done': True, 'record': record, 'candidates': candidates},
            'events': events, 'probe_count': len(record),
            'details': {'observer_sha256': signature, 'selector_cells': selector_cells}}
