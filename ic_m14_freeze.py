"""Bind the cycle4 domain and the M11 lower-bound certificate."""

from itertools import product

from ic_coherent_feedback import read_json
from ic_m9 import _atomic_json
from ic_m10_verify import require, same
import ic_m10_core as core
import ic_m11_freeze as m11
from ic_m12_freeze import (
    BATCH_SIZE, DEFAULT_WORKERS, M12_SOURCE_FILES, ROOT, _candidate_bindings, _m11_binding,
    _source_digest, inputs_digest, resolve_reference,
)


VERSION = "M14-v1"
TOPOLOGY = "cycle4"
FREEZE = ROOT / "docs/M14_FREEZE.json"
PROOF = ROOT / "results/m14_cycle4_proof.json.gz"
FULL_INPUT_COUNT = 262_144
WIDTH = 18
BIT_MASKS = tuple(1 << shift for shift in range(WIDTH - 1, -1, -1))
MAX_SEGMENT_SECONDS = 8 * 60 * 60
WALL_BUDGET_SECONDS = 48 * 60 * 60
SOURCE_FILES = (*M12_SOURCE_FILES, "ic_m13_runtime.py", "ic_m13_accept.py",
                "ic_m14.py", "ic_m14_freeze.py", "ic_m14_runtime.py")


def full_domain():
    """Indexed Boolean lexicographic order, with false before true."""
    return [list(bits) for bits in product((False, True), repeat=WIDTH)]


def input_batch(start, stop):
    """Reconstruct one contiguous range without enumerating any preceding vectors."""
    return [[bool(value & bit) for bit in BIT_MASKS] for value in range(start, stop)]


def frozen_bindings(*, m11_freeze_path=m11.FREEZE, m11_proof_path=m11.PROOF):
    definitions = core.frozen_bindings()
    parent = m11.require_frozen(m11_freeze_path)
    require(definitions["input_widths"][TOPOLOGY] == WIDTH, "unexpected cycle4 width")
    small = next(row["inputs"] for row in parent["domains"] if row["id"] == TOPOLOGY)
    require(len({tuple(bits) for bits in small}) == len(small) == core.SMALL_INPUTS
            and all(len(bits) == WIDTH and all(type(bit) is bool for bit in bits) for bits in small),
            "M11 cycle4 search domain must be a subset of the full domain")
    binding = _m11_binding(m11_freeze_path, m11_proof_path)
    require(binding["optima"][TOPOLOGY]["upper_bound"] == 266, "unexpected M11 cycle4 lower bound")
    return {
        "contract": VERSION,
        "topology": definitions["topologies"][core.TOPOLOGY_IDS.index(TOPOLOGY)],
        "factor_numbering": definitions["factor_numbering"],
        "reference": definitions["reference"],
        "domain": {
            "width": WIDTH,
            "count": FULL_INPUT_COUNT,
            "ordering": "Boolean input slots in lexicographic order, false before true",
            "slots": core.input_slots(TOPOLOGY),
            "inputs_sha256": inputs_digest(full_domain()),
        },
        "candidates": _candidate_bindings(parent),
        "schedule": "fifo",
        "budget": parent["budget"],
        "batch_size": BATCH_SIZE,
        "default_workers": DEFAULT_WORKERS,
        "max_segment_seconds": MAX_SEGMENT_SECONDS,
        "wall_budget_seconds": WALL_BUDGET_SECONDS,
        "objective": "minimize maximum complete FIFO interactions and retain every tied raw candidate",
        "m11": binding,
        "sources": {name: _source_digest(ROOT / name) for name in SOURCE_FILES},
    }


def check_output(path, freeze_path, bindings=None, *, writing_freeze=False):
    protected = [ROOT / name for name in SOURCE_FILES]
    protected.extend(ROOT / name for name in (
        "docs/M10_FREEZE.json", "docs/M11_FREEZE.json", "docs/M12_FREEZE.json",
        "results/m10_topology.json.gz", "results/m11_exact_proof.json.gz",
        "results/m12_full_domain.json.gz", "results/m12_cycle4_pilot.json.gz",
    ))
    protected.append(PROOF if writing_freeze else freeze_path)
    if bindings is not None:
        protected.extend(resolve_reference(bindings["m11"][field]) for field in ("freeze_path", "proof_path"))
    require(path.resolve() not in {candidate.resolve() for candidate in protected},
            "M14 output would overwrite bound evidence or source")


def freeze(path=FREEZE):
    check_output(path, path, writing_freeze=True)
    bindings = frozen_bindings()
    _atomic_json(path, bindings)
    return bindings


def require_frozen(path=FREEZE):
    actual = read_json(path)
    same(actual, frozen_bindings(), "M14 freeze differs from the frozen sources or evidence")
    return actual
