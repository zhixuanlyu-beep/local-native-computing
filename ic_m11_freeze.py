"""Freeze the M10 search domain and the M11 exact-optimality claims."""

from __future__ import annotations

import gzip
from hashlib import sha256
from pathlib import Path
import zlib

from ic_coherent_feedback import read_json, spec_digest
from ic_evidence_json import loads as json_loads
from ic_localization.report import same_evidence
from ic_m9 import _atomic_json

import ic_m10 as m10
import ic_m10_core as core


ROOT = Path(__file__).resolve().parent
VERSION = "M11-v1"
FREEZE = ROOT / "docs/M11_FREEZE.json"
BASELINE = m10.REPORT
PROOF = ROOT / "results/m11_exact_proof.json.gz"

EXPECTED_OPTIMA = {
    "star4": {
        "upper_bound": 82,
        "representative": "Q146",
        "winners": (
            "Q146", "Q147", "Q148", "Q149", "Q150", "Q151", "Q152", "Q153",
            "Q154", "Q155", "Q156", "Q157", "Q158", "Q159", "Q160", "Q161",
            "Q178", "Q179", "Q180", "Q181", "Q182", "Q183", "Q184", "Q185",
            "Q186", "Q187", "Q188", "Q189", "Q190", "Q191", "Q192", "Q193",
            "Q242", "Q243", "Q244", "Q245", "Q246", "Q247", "Q248", "Q249",
            "Q250", "Q251", "Q252", "Q253", "Q254", "Q255", "Q256", "Q257",
            "Q274", "Q275", "Q276", "Q277", "Q278", "Q279", "Q280", "Q281",
            "Q282", "Q283", "Q284", "Q285", "Q286", "Q287", "Q288", "Q289",
            "Q338", "Q339", "Q340", "Q341", "Q342", "Q343", "Q344", "Q345",
            "Q346", "Q347", "Q348", "Q349", "Q350", "Q351", "Q352", "Q353",
            "Q370", "Q371", "Q372", "Q373", "Q374", "Q375", "Q376", "Q377",
            "Q378", "Q379", "Q380", "Q381", "Q382", "Q383", "Q384", "Q385",
        ),
    },
    "cycle4": {
        "upper_bound": 266,
        "representative": "Q178",
        "winners": (
            "Q154", "Q155", "Q156", "Q157", "Q158", "Q159", "Q160", "Q161",
            "Q178", "Q179", "Q180", "Q181", "Q182", "Q183", "Q184", "Q185",
            "Q186", "Q187", "Q188", "Q189", "Q190", "Q191", "Q192", "Q193",
            "Q250", "Q251", "Q252", "Q253", "Q254", "Q255", "Q256", "Q257",
            "Q282", "Q283", "Q284", "Q285", "Q286", "Q287", "Q288", "Q289",
            "Q338", "Q339", "Q340", "Q341", "Q342", "Q343", "Q344", "Q345",
            "Q346", "Q347", "Q348", "Q349", "Q350", "Q351", "Q352", "Q353",
            "Q378", "Q379", "Q380", "Q381", "Q382", "Q383", "Q384", "Q385",
        ),
    },
}

OBJECTIVE = "minimize the maximum complete FIFO interaction count over 64 search inputs"

M11_SOURCE_FILES = (
    "ic_bounded_execution.py",
    "ic_coherent_feedback.py",
    "ic_coherent_output_decoder.py",
    "ic_evidence_json.py",
    "ic_fast_reducer.py",
    "ic_m8.py",
    "ic_m8_concept_verifier.py",
    "ic_m8_concepts.py",
    "ic_m8_counting.py",
    "ic_m9.py",
    "ic_m9_accel.py",
    "ic_m9_core.py",
    "ic_m9_search.py",
    "ic_m9_native.c",
    "ic_m10.py",
    "ic_m10_core.py",
    "ic_m10_search.py",
    "ic_m10_verify.py",
    "ic_m11.py",
    "ic_m11_freeze.py",
    "ic_m11_runtime.py",
    "ic_observation_contracts.py",
    "ic_package_codec.py",
    "ic_primitive_port_verifier.py",
    "ic_research_artifacts.py",
    "ic_schedule_audit.py",
    "ic_localization/__init__.py",
    "ic_localization/backend.py",
    "ic_localization/evidence.py",
    "ic_localization/model.py",
    "ic_localization/report.py",
    "lafont_ic_macro_builder.py",
    "source_feedback_audit.py",
    "source_ic_coherent_compiler.py",
)

