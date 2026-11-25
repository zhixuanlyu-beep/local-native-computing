"""Freeze the M12 full-domain definitions and bind the verified M11 proof.

The M12 manifest records compact definitions for the complete Boolean input
domain. Both construction and independent verification regenerate those
vectors from the frozen M10 topology and compare a canonical digest. This
keeps the manifest reviewable while making input order, width, and coverage
explicitly testable.
"""

from __future__ import annotations

from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m9_core import canonical_transform
from ic_localization.report import same_evidence

import ic_m10_core as core
import ic_m11_freeze as m11_freeze


ROOT = Path(__file__).resolve().parent
VERSION = "M12-v1"
FREEZE = ROOT / "docs/M12_FREEZE.json"
PROOF = ROOT / "results/m12_full_domain.json.gz"
PILOT = ROOT / "results/m12_cycle4_pilot.json.gz"

FULL_INPUT_COUNT = 16_384
BATCH_SIZE = 256
DEFAULT_WORKERS = 4
PILOT_INPUT_COUNT = 4_096
PILOT_TOPOLOGY = "cycle4"
PILOT_ORDERING = (
    "ascending SHA-256(\"M12-v1:cycle4:<bit string>\") among inputs outside "
    "the M11 small search and holdout domains, then bit string"
)
OBJECTIVE = (
    "minimize the maximum complete FIFO interaction count over all 16,384 "
    "inputs for star4 and retain every tied candidate"
)

# M12 imports every source that can determine candidate compilation, graph
# construction, FIFO execution, evidence serialization, or M11 verification.
M12_SOURCE_FILES = (
    *m11_freeze.M11_SOURCE_FILES,
    "ic_m12.py",
    "ic_m12_freeze.py",
    "ic_m12_runtime.py",
)

MANIFEST_FIELDS = (
    "contract",
    "variable_count",
    "input_widths",
    "candidate_count",
    "full_input_count",
    "batch_size",
    "default_workers",
    "candidates",
    "topologies",
    "domains",
    "reference",
    "factor_numbering",
    "schedule",
    "budget",
    "objective",
    "m11",
    "pilot",
    "sources",
)

M11_FIELDS = (
    "freeze_path",
    "freeze_sha256",
    "proof_path",
    "proof_sha256",
    "contract",
    "optima",
)

PILOT_FIELDS = (
    "topology",
    "count",
    "ordering",
    "excluded_m11_domains",
    "inputs_sha256",
)

DOMAIN_FIELDS = (
    "id",
    "input_width",
    "ordering",
    "inputs_sha256",
)


def _digest_text(value):
    return sha256(value.encode("utf-8")).hexdigest()


def _file_digest(path):
    path = Path(path)
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise ValueError(f"M12 bound evidence is unavailable: {path}") from error


def resolve_reference(reference):
    """Resolve a manifest reference against the source tree root."""
    path = Path(reference)
    return path if path.is_absolute() else ROOT / path


def portable_reference(path):
    """Store in-tree evidence relative to ROOT and temporary evidence absolute."""
    path = Path(path)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        if not path.is_absolute():
            raise ValueError(f"M12 evidence lies outside the repository: {path}") from None
        return str(resolved)


def _source_digest(path):
    path = Path(path)
    try:
        return _digest_text(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"M12 source is unavailable: {path}") from error


def _source_bindings():
    return {name: _source_digest(ROOT / name) for name in M12_SOURCE_FILES}


def _bits_text(bits):
    return "".join("1" if bit else "0" for bit in bits)


def inputs_digest(inputs):
    """Canonical digest of an ordered Boolean input domain."""
    return _digest_text("\n".join(_bits_text(bits) for bits in inputs))


def full_domain(topology):
    """Return the complete 16,384-vector star4 domain."""
    if topology != "star4":
        raise ValueError("M12 full-domain proof is scoped to star4")
    input_bits = 2 + 4 * len(core.topology_definition(topology)["edges"])
    inputs = [list(bits) for bits in product((False, True), repeat=input_bits)]
    if len(inputs) != FULL_INPUT_COUNT:
        raise AssertionError("M12 full domain does not contain 16,384 inputs")
    return inputs


def full_domain_batches(topology, batch_size=BATCH_SIZE):
    """Yield contiguous batches as (start, inputs) pairs."""
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("M12 batch size must be a positive integer")
    inputs = full_domain(topology)
    for start in range(0, len(inputs), batch_size):
        yield start, inputs[start:start + batch_size]


