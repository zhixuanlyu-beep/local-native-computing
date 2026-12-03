"""Cross-check eager primitive waves and the balanced transfer measurement."""

import unittest
from collections import deque
from itertools import combinations
from time import monotonic

from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_scale.audit import Audit
from ic_scale.storage import digest, read

from observer_native.span import WaveSpec
from observer_native.span_campaign import PROTOCOL, execute, inventory, verify_waves


def _bridge():
    """Two initial gamma pairs must both reduce to expose one epsilon pair."""
    net = Net()
    a, b, c, d = [net.cell('g') for _ in range(4)]
    x, y = [net.cell('e') for _ in range(2)]
    for left, right in (((a, 0), (b, 0)), ((c, 0), (d, 0)), ((a, 1), (x, 0)),
                        ((b, 2), (c, 1)), ((d, 2), (y, 0)), ((a, 2), (b, 1)), ((c, 2), (d, 1))):
        net.link(left, right)
    return net


def _enumerate_minimum(graph):
    queue = deque([(graph, 0)])
    seen = {digest(graph.to_dict())}
    while queue:
        spec, ticks = queue.popleft()
        pairs = sorted(spec.instantiate().active())
        if not pairs:
            return ticks
        for width in range(1, len(pairs) + 1):
            for subset in combinations(pairs, width):
                net = spec.instantiate()
                for pair in subset:
                    net.reduce(*pair)
                after = GraphSpec.from_net(net)
                key = digest(after.to_dict())
                if key not in seen:
                    seen.add(key)
                    queue.append((after, ticks + 1))
    raise AssertionError('small terminating fixture has no normal form')


class ObserverSpanIntegrity(unittest.TestCase):
    def setUp(self):
        self.protocol = read(PROTOCOL)
        self.jobs = [(case, self.protocol['budget'], self.protocol['case_seconds'])
                     for case in inventory(self.protocol, 'pilot')]

    def test_eager_wave_count_matches_optimal_partial_wave_search(self):
        fixtures = [_bridge(), _bridge()]
        extra = fixtures[-1]
        x, y = extra.cell('e'), extra.cell('e')
        extra.link((x, 0), (y, 0))
        for index, net in enumerate(fixtures):
            graph = WaveSpec.from_net(net)
            audit = Audit({'schedule': 'fifo', 'seed': None}, self.protocol['budget'], monotonic() + 10)
            end = audit.reduce(graph, label='small')
            self.assertEqual(end.wave_sizes, [2 + index, 1])
            self.assertEqual(len(end.wave_sizes), _enumerate_minimum(GraphSpec.from_net(net)))
            self.assertEqual(end.cycles, 2)

    def test_literal_snapshot_and_reordered_waves(self):
        for job in self.jobs:
            with self.subTest(case=job[0]['id']):
                direct = execute(job)
                literal = execute(job, literal=True)
                backward = execute(job, literal=True, reverse=True)
                self.assertEqual(direct['status'], 'passed', direct['reason'])
                self.assertEqual(literal, direct)
                self.assertEqual(backward['status'], 'passed', backward['reason'])
                self.assertEqual(backward['result']['wave_sizes'], direct['result']['wave_sizes'])
                self.assertEqual(backward['result']['output'], direct['result']['output'])
                self.assertEqual(backward['cost'], direct['cost'])

    def test_wave_ledger_rejects_same_wave_collapse(self):
        job = self.jobs[-1]
        row = execute(job)
        self.assertEqual(row['status'], 'passed', row['reason'])
        result = row['result']
        result['wave_sizes'] = [row['cost']['W']]
        with self.assertRaisesRegex(ValueError, 'anchor wave'):
            verify_waves(job[0], result, row['stages'][0])


if __name__ == '__main__':
    unittest.main()
