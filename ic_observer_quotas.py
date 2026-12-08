"""Exact prefix-observer quotas and a literal minimax review tool."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path


def _validate(depth, caps):
    if type(depth) is not int or depth < 0 or any(type(cap) is not int or cap < 0 for cap in caps):
        raise ValueError('depth and round caps must be nonnegative integers')


def block_plan(depth, caps):
    """Return a minimum-total allocation of bit positions, or None."""
    caps = tuple(caps)
    _validate(depth, caps)
    limits = [(cap + 1).bit_length() - 1 for cap in caps]
    if sum(limits) < depth:
        return None
    if depth == 0:
        return (0,) * len(caps)
    low, high = 0, min(depth, max(limits)) + 1
    while high - low > 1:
        middle = (low + high) // 2
        if sum(min(limit, middle) for limit in limits) <= depth:
            low = middle
        else:
            high = middle
    plan = [min(limit, low) for limit in limits]
    extra = depth - sum(plan)
    for index, limit in enumerate(limits):
        if extra and limit > low:
            plan[index] += 1
            extra -= 1
    return tuple(plan)


def _cost(plan):
    return None if plan is None else sum((1 << length) - 1 for length in plan)


def _words(depth):
    return (''.join(bits) for bits in product('01', repeat=depth))


def _answer(word, prefix):
    return '1' if word.startswith(prefix + '1') else '0'


class LiteralMinimax:
    """Enumerate reply partitions without a tree, rank, or block argument."""

    def __init__(self, depth):
        _validate(depth, ())
        if depth > 4:
            raise ValueError('literal minimax search covers depths 0 through 4')
        self.hidden = tuple(_words(depth))
        self.prefixes = tuple(prefix for length in range(depth) for prefix in _words(length))
        self.columns = [sum(1 << i for i, word in enumerate(self.hidden) if _answer(word, prefix) == '1')
                        for prefix in self.prefixes]
        self.full = (1 << len(self.hidden)) - 1
        self.partitions = {}
        self.values = {}

    def batches(self, mask):
        if mask not in self.partitions:
            found = {(mask,): ()}
            for i, column in enumerate(self.columns):
                yes = mask & column
                if yes in (0, mask):
                    continue
                for groups, sample in list(found.items()):
                    split = tuple(sorted(part for group in groups for part in (group & yes, group & ~yes) if part))
                    old = found.get(split)
                    if old is None or len(sample) + 1 < len(old):
                        found[split] = (*sample, i)
            self.partitions[mask] = sorted(((len(sample), groups, sample) for groups, sample in found.items()))
        return self.partitions[mask]

    def optimum(self, caps, mask=None):
        if mask is None:
            caps = tuple(caps)
            _validate(len(self.hidden[0]), caps)
            mask = self.full
        if mask.bit_count() == 1:
            return 0, ()
        if not caps or sum(caps) < (mask.bit_count() - 1).bit_length():
            return None, ()
        key = (mask, caps)
        if key in self.values:
            return self.values[key]
        value, chosen = None, ()
        for width, groups, sample in self.batches(mask):
            if width > caps[0] or (value is not None and width >= value):
                break
            worst = 0
            for group in groups:
                cost, _ = self.optimum(caps[1:], group)
                if cost is None or (value is not None and cost + width >= value):
                    break
                worst = max(worst, cost)
            else:
                value, chosen = width + worst, sample
        self.values[key] = value, chosen
        return self.values[key]

    def strategy(self, caps, mask=None):
        if mask is None:
            caps = tuple(caps)
            _validate(len(self.hidden[0]), caps)
            mask = self.full
        value, indexes = self.optimum(caps, mask)
        if value is None:
            return None
        if mask.bit_count() == 1:
            return {'word': self.hidden[mask.bit_length() - 1]}
        probes = [self.prefixes[i] for i in indexes]
        groups = {}
        for index, word in enumerate(self.hidden):
            if mask & (1 << index):
                reply = ''.join(_answer(word, prefix) for prefix in probes)
                groups[reply] = groups.get(reply, 0) | (1 << index)
        return {'batch': probes, 'branches': {reply: self.strategy(caps[1:], group)
                                              for reply, group in groups.items()}}


def check_strategy(depth, caps, strategy):
    """Verify every reachable branch of a supplied strategy and count its costs."""
    caps = tuple(caps)
    _validate(depth, caps)

    def check(node, words, round_index):
        if type(node) is not dict:
            raise ValueError('each reachable strategy node must be an object')
        if set(node) == {'word'}:
            if len(words) != 1 or node['word'] != words[0]:
                raise ValueError('a leaf misidentifies or fails to distinguish a hidden word')
            return Counter({0: 1})
        if set(node) != {'batch', 'branches'} or round_index >= len(caps):
            raise ValueError('invalid strategy node or too many rounds')
        probes, branches = node['batch'], node['branches']
        if (type(probes) is not list or len(probes) > caps[round_index] or any(
                type(p) is not str or len(p) >= depth or set(p) - {'0', '1'} for p in probes)):
            raise ValueError('invalid prefix or exceeded round cap')
        groups = {}
        for word in words:
            observation = ''.join(_answer(word, prefix) for prefix in probes)
            groups.setdefault(observation, []).append(word)
        if type(branches) is not dict or set(groups) != set(branches):
            raise ValueError('branch keys must match the reachable literal answers')
        counts = Counter()
        for observations, group in groups.items():
            for cost, count in check(branches[observations], group, round_index + 1).items():
                counts[cost + len(probes)] += count
        return counts

    counts = check(strategy, list(_words(depth)), 0)
    return {'worst_probes': max(counts), 'hidden_word_count': sum(counts.values()),
            'cost_distribution': sorted([cost, n] for cost, n in counts.items())}


def _suite(depth):
    if depth <= 3:
        return (caps for rounds in range(5) for caps in product(range(1 << depth), repeat=rounds))
    # All two-round caps plus a nonuniform multiround alphabet with unused rounds.
    return (*product(range(16), repeat=2), *product((0, 1, 2, 3, 7, 15), repeat=3),
            *product((0, 1, 2, 3), repeat=4))


def audit():
    depths = []
    for depth in range(5):
        literal = LiteralMinimax(depth)
        digest = sha256()
        counts = Counter()
        for caps in _suite(depth):
            plan = block_plan(depth, caps)
            expected = _cost(plan)
            cost, _ = literal.optimum(caps)
            if cost != expected:
                raise ValueError(f'minimax contradicts allocation at depth {depth}, caps {caps}: {cost} vs {expected}')
            if cost is not None:
                verified = check_strategy(depth, caps, literal.strategy(caps))
                if verified['worst_probes'] != cost:
                    raise ValueError(f'minimax strategy does not witness its cost: {depth}, {caps}')
            digest.update(json.dumps([caps, cost], separators=(',', ':')).encode() + b'\n')
            counts['feasible' if cost is not None else 'impossible'] += 1
        depths.append({'depth': depth, 'cases': sum(counts.values()), 'feasible': counts['feasible'],
                       'impossible': counts['impossible'], 'literal_values_sha256': digest.hexdigest()})
    return {'format': 'IC-PREFIX-QUOTA-AUDIT-1', 'depths': depths}


def _json(value):
    return json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n'


def _read_json(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('duplicate JSON object key')
        return result

    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='action', required=True)
    for action in ('plan', 'solve', 'check'):
        mode = modes.add_parser(action)
        mode.add_argument('depth', type=int)
        if action == 'check':
            mode.add_argument('strategy', type=Path)
        if action == 'solve':
            mode.add_argument('--output', type=Path)
        mode.add_argument('caps', nargs='*', type=int)
    modes.add_parser('audit').add_argument('output', type=Path, nargs='?')
    modes.add_parser('verify').add_argument('archive', type=Path)
    args = parser.parse_args()
    if args.action in ('audit', 'verify'):
        observed = audit()
        if args.action == 'verify':
            if _read_json(args.archive) != observed:
                parser.exit(1, 'literal quota audit differs from the archive\n')
            print(f"Verified {sum(row['cases'] for row in observed['depths'])} literal minimax cases")
        elif args.output:
            args.output.write_text(_json(observed), encoding='utf-8', newline='\n')
        else:
            print(_json(observed), end='')
        return
    caps = tuple(args.caps)
    _validate(args.depth, caps)
    if args.action == 'check':
        submitted = _read_json(args.strategy)
        wrapped = type(submitted) is dict and set(submitted) == {'minimum_total', 'strategy'}
        observed = check_strategy(args.depth, caps, submitted['strategy'] if wrapped else submitted)
        if wrapped and (type(submitted['minimum_total']) is not int
                        or observed['worst_probes'] != submitted['minimum_total']):
            parser.exit(1, 'submitted cost differs from the checked worst-case cost\n')
    elif args.action == 'solve':
        solver = LiteralMinimax(args.depth)
        cost, _ = solver.optimum(caps)
        observed = {'minimum_total': cost, 'strategy': solver.strategy(caps)}
        if args.output:
            args.output.write_text(_json(observed), encoding='utf-8', newline='\n')
            return
    else:
        lengths = block_plan(args.depth, caps)
        observed = {'minimum_total': _cost(lengths), 'block_lengths': lengths}
    print(_json(observed), end='')


if __name__ == '__main__':
    main()
