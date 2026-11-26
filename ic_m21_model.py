"""Frozen M21 component rules, probe strategies, and independent oracle.

The hidden component is a three-question truth table.  The oracle reads that
table and computes the observations an external strategy can obtain.  Graph
construction receives only the frozen strategy declarations, while the
verifier retains the rule table and computes expected records after a native
run has ended.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations, product


RULE_IDS = ("H00", "H01", "H10", "H11")
RULES = {
    "H00": (0, 0, 0),
    "H01": (0, 1, 0),
    "H10": (1, 0, 0),
    "H11": (1, 0, 1),
}
PROBES = (0, 1, 2)
PROBE_NAMES = {0: "Q0", 1: "Q1", 2: "Q2"}
SCHEDULES = (("fifo", None), ("lifo", None), ("seeded", 17))
BUDGET = {"primitive_interactions": 10_000, "live_cells": 512}


# Fixed strategies declare only their probe order.  The adaptive strategy
# declares its first probe and the two response-dependent branches.  Neither
# declaration depends on a hidden rule.
STRATEGY_SPECS = {
    "passive": {"mode": "passive", "probes": ()},
    "fixed_q0": {"mode": "fixed", "probes": (0,)},
    "fixed_q1": {"mode": "fixed", "probes": (1,)},
    "fixed_q2": {"mode": "fixed", "probes": (2,)},
    "fixed_q0q1": {"mode": "fixed", "probes": (0, 1)},
    "fixed_q0q2": {"mode": "fixed", "probes": (0, 2)},
    "fixed_q1q2": {"mode": "fixed", "probes": (1, 2)},
    "fixed_q0q1q2": {"mode": "fixed", "probes": (0, 1, 2)},
    "adaptive": {"mode": "adaptive", "first": 0, "branches": {0: 1, 1: 2}},
}
STRATEGIES = tuple(STRATEGY_SPECS)


def case_name(rule: str, strategy: str, schedule: str) -> str:
    """Return the canonical, filename-safe identity for one matrix case."""
    return f"{rule}-{strategy}-{schedule}"


def make_case(rule: str, strategy: str, schedule: str) -> dict:
    """Construct one validated, JSON-safe M21 case."""
    if rule not in RULES:
        raise ValueError(f"unknown M21 rule: {rule!r}")
    if strategy not in STRATEGY_SPECS:
        raise ValueError(f"unknown M21 strategy: {strategy!r}")
    selected = [(policy, seed) for policy, seed in SCHEDULES if policy == schedule]
    if len(selected) != 1:
        raise ValueError(f"unknown M21 schedule: {schedule!r}")
    _, seed = selected[0]
    return {
        "name": case_name(rule, strategy, schedule),
        "rule": rule,
        "strategy": strategy,
        "schedule": schedule,
        "seed": seed,
    }


MATRIX_CASES = tuple(
    make_case(rule, strategy, schedule)
    for rule in RULE_IDS
    for strategy in STRATEGIES
    for schedule, _ in SCHEDULES
)
SMOKE_CASES = (
    make_case("H01", "adaptive", "fifo"),
    make_case("H11", "adaptive", "fifo"),
    make_case("H00", "fixed_q1q2", "fifo"),
    make_case("H10", "fixed_q1q2", "fifo"),
)
CASE_INDEX = {case["name"]: case for case in MATRIX_CASES}


def cases() -> list[dict]:
    """Return the frozen 4 x 9 x 3 acceptance matrix."""
    return [dict(case) for case in MATRIX_CASES]


def validate_case(case: Mapping) -> dict:
    """Validate the complete M21 case identity without consulting a graph."""
    required = {"name", "rule", "strategy", "schedule", "seed"}
    if not isinstance(case, Mapping) or set(case) != required:
        raise ValueError("an M21 case must contain exactly name, rule, strategy, schedule, and seed")
    rule, strategy, schedule, seed = (
        case["rule"], case["strategy"], case["schedule"], case["seed"]
    )
    if not isinstance(case["name"], str) or not case["name"]:
        raise ValueError("an M21 case needs a nonempty name")
    if rule not in RULES:
        raise ValueError(f"unknown M21 rule: {rule!r}")
    if strategy not in STRATEGY_SPECS:
        raise ValueError(f"unknown M21 strategy: {strategy!r}")
    if schedule not in ("fifo", "lifo", "seeded"):
        raise ValueError(f"unknown M21 schedule: {schedule!r}")
    expected_seed = 17 if schedule == "seeded" else None
    if seed != expected_seed:
        raise ValueError("the seeded M21 schedule is frozen at seed 17")
    if case["name"] != case_name(rule, strategy, schedule):
        raise ValueError("M21 case name differs from its rule, strategy, and schedule")
    return dict(case)


def validate_budget(budget: Mapping) -> dict:
    """Validate per-case resource limits no higher than the frozen defaults.

    Lower limits are useful for negative controls.  A qualifying campaign
    must stay within the declared 10,000-interaction and 512-cell ceilings.
    """
    required = {"primitive_interactions", "live_cells"}
    if not isinstance(budget, Mapping) or set(budget) != required:
        raise ValueError("an M21 budget must contain primitive_interactions and live_cells")
    for key in required:
        if type(budget[key]) is not int or budget[key] < 0:
            raise ValueError("M21 budget limits must be non-negative integers")
        if budget[key] > BUDGET[key]:
            raise ValueError(f"M21 {key} budget exceeds the frozen default")
    return dict(budget)


def _probe_sequence(rule: str, strategy: str) -> tuple[int, ...]:
    """Choose probes using only the strategy declaration and prior replies."""
    spec = STRATEGY_SPECS[strategy]
    if spec["mode"] == "passive":
        return ()
    if spec["mode"] == "fixed":
        return tuple(spec["probes"])
    first = spec["first"]
    first_bit = RULES[rule][first]
    second = spec["branches"][first_bit]
    return first, second


def probe_sequence(rule: str, strategy: str) -> list[int]:
    """Expose the expected probes for one hidden rule and declared strategy.

    This helper belongs to the verifier.  Native construction receives only
    ``strategy_spec`` and must discover the second adaptive probe by reply.
    """
    if rule not in RULES:
        raise ValueError(f"unknown M21 rule: {rule!r}")
    if strategy not in STRATEGY_SPECS:
        raise ValueError(f"unknown M21 strategy: {strategy!r}")
    return list(_probe_sequence(rule, strategy))


def _validate_terminal_record(terminal_record) -> tuple[tuple[int, int], ...]:
    if not isinstance(terminal_record, Sequence) or isinstance(
        terminal_record, (str, bytes, bytearray)
    ):
        raise ValueError("an M21 terminal record must be an ordered sequence")
    pairs = []
    for entry in terminal_record:
        if not isinstance(entry, Sequence) or isinstance(entry, (str, bytes, bytearray)):
            raise ValueError("each M21 terminal-record entry must be a probe/reply pair")
        if len(entry) != 2:
            raise ValueError("each M21 terminal-record entry must contain two integers")
        probe, bit = entry
        if type(probe) is not int or probe not in PROBES or type(bit) is not int or bit not in (0, 1):
            raise ValueError("M21 terminal-record entries must be a Q0/Q1/Q2 probe and a bit")
        pairs.append((probe, bit))
    return tuple(pairs)


def _expected_record_shape(strategy: str, record: tuple[tuple[int, int], ...]) -> None:
    """Reject reordered or invented records before computing an observation key."""
    spec = STRATEGY_SPECS[strategy]
    probes = tuple(probe for probe, _ in record)
    if spec["mode"] == "passive":
        if record:
            raise ValueError("the passive strategy records no probes")
        return
    if spec["mode"] == "fixed":
        if probes != tuple(spec["probes"]):
            raise ValueError("the terminal record does not follow the fixed strategy")
        return
    if len(record) != 2 or probes[0] != spec["first"]:
        raise ValueError("the adaptive strategy records its first probe and one branch")
    expected_second = spec["branches"][record[0][1]]
    if probes[1] != expected_second:
        raise ValueError("the adaptive terminal record follows the wrong response branch")


def observation_key(strategy: str, terminal_record) -> str:
    """Return the strategy-local observable represented by a native record."""
    if strategy not in STRATEGY_SPECS:
        raise ValueError(f"unknown M21 strategy: {strategy!r}")
    record = _validate_terminal_record(terminal_record)
    _expected_record_shape(strategy, record)
    spec = STRATEGY_SPECS[strategy]
    if spec["mode"] == "passive":
        return "DONE"
    bits = "".join(str(bit) for _, bit in record)
    if spec["mode"] == "adaptive":
        return "H" + bits
    label = "+".join(PROBE_NAMES[probe] for probe in spec["probes"])
    return label + ":" + bits


def partitions(strategy: str) -> dict[str, list[str]]:
    """Group all hidden rules by the observation their records expose."""
    if strategy not in STRATEGY_SPECS:
        raise ValueError(f"unknown M21 strategy: {strategy!r}")
    groups: dict[str, list[str]] = {}
    for rule in RULE_IDS:
        record = tuple((probe, RULES[rule][probe]) for probe in _probe_sequence(rule, strategy))
        key = observation_key(strategy, record)
        groups.setdefault(key, []).append(rule)
    return groups


def all_partitions() -> dict[str, dict[str, list[str]]]:
    """Return every frozen strategy partition in declaration order."""
    return {strategy: partitions(strategy) for strategy in STRATEGIES}


def expected_record(case: Mapping) -> dict:
    """Compute one observation solely from the frozen truth table and strategy."""
    case = validate_case(case)
    rule, strategy = case["rule"], case["strategy"]
    probes = _probe_sequence(rule, strategy)
    responses = tuple(RULES[rule][probe] for probe in probes)
    terminal_record = [[probe, bit] for probe, bit in zip(probes, responses)]
    key = observation_key(strategy, terminal_record)
    candidates = list(partitions(strategy)[key])
    schedule_spec = next(
        {"policy": policy, "seed": seed} for policy, seed in SCHEDULES if policy == case["schedule"]
    )
    return {
        "rule": rule,
        "strategy": strategy,
        "schedule": schedule_spec,
        "probes": list(probes),
        "responses": list(responses),
        "terminal_record": terminal_record,
        "observable": key,
        "partition": candidates,
        "identifiable": len(candidates) == 1,
        "identified_rule": candidates[0] if len(candidates) == 1 else None,
    }


def _fixed_sequence_partitions(probes: tuple[int, ...]) -> dict[str, list[str]]:
    if not isinstance(probes, tuple) or len(probes) > 2 or any(
        type(probe) is not int or probe not in PROBES for probe in probes
    ):
        raise ValueError("a fixed sequence has at most two Q0/Q1/Q2 probes")
    groups: dict[str, list[str]] = {}
    label = "+".join(PROBE_NAMES[probe] for probe in probes)
    for rule in RULE_IDS:
        bits = "".join(str(RULES[rule][probe]) for probe in probes)
        groups.setdefault(label + ":" + bits, []).append(rule)
    return groups


def fixed_sequence_audit(probes: Sequence[int]) -> dict:
    """Audit one fixed sequence of zero, one, or two probes."""
    sequence = tuple(probes)
    groups = _fixed_sequence_partitions(sequence)
    collisions = sorted(
        {
            tuple(sorted(pair))
            for rules in groups.values()
            for pair in combinations(rules, 2)
        }
    )
    return {
        "probes": list(sequence),
        "groups": groups,
        "max_group_size": max(map(len, groups.values()), default=0),
        "colliding_pairs": [list(pair) for pair in collisions],
        "identifiable": len(groups) == len(RULE_IDS),
    }


def two_probe_audit() -> dict:
    """Enumerate every fixed sequence of at most two probes and adaptive."""
    sequences = [
        sequence for length in range(3) for sequence in product(PROBES, repeat=length)
    ]
    rows = [fixed_sequence_audit(sequence) for sequence in sequences]
    exact_two = [row for row in rows if len(row["probes"]) == 2]
    adaptive = partitions("adaptive")
    return {
        "budget": 2,
        "fixed_sequences": rows,
        "fixed_sequence_count": len(rows),
        "exact_two_probe_count": len(exact_two),
        "exact_two_probe_sequences_all_confuse": all(
            not row["identifiable"] for row in exact_two
        ),
        "confusing_fixed_sequence_count": sum(not row["identifiable"] for row in rows),
        "all_fixed_sequences_confuse": all(not row["identifiable"] for row in rows),
        "adaptive_groups": adaptive,
        "adaptive_group_count": len(adaptive),
        "adaptive_identifies_all": (
            len(adaptive) == len(RULE_IDS) and all(len(group) == 1 for group in adaptive.values())
        ),
    }


def verify_two_probe_claim() -> dict:
    """Raise unless two probes identify all rules only with result control."""
    audit = two_probe_audit()
    if (audit["fixed_sequence_count"] != 13
            or audit["exact_two_probe_count"] != 9
            or not audit["exact_two_probe_sequences_all_confuse"]
            or not audit["all_fixed_sequences_confuse"]):
        raise ValueError("a two-probe fixed sequence distinguishes all frozen rules")
    if not audit["adaptive_identifies_all"]:
        raise ValueError("the adaptive two-probe strategy fails to distinguish all frozen rules")
    return audit


__all__ = [
    "BUDGET",
    "CASE_INDEX",
    "MATRIX_CASES",
    "PROBES",
    "PROBE_NAMES",
    "RULE_IDS",
    "RULES",
    "SCHEDULES",
    "SMOKE_CASES",
    "STRATEGIES",
    "STRATEGY_SPECS",
    "all_partitions",
    "cases",
    "expected_record",
    "fixed_sequence_audit",
    "observation_key",
    "partitions",
    "two_probe_audit",
    "validate_budget",
    "validate_case",
    "verify_two_probe_claim",
]
