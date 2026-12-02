# Batched prefix observation in primitive interaction nets

The [exact query theorem](OBSERVER_ROUND_COMPLEXITY.md) concerns probes and
logical rounds. This experiment measures the cost of running an optimal
batch strategy in a single primitive interaction net. The [frozen protocol
commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/8d54c59aae9e341209b3e56a54253428133e50a6)
defines the comparisons, cases, schedules, and budgets. The [implementation
commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/82b084194897c56de2df5e39b5885b2c58d07ef5)
fixes the compiler and analysis before the main and holdout runs.

## Native control and accounting

For each possible prefix that could be known at the start of a round, the
compiler wires the complete block of requests in breadth-first order. The
observer uses only the depth and block lengths. A separately constructed
component encodes the hidden word using the existing M22 reply protocol.
A single initial graph joins the two parts.

Inside a block, the graph issues its prewired requests serially, each
released by the preceding reply's ready signal. The replies also control
a separate continuation accumulator. A zero keeps the previous candidate.
A one selects the continuation for the positive query prefix followed by
`1` and enough zeroes to fill the block. In breadth-first order the last
positive reply locates the last `1` of the newly identified bits. Its
proposal therefore gives the correct prefix, and the default is the
all-zero block suffix if every reply was zero. After the last reply the
accumulator releases the selected next block. Native erasure consumes
unselected terms. This is one implementation of a logical round with
serial requests. Physical parallelism and latency remain open.

The audit records the active-pair steps for every request, reply, and
completion event. The measured first request of a new block must follow
the previous block's last reply. A separately assembled table checks each
probe, reply, and terminal record. The observer part's digest must agree
for every hidden word and schedule of a given plan. The archive accounts
for the full initial graph, including all prewired alternatives, and the
complete terminal graph, including the retained strategy-specific record.
`P` counts live primitive cells at atomic rewrite boundaries. Host data
structures are outside the cell ledger.

For a fixed initial graph, interactions on disjoint pairs commute. The
campaign checks that completed schedules agree on the rule counts and
`I`, `W`, `A`, and `F`. The schedules may reach different peaks between
rewrites. [Lafont, *Interaction Combinators*, §2.1](https://doi.org/10.1006/inco.1997.2643)

The checks include reconstruction with the scheduled reducer, replay of a
small case's exact ordered pairs with the literal reducer, a switched
native continuation, corrupted early and wrong-request evidence, and a
one-interaction cutoff. The early-release check mutates the event evidence.
The swapped-continuation check actually rewires the choice within the
constructed observer and executes the resulting graph.

## Main results

All 408 cases completed and reproduced from a fresh checkout of the
implementation commit. All 136 word-and-strategy groups agreed across
FIFO, LIFO, and the seeded schedule on `I`, `W`, `A`, `F`, and the rule
census. The standalone observer digest agreed across words and schedules
for each intermediate plan. [Main archive](../results/observer_native/main.json.gz)

Reversing the blocks changed both work and peak space in all 42
query-optimal order pairs. The table reports the reversed order's costs
minus the original order's costs, paired by word and schedule. The
contrast permutes block lengths and can change which prefixes the
observer queries. The order inside every block is breadth first.

| Depth | Original → reversed | Probes per plan | Pairs | Change in `W` | Change in `P` |
| ---: | --- | ---: | ---: | ---: | ---: |
| 3 | `1+2` → `2+1` | 4 | 24 | −4 to −3 | −4 |
| 5 | `2+3` → `3+2` | 10 | 18 | −8 to −3 | −8 |

For example, at depth 3 with hidden word `000` under FIFO, `1+2` used
380 interactions and peaked at 456 cells. `2+1` used 376 interactions
and peaked at 452 cells. The query count is four for both plans, so
this finite pair refutes the hypothesized invariance to block order.

In all 132 paired main comparisons, an optimal intermediate plan used
less work and peak space than the fully fixed anchor. In those same
comparisons against the fully adaptive anchor, it used more of both.
At depth 4, the balanced `2+2` plan also used less of both than the
`1+3` and `3+1` plans in all 96 pairs at the same round count. The full
archive records schedule-stratified differences and explicit witnesses.
In every pilot and main case, `P` equals `I`. The endpoint comparisons
include the anchor builders, the component copies, and each plan's own
retained record. They measure those complete implementations.

## Holdout results

All 168 holdout cases passed. At depth 7, both block orders used the
optimal 22 probes. Switching from `3+4` to `4+3` saved 3–11 interactions
and 16 peak cells in all 12 paired cases. For instance, with hidden word
`0010110` under FIFO, work fell from 57,155 to 57,144 and peak cells fell
from 57,236 to 57,220. At depth 6, `2+2+2` saved 972–992 interactions and
1,032–1,044 peak cells against `1+2+3` and `3+2+1` in all 48 paired
cases with the same round count. [Holdout archive](../results/observer_native/holdout.json.gz)

All 48 optimal-plan comparisons against the fixed anchor used less
work and fewer peak cells. All 48 comparisons with the fully adaptive
anchor used more of both. The initial-cell count was the peak in every
holdout execution as well.

The initial holdout process ended before it wrote an aggregate archive.
The completed run used the same cases, code, and per-case limits in
separate shards, saving each result before moving to the next case.
The canonical report was assembled in the original case order.

The [compact-address follow-up](OBSERVER_COMPACT_RESULTS.md) uses the
same observation contract and measures the effect of changing request
and menu wiring, including cases at depths 8 and 10.

## Why the number of initial cells changes

For two plans at the same depth with the same probe count `q` and the
same number of rounds `r`, let `b` and `b'` be their final block lengths.
For this compiler, changing the final block from `b` to `b'` changes `I`
by exactly `2(2^b' − 2^b)` cells. The hidden component uses the same `q`
reply slots in both cases, so its initial size cancels.

To count the observer, first consider all prewired branches. Each binary
prefix shorter than the depth occurs in exactly one request packet. Each
possible prefix at a later block boundary is offered by exactly one
earlier branch, either by the all-zero default or by the proposal for its
last `1`. If there are `S` prewired blocks, the graph has `S` trailing
erasers in the fixed request lists. Exactly `S−1` proposal and default
slots carry another block instead of a placeholder eraser. Their net
contribution is independent of block order.

The remaining difference is in the response slots. Put `m = 2^b−1`,
the number of probes in the final block. Each of the `q−m` earlier reply
slots allocates one continuation menu cell and one default eraser, except
that the first slot of each of the `r−1` nonfinal blocks uses its default.
Each of the final `m` reply slots uses four erasers. These terms sum to
`2q + 2m − (r−1)`. The other response wiring and the total number of
ready gates depend on `q` and `r`. This accounts for the exact change in
initial cells. Putting the shortest block last minimizes initial cells
among these permutations. Peak space and work also depend on the reduction.

## Reproduce

Run from the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_native_integrity -v
python -m observer_native.campaign --verify results/observer_native/pilot.json.gz --workers 1
python -m observer_native.campaign --verify results/observer_native/main.json.gz --workers 2
python -m observer_native.campaign --verify results/observer_native/holdout.json.gz --workers 2
```

To regenerate an archive, use `--suite pilot|main|holdout --output PATH`.
Verification reconstructs the graphs, native pair stream, event steps,
resource ledgers, and statistics. The gzip archive contains every case's
semantic and event evidence, digests of the ordered pair stream and
complete graph, and paired contrasts by depth and schedule. The verifier
compares the whole reconstructed report with the archive. Time is a
cutoff, and the archived resource counts exclude host elapsed time. Any
cutoff remains visible as an incomplete case.