def pilot_inputs(topology=PILOT_TOPOLOGY, count=PILOT_INPUT_COUNT):
    """Select the frozen SHA-256-ordered out-of-M11 cycle4 inputs."""
    if topology != PILOT_TOPOLOGY:
        raise ValueError("M12 cycle4 pilot is frozen to cycle4")
    if type(count) is not int or count <= 0:
        raise ValueError("M12 pilot count must be a positive integer")
    small = {tuple(bits) for bits in core.frozen_domains()[1]["inputs"]}
    holdout = {tuple(bits) for bits in core.holdout_domains()[1]["inputs"]}
    excluded = small | holdout
    width = 2 + 4 * len(core.topology_definition(topology)["edges"])
    available = [bits for bits in product((False, True), repeat=width)
                 if bits not in excluded]
    if count > len(available):
        raise ValueError("M12 pilot count exceeds the available domain")
    selected = sorted(
        available,
        key=lambda bits: (
            sha256(f"M12-v1:{topology}:{_bits_text(bits)}".encode("utf-8")).hexdigest(),
            _bits_text(bits),
        ),
    )[:count]
    return [list(bits) for bits in selected]


def _full_domains():
    return [
        {
            "id": topology,
            "input_width": 2 + 4 * len(core.topology_definition(topology)["edges"]),
            "ordering": "Boolean input slots in lexicographic order, false before true",
            "inputs_sha256": inputs_digest(full_domain(topology)),
        }
        for topology in ("star4",)
    ]


def _check_m11_search_subset(m11_bindings):
    """Prove the already-certified 64-input domain lies inside star4 full."""
    domain = next((row for row in m11_bindings["domains"]
                   if row.get("id") == "star4"), None)
    if not isinstance(domain, dict):
        raise ValueError("M11 freeze has no star4 search domain")
    m11_inputs = [tuple(bits) for bits in domain.get("inputs", [])]
    if len(m11_inputs) != core.SMALL_INPUTS or len(set(m11_inputs)) != core.SMALL_INPUTS:
        raise ValueError("M11 star4 search domain is incomplete or duplicated")
    m12_inputs = {tuple(bits) for bits in full_domain("star4")}
    if not set(m11_inputs).issubset(m12_inputs):
        raise ValueError("M11 star4 search inputs are not a subset of the M12 full domain")


def _candidate_bindings(bindings):
    """Check the catalog identity and order without recompiling candidates."""
    candidates = bindings["candidates"]
    if not isinstance(candidates, list) or len(candidates) != core.CANDIDATES:
        raise ValueError("M11 freeze candidate coverage is incomplete")
    expected_ids = [f"Q{index:03d}" for index in range(core.CANDIDATES)]
    if [row.get("id") if isinstance(row, dict) else None
            for row in candidates] != expected_ids:
        raise ValueError("M11 freeze candidate order is invalid")
    for raw_index, candidate in enumerate(candidates):
        if candidate.get("raw_index") != raw_index:
            raise ValueError("M11 freeze raw candidate index is invalid")
        transform = candidate.get("transform")
        if candidate.get("canonical") != canonical_transform(transform):
            raise ValueError("M11 freeze canonical candidate description is invalid")
    return candidates


