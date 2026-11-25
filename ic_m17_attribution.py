"""Instrument the accepted M15 constructor and reducer without changing them."""

from collections import Counter
from inspect import getsourcelines
from sys import _getframe
from unittest.mock import patch

import ic_m15_runtime as runtime
from ic_primitive_port_verifier import RULES
from ic_schedule_audit import ScheduledNet
from lafont_ic_macro_builder import build_C_n


PROGRAM = "program-code"
ACTIVATION = "stage-activation"
READOUT = "result-readout-and-mirror"
CLEANUP = "continuation-and-cleanup"
CROSS = "cross-component"
ORIGINS = (PROGRAM, ACTIVATION, READOUT, CLEANUP)
RIGHT_HAND_KINDS = {(left, right): tuple(rhs[0].values())
                    for (a, b), rhs in RULES.items() for left, right in ((a, b), (b, a))}


def line_for(function, text):
    lines, start = getsourcelines(function)
    return next(start + index for index, line in enumerate(lines) if text in line)


PROGRAM_LITERAL = line_for(runtime.build_dataflow, "program = compiler.code_spec.open_root")
PROGRAM_AND_GRANT_FANS = line_for(runtime._add_stage, 'program_fan, go_fan = net.cell')
PROGRESS_START = line_for(runtime._add_stage, "readiness = net.boundary")
ACTIVATION_START = line_for(runtime._add_stage, "if argument is None:")
CONTINUATION_START = line_for(runtime._add_stage, "skip = frame")


class OriginNet(runtime.Net):
    def __init__(self):
        super().__init__()
        self.origins = {}
        self._program_fan_next = True

    def cell(self, kind):
        name = super().cell(kind)
        current = _getframe(1)
        code_fan = False
        while current is not None:
            code = current.f_code
            if code is build_C_n.__code__:
                code_fan = True
            if code is runtime.build_dataflow.__code__:
                origin = PROGRAM if current.f_lineno == PROGRAM_LITERAL else CLEANUP
                break
            if code is runtime._add_stage.__code__:
                line = current.f_lineno
                if line >= CONTINUATION_START:
                    origin = CLEANUP
                elif PROGRESS_START <= line < ACTIVATION_START:
                    origin = READOUT
                elif line == PROGRAM_AND_GRANT_FANS:
                    origin = PROGRAM if self._program_fan_next else ACTIVATION
                    self._program_fan_next = not self._program_fan_next
                elif code_fan and line >= ACTIVATION_START:
                    origin = PROGRAM
                else:
                    origin = ACTIVATION
                break
            current = current.f_back
        else:
            raise AssertionError("initial cell allocated outside the accepted constructor")
        self.origins[name] = origin
        return name


class AttributedNet(ScheduledNet):
    def __init__(self, schedule, origins):
        super().__init__(schedule)
        self.origins = origins
        self.initial_counts = Counter(origins.values())
        self.interactions = Counter()
        self.allocations = Counter()
        self.cross_interactions = Counter()
        self.cross_allocations = Counter()

    def reduce(self, u, v):
        left, right = self.origins.pop(u), self.origins.pop(v)
        first_kind = self.nodes[u]
        products = RIGHT_HAND_KINDS[first_kind, self.nodes[v]]
        category = left if left == right else CROSS
        self.interactions[category] += 1
        self.allocations[category] += len(products)
        if left != right:
            pair = (left, right) if left < right else (right, left)
            self.cross_interactions[pair] += 1
            self.cross_allocations[pair] += len(products)
        first = self.next
        super().reduce(u, v)
        # Commutation preserves the origin of each copied kind. Erasure's
        # new epsilons inherit the origin of the incoming epsilon.
        for index, kind in enumerate(products, first):
            self.origins[f"c{index}"] = left if kind == first_kind else right

    def profile(self, resources):
        if self.origins.keys() != self.nodes.keys():
            raise ValueError("component provenance does not cover all live cells")
        final = Counter(self.origins.values())
        rows = {origin: {"initial_cells": self.initial_counts[origin],
                         "final_cells": final[origin],
                         "primitive_interactions": self.interactions[origin],
                         "runtime_cells_allocated": self.allocations[origin],
                         "total_symbolic_cells_allocated": self.initial_counts[origin] + self.allocations[origin]}
                for origin in (*ORIGINS, CROSS)}
        for field in rows[CROSS]:
            if sum(row[field] for row in rows.values()) != resources[field]:
                raise ValueError(f"component census disagrees with M15 resources for {field}")
        return {"categories": rows, "cross_pairs": [
            {"origins": list(origins), "primitive_interactions": count,
             "runtime_cells_allocated": self.cross_allocations[origins]}
            for origins, count in sorted(self.cross_interactions.items())]}


def profile_case(initial, length, schedule, *, compiler, library, budget, trace=None):
    with patch.object(runtime, "Net", OriginNet):
        built = runtime.build_dataflow(initial, length, compiler=compiler, library=library)
    owners = {f"c{index}": built.net.origins[cell] for index, cell in enumerate(built.net.nodes)}
    actual = AttributedNet(schedule, owners)
    with patch.object(runtime, "ScheduledNet", return_value=actual):
        record = runtime.run_dataflow(built, schedule, compiler=compiler, budget=budget, trace=trace)
    return record, actual.profile(record["resources"])
