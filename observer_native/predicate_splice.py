"""Direct primitive splices for the gamma/epsilon predicate observer."""

from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_schedule_audit import ScheduledNet


class _DirectSplice(Net):
    """Specialize the open auxiliary cases, with literal reduction for feedback wires."""

    def reduce(self, u, v):
        first, second = self.nodes[u], self.nodes[v]
        if first == second == 'e':
            del self.adj[u, 0], self.adj[v, 0]
            del self.nodes[u], self.nodes[v]
            return

        if (first, second) in (('g', 'e'), ('e', 'g')):
            gamma, eraser = (u, v) if first == 'g' else (v, u)
            left, right = self.adj[gamma, 1], self.adj[gamma, 2]
            if left[0] != gamma and right[0] != gamma:
                left_eraser, right_eraser = self.cell('e'), self.cell('e')
                del self.adj[gamma, 0], self.adj[gamma, 1], self.adj[gamma, 2], self.adj[eraser, 0]
                del self.nodes[gamma], self.nodes[eraser]
                self.adj[left] = self.adj[right] = None
                self.link(left, (left_eraser, 0))
                self.link(right, (right_eraser, 0))
                return

        if first == second == 'g':
            left1, left2 = self.adj[u, 1], self.adj[u, 2]
            right1, right2 = self.adj[v, 1], self.adj[v, 2]
            endpoints = (left1, left2, right1, right2)
            if all(endpoint[0] not in (u, v) for endpoint in endpoints):
                del self.adj[u, 0], self.adj[u, 1], self.adj[u, 2]
                del self.adj[v, 0], self.adj[v, 1], self.adj[v, 2]
                del self.nodes[u], self.nodes[v]
                for endpoint in endpoints:
                    self.adj[endpoint] = None
                self.link(left1, right2)
                self.link(left2, right1)
                return

        return super().reduce(u, v)


class PredicateNet(ScheduledNet, _DirectSplice):
    """Use the common validated scheduler, accounting, and direct local splices."""


class PredicateGraphSpec(GraphSpec):
    def instantiate(self, net=None, bindings=None):
        if type(net) is ScheduledNet and bindings is None:
            net = PredicateNet(net.schedule, debug_local_invariants=net.debug_local_invariants)
        return super().instantiate(net, bindings)