def _m11_binding(m11_freeze_path, m11_proof_path):
    m11_freeze_path = resolve_reference(m11_freeze_path)
    m11_proof_path = resolve_reference(m11_proof_path)
    m11 = m11_freeze.require_frozen(m11_freeze_path)
    proof = read_json(m11_proof_path)
    if not isinstance(proof, dict) or proof.get("contract") != m11_freeze.VERSION:
        raise ValueError("M11 proof has the wrong contract")
    if proof.get("freeze_sha256") != spec_digest(m11):
        raise ValueError("M11 proof does not bind the verified M11 freeze")
    topologies = proof.get("topologies")
    if not isinstance(topologies, list) or len(topologies) != len(core.TOPOLOGY_IDS):
        raise ValueError("M11 proof has incomplete topology evidence")
    if [claim.get("id") if isinstance(claim, dict) else None
            for claim in topologies] != list(core.TOPOLOGY_IDS):
        raise ValueError("M11 proof topology order is invalid")
    for claim, topology in zip(topologies, core.TOPOLOGY_IDS, strict=True):
        optimum = m11["optima"][topology]
        if claim.get("upper_bound") != optimum["upper_bound"]:
            raise ValueError("M11 proof optimum differs from its freeze")
        rows = claim.get("candidates")
        if not isinstance(rows, list) or len(rows) != len(m11["candidates"]):
            raise ValueError("M11 proof candidate coverage is incomplete")
        winners = [row.get("candidate") for row in rows
                   if isinstance(row, dict) and row.get("witness") is None]
        if winners != optimum["winners"]:
            raise ValueError("M11 proof tie set differs from its freeze")
    return {
        "freeze_path": portable_reference(m11_freeze_path),
        "freeze_sha256": spec_digest(m11),
        "proof_path": portable_reference(m11_proof_path),
        "proof_sha256": _file_digest(m11_proof_path),
        "contract": m11_freeze.VERSION,
        "optima": {
            topology: {
                "upper_bound": m11["optima"][topology]["upper_bound"],
                "winners": list(m11["optima"][topology]["winners"]),
                "representative": m11["optima"][topology]["representative"],
            }
            for topology in core.TOPOLOGY_IDS
        },
    }


def frozen_bindings(*, m11_freeze_path=m11_freeze.FREEZE,
                    m11_proof_path=m11_freeze.PROOF):
    """Build the complete M12 manifest from frozen definitions and M11 bytes."""
    definitions = core.frozen_bindings()
    m11 = _m11_binding(m11_freeze_path, m11_proof_path)
    m11_bindings = m11_freeze.require_frozen(m11_freeze_path)
    candidates = _candidate_bindings(m11_bindings)
    pilot = pilot_inputs()
    return {
        "contract": VERSION,
        "variable_count": definitions["variable_count"],
        "input_widths": definitions["input_widths"],
        "candidate_count": definitions["candidate_count"],
        "full_input_count": FULL_INPUT_COUNT,
        "batch_size": BATCH_SIZE,
        "default_workers": DEFAULT_WORKERS,
        "candidates": candidates,
        "topologies": definitions["topologies"],
        "domains": _full_domains(),
        "reference": definitions["reference"],
        "factor_numbering": definitions["factor_numbering"],
        "schedule": "fifo",
        "budget": dict(m11_bindings["budget"]),
        "objective": OBJECTIVE,
        "m11": m11,
        "pilot": {
            "topology": PILOT_TOPOLOGY,
            "count": PILOT_INPUT_COUNT,
            "ordering": PILOT_ORDERING,
            "excluded_m11_domains": "frozen M11 cycle4 small search and holdout domains",
            "inputs_sha256": inputs_digest(pilot),
        },
        "sources": _source_bindings(),
    }


def _protected_paths():
    return {
        Path(m11_freeze.FREEZE).resolve(),
        Path(m11_freeze.PROOF).resolve(),
        Path(m11_freeze.BASELINE).resolve(),
        PROOF.resolve(),
        PILOT.resolve(),
    }


def freeze(path=FREEZE, *, m11_freeze_path=m11_freeze.FREEZE,
           m11_proof_path=m11_freeze.PROOF):
    """Write the M12 pre-search freeze without changing M11 evidence."""
    path = Path(path)
    if path.resolve() in _protected_paths():
        raise ValueError("M12 freeze cannot replace prior evidence")
    bindings = frozen_bindings(m11_freeze_path=m11_freeze_path,
                               m11_proof_path=m11_proof_path)
    _atomic_json(path, bindings)
    return bindings


