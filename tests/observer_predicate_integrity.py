"""Falsification checks for the structured native prefix predicate."""

import unittest
from unittest.mock import patch

from ic_m21_runtime import _atom, _erase, _frame
from ic_native_control_packets import control_packet
from ic_observer_rounds import words
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_safe_program_activation import loop, take
from ic_scale.storage import read
from ic_schedule_audit import Schedule, ScheduledNet
from lafont_ic_macro_builder import build_M_star, macro_connect
from observer_native.predicate import build_observer
from observer_native.predicate_campaign import PROTOCOL, execute, inventory
from observer_native.predicate_component import build_component, query_packet
from observer_native.predicate_splice import PredicateGraphSpec


def literal_query(hidden, prefix):
    net, _, _ = build_component(hidden, 1)
    macro_connect(net, query_packet(net, prefix, len(hidden)), ('F', 'REQ_0'))
    response = build_M_star(net, 2)
    macro_connect(net, ('F', 'RESP_0'), response.principal)
    ready, packet = response.auxiliaries
    macro_connect(net, ready, net.boundary('READY'))
    control = build_M_star(net, 3)
    macro_connect(net, packet, control.principal)
    bit, selector, returned = control.auxiliaries
    macro_connect(net, bit, net.boundary('BIT'))
    _erase(net, selector)
    _erase(net, returned)
    for _ in range(1000):
        pairs = net.active()
        if not pairs:
            return (_atom(net, net.adj['F', 'READY']), _atom(net, net.adj['F', 'BIT']), len(net.nodes))
        net.reduce(*pairs[0])
    raise AssertionError('literal predicate did not reach its terminal')


def internal_matchings(ports):
    if not ports:
        yield ()
        return
    head, *tail = ports
    yield from internal_matchings(tail)
    for index, port in enumerate(tail):
        for rest in internal_matchings(tail[:index] + tail[index + 1:]):
            yield ((head, port), *rest)


class PredicateObserverIntegrity(unittest.TestCase):
    def test_literal_predicate_on_every_small_word_and_prefix(self):
        for depth in (2, 3):
            for hidden in words(depth):
                for length in range(depth):
                    for prefix in words(length):
                        with self.subTest(hidden=hidden, prefix=prefix):
                            self.assertEqual(literal_query(hidden, prefix),
                                             (1, int(hidden.startswith(prefix + '1')), 2))

    def test_exact_observer_and_component_initial_sizes(self):
        for blocks in ([1, 1], [1, 2], [2, 1], [1, 2, 3]):
            depth = sum(blocks)
            sites = 2**depth - 1
            queries = sum(2**width - 1 for width in blocks)
            final_queries = 2**blocks[-1] - 1
            net, _, _, query_cells = build_observer(depth, blocks)
            self.assertLessEqual(set(net.nodes.values()), {'g', 'e'})
            self.assertEqual(query_cells, sites * (6 * depth - 1))
            self.assertEqual(len(net.nodes), (8 * depth + 4) * sites + 12 * queries + 2 * final_queries + 2)
            for bit in '01':
                component, _, _ = build_component(bit * depth, queries)
                self.assertLessEqual(set(component.nodes.values()), {'g', 'e'})
                self.assertEqual(len(component.nodes), queries * (30 * depth + 6))

    def test_direct_splice_matches_complete_literal_traces(self):
        protocol = read(PROTOCOL)
        for case in inventory(protocol, 'pilot'):
            job = case, protocol['budget'], protocol['case_seconds']
            fast = execute(job)
            with patch('observer_native.predicate.PredicateGraphSpec', GraphSpec):
                literal = execute(job)
            self.assertEqual(literal['status'], 'passed', literal['reason'])
            self.assertEqual(fast, literal)

    def test_all_local_gamma_epsilon_auxiliary_matchings(self):
        for kinds in (('g', 'g'), ('g', 'e'), ('e', 'e')):
            ports = [(f'c{index}', port) for index, kind in enumerate(kinds)
                     if kind == 'g' for port in (1, 2)]
            for matching in internal_matchings(ports):
                with self.subTest(kinds=kinds, matching=matching):
                    net = Net()
                    left, right = (net.cell(kind) for kind in kinds)
                    net.link((left, 0), (right, 0))
                    for a, b in matching:
                        net.link(a, b)
                    for cell, port in ports:
                        if net.adj[cell, port] is None:
                            net.link((cell, port), net.boundary(f'{cell}-{port}'))
                    plain = GraphSpec.from_net(net).instantiate(ScheduledNet(Schedule()))
                    direct = PredicateGraphSpec.from_net(net).instantiate(ScheduledNet(Schedule()))
                    for candidate in (plain, direct):
                        candidate.reduce(*candidate.next_active())
                    self.assertEqual(GraphSpec.from_net(direct), GraphSpec.from_net(plain))
                    self.assertEqual(direct.statistics(), plain.statistics())

    def test_changed_query_operand_is_rejected(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))

        def changed(net, prefix, depth):
            return query_packet(net, '0' if not prefix else prefix, depth)

        with patch('observer_native.predicate.query_packet', side_effect=changed):
            result = execute((case, protocol['budget'], protocol['case_seconds']))
        self.assertEqual(result['status'], 'failed')
        self.assertIn('terminal transcript differs', result['reason'])

    def test_early_native_reply_is_rejected(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))

        def premature(hidden, count, *, net, boundary_prefix):
            net, replies, readers = build_component(hidden, count, net=net, boundary_prefix=boundary_prefix)
            boundary = boundary_prefix + 'RESP_0'
            _erase(net, take(net, ('F', boundary)))
            reply = _frame(net, [loop(net), control_packet(True).open_root(net)])
            macro_connect(net, reply, net.boundary(boundary))
            replies[reply[0]] = {'role': 'response', 'bit': 1, 'serial': 0}
            return net, replies, readers

        with patch('observer_native.predicate.build_component', side_effect=premature):
            result = execute((case, protocol['budget'], protocol['case_seconds']))
        self.assertEqual(result['status'], 'failed')
        self.assertRegex(result['reason'], 'expected probe or reply|round causality')


if __name__ == '__main__':
    unittest.main()
