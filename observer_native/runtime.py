"""Compile complete prefix-query batches as a single primitive observer."""

from itertools import accumulate

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_runtime import _erase, _frame, build_component, completion_gate
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_program_suspension import append_spec
from ic_research_artifacts import GraphSpec
from ic_safe_program_activation import gate_port, loop, take
from ic_scale.observation import _decode, _tag, _target, answer, prefix_index, prefixes
from ic_scale.storage import digest
from lafont_ic_macro_builder import build_M, build_M_star, build_selector, macro_connect


def _continuation_menu(net, proposal, current):
    return _frame(net, [proposal, current])


def build_observer(depth, blocks):
    """Build the observer from depth and block lengths, before encoding a word."""
    if not blocks or any(type(size) is not int or size < 1 for size in blocks) or sum(blocks) != depth:
        raise ValueError('positive block lengths must sum to depth')
    ends = tuple(accumulate(2**size - 1 for size in blocks))
    count = ends[-1]
    net = Net()
    launches = [build_M_star(net, 6) for _ in range(count)]
    terminals = build_M(net, count)
    macro_connect(net, terminals.principal, net.boundary('RECORD'))
    anchors = {}

    def unused():
        return net.cell('e'), 0

    def block_packet(prefix, round_index):
        width = blocks[round_index]
        start = ends[round_index - 1] if round_index else 0
        next_exists = round_index < len(blocks) - 1
        queries = [tail for size in range(width) for tail in words(size)]
        rest = unused()
        for offset, tail in reversed(tuple(enumerate(queries))):
            query = prefix_index(prefix + tail)
            selector = build_selector(net, 2**depth - 1, query + 1)
            anchors[selector.principal[0]] = {'role': 'request', 'q': query, 'serial': start + offset}
            proposal = (block_packet(prefix + (tail + '1').ljust(width, '0'), round_index + 1)
                        if next_exists else unused())
            default = (block_packet(prefix + '0' * width, round_index + 1)
                       if next_exists and offset == 0 else unused())
            rest = _frame(net, [selector.principal, selector.auxiliaries[0], _tag(net, query, depth),
                                rest, proposal, default])
        return rest

    macro_connect(net, block_packet('', 0), launches[0].principal)
    readers = []
    for block_number, end in enumerate(ends):
        start = ends[block_number - 1] if block_number else 0
        next_exists = block_number < len(blocks) - 1
        accumulator = None
        for serial in range(start, end):
            send, returned, tag, rest, proposal, default = launches[serial].auxiliaries
            macro_connect(net, _frame(net, [send, returned]), net.boundary(f'REQ_{serial}'))
            incoming = build_M_star(net, 2)
            readers.append(incoming.principal[0])
            macro_connect(net, incoming.principal, net.boundary(f'RESP_{serial}'))
            ready, packet = incoming.auxiliaries
            control = build_M_star(net, 3)
            macro_connect(net, control.principal, packet)
            bit, select, selected = control.auxiliaries
            macro_connect(net, _frame(net, [tag, bit]), terminals.auxiliaries[serial])

            if next_exists:
                if accumulator is None:
                    accumulator = default
                else:
                    _erase(net, default)
                # The last positive reply in breadth-first order uniquely
                # determines the new prefix. A zero keeps the current choice.
                macro_connect(net, select, _continuation_menu(net, proposal, accumulator))
                accumulator = selected
            else:
                for port in (select, selected, proposal, default):
                    _erase(net, port)

            if serial + 1 < end:
                next_request, _ = gate_port(net, completion_gate(), ready, rest)
                macro_connect(net, next_request, launches[serial + 1].principal)
            else:
                _erase(net, rest)
                if next_exists:
                    _erase(net, ready)
                    macro_connect(net, accumulator, launches[serial + 1].principal)
                else:
                    done, gate = gate_port(net, completion_gate(), ready, loop(net))
                    macro_connect(net, done, net.boundary('DONE'))
                    anchors[gate] = {'role': 'completion'}
    net.check()
    return net, anchors, readers


def run(case, audit):
    depth, hidden, blocks = (case[key] for key in ('depth', 'hidden', 'blocks'))
    if len(hidden) != depth or set(hidden) - {'0', '1'}:
        raise ValueError('hidden input must be a binary word at the declared depth')
    with audit.timed('construction'):
        observer, anchors, readers = build_observer(depth, blocks)
        observer_spec = GraphSpec.from_net(observer)
    with audit.timed('encode'):
        table = tuple(answer(hidden, prefix) for prefix in prefixes(depth))
        component, replies, menus = build_component(table, len(readers))
    with audit.timed('construction'):
        component_spec = GraphSpec.from_net(component)
        bindings = {label: take(observer, ('F', label)) for label in component_spec.boundaries}
        renamed = dict(zip(component.nodes, append_spec(component_spec, observer, bindings), strict=True))
        for anchor in anchors.values():
            if anchor['role'] == 'request':
                anchor['partner'] = renamed[menus[anchor['serial']]]
        for cell, event in replies.items():
            anchors[renamed[cell]] = {**event, 'partner': readers[event['serial']]}
        dense = {cell: f'c{index}' for index, cell in enumerate(observer.nodes)}
        anchors = {dense[cell]: {**event, 'partner': dense.get(event.get('partner'))}
                   for cell, event in anchors.items()}

    events = []

    def observe_pair(step, pair, net):
        if all(net.nodes[cell] == 'g' for cell in pair):
            for cell, partner in zip(pair, reversed(pair)):
                event = anchors.get(cell)
                if event is not None and event['partner'] in (None, partner):
                    events.append({**event, 'cell': cell, 'partner': partner, 'step': step})

    terminal = audit.reduce(observer, label='observation', on_pair=observe_pair, event_log=events,
                            initial_categories={'observer': len(observer_spec.kinds),
                                                'hidden_component': len(component_spec.kinds)})
    with audit.timed('readout'):
        record = _decode(terminal, len(readers), depth)
        if not port_graph_isomorphic(terminal, _target(record, depth)):
            raise ValueError('complete observer terminal differs from the record topology')
        candidates = [word for word in words(depth)
                      if all(answer(word, prefixes(depth)[q]) == bit for q, bit in record)]
    return {'output': {'done': True, 'record': record, 'candidates': candidates},
            'comparison_output': {'done': True, 'candidates': candidates},
            'events': events, 'probe_count': len(record),
            'details': {'observer_sha256': digest(observer_spec.to_dict())}}
