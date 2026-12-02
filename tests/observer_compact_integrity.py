"""Check compact path selection independently against literal primitive rules."""

import unittest
from unittest.mock import patch

from ic_primitive_port_verifier import Net
from ic_scale.storage import read
from lafont_ic_macro_builder import macro_connect
from observer_native.compact_campaign import PROTOCOL, execute, inventory, layout_delta
from observer_native.compact_selector import build_selector


class CompactObserverIntegrity(unittest.TestCase):
    def test_every_small_address_selects_one_literal_leaf(self):
        for depth in range(1, 5):
            for query in range(2**depth - 1):
                with self.subTest(depth=depth, query=query):
                    net = Net()
                    selector = build_selector(net, depth, query)
                    self.assertEqual(len(net.nodes), 2 * depth)
                    output = net.boundary('chosen')
                    macro_connect(net, selector.auxiliaries[0], output)
                    layer = [net.boundary(f'leaf-{n}') for n in range(2**depth)]
                    for _ in range(depth):
                        next_layer = []
                        for left, right in zip(layer[::2], layer[1::2]):
                            cell = net.cell('g')
                            net.link((cell, 1), left)
                            net.link((cell, 2), right)
                            next_layer.append((cell, 0))
                        layer = next_layer
                    net.link(selector.principal, layer[0])
                    active = net.active()
                    pairs = 0
                    while active:
                        left, right = active[0]
                        pairs += net.nodes[left] == net.nodes[right] == 'g'
                        net.reduce(left, right)
                        active = net.active()
                    self.assertEqual(pairs, depth)
                    self.assertEqual(net.adj[output], ('F', f'leaf-{query}'))
                    for other in set(range(2**depth)) - {query}:
                        self.assertEqual(net.nodes[net.adj['F', f'leaf-{other}'][0]], 'e')

    def test_dummy_address_is_excluded(self):
        with self.assertRaises(ValueError):
            build_selector(Net(), 3, 7)

    def test_compact_layout_matches_reference_and_exact_size(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))
        target = execute((case, protocol['budget'], protocol['case_seconds']))
        reference = next(row for row in read('results/observer_native/main.json.gz')['measurements']
                         if row['case']['id'] == case['id'])
        self.assertEqual(target['status'], 'passed', target['reason'])
        self.assertEqual(target['result']['output'], reference['result']['output'])
        self.assertEqual(target['cost']['I'] - reference['cost']['I'], layout_delta(3, 4))

    def test_shifted_native_address_is_rejected(self):
        protocol = read(PROTOCOL)
        case = next(inventory(protocol, 'pilot'))

        def shifted(net, depth, query):
            return build_selector(net, depth, (query + 1) % (2**depth - 1))

        with patch('observer_native.compact.build_selector', side_effect=shifted):
            row = execute((case, protocol['budget'], protocol['case_seconds']))
        self.assertEqual(row['status'], 'failed')
        self.assertRegex(row['reason'], 'transcript|expected probe')


if __name__ == '__main__':
    unittest.main()