MANIFEST_FIELDS = (
    "contract", "variable_count", "input_widths", "candidate_count",
    "small_input_count", "holdout_input_count", "candidates", "topologies",
    "domains", "holdouts", "reference", "factor_numbering", "schedule",
    "budget", "candidate_input_checks", "objective", "optima", "baseline",
    "sources",
)

BASELINE_FIELDS = (
    "archive_sha256", "decoded_sha256", "contract", "freeze_sha256",
    "implementation_status", "topology_ids",
)


def _source_digest(path):
    path = Path(path)
    try:
        content = path.read_text(encoding="utf-8").encode("utf-8")
    except OSError as error:
        raise ValueError(f"M11 source is unavailable: {path}") from error
    return sha256(content).hexdigest()


def _m11_sources():
    return {name: _source_digest(ROOT / name) for name in M11_SOURCE_FILES}


def _canonical_optima():
    return {
        topology: {
            "upper_bound": value["upper_bound"],
            "winners": list(value["winners"]),
            "representative": value["representative"],
        }
        for topology, value in EXPECTED_OPTIMA.items()
    }


def _decode_baseline(raw, path):
    try:
        decoded = gzip.decompress(raw)
        report = json_loads(decoded)
    except (EOFError, OSError, ValueError, zlib.error) as error:
        raise ValueError(f"M10 baseline archive is unreadable: {path}") from error
    return decoded, report


def _validate_baseline_header(report, path):
    if not isinstance(report, dict):
        raise ValueError(f"M10 baseline archive has no report header: {path}")
    expected = {"contract", "freeze_sha256", "candidate_input_checks", "topologies",
                "implementation_status", "host_seconds", "verification"}
    if report.keys() != expected:
        raise ValueError(f"M10 baseline archive has an unexpected header: {path}")
    if report["contract"] != core.VERSION:
        raise ValueError(f"M10 baseline archive has the wrong contract: {path}")
    if report["implementation_status"] != "accepted":
        raise ValueError(f"M10 baseline archive is not accepted: {path}")
    if report["candidate_input_checks"] != m10.MATRIX_CHECKS:
        raise ValueError(f"M10 baseline archive has the wrong coverage claim: {path}")
    topologies = report["topologies"]
    if not isinstance(topologies, list) or [item.get("id") if isinstance(item, dict) else None
                                           for item in topologies] != list(core.TOPOLOGY_IDS):
        raise ValueError(f"M10 baseline archive has the wrong topology order: {path}")
    if not isinstance(report["freeze_sha256"], str) or len(report["freeze_sha256"]) != 64:
        raise ValueError(f"M10 baseline archive has an invalid freeze digest: {path}")
    return report


def _baseline_binding(path):
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ValueError(f"M10 baseline archive is unavailable: {path}") from error
    decoded, report = _decode_baseline(raw, path)
    _validate_baseline_header(report, path)
    if report["freeze_sha256"] != spec_digest(_m10_freeze_binding()):
        raise ValueError("M10 baseline archive does not bind the reconstructed M10 freeze")
    return {
        "archive_sha256": sha256(raw).hexdigest(),
        "decoded_sha256": sha256(decoded).hexdigest(),
        "contract": report["contract"],
        "freeze_sha256": report["freeze_sha256"],
        "implementation_status": report["implementation_status"],
        "topology_ids": [item["id"] for item in report["topologies"]],
    }


def _m10_freeze_binding():
    """Reconstruct M10's freeze binding from its current implementation."""
    return m10.frozen_bindings()


def _protected_paths(*, baseline_path=BASELINE):
    from ic_m9 import FREEZE as m9_freeze, PROTECTED as m9_protected, REPORT as m9_report

    return {
        BASELINE.resolve(),
        Path(baseline_path).resolve(),
        m10.FREEZE.resolve(),
        m10.REPORT.resolve(),
        m9_freeze.resolve(),
        m9_report.resolve(),
        *(path.resolve() for path in m9_protected),
        *((ROOT / name).resolve() for name in M11_SOURCE_FILES),
    }


def frozen_bindings(*, baseline_path=BASELINE):
    """Build a pre-proof manifest from M10 definitions and baseline bytes."""
    definitions = core.frozen_bindings()
    sources = _m11_sources()
    return {
        "contract": VERSION,
        "variable_count": definitions["variable_count"],
        "input_widths": definitions["input_widths"],
        "candidate_count": definitions["candidate_count"],
        "small_input_count": definitions["small_input_count"],
        "holdout_input_count": definitions["holdout_input_count"],
        "candidates": definitions["candidates"],
        "topologies": definitions["topologies"],
        "domains": definitions["domains"],
        "holdouts": definitions["holdouts"],
        "reference": definitions["reference"],
        "factor_numbering": definitions["factor_numbering"],
        "schedule": "fifo",
        "budget": dict(m10.BUDGET),
        "candidate_input_checks": m10.MATRIX_CHECKS,
        "objective": OBJECTIVE,
        "optima": _canonical_optima(),
        "baseline": _baseline_binding(baseline_path),
        "sources": sources,
    }


