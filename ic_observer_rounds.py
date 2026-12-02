"""Exact and finite checks for the M22 prefix observer's query complexity."""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Iterator
from itertools import product
from pathlib import Path


def words(depth: int) -> Iterator[str]:
    for bits in product("01", repeat=depth):
        yield "".join(bits)


def reply_capacity(probes: int, rounds: int) -> int:
    """Maximum transcript count allowed by the tree bound alone."""
    base, extra = divmod(probes, rounds)
    return (base + 1) ** (rounds - extra) * (base + 2) ** extra


def block_lengths(depth: int, rounds: int) -> tuple[int, ...]:
    short, long_blocks = divmod(depth, rounds)
    return (short,) * (rounds - long_blocks) + (short + 1,) * long_blocks


def block_cost(depth: int, rounds: int) -> int:
    return sum(2**length - 1 for length in block_lengths(depth, rounds))


def transcript_lower_bound(depth: int, rounds: int) -> int:
    target = 2**depth
    low, high = 0, block_cost(depth, rounds)
    while low < high:
        middle = (low + high) // 2
        if reply_capacity(middle, rounds) >= target:
            high = middle
        else:
            low = middle + 1
    return low


def minimum_cuts(depth: int, capacity: int) -> int:
    """Fewest binomial-tree edge cuts that leave at most capacity vertices per part."""
    if capacity < 1:
        raise ValueError("component capacity must be positive")
    suffix_bits = min(depth, capacity.bit_length() - 1)
    return 2 ** (depth - suffix_bits) - 1


def two_round_optimum(depth: int) -> int:
    """Exact worst-case query count with at most two batches."""
    return block_cost(depth, 2)


def block_search(
    lengths: tuple[int, ...], ask: Callable[[tuple[str, ...]], tuple[int, ...]]
) -> tuple[str, int]:
    """Recover the word through complete batches of continuation probes."""
    known = ""
    probes_used = 0
    for length in lengths:
        if not length:
            continue
        batch = tuple(known + tail for size in range(length) for tail in words(size))
        replies = ask(batch)
        probes_used += len(batch)
        reply_table = dict(zip(batch, replies, strict=True))
        for _ in range(length):
            known += str(reply_table[known])
    return known, probes_used


def _prefix_reply(word: str, probe: str) -> int:
    return int(word.startswith(probe + "1"))


def partition_cut_dp(depth: int, capacity: int) -> int:
    """Check the capacity formula by considering both choices at every child edge."""
    # A row holds the fewest cuts for each attainable residual root size.
    subtree_costs = [{1: 0}]
    for _ in range(depth):
        root_costs = {1: 0}
        for child_costs in subtree_costs:
            cut_cost = min(child_costs.values()) + 1
            next_costs = {size: cuts + cut_cost for size, cuts in root_costs.items()}
            for root_size, root_cuts in root_costs.items():
                for child_size, child_cuts in child_costs.items():
                    size = root_size + child_size
                    if size <= capacity:
                        cuts = root_cuts + child_cuts
                        next_costs[size] = min(cuts, next_costs.get(size, cuts))
            root_costs = next_costs
        subtree_costs.append(root_costs)
    return min(subtree_costs[-1].values())


