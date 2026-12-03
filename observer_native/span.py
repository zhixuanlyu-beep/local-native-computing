"""Measure eager primitive waves of the serial and batch prefix observers."""

from collections import deque
from dataclasses import dataclass

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_scale.observation import _decode, _target, prefix_index
from ic_scale.storage import digest
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import macro_connect

from .balanced_transfer import prepare_frames
from .batch_observer import build_observer as build_batch
from .predicate_component import build_component
from .predicate_splice import PredicateNet
from .stream import recover_prefix
from .stream_observer import build_observer as build_serial


class _Waves:
    def __init__(self, schedule, reverse):
        super().__init__(schedule)
        self.reverse_wave = reverse
        self.wave_sizes = []
        self._current_wave = deque()

    def next_active(self):
        if not self._current_wave:
            snapshot = sorted(self._snapshot(), reverse=self.reverse_wave)
            if not snapshot:
                return None
            self.wave_sizes.append(len(snapshot))
            self._current_wave.extend(snapshot)
        return self._current_wave.popleft()


class _WaveFast(_Waves, PredicateNet):
    def _snapshot(self):
        return self._active_pairs


class _WaveLiteral(_Waves, ScheduledNet):
    def _snapshot(self):
        return Net.active(self)


@dataclass(frozen=True)
class WaveSpec(GraphSpec):
    literal: bool = False
    reverse: bool = False

    def instantiate(self, net=None, bindings=None):
        reducer = _WaveLiteral if self.literal else _WaveFast
        return super().instantiate(reducer(net.schedule, self.reverse), bindings)


def run(case, audit, *, literal=False, reverse=False):
    depth, hidden, blocks, layout = (case[key] for key in ('depth', 'hidden', 'blocks', 'layout'))
    if len(hidden) != depth or set(hidden) - {'0', '1'}:
        raise ValueError('hidden input must be a binary word at the declared depth')
    with audit.timed('construction'):
        build = {'serial': build_serial, 'batch': build_batch, 'balanced': build_batch}[layout]
        net, anchors, reply_readers, bundles = build(depth, blocks)
        ready_anchors = prepare_frames(net, blocks, bundles, balanced=layout == 'balanced')
        before = len(net.nodes)
        signature = digest([list(net.nodes.items()), list(net.adj.items()), sorted(net.free), net.cycles])
    with audit.timed('encode'):
        _, replies, request_readers = build_component(hidden, len(reply_readers), net=net,
                                                       boundary_prefix='component-')
    with audit.timed('construction'):
        for event in anchors.values():
            event['partner'] = request_readers[event['serial']] if event['role'] == 'request' else None
        for serial in range(len(reply_readers)):
            for label in (f'REQ_{serial}', f'RESP_{serial}'):
                macro_connect(net, ('F', label), ('F', 'component-' + label))
        anchors.update({cell: {**reply, 'partner': reply_readers[reply['serial']]}
                        for cell, reply in replies.items()})
        if net.next != len(net.nodes):
            raise ValueError('the constructor removed a cell before graph capture')
        categories = {'observer': before, 'hidden_component': len(net.nodes) - before}
        graph = GraphSpec.from_net(net)
        spec = WaveSpec(graph.kinds, graph.boundaries, graph.wires, graph.cycles, literal, reverse)
    del net

    selected, issued = {}, {}
    events, transfers, ready_events = [], [], []

    def observe_pair(step, pair, graph):
        left, right = pair
        if graph.nodes[left] != 'g' or graph.nodes[right] != 'g':
            return
        wave = len(graph.wave_sizes)
        for cell, partner in ((left, right), (right, left)):
            bundle = bundles.get(cell)
            if bundle is not None and bundle['partner'] == partner:
                selected[bundle['block']] = bundle['bits']
                transfers.append({**bundle, 'cell': cell, 'step': step, 'wave': wave})
            ready = ready_anchors.get(cell)
            if ready is not None and ready['partner'] == partner:
                ready_events.append({**ready, 'cell': cell, 'step': step, 'wave': wave})
            anchor = anchors.get(cell)
            if anchor is None or anchor['partner'] not in (None, partner):
                continue
            event = {**anchor, 'cell': cell, 'partner': partner, 'step': step, 'wave': wave}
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
            'events': events, 'probe_count': len(record), 'wave_sizes': terminal.wave_sizes,
            'details': {'observer_sha256': signature, 'block_chunks': chunks, 'transfers': transfers,
                        'ready': ready_events}}
