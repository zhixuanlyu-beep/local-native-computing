"""Two-batch prefix search with one adversarial reply flip."""

from __future__ import annotations

import argparse
import json
from functools import cache
from itertools import combinations, product
from pathlib import Path


MAX_MULTIPLICITY = 3


def components(multiplicities):
    """Contract the unqueried edges of the clear-rightmost-one tree."""
    size = len(multiplicities) + 1
    root, mass = [0] * size, [0] * size
    edges = []
    for child in range(size):
        count = multiplicities[child - 1] if child else 0
        if count:
            parent_root = root[child & (child - 1)]
            root[child] = child
            edges.append((child, parent_root, count))
        elif child:
            root[child] = root[child & (child - 1)]
        mass[root[child]] += 1
    return mass, edges


def continuation(multiplicities):
    """Exact worst second-batch cost for a fixed first-batch multiset."""
    mass, edges = components(multiplicities)
    truth = [max(0, 3 * (count - 1)) for count in mass]
    inconsistent = 0
    for left, right, count in edges:
        if count == 1:
            truth[left] += mass[right] + 1
            truth[right] += mass[left] + 1
        elif count == 2:
            inconsistent = max(inconsistent, mass[left] + mass[right] - 1)
    return max(max(truth), inconsistent)


def first_prefixes(depth):
    """Order prefixes by the child reached by its cut, from 1 to 2^d-1."""
    for child in range(1, 1 << depth):
        word = format(child, f'0{depth}b')
        yield word[:word.rfind('1')]


def check_strategy(depth, strategy):
    """Check an explicit strategy by enumerating words and flipped replies."""
    def read_batch(value):
        if (not isinstance(value, list)
                or any(not isinstance(p, str) or len(p) >= depth or set(p) - {'0', '1'} for p in value)):
            raise ValueError('each batch must be a list of binary prefixes shorter than the word')
        return value

    def responses(word, prefixes, remaining):
        honest = ''.join('1' if word.startswith(p + '1') else '0' for p in prefixes)
        yield honest, remaining
        if remaining:
            for offset, bit in enumerate(honest):
                flip = '0' if bit == '1' else '1'
                yield honest[:offset] + flip + honest[offset + 1:], 0

    if depth < 0 or not isinstance(strategy, dict) or strategy.keys() != {'first', 'second'}:
        raise ValueError('provide a nonnegative depth and a strategy with first and second fields')
    first = read_batch(strategy['first'])
    second = strategy['second']
    possible = {}
    for index in range(1 << depth):
        word = format(index, f'0{depth}b') if depth else ''
        for reply, remaining in responses(word, first, 1):
            possible.setdefault(reply, []).append((word, remaining))
    if not isinstance(second, dict) or second.keys() != possible.keys():
        raise ValueError('provide a second batch for each reachable first transcript')

    worst = 0
    for transcript, candidates in possible.items():
        batch = read_batch(second[transcript])
        worst = max(worst, len(batch))
        decoder = {}
        for word, remaining in candidates:
            for reply, _ in responses(word, batch, remaining):
                other = decoder.setdefault(reply, word)
                if other != word:
                    raise ValueError(f'words {other!r} and {word!r} share replies {transcript!r}, {reply!r}')
    return {'first': len(first), 'worst_second': worst, 'worst_total': len(first) + worst,
            'first_transcripts': len(possible)}


def _literal(depth):
    """Find branch optima from explicit answer strings and error masks."""
    n = 1 << depth
    prefixes = tuple(first_prefixes(depth))
    words = [format(i, f'0{depth}b') for i in range(n)]
    answers = [tuple(word.startswith(prefix + '1') for prefix in prefixes) for word in words]
    pairs = list(combinations(range(n), 2))
    # Independent finite search over all second-round multiplicities.
    differences = [
        tuple(i for i, (u, v) in enumerate(zip(answers[a], answers[b], strict=True)) if u != v)
        for a, b in pairs
    ]
    feasible = []
    for counts in product(range(MAX_MULTIPLICITY + 1), repeat=len(prefixes)):
        mask = 0
        for i, changes in enumerate(differences):
            distance = min(3, sum(counts[j] for j in changes))
            mask |= ((1 << distance) - 1) << (3 * i)
        feasible.append((sum(counts), mask))
    feasible.sort(key=lambda row: row[0])

    @cache
    def last(clean, spent):
        required = 0
        union = clean | spent
        for i, (a, b) in enumerate(pairs):
            if (union >> a) & (union >> b) & 1:
                budgets = ((clean >> a) & 1) + ((clean >> b) & 1)
                required |= 1 << (3 * i + budgets)
        return next(q for q, covered in feasible if required & covered == required)

    def worst(first):
        slots = [i for i, count in enumerate(first) for _ in range(count)]
        clean, spent = {}, {}
        for i, bits in enumerate(answers):
            recorded = sum(bits[col] << offset for offset, col in enumerate(slots))
            clean[recorded] = clean.get(recorded, 0) | (1 << i)
            for offset in range(len(slots)):
                flipped = recorded ^ (1 << offset)
                spent[flipped] = spent.get(flipped, 0) | (1 << i)
        return max(last(clean.get(reply, 0), spent.get(reply, 0)) for reply in clean.keys() | spent.keys())

    return worst, last.cache_info


