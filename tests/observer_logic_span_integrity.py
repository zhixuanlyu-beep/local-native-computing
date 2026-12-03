"""Check the strict predicate under literal waves and delayed arguments."""

import unittest
from itertools import product
from time import monotonic
from unittest.mock import patch

from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m21_runtime import _erase
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import Net
from ic_safe_program_activation import loop
from ic_scale.audit import Audit
from ic_scale.storage import read
from lafont_ic_macro_builder import build_M_star, macro_connect

from observer_native.balanced_predicate import _gate, conjunction, reply_packet
from observer_native.logic_span_campaign import PROTOCOL, execute, inventory, require_all_coordinates
from observer_native.span import WaveSpec


def reduce(net, *, record=None, literal=True):
    graph = WaveSpec.from_net(net)
    spec = WaveSpec(graph.kinds, graph.boundaries, graph.wires, graph.cycles, literal)
    audit = Audit({'schedule': 'fifo', 'seed': None}, {'live_cells': 10000, 'interactions': 10000}, monotonic() + 30)
    return audit.reduce(spec, label='strict-fixture', on_pair=record)


def delayed_packet_graph():
    net = Net()
    token = loop(net)
    for _ in range(24):
        token = _gate(net, token, loop(net))
    late = _gate(net, token, reply_packet(net, True))
    packet = conjunction(net, [reply_packet(net, False), late])
    late_reader, _ = net.adj[late]
    observer = build_M_star(net, 2)
    macro_connect(net, packet, observer.principal)
    ready, value = observer.auxiliaries
    _erase(net, ready)
    macro_connect(net, value, net.boundary('ROOT'))
    return net, {'argument': late_reader, 'reply': observer.principal[0]}


class ObserverLogicSpanIntegrity(unittest.TestCase):
    def test_complete_truth_tables_for_even_and_uneven_trees(self):
        for width in (2, 3, 4, 5, 7):
            for bits in product((False, True), repeat=width):
                net, target = Net(), Net()
                leaves = [reply_packet(net, bit) for bit in bits]
                macro_connect(net, conjunction(net, leaves), net.boundary('ROOT'))
                macro_connect(target, reply_packet(target, all(bits)), target.boundary('ROOT'))
                self.assertTrue(port_graph_isomorphic(reduce(net), target), bits)

    def test_literal_wave_and_pair_replay_of_registered_pilot(self):
        protocol = read(PROTOCOL)
        for case in inventory(protocol, 'pilot'):
            with self.subTest(case=case['id']):
                job = case, protocol['budget'], protocol['case_seconds']
                direct = execute(job)
                literal = execute(job, literal=True)
                reverse = execute(job, literal=True, reverse=True)
                self.assertEqual(direct['status'], 'passed', direct['reason'])
                self.assertEqual(literal, direct)
                self.assertEqual(reverse['status'], 'passed', reverse['reason'])
                self.assertEqual(reverse['result']['waves'], direct['result']['waves'])
                self.assertEqual(reverse['result']['arguments']['lags'], direct['result']['arguments']['lags'])

    def test_removing_the_join_fails_a_delayed_input_control(self):
        def bypass(net, left, right, result):
            _erase(net, left)
            _erase(net, right)
            return result

        strict = delayed_packet_graph()
        with patch('observer_native.balanced_predicate._synchronize', side_effect=bypass):
            unguarded = delayed_packet_graph()

        def capture(fixture):
            graph, anchors = fixture
            found = {}

            def record(step, pair, state):
                for phase, anchor in anchors.items():
                    if anchor in pair and all(state.nodes[id_] == 'g' for id_ in pair):
                        found[phase] = len(state.wave_sizes)

            terminal = reduce(graph, record=record)
            self.assertTrue(port_graph_isomorphic(terminal, control_packet(False).instantiate()))
            return found['reply'], [found['argument']]

        require_all_coordinates(*capture(strict))
        with self.assertRaisesRegex(ValueError, 'did not wait'):
            require_all_coordinates(*capture(unguarded))


if __name__ == '__main__':
    unittest.main()
