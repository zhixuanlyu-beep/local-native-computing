"""Audit prefix probes whose prior coordinates arrive through native block bundles."""

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_observer_rounds import words
from ic_scale.observation import _decode, _target, prefix_index
from ic_scale.storage import digest
from lafont_ic_macro_builder import macro_connect

from .predicate_component import build_component
from .predicate_splice import PredicateGraphSpec
from .stream_observer import build_observer


def recover_prefix(record, blocks):
    """Read the unique prefix path from a complete transcript, without domain enumeration."""
    known = ''
    start = 0
    chunks = []
    for width in blocks:
        expected = [prefix_index(known + tail) for length in range(width) for tail in words(length)]
        stop = start + len(expected)
        segment = record[start:stop]
        if [entry[0] for entry in segment] != expected:
            raise ValueError('terminal transcript does not query the whole block for its learned prefix')
        answers = dict(segment)
        begin = len(known)
        for _ in range(width):
            known += str(answers[prefix_index(known)])
        chunks.append(known[begin:])
        start = stop
    if start != len(record):
        raise ValueError('terminal transcript contains queries outside the plan')
    return known, chunks


def run(case, audit):
    depth, hidden, blocks = (case[key] for key in ('depth', 'hidden', 'blocks'))
    if len(hidden) != depth or set(hidden) - {'0', '1'}:
        raise ValueError('hidden input must be a binary word at the declared depth')
    with audit.timed('construction'):
        net, anchors, reply_readers, bundles = build_observer(depth, blocks)
        before = len(net.nodes)
        signature = digest([list(net.nodes.items()), list(net.adj.items()), sorted(net.free), net.cycles])
    with audit.timed('encode'):
        _, replies, request_readers = build_component(hidden, len(reply_readers), net=net,
                                                       boundary_prefix='component-')
    with audit.timed('construction'):
        for serial in range(len(reply_readers)):
            for label in (f'REQ_{serial}', f'RESP_{serial}'):
                macro_connect(net, ('F', label), ('F', 'component-' + label))
        for event in anchors.values():
            event['partner'] = request_readers[event['serial']] if event['role'] == 'request' else None
        for cell, reply in replies.items():
            anchors[cell] = {**reply, 'partner': reply_readers[reply['serial']]}
        if net.next != len(net.nodes):
            raise ValueError('the constructor removed a cell before graph capture')
        categories = {'observer': before, 'hidden_component': len(net.nodes) - before}
        spec = PredicateGraphSpec.from_net(net)
    del net

    selected, issued = {}, {}
    events, transfers = [], []

    def observe_pair(step, pair, graph):
        left, right = pair
        if graph.nodes[left] != 'g' or graph.nodes[right] != 'g':
            return
        for cell, partner in ((left, right), (right, left)):
            bundle = bundles.get(cell)
            if bundle is not None and bundle['partner'] == partner:
                selected[bundle['block']] = bundle['bits']
                transfers.append({**bundle, 'cell': cell, 'step': step})
            anchor = anchors.get(cell)
            if anchor is None or anchor['partner'] not in (None, partner):
                continue
            event = {**anchor, 'cell': cell, 'partner': partner, 'step': step}
            if event['role'] == 'request':
                block, tail = event['block'], event['tail']
                query = prefix_index(''.join(selected[i] for i in range(block)) + tail) if all(
                    i in selected for i in range(block)) else None
                event['q'] = issued[event['serial']] = query
            elif event['role'] == 'response':
                event['q'] = issued.get(event['serial'])
            events.append(event)

    terminal = audit.reduce(spec, label='observation', on_pair=observe_pair, event_log=events,
                            initial_categories=categories)
    with audit.timed('readout'):
        raw = _decode(terminal, len(reply_readers), depth)
        if any(not 1 <= tag < 2**depth for tag, _ in raw):
            raise ValueError('terminal tag does not encode an admissible prefix plus one')
        if not port_graph_isomorphic(terminal, _target(raw, depth)):
            raise ValueError('terminal contains a graph outside the completed native record')
        record = [[tag - 1, bit] for tag, bit in raw]
        identified, chunks = recover_prefix(record, blocks)
    return {'output': {'done': True, 'record': record, 'candidates': [identified]},
            'events': events, 'probe_count': len(record),
            'details': {'observer_sha256': signature, 'block_chunks': chunks, 'transfers': transfers}}
