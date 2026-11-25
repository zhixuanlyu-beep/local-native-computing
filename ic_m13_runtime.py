"""Exact ordered-IR construction templates for M13 and M14.

The M12 literal builder constructs every input package and the complete graph
for every case.  The input packages have a fixed ordered cell layout for a
compiled candidate.  Only a few wire endpoints inside each package depend on
the input bit.  ``OrderedTemplate`` records those local replacements after
checking them against literal graph syntax.  It still returns a fresh
``GraphSpec`` for every case and therefore preserves the construction order
used by FIFO execution.

This module is an execution accelerator.  Independent proof verification can
rebuild every graph through ``ic_m10_core.build_network`` and does not consult
the template records.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from time import perf_counter

from ic_coherent_feedback import spec_digest
from ic_m10_verify import require
from ic_research_artifacts import GraphSpec

import ic_m10_core as core
import ic_m10_search as search
from ic_m12_runtime import Case, Replay


CONTRACT = "M13-ordered-template-v1"


@dataclass(frozen=True)
class WirePatch:
    """One wire that differs when an input slot changes from false to true."""

    input_index: int
    wire_index: int
    left: tuple
    right: tuple

    def to_dict(self):
        return {
            "input_index": self.input_index,
            "wire_index": self.wire_index,
            "left": list(self.left),
            "right": list(self.right),
        }


@dataclass(frozen=True)
class OrderedTemplate:
    """A validated, bit-independent graph layout and local wire patches."""

    contract: str
    topology: str
    candidate: str
    representation: str
    input_width: int
    kinds: tuple[str, ...]
    boundaries: tuple[str, ...]
    cycles: int
    base_wires: tuple[tuple[tuple, tuple], ...]
    patches: tuple[WirePatch, ...]
    base_graph_sha256: str
    template_sha256: str

    def build(self, bits):
        """Return the exact literal graph for one frozen Boolean vector."""
        require(type(bits) is tuple and len(bits) == self.input_width,
                "template input has the wrong width or container")
        require(all(type(bit) is bool for bit in bits), "template input must contain Boolean values")
        wires = list(self.base_wires)
        for patch in self.patches:
            if bits[patch.input_index]:
                wires[patch.wire_index] = (patch.left, patch.right)
        return GraphSpec(self.kinds, self.boundaries, tuple(wires), self.cycles)

    def metadata(self):
        """Return a JSON-safe record that binds the template construction."""
        return {
            "contract": self.contract,
            "topology": self.topology,
            "candidate": self.candidate,
            "representation": self.representation,
            "input_width": self.input_width,
            "cell_count": len(self.kinds),
            "wire_count": len(self.base_wires),
            "boundaries": list(self.boundaries),
            "cycles": self.cycles,
            "patch_count": len(self.patches),
            "patches_by_input": [
                sum(patch.input_index == index for patch in self.patches)
                for index in range(self.input_width)
            ],
            "base_graph_sha256": self.base_graph_sha256,
            "template_sha256": self.template_sha256,
        }


def _candidate_identity(candidate):
    require(isinstance(candidate, dict) and {"id", "transform"} <= set(candidate),
            "template requires a frozen candidate row")
    return candidate["id"], candidate["transform"]


def _literal_graph(candidate, prepared, bits, topology):
    return core.build_network(candidate["transform"], tuple(bits), topology=topology,
                              compiled=prepared["compiled"])


def _template_digest(topology, candidate, representation, input_width, kinds, boundaries,
                     cycles, base_wires, patches):
    payload = {
        "contract": CONTRACT,
        "topology": topology,
        "candidate": candidate,
        "representation": representation,
        "input_width": input_width,
        "kinds": list(kinds),
        "boundaries": list(boundaries),
        "cycles": cycles,
        "base_wires": [[list(left), list(right)] for left, right in base_wires],
        "patches": [patch.to_dict() for patch in patches],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def _same_layout(left, right, bits):
    require(left.kinds == right.kinds and left.boundaries == right.boundaries
            and left.cycles == right.cycles,
            f"template layout differs from literal construction for {bits!r}")
    require(len(left.wires) == len(right.wires),
            f"template wire count differs from literal construction for {bits!r}")


def build_ordered_template(candidate, prepared, topology="cycle4"):
    """Derive an exact ordered graph template from literal boundary cases.

    The all-false graph supplies the base layout.  Each one-hot graph must have
    the same cell kinds, boundaries, cycle count, and wire count.  Any changed
    wire is recorded for that input position.  The all-true and alternating
    vectors then check that local replacements compose without hidden changes.
    """
    candidate_id, transform = _candidate_identity(candidate)
    require(topology in core.TOPOLOGY_IDS, "unknown template topology")
    require(isinstance(prepared, dict) and {"compiled", "compiled_ir_sha256"} <= set(prepared),
            "template requires a prepared candidate")
    width = 2 + 4 * len(core.topology_definition(topology)["edges"])
    base_bits = (False,) * width
    base = _literal_graph(candidate, prepared, base_bits, topology)
    require(base.boundaries == ("OUT",) and base.cycles == 0,
            "M13 templates require one OUT boundary and no wire cycles")

    patches = []
    occupied = set()
    for input_index in range(width):
        bits = tuple(index == input_index for index in range(width))
        graph = _literal_graph(candidate, prepared, bits, topology)
        _same_layout(base, graph, bits)
        for wire_index, (base_wire, changed_wire) in enumerate(zip(base.wires, graph.wires, strict=True)):
            if base_wire == changed_wire:
                continue
            require(wire_index not in occupied,
                    "one literal wire changed for more than one input slot")
            occupied.add(wire_index)
            patches.append(WirePatch(input_index, wire_index, changed_wire[0], changed_wire[1]))

    kinds = base.kinds
    boundaries = base.boundaries
    cycles = base.cycles
    base_wires = base.wires
    representation = prepared["compiled"].transform.representation
    patch_rows = tuple(patches)
    template_digest = _template_digest(topology, candidate_id, representation, width, kinds,
                                       boundaries, cycles, base_wires, patch_rows)
    template = OrderedTemplate(
        contract=CONTRACT,
        topology=topology,
        candidate=candidate_id,
        representation=representation,
        input_width=width,
        kinds=kinds,
        boundaries=boundaries,
        cycles=cycles,
        base_wires=base_wires,
        patches=patch_rows,
        base_graph_sha256=core.graph_digest(base),
        template_sha256=template_digest,
    )

    checks = [
        (True,) * width,
        tuple(index % 2 == 0 for index in range(width)),
        tuple(index % 3 == 0 for index in range(width)),
    ]
    for bits in checks:
        actual = template.build(bits)
        expected = _literal_graph(candidate, prepared, bits, topology)
        require(actual == expected,
                f"template composition differs from literal construction for {bits!r}")
        require(spec_digest(actual.to_dict()) == spec_digest(expected.to_dict()),
                f"template digest differs from literal construction for {bits!r}")
    return template


def template_supported(candidate, prepared, topology="cycle4"):
    """Return a validated template, or ``None`` when literal layout is required."""
    try:
        return build_ordered_template(candidate, prepared, topology)
    except ValueError as error:
        if str(error).startswith("template layout differs"):
            return None
        raise


class TemplateReplay(Replay):
    """M12 replay interface with optional template construction in ``build``.

    ``use_templates`` can be fixed per process or changed for a matched
    comparison.  Unsupported compiled layouts use the literal builder.
    """

    def __init__(self, topology, budget=None, *, engine="python", native_library=None,
                 use_templates=True):
        super().__init__(topology, budget, engine=engine, native_library=native_library)
        if type(use_templates) is not bool:
            raise ValueError("use_templates must be Boolean")
        self.use_templates = use_templates
        self.metrics["template_setups"] = 0
        self.metrics["literal_layout_fallbacks"] = 0
        self.metrics["template_setup_seconds"] = 0.0
        self.metrics["template_builds"] = 0
        self.metrics["template_build_seconds"] = 0.0

    def prepare(self, candidate):
        """Compile once and attach the validated ordered template."""
        prepared = super().prepare(candidate)
        started = perf_counter()
        template = None
        if self.use_templates:
            template = template_supported(candidate, prepared, self.topology)
            if template is None:
                self.metrics["literal_layout_fallbacks"] += 1
        elapsed = perf_counter() - started
        self.metrics["template_setups"] += template is not None
        self.metrics["template_setup_seconds"] += elapsed
        return {**prepared, "template": template}

    def build(self, candidate, prepared, bits, index=0):
        """Build a fresh exact graph from the prepared template."""
        if type(index) is not int or index < 0:
            raise ValueError("case index must be a non-negative integer")
        template = prepared.get("template") if isinstance(prepared, dict) else None
        require(template is None or isinstance(template, OrderedTemplate),
                "prepared candidate has an invalid M13 template")
        values = tuple(bits)
        started = perf_counter()
        if template is None:
            graph = core.build_network(candidate["transform"], values, topology=self.topology,
                                       compiled=prepared["compiled"])
        else:
            graph = template.build(values)
        reference = core.reference(values, self.topology)
        expected = search._expected(reference)
        graph_sha256 = core.graph_digest(graph)
        elapsed = perf_counter() - started
        self.metrics["graph_constructions"] += 1
        self.metrics["construction_seconds"] += elapsed
        self.metrics["template_builds"] += template is not None
        self.metrics["template_build_seconds"] += elapsed
        return Case(self.topology, candidate["id"], values, index, graph, graph_sha256,
                    reference, expected)


def template_replay(topology, budget, *, engine="python", native_library=None,
                    use_templates=True):
    """Stable factory used by the M14 builder and acceptance tools."""
    return TemplateReplay(topology, budget, engine=engine, native_library=native_library,
                          use_templates=use_templates)
