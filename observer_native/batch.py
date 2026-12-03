"""Record physical request readiness while reducing a barrier observer."""

from collections import deque
from dataclasses import dataclass

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_research_artifacts import GraphSpec
from ic_scale.observation import _decode, _target, prefix_index
from ic_scale.storage import digest
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import macro_connect

from .batch_observer import build_observer
from .predicate_component import build_component
from .predicate_splice import PredicateNet
from .stream import recover_prefix


class _Readiness:
    def __init__(self, schedule, groups):
        super().__init__(schedule)
        self._groups = iter(groups) if schedule.policy == 'witness' else iter(())
        self._holding = next(self._groups, ())
        self._release = deque()
        self._serials = {pair: serial for serial, pair in enumerate(pair for group in groups for pair in group)}
        self.activations = {}

    def link(self, first, second):
        super().link(first, second)
        if first[1] != 0 or second[1] != 0:
            return
        serial = self._serials.get(tuple(sorted((first[0], second[0]))))
        if serial is not None:
            if serial in self.activations:
                raise ValueError('a request pair activated more than once')
            self.activations[serial] = self._steps + 1 if self._audit_started else 0

    def next_active(self):
        if self.schedule.policy != 'witness':
            return super().next_active()
        if self._release:
            return self._release.popleft()
        if self._holding and all(self._pair_is_current(pair) for pair in self._holding):
            self._release.extend(self._holding)
            self._holding = next(self._groups, ())
            return self._release.popleft()
        for pair in self._active_pairs:
            if pair not in self._serials and self._pair_is_current(pair):
                return pair
        if self._holding:
            raise ValueError('witness stalled before a whole block was simultaneously active')
        return None


class _ObservedNet(_Readiness, PredicateNet):
    pass


class _ObservedLiteralNet(_Readiness, ScheduledNet):
    pass


@dataclass(frozen=True)
class _ObservedSpec(GraphSpec):
    groups: tuple = ()
    literal: bool = False

    def instantiate(self, net=None, bindings=None):
        reducer = _ObservedLiteralNet if self.literal else _ObservedNet
        return super().instantiate(reducer(net.schedule, self.groups), bindings)


def run(case, audit, *, literal=False):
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
        groups = [[] for _ in blocks]
        for cell, event in anchors.items():
            event['partner'] = None
            if event['role'] == 'request':
                partner = request_readers[event['serial']]
                event['partner'] = partner
                groups[event['block']].append(tuple(sorted((cell, partner))))
        for serial in range(len(reply_readers)):
            for label in (f'REQ_{serial}', f'RESP_{serial}'):
                macro_connect(net, ('F', label), ('F', 'component-' + label))
        anchors.update({cell: {**reply, 'partner': reply_readers[reply['serial']]}
                        for cell, reply in replies.items()})
        if net.next != len(net.nodes):
            raise ValueError('the constructor removed a cell before graph capture')
        categories = {'observer': before, 'hidden_component': len(net.nodes) - before}
        graph = GraphSpec.from_net(net)
        spec = _ObservedSpec(graph.kinds, graph.boundaries, graph.wires, graph.cycles,
                             tuple(map(tuple, groups)), literal)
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
            'details': {'observer_sha256': signature, 'block_chunks': chunks, 'transfers': transfers,
                        'activation_cuts': [terminal.activations.get(i) for i in range(len(record))]}}