def exhaustive_two_rounds(depth: int) -> dict:
    """Enumerate every first batch by direct reply grouping, without the tree proof."""
    if not 1 <= depth <= 4:
        raise ValueError("exhaustive search covers depths 1 through 4")
    hidden_words = tuple(words(depth))
    probes = tuple(prefix for size in range(depth) for prefix in words(size))
    columns = tuple(sum(_prefix_reply(word, probe) << index
                        for index, word in enumerate(hidden_words)) for probe in probes)
    # Index each answer vector by a bit mask over its hidden words.
    reply_sets: list[tuple[int, ...]] = [(2 ** len(hidden_words) - 1,)]
    minimum_by_capacity: list[int | None] = [None] * (len(hidden_words) + 1)
    exact_cost = len(probes)
    count_by_optimal_first_size: dict[int, int] = {}
    for mask in range(2 ** len(probes)):
        if mask:
            last_bit = mask & -mask
            yes = columns[last_bit.bit_length() - 1]
            groups = reply_sets[mask ^ last_bit]
            reply_sets.append(tuple(part for group in groups
                                    for part in (group & yes, group & ~yes) if part))
        worst_group = max(group.bit_count() for group in reply_sets[mask])
        first_size = mask.bit_count()
        previous = minimum_by_capacity[worst_group]
        if previous is None or first_size < previous:
            minimum_by_capacity[worst_group] = first_size
        # Consecutive prefix intervals are nested or disjoint. In these
        # groups, one second-batch query per split is sufficient and necessary.
        total = first_size + worst_group - 1
        if total < exact_cost:
            exact_cost = total
            count_by_optimal_first_size.clear()
        if total == exact_cost:
            count_by_optimal_first_size[first_size] = (
                count_by_optimal_first_size.get(first_size, 0) + 1
            )

    fewest = len(probes)
    cuts = []
    for observed in minimum_by_capacity[1:]:
        if observed is not None:
            fewest = min(fewest, observed)
        cuts.append(fewest)
    return {
        "depth": depth,
        "first_batches": len(reply_sets),
        "minimum_first_batch_by_capacity": cuts,
        "optimal_first_batch_counts": sorted(count_by_optimal_first_size.items()),
        "optimum": exact_cost,
    }


def make_report() -> dict:
    bounds = []
    for depth in range(1, 13):
        for rounds in range(1, depth + 1):
            lower = transcript_lower_bound(depth, rounds)
            upper = block_cost(depth, rounds)
            proven = upper if rounds == 2 or lower == upper else None
            bounds.append({"depth": depth, "rounds": rounds, "transcript_lower": lower,
                           "block_upper": upper, "exact": proven})

    exhaustive = []
    for depth in range(1, 5):
        result = exhaustive_two_rounds(depth)
        expected_cuts = [minimum_cuts(depth, size) for size in range(1, 2**depth + 1)]
        if (result["minimum_first_batch_by_capacity"] != expected_cuts
                or result["optimum"] != two_round_optimum(depth)):
            raise ValueError(f"exhaustive reply audit falsified the formula at depth {depth}")
        exhaustive.append(result)

    capacity_checks = []
    for depth in (7, 9):
        upper = two_round_optimum(depth)
        # A larger capacity has second-batch cost alone above the upper bound.
        cuts = [partition_cut_dp(depth, size) for size in range(1, upper + 2)]
        expected = [minimum_cuts(depth, size) for size in range(1, upper + 2)]
        if cuts != expected or min(k + i for i, k in enumerate(cuts)) != upper:
            raise ValueError(f"dynamic partition audit falsified the formula at depth {depth}")
        capacity_checks.append({"depth": depth, "minimum_first_batch_by_capacity": cuts,
                                "optimum": upper})

    replays = 0
    for depth in range(1, 9):
        for hidden in words(depth):
            def ask(batch: tuple[str, ...]) -> tuple[int, ...]:
                return tuple(_prefix_reply(hidden, probe) for probe in batch)

            for rounds in range(1, depth + 1):
                result = block_search(block_lengths(depth, rounds), ask)
                if result != (hidden, block_cost(depth, rounds)):
                    raise ValueError(f"block replay failed for {hidden!r} in {rounds} rounds")
                replays += 1
    return {"schema": 1, "bounds": bounds, "exhaustive_two_rounds": exhaustive,
            "partition_dp_checks": capacity_checks, "block_replays": replays}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output", type=Path, help="write the deterministic report")
    output.add_argument("--verify", type=Path, help="recompute and verify the archived report")
    args = parser.parse_args()
    report = json.dumps(make_report(), indent=2, sort_keys=True) + "\n"
    if args.verify:
        if args.verify.read_text(encoding="utf-8") != report:
            parser.exit(1, f"report differs from recomputed evidence: {args.verify}\n")
        print(f"Verified {args.verify}")
    elif args.output:
        args.output.write_text(report, encoding="utf-8", newline="\n")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