def _literal_audit(depth):
    evaluator, cache_stats = _literal(depth)
    m = (1 << depth) - 1
    profile = [None] * (3 * m + 1)
    best, optimizers = None, []
    for first in product(range(MAX_MULTIPLICITY + 1), repeat=m):
        queries = sum(first)
        tail = evaluator(first)
        if tail != continuation(first):
            raise ValueError(f'literal second round differs at depth {depth}, first batch {first}')
        if profile[queries] is None or tail < profile[queries]:
            profile[queries] = tail
        total = queries + tail
        if best is None or total < best:
            best, optimizers = total, []
        if total == best:
            optimizers.append(list(first))
    return {'depth': depth, 'batches_checked': (MAX_MULTIPLICITY + 1)**m,
            'literal_candidate_states': cache_stats().currsize,
            'best_second_by_first_cost': profile, 'minimum_total': best, 'optimal_first_batches': optimizers}


def optimize_supports(depth):
    """Exact cut-support search using the structural second-batch formula."""
    n = 1 << depth
    if n == 1:
        return {'depth': 0, 'minimum_total': 0, 'optimal_first_batches': [[]]}
    width = (depth + 1) // 2
    stride = 1 << (depth - width)
    seed = [2 if child % stride == 0 else 0 for child in range(1, n)]
    best = sum(seed) + continuation(seed)
    candidates, complete, pruned, nodes = [], 0, 0, 0
    first = [0] * (n - 1)

    for support in range(1 << (n - 1)):
        flags = [(support >> i) & 1 for i in range(n - 1)]
        mass, edges = components(flags)
        loads = [max(0, 3 * (count - 1)) for count in mass]
        base = max(loads)
        if len(edges) + base > best:
            pruned += 1
            continue

        def assign(index, cost, bound):
            nonlocal best, complete, nodes
            nodes += 1
            if cost + len(edges) - index + bound > best:
                return
            if index == len(edges):
                complete += 1
                total = cost + bound
                if total < best:
                    best = total
                    candidates.clear()
                candidates.append(first.copy())
                return
            left, right, _ = edges[index]
            first[left - 1] = 1
            loads[left] += mass[right] + 1
            loads[right] += mass[left] + 1
            assign(index + 1, cost + 1, max(bound, loads[left], loads[right]))
            loads[left] -= mass[right] + 1
            loads[right] -= mass[left] + 1
            first[left - 1] = 2
            assign(index + 1, cost + 2, max(bound, mass[left] + mass[right] - 1))
            first[left - 1] = 3
            assign(index + 1, cost + 3, bound)
            first[left - 1] = 0

        assign(0, 0, base)
    return {'depth': depth, 'supports': 1 << (n - 1), 'supports_rejected_at_root': pruned,
            'assignment_nodes': nodes, 'complete_assignments_after_pruning': complete,
            'minimum_total': best, 'optimal_first_batches': candidates}


def _keep(table, key, cost):
    table[key] = min(table.get(key, cost), cost)


def _pareto(table):
    low = {}
    kept = {}
    for (size, load), cost in sorted(table.items()):
        if size not in low or cost < low[size]:
            kept[size, load] = cost
            low[size] = cost
    return kept


