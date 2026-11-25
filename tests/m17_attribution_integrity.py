"""Check construction lineage through the primitive rules that allocate cells."""

import unittest

from ic_m17_attribution import ACTIVATION, CROSS, PROGRAM, AttributedNet
from ic_schedule_audit import Schedule


class Attribution(unittest.TestCase):
    def reduce_pair(self, kinds):
        net = AttributedNet(Schedule(), {"c0": PROGRAM, "c1": ACTIVATION})
        for kind in kinds:
            cell = net.cell(kind)
            if kind != "e":
                for port in (1, 2):
                    net.link((cell, port), net.boundary(f"{cell}-{port}"))
        net.link(("c0", 0), ("c1", 0))
        net.begin_audit()
        net.reduce(*net.next_active())
        return net, net.profile(net.statistics())

    def test_cross_component_commutation_retains_both_origins(self):
        net, profile = self.reduce_pair(("g", "d"))
        for cell, kind in net.nodes.items():
            self.assertEqual(net.origins[cell], PROGRAM if kind == "g" else ACTIVATION)
        self.assertEqual(profile["categories"][CROSS]["primitive_interactions"], 1)
        self.assertEqual(profile["categories"][CROSS]["runtime_cells_allocated"], 4)
        self.assertEqual(profile["cross_pairs"], [{"origins": [PROGRAM, ACTIVATION],
                         "primitive_interactions": 1, "runtime_cells_allocated": 4}])

    def test_eraser_descendants_keep_the_incoming_epsilon_origin(self):
        net, profile = self.reduce_pair(("e", "g"))
        self.assertEqual(list(net.origins.values()), [PROGRAM, PROGRAM])
        self.assertEqual(profile["categories"][CROSS]["runtime_cells_allocated"], 2)


if __name__ == "__main__":
    unittest.main()
