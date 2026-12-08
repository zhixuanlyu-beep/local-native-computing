"""Single-net prefix observation with coordinate-wise native predicates."""

from itertools import accumulate

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_runtime import _erase, _frame, completion_gate
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import gate_port, loop
from ic_scale.observation import _decode, _tag, _target, answer, prefix_index, prefixes
from ic_scale.storage import digest
from lafont_ic_macro_builder import build_M, build_M_star, macro_connect

from .predicate_component import build_component, query_packet
from .predicate_splice import PredicateGraphSpec


def build_observer(depth, blocks):
    if (depth < 2 or not blocks or any(type(n) is not int or n < 1 for n in blocks)
            or sum(blocks) != depth):
        raise ValueError('positive block lengths must sum to a depth of at least two')
    ends = tuple(accumulate(2**size - 1 for size in blocks))
    net, anchors, readers = Net(), {}, []
    launches = [build_M_star(net, 5) for _ in range(ends[-1])]
    record = build_M(net, ends[-1])
    macro_connect(net, record.principal, net.boundary('RECORD'))
    query_cells = 0

    def empty():
        return net.cell('e'), 0

    def block_packet(prefix, block):
        nonlocal query_cells
        width = blocks[block]
        start = ends[block - 1] if block else 0
        continues = block + 1 < len(blocks)
        tails = [tail for size in range(width) for tail in words(size)]
        rest = empty()
        for i, tail in reversed(tuple(enumerate(tails))):
            probe = prefix + tail
            query = prefix_index(probe)
            before = len(net.nodes)
            request = query_packet(net, probe, depth)
            query_cells += len(net.nodes) - before
            anchors[request[0]] = {'role': 'request', 'q': query, 'serial': start + i}
            proposal = (block_packet(prefix + (tail + '1').ljust(width, '0'), block + 1)
                        if continues else empty())
            default = (block_packet(prefix + '0' * width, block + 1)
                       if continues and i == 0 else empty())
            rest = _frame(net, [request, _tag(net, query, depth), rest, proposal, default])
        return rest

    macro_connect(net, block_packet('', 0), launches[0].principal)
    start = 0
    for end in ends:
        continues = end < ends[-1]
        accumulator = None
        for serial in range(start, end):
            address, tag, rest, proposal, default = launches[serial].auxiliaries
            macro_connect(net, address, net.boundary(f'REQ_{serial}'))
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
                # Reply bits choose only the next block, and the fixed rest
                # of the current block stays on its own ready-gated wire.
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
    if sorted(event['q'] for event in anchors.values() if event['role'] == 'request') != list(range(2**depth - 1)):
        raise ValueError('prewired requests omit or duplicate a prefix')
    return net, anchors, readers, query_cells


def run(case, audit):
    depth, hidden, blocks = (case[name] for name in ('depth', 'hidden', 'blocks'))
    if len(hidden) != depth or set(hidden) - {'0', '1'}:
        raise ValueError('hidden input must be a binary word at the declared depth')
    with audit.timed('construction'):
        net, anchors, readers, query_cells = build_observer(depth, blocks)
        before = len(net.nodes)
        signature = digest([list(net.nodes.items()), list(net.adj.items()), sorted(net.free), net.cycles])
    with audit.timed('encode'):
        _, reply_events, request_readers = build_component(hidden, len(readers), net=net,
                                                            boundary_prefix='component-')
    with audit.timed('construction'):
        for serial in range(len(readers)):
            for label in (f'REQ_{serial}', f'RESP_{serial}'):
                macro_connect(net, ('F', label), ('F', 'component-' + label))
        for event in anchors.values():
            if event['role'] == 'request':
                event['partner'] = request_readers[event['serial']]
        for cell, reply in reply_events.items():
            anchors[cell] = {**reply, 'partner': readers[reply['serial']]}
        # Compilation allocates consecutive IDs and removes only wire proxies.
        # GraphSpec reconstructs those same IDs in cell-insertion order.
        if net.next != len(net.nodes):
            raise ValueError('the component removed a cell during construction')
        for event in anchors.values():
            event.setdefault('partner', None)
        categories = {'observer': before, 'hidden_component': len(net.nodes) - before}

    issued, events = {}, []

    def observe_pair(step, pair, graph):
        left, right = pair
        if graph.nodes[left] != 'g' or graph.nodes[right] != 'g':
            return
        for cell, partner in ((left, right), (right, left)):
            anchor = anchors.get(cell)
            if anchor is None or anchor['partner'] not in (None, partner):
                continue
            event = {**anchor, 'cell': cell, 'partner': partner, 'step': step}
            if event['role'] == 'request':
                issued[event['serial']] = event['q']
            elif event['role'] == 'response':
                # A response belongs to its physical serial slot. Its query
                # label comes from that slot's observed launch.
                event['q'] = issued.get(event['serial'])
            events.append(event)

    with audit.timed('construction'):
        spec = PredicateGraphSpec.from_net(net)
    del net
    terminal = audit.reduce(spec, label='observation', on_pair=observe_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        record = _decode(terminal, len(readers), depth)
        if not port_graph_isomorphic(terminal, _target(record, depth)):
            raise ValueError('terminal contains a graph outside the completed record')
        questions = prefixes(depth)
        candidates = [word for word in words(depth)
                      if all(answer(word, questions[q]) == bit for q, bit in record)]
    return {'output': {'done': True, 'record': record, 'candidates': candidates},
            'events': events, 'probe_count': len(record),
            'details': {'observer_sha256': signature, 'query_cells': query_cells}}
