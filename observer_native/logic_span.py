"""Collect coordinate, packet, and whole-graph normalization events."""

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_scale.observation import _decode, _target, prefix_index
from ic_scale.storage import digest
from lafont_ic_macro_builder import macro_connect

from .balanced_predicate import balance_requests, build_component as build_strict
from .balanced_transfer import prepare_frames
from .batch_observer import build_observer
from .predicate_component import build_component as build_fold
from .span import WaveSpec
from .stream import recover_prefix


def run(case, audit, *, literal=False, reverse=False):
    depth, hidden, blocks, layout = (case[key] for key in ('depth', 'hidden', 'blocks', 'layout'))
    if len(hidden) != depth:
        raise ValueError('hidden word length differs from the declared depth')
    with audit.timed('construction'):
        net, anchors, reply_readers, bundles = build_observer(depth, blocks)
        ready_anchors = prepare_frames(net, blocks, bundles, balanced=True)
        before = len(net.nodes)
    with audit.timed('encode'):
        build = {'frame': build_fold, 'strict': build_strict}[layout]
        _, replies, request_readers = build(hidden, len(reply_readers), net=net, boundary_prefix='component-')
    with audit.timed('construction'):
        requests = sorted((event['serial'], cell) for cell, event in anchors.items() if event['role'] == 'request')
        coordinates = balance_requests(net, [cell for _, cell in requests], request_readers, depth)
        for serial, cell in requests:
            anchors[cell]['partner'] = request_readers[serial]
        for serial, _ in requests:
            for label in (f'REQ_{serial}', f'RESP_{serial}'):
                macro_connect(net, ('F', label), ('F', 'component-' + label))
        anchors.update({cell: {**reply, 'partner': reply_readers[reply['serial']]} for cell, reply in replies.items()})
        if net.next != len(net.nodes):
            raise ValueError('the constructor removed a cell before graph capture')
        categories = {'observer': before, 'hidden_component': len(net.nodes) - before}
        spec = WaveSpec.from_net(net)
        if literal or reverse:
            spec = WaveSpec(spec.kinds, spec.boundaries, spec.wires, spec.cycles, literal, reverse)
    del net

    selected, issued = {}, {}
    events, transfers, ready_events, coordinate_events = [], [], [], []

    def observe_pair(step, pair, graph):
        left, right = pair
        if graph.nodes[left] != 'g' or graph.nodes[right] != 'g':
            return
        wave = len(graph.wave_sizes)
        for cell, partner in ((left, right), (right, left)):
            location = coordinates.get(cell)
            if location is not None:
                serial, index = location
                coordinate_events.append({'serial': serial, 'index': index, 'cell': cell,
                                          'partner': partner, 'step': step, 'wave': wave})
            bundle = bundles.get(cell)
            if bundle is not None and bundle['partner'] == partner:
                selected[bundle['block']] = bundle['bits']
                transfers.append({**bundle, 'cell': cell, 'step': step, 'wave': wave})
            ready = ready_anchors.get(cell)
            if ready is not None and ready['partner'] == partner:
                ready_events.append({**ready, 'cell': cell, 'step': step, 'wave': wave})
            anchor = anchors.get(cell)
            if anchor is None or anchor.get('partner', partner) != partner:
                continue
            event = {**anchor, 'cell': cell, 'partner': partner, 'step': step, 'wave': wave}
            if event['role'] == 'request':
                block = event['block']
                prefix = ''.join(selected[i] for i in range(block))
                event['q'] = issued[event['serial']] = prefix_index(prefix + event['tail'])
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
            'events': events, 'probe_count': len(record), 'wave_sizes': terminal.wave_sizes,
            'details': {'block_chunks': chunks, 'transfers': transfers, 'ready': ready_events,
                        'coordinates': coordinate_events}}
