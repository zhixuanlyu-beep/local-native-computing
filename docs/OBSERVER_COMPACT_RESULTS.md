# Path-sized selectors for batched prefix observation

The [frozen protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/e605ba4ae3719ff0852da3736a96b584f81ccf1a)
tests whether the prefix observer can run at depth 10 under the same
primitive resource limits as the [previous experiment](OBSERVER_NATIVE_RESULTS.md).
The [compact implementation](https://github.com/zhixuanlyu-beep/local-native-computing/commit/74895597b92665006fe07e4f5b13196832f39d41)
was published before the matrix run.
Both implementations use one primitive graph. Requests remain serial
within a logical round, and the retained transcript, reply packets, batch
choices, and completion contract are the same. The changed parts are
the request selector and the shape of the reply menu.

## Selection and initial-cell count

The component menu has `2^d` ordered leaves. The last leaf is an eraser,
and the others hold the same reply packets as the previous menu. A
selector contains `d` gamma cells along the address path and `d` epsilon
cells, one at each unselected sibling. A gamma–gamma rewrite joins the
selected subtrees and connects the sibling to its eraser. Repeating
this step routes the selected reply through the output wire. The
unselected subtrees reduce by ordinary erasure. This construction uses
the standard primitive rules. [Lafont, *Interaction Combinators*](https://doi.org/10.1006/inco.1997.2643)

For depth `d ≥ 2`, write `N = 2^d−1` for the admissible queries and `q`
for the number of requests executed by a block plan. Both observers
compile exactly one selector for each of the `N` possible query IDs. The previous selectors
contain `N−1` gamma cells and `N−1` epsilon cells each. The new selectors
contain `2d` cells each. Replacing the `N`-leaf menu with a balanced
`N+1`-leaf menu adds one gamma and one epsilon to each of the `q` reply
tables. The rest of the initial construction has the same cell count.
Compact minus previous initial size is therefore exactly

```text
ΔI = N (2d − 2(N−1)) + 2q.
```

At depth 10, `q = 29`. The selector portion falls from 2,091,012 to
20,460 cells. The formula gives a reduction of 2,070,494 cells across
the entire initial graph for those plans. This calculation uses the
two graph constructors and can be checked without allocating the
oversized reference net. Full reply tables are still copied once per
executed request, and the compact experiment measures the cost of
reducing every remaining term and rejected branch.

## Exact change in primitive work

In the paired runs, initial size and work each changed by a constant
at a given depth and probe count. The work change has a local
accounting proof. Exactly `N−q` selectors belong to unrequested packets.
Erasure of each such packet supplies an eraser to the selector's
principal and its return wire. A remaining selector gamma is erased,
and each existing epsilon leaf eventually meets a propagated epsilon.
An unused selector thus contributes the same two-per-level difference
as its initial size, with the return wire's constant cost cancelling
between layouts. Its contribution to compact minus previous work is
`2d − 2(N−1)`.

For each requested packet, the previous mirrored selector meets all
`N−1` menu gammas. In the balanced layout, `d` gamma–gamma steps route
the selected leaf and `N−d` gamma–epsilon steps erase the remaining
menu gammas. The extra dummy leaf takes one epsilon–epsilon step.
Erasing the ordinary unselected reply packets costs the same in both
layouts because the same query selects the same reply. Consequently
the routing change adds exactly two interactions per actual request.
Other control and record rewrites have the same local inputs. Using
commutation of disjoint active pairs, the paired reduction counts give
the exact work difference to normal form.

```text
ΔW = (N−q) (2d − 2(N−1)) + 2q.
```

This post-measurement derivation explains why work fell by 10 at depth
3 and by 24,946 at depth 7 in every paired case. It also predicts the
work cost of the unbounded legacy depth-10 run from the compact counts.
The complete output graph retains the same number of cells, so the
allocation balance `A = F + 2W` gives `ΔA = 2 ΔW`. Peak live cells
remain a measurement of an actual schedule.

Additional small controls verify the tradeoff when most selectors are
used. At depth 2, two one-bit rounds add four initial cells and four
interactions. At depth 3, the single block that issues all seven queries
saves 28 initial cells while using 14 more interactions. In that block
every selector runs, so none of the dormant-selector savings applies.

## Results

All 108 frozen cases passed. Every observer graph for a fixed depth and
block plan was independent of the hidden word and schedule. Each fixed
initial graph had the same rule census and `I`, `W`, `A`, and `F` under
all three schedules. Peak live cells equalled initial cells on this
matrix. [Machine-readable archive](../results/observer_native/compact-matrix.json.gz)

| Depth | Cases passed | Queries per case | Peak live cells `P` | Primitive work `W` |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 48/48 | 4 | 418–422 | 366–378 |
| 7 | 24/24 | 22 | 27,038–27,054 | 32,194–32,215 |
| 8 | 18/18 | 17 | 44,650–44,658 | 53,701–53,811 |
| 10 | 18/18 | 29 | 284,874–284,890 | 348,581–348,817 |

The 72 archived pairs yielded identical decoded records and outputs.
At depth 3, each compact run saved 34 initial and peak cells and 10
interactions. At depth 7, each saved 30,182 initial and peak cells and
24,946 interactions. At depth 10, all 18 runs met both primitive limits
and the case wall-time cutoff. The exact work-difference formula predicts
2,360,379–2,360,615 legacy rewrites to normal form for these same plans,
conditional on allowing the oversized initial graph to run. The legacy
depth-10 costs in this comparison are structural deductions.

The [structured reply-predicate follow-up](OBSERVER_PREDICATE_RESULTS.md)
reduces the copied reply table and compares the two implementations on
identical cases at depths 3, 7, and 10.

## Verification

The literal reducer tests all admissible addresses at depths 1–4 against
separately constructed ordered menus, including the number of selected
path rewrites and the erasure at each leftover leaf. A shifted native
address is rejected by the transcript or request/reply event checker.
The matrix compares complete terminal graphs and the ordered probe and
reply events against the prefix contract. It checks identical initial
observers across hidden words and agreement of the rule census and
`I`, `W`, `A`, and `F` across schedules for a fixed initial graph.

At depths 3 and 7 the paired references are the same word, block plan,
and schedule in the published native archive. Their archive bytes are
bound by SHA-256. The report records the paired difference in each
resource measure and tests the exact `ΔI` prediction for every pair.

## Reproduce

Run from the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_compact_integrity -v
python -m observer_native.compact_campaign --verify results/observer_native/compact-pilot.json.gz --workers 1
python -m observer_native.compact_campaign --verify results/observer_native/compact-matrix.json.gz --workers 2
```

Use `--suite matrix --output PATH` to generate the report. An optional
`--checkpoints DIRECTORY` saves completed cases under the experiment's
manifest digest. Use an empty checkpoint directory for a fresh replay.
The recorded costs are symbolic primitive resources. Each case also
has a host wall-time cutoff, which remains separate from the cell and
interaction limits.