def min_first_for_tail(depth, tail):
    """Least first-batch size under an absolute cap on the second batch."""
    size_limit = min(1 << depth, tail // 3 + 1)
    open_ranks, closed_ranks = [], []
    for rank in range(depth + 1):
        open_at_rank, closed_at_rank = {}, {}
        for target in range(1, size_limit + 1):
            room = tail - 3 * (target - 1)
            states = {(1, 0): 0}
            for child in range(rank):
                options = open_ranks[child][target].copy()
                for size, closes in closed_ranks[child].items():
                    for load, cost in closes:
                        if load + target + 1 <= tail - 3 * (size - 1):
                            _keep(options, (0, size + 1), cost + 1)
                        cut = 2 if target + size - 1 <= tail else 3
                        _keep(options, (0, 0), cost + cut)
                merged = {}
                for (a, load), cost in states.items():
                    for (extra, extra_load), extra_cost in options.items():
                        if a + extra <= target and load + extra_load <= room:
                            _keep(merged, (a + extra, load + extra_load), cost + extra_cost)
                states = _pareto(merged)
                if not states:
                    break
            open_at_rank[target] = states
            closed_at_rank[target] = [(load, cost) for (a, load), cost in states.items() if a == target]
        open_ranks.append(open_at_rank)
        closed_ranks.append(closed_at_rank)
    return min(cost for rows in closed_ranks[-1].values() for _, cost in rows)


def _threshold_audit(depth):
    stride = 1 << (depth // 2)
    candidate = [2 if child % stride == 0 else 0 for child in range(1, 1 << depth)]
    upper = sum(candidate) + continuation(candidate)
    costs = [min_first_for_tail(depth, tail) for tail in range(upper + 1)]
    optimum = min(tail + first for tail, first in enumerate(costs))
    return {'depth': depth, 'first_costs_by_second_cap': costs, 'minimum_total': optimum,
            'double_block_total': upper}


def audit():
    example = {'first': ['', ''], 'second': {'00': ['0'] * 3, '01': ['', '0', '1'],
                                             '10': ['', '0', '1'], '11': ['1'] * 3}}
    example_cost = check_strategy(2, example)
    literal = [_literal_audit(d) for d in range(1, 4)]
    structural = [optimize_supports(d) for d in range(1, 5)]
    thresholds = [_threshold_audit(d) for d in range(1, 9)]
    for direct, derived in zip(literal, structural[:3], strict=True):
        if (direct['minimum_total'] != derived['minimum_total']
                or sorted(direct['optimal_first_batches']) != sorted(derived['optimal_first_batches'])):
            raise ValueError('literal optimizer and cut-support optimizer disagree')
        for cap, first in enumerate(thresholds[direct['depth'] - 1]['first_costs_by_second_cap']):
            expect = next(q for q, worst in enumerate(direct['best_second_by_first_cost']) if worst <= cap)
            if first != expect:
                raise ValueError('threshold dynamic program and literal profile disagree')
    for first, second in zip(structural, thresholds[:4], strict=True):
        if first['minimum_total'] != second['minimum_total']:
            raise ValueError('threshold optimizer and cut-support optimizer disagree')
    if any(row['minimum_total'] != row['double_block_total'] for row in thresholds):
        raise ValueError('the double-block witness misses a measured optimum')
    if example_cost['worst_total'] != literal[1]['minimum_total']:
        raise ValueError('the explicit depth-two witness misses the optimum')
    return {'format': 'IC-PREFIX-ONE-LIE-AUDIT-1', 'literal': literal, 'structural': structural,
            'threshold_dynamic_program': thresholds, 'depth_two_strategy': example,
            'depth_two_strategy_cost': example_cost}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    modes.add_parser('audit').add_argument('output', type=Path, nargs='?')
    modes.add_parser('verify').add_argument('archive', type=Path)
    batch = modes.add_parser('batch')
    batch.add_argument('depth', type=int)
    batch.add_argument('multiplicities', nargs='*', type=int)
    check = modes.add_parser('check')
    check.add_argument('depth', type=int)
    check.add_argument('strategy', type=Path)
    args = parser.parse_args()
    if args.action == 'batch':
        if (args.depth < 0 or len(args.multiplicities) != (1 << args.depth) - 1
                or any(m < 0 for m in args.multiplicities)):
            parser.error('provide exactly 2^depth − 1 nonnegative multiplicities')
        second = continuation(args.multiplicities)
        observed = {'prefixes': list(first_prefixes(args.depth)), 'first': sum(args.multiplicities),
                    'worst_second': second, 'worst_total': sum(args.multiplicities) + second}
    elif args.action == 'check':
        try:
            observed = check_strategy(args.depth, json.loads(args.strategy.read_text(encoding='utf-8')))
        except (OSError, ValueError) as error:
            parser.error(str(error))
    else:
        observed = audit()
    if args.action == 'verify':
        if json.loads(args.archive.read_text(encoding='utf-8')) != observed:
            parser.exit(1, 'one-lie audit differs from the archive\n')
        print('Verified literal, cut-support, and dynamic-programming one-flip audits')
    else:
        content = json.dumps(observed, indent=2, sort_keys=True, allow_nan=False) + '\n'
        if args.action == 'audit' and args.output:
            args.output.write_text(content, encoding='utf-8', newline='\n')
        else:
            print(content, end='')


if __name__ == '__main__':
    main()