def _require_shape(bindings):
    if not isinstance(bindings, dict) or set(bindings) != set(MANIFEST_FIELDS):
        raise ValueError("M12 freeze has unexpected fields")
    if bindings["contract"] != VERSION:
        raise ValueError("M12 freeze has the wrong contract")
    if bindings["schedule"] != "fifo":
        raise ValueError("M12 freeze has the wrong schedule")
    if bindings["full_input_count"] != FULL_INPUT_COUNT:
        raise ValueError("M12 freeze has the wrong full input count")
    if bindings["batch_size"] != BATCH_SIZE:
        raise ValueError("M12 freeze has the wrong batch size")
    if bindings["default_workers"] != DEFAULT_WORKERS:
        raise ValueError("M12 freeze has the wrong worker count")
    if not isinstance(bindings["m11"], dict) or set(bindings["m11"]) != set(M11_FIELDS):
        raise ValueError("M12 freeze has invalid M11 binding fields")
    if not isinstance(bindings["pilot"], dict) or set(bindings["pilot"]) != set(PILOT_FIELDS):
        raise ValueError("M12 freeze has invalid pilot fields")
    if not isinstance(bindings["domains"], list) or len(bindings["domains"]) != 1:
        raise ValueError("M12 freeze has the wrong domain coverage")
    for domain in bindings["domains"]:
        if not isinstance(domain, dict) or set(domain) != set(DOMAIN_FIELDS):
            raise ValueError("M12 freeze has invalid domain fields")
    if not isinstance(bindings["sources"], dict):
        raise ValueError("M12 freeze has invalid source digests")


def _validate_digest(value, label):
    if not isinstance(value, str) or len(value) != 64 or any(
            character not in "0123456789abcdef" for character in value):
        raise ValueError(f"M12 freeze has an invalid {label} digest")


def require_frozen(path=FREEZE):
    """Validate M12 definitions, candidate order, sources, and M11 evidence."""
    bindings = read_json(path)
    _require_shape(bindings)
    definitions = core.frozen_bindings()
    for name in ("variable_count", "input_widths", "candidate_count",
                 "topologies", "reference", "factor_numbering"):
        if not same_evidence(bindings[name], definitions[name]):
            raise ValueError(f"M12 freeze {name} differs from the frozen M10 definition")
    if not same_evidence(bindings["domains"], _full_domains()):
        raise ValueError("M12 freeze domains differ from regenerated full domains")
    expected_pilot = {
        "topology": PILOT_TOPOLOGY,
        "count": PILOT_INPUT_COUNT,
        "ordering": PILOT_ORDERING,
        "excluded_m11_domains": "frozen M11 cycle4 small search and holdout domains",
        "inputs_sha256": inputs_digest(pilot_inputs()),
    }
    if not same_evidence(bindings["pilot"], expected_pilot):
        raise ValueError("M12 freeze pilot differs from deterministic selection")
    m11 = bindings["m11"]
    m11_bindings = m11_freeze.require_frozen(resolve_reference(m11["freeze_path"]))
    _check_m11_search_subset(m11_bindings)
    if not same_evidence(bindings["candidates"], _candidate_bindings(m11_bindings)):
        raise ValueError("M12 freeze candidates differ from regenerated ordered IR")
    if bindings["objective"] != OBJECTIVE:
        raise ValueError("M12 freeze objective differs from the approved objective")
    if not same_evidence(bindings["budget"], m11_bindings["budget"]):
        raise ValueError("M12 freeze budget differs from M11")
    for name in ("freeze_sha256", "proof_sha256"):
        _validate_digest(m11[name], name)
    for name in ("freeze_path", "proof_path"):
        if not isinstance(m11[name], str):
            raise ValueError(f"M12 freeze M11 {name} is invalid")
    if m11["freeze_sha256"] != spec_digest(m11_bindings):
        raise ValueError("M11 freeze bytes differ from the M12 binding")
    if m11["proof_sha256"] != _file_digest(resolve_reference(m11["proof_path"])):
        raise ValueError("M11 proof bytes differ from the M12 binding")
    expected_m11 = _m11_binding(resolve_reference(m11["freeze_path"]),
                                resolve_reference(m11["proof_path"]))
    if not same_evidence(m11, expected_m11):
        raise ValueError("M12 M11 binding differs from verified M11 evidence")
    if not same_evidence(bindings["sources"], _source_bindings()):
        raise ValueError("M12 source digests differ from the repository")
    return bindings


def verify_m11(bindings, *, workers=2, engine="python"):
    """Replay the M11 proof through its independent verifier."""
    _require_shape(bindings)
    m11 = bindings["m11"]
    started = perf_counter()
    from ic_m11 import verify_proof
    result = verify_proof(resolve_reference(m11["proof_path"]),
                          freeze_path=resolve_reference(m11["freeze_path"]),
                          workers=workers, engine=engine)
    return {
        "engine": result["engine"],
        "topology_workers": result["topology_workers"],
        "topologies": result["topologies"],
        "wall_seconds": result["wall_seconds"],
        "verification_seconds": perf_counter() - started,
    }