def freeze(path=FREEZE, *, baseline_path=BASELINE):
    """Write the M11 pre-proof freeze without touching the M10 archive."""
    path = Path(path)
    if path.resolve() in {PROOF.resolve(), *_protected_paths(baseline_path=baseline_path)}:
        raise ValueError("the M11 freeze cannot replace frozen inputs or prior evidence")
    bindings = frozen_bindings(baseline_path=baseline_path)
    _atomic_json(path, bindings)
    return bindings


def _require_shape(bindings):
    if not isinstance(bindings, dict) or set(bindings) != set(MANIFEST_FIELDS):
        raise ValueError("M11 freeze has unexpected fields")
    if bindings["contract"] != VERSION:
        raise ValueError("M11 freeze has the wrong contract")
    if bindings["schedule"] != "fifo":
        raise ValueError("M11 freeze has the wrong schedule")
    if not isinstance(bindings["optima"], dict) or set(bindings["optima"]) != set(core.TOPOLOGY_IDS):
        raise ValueError("M11 freeze has the wrong topology order")
    if not isinstance(bindings["baseline"], dict) or set(bindings["baseline"]) != set(BASELINE_FIELDS):
        raise ValueError("M11 freeze has invalid baseline fields")
    if not isinstance(bindings["sources"], dict):
        raise ValueError("M11 freeze has invalid source digests")


def require_frozen(path=FREEZE):
    """Load and validate the freeze using definitions reconstructed from M10."""
    bindings = read_json(path)
    _require_shape(bindings)
    definitions = core.frozen_bindings()
    for name in ("variable_count", "input_widths", "candidate_count", "small_input_count",
                 "holdout_input_count", "candidates", "topologies", "domains", "holdouts",
                 "reference", "factor_numbering"):
        if not same_evidence(bindings[name], definitions[name]):
            raise ValueError(f"M11 freeze {name} differs from the M10 search definitions")
    if not same_evidence(bindings["budget"], dict(m10.BUDGET)):
        raise ValueError("M11 freeze budget differs from M10")
    if bindings["candidate_input_checks"] != m10.MATRIX_CHECKS:
        raise ValueError("M11 freeze candidate coverage differs from M10")
    if bindings["objective"] != OBJECTIVE:
        raise ValueError("M11 freeze objective differs from the approved objective")
    if not same_evidence(bindings["optima"], _canonical_optima()):
        raise ValueError("M11 freeze optimum claims differ from the approved claims")
    expected_sources = _m11_sources()
    if not same_evidence(bindings["sources"], expected_sources):
        raise ValueError("M11 freeze source digests differ from the repository")
    baseline = bindings["baseline"]
    for name in ("archive_sha256", "decoded_sha256", "freeze_sha256"):
        digest = baseline[name]
        if not isinstance(digest, str) or len(digest) != 64 or any(
                character not in "0123456789abcdef" for character in digest):
            raise ValueError(f"M11 freeze has an invalid baseline {name}")
    if baseline["contract"] != core.VERSION:
        raise ValueError("M11 freeze baseline has the wrong M10 contract")
    if baseline["implementation_status"] != "accepted":
        raise ValueError("M11 freeze baseline is not accepted")
    if baseline["topology_ids"] != list(core.TOPOLOGY_IDS):
        raise ValueError("M11 freeze baseline has the wrong topology order")
    m10_freeze = _m10_freeze_binding()
    if baseline["freeze_sha256"] != spec_digest(m10_freeze):
        raise ValueError("M11 freeze baseline does not bind the reconstructed M10 freeze")
    return bindings


def read_baseline(path, bindings):
    """Read the digest-bound M10 archive and validate its trusted header."""
    _require_shape(bindings)
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ValueError(f"M10 baseline archive is unavailable: {path}") from error
    if sha256(raw).hexdigest() != bindings["baseline"]["archive_sha256"]:
        raise ValueError("M10 baseline archive digest differs from the M11 freeze")
    decoded, report = _decode_baseline(raw, path)
    if sha256(decoded).hexdigest() != bindings["baseline"]["decoded_sha256"]:
        raise ValueError("M10 baseline decoded digest differs from the M11 freeze")
    report = _validate_baseline_header(report, path)
    if report["freeze_sha256"] != bindings["baseline"]["freeze_sha256"]:
        raise ValueError("M10 baseline freeze digest differs from the M11 freeze")
    return report
