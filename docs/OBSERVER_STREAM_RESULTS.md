# Native transfer of learned prefix blocks

The [registered protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/ff2339ed18001ee90dcbc170b82d033e49249c2a)
holds the structured reply predicate and prefix interface fixed. It changes
the observer that carries earlier answers into later query batches.
The [compiler and literal-reducer pilot were frozen](https://github.com/zhixuanlyu-beep/local-native-computing/commit/3f9f500dceb411e8a044712857f31dd19fd5e541)
before execution of the registered matrix.

## What crosses the round boundary

An observer slot has a fixed local query suffix and ports for the
coordinates learned in preceding blocks. Each nonfinal block builds
one bundle for each possible word of that block. A bundle supplies a
query argument and a query-record atom for every downstream use of
one of its coordinates. The two atoms for a use come from the same
compiled bit. A ready atom is carried in the same bundle.

Every block asks its complete continuation tree in breadth-first order.
The last positive response identifies the deepest queried prefix that
ends just before a `1` in the block word. Adding that `1` and padding
with zeros reconstructs the local word. The default is all zeros. The
native choice fold implements these replacements, and its surviving
bundle supplies the next block's launch gate. No observation is needed
to choose requests within an already-started block. Inducting on the
blocks gives the same query sequence as the scalar block strategy.

The returned record encodes the heap query index plus one. This is
the zero-padded binary number `1p`, so a dynamic prefix `p` can be
copied directly into the tag. The verifier decodes the retained tag
and subtracts one. It also checks the consumption of each selected
bundle on its actual native cell pair and verifies its position
between the prior block's last reply and the next block's first
request. The scheduler callback records those events. The network's
own wires and primitive rules determine every request and reply.

## Size and work

Write `d` for depth, `q` for total queries, `b_i` for the width of block
`i`, and `Q_i` for the number of queries after it. Each request has a
size-`O(d)` argument-and-record interface. Each of the `2^b_i` local
alternatives supplies `b_i Q_i` pairs of coordinate arguments and tag
atoms. The hidden component retains its exact size `q(30d+6)`.
Together these give an initial-size bound of

```text
O(dq + Σ_i 2^b_i b_i Q_i).
```

If every block has width at most a fixed `B`, then `q` is linear in `d`,
since `b_i ≤ 2^b_i−1 ≤ (2^B−1)b_i`. Also `Σ_i b_i Q_i ≤ dq`.
The hidden component supplies a matching quadratic lower bound on
initial cells. This family lets the number of rounds grow with depth.
The initial graph uses only gamma and epsilon cells. Each interaction
either removes two cells or consumes a gamma without increasing the
cell count. No rule in this fragment creates a gamma. There can be at
most `I/2` interactions that remove cells and at most `I` of the other
kind. Thus the peak `P=I` is `Θ(d²)` and total primitive work
`W≤3I/2` is `O(d²)` for fixed `B` under any primitive schedule.

For exact counting, let `n_i=2^b_i−1`, let `c_i` be the number of earlier
coordinates, and write `m=n_r` for the final block's probe count in `r`
rounds. An argument and a tag atom cost six cells for each fixed
coordinate. The two frame envelopes and reply wiring add `2d+2` per
slot. The global record and ready gates, continuation choices and
cleanup add `3q+m+r−1`. Each bundle costs `8 b_i Q_i+1` cells, including
its own envelope and ready atom. The shared mirrored reader adds
`2 b_i Q_i` cells. Thus the exact initial size is

```text
I = q(30d+6)
  + Σ_i n_i(8d−6c_i+2) + 3q + m + r − 1
  + Σ_{i<r} [2^b_i(8 b_i Q_i+1) + 2 b_i Q_i].
```

The bound predicts 194,770 cells for six width-four blocks at depth 24,
and 87,038 for eight width-three blocks. These figures include the
unused bundle alternatives. The old coordinate compiler would already
exceed 500,000 cells from its prewired observer alone at depth 13.

## Registered results

All 126 cases completed under the declared cell, interaction, and
host-time limits. Each fixed graph had the same primitive rule counts
and cost ledger under FIFO, LIFO, and seeded reduction. The observer
digest was independent of the hidden word and schedule for each plan.
[Matrix archive](../results/observer_native/stream-matrix.json.gz)

| Depth | Cases passed | Probes per case | Peak live cells `P` | Primitive work `W` |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 48/48 | 4 | 542–562 | 432–464 |
| 7 | 24/24 | 22 | 8,818–9,590 | 8,001–8,980 |
| 12 | 18/18 | 28 or 45 | 20,670–43,384 | 19,174–43,159 |
| 16 | 18/18 | 43 or 60 | 45,028–81,846 | 42,429–82,386 |
| 24 | 9/9 | 56 in eight rounds | 87,038 | 82,030–82,642 |
| 24 | 9/9 | 90 in six rounds | 194,770 | 197,176–198,100 |

The archive SHA-256 is
`26e62bbc1f26e0dccf33b94cf50063fbd07ccd026e0ff695726800a43db1b8a4`.
At depths 16 and 24 each plan covers the three registered words.
The graph-size result covers all valid block plans in this compiler.
The measured terminal equivalence covers the declared matrix with
deterministic noiseless replies and serial primitive requests within
each logical round.

## Matched comparisons

All 90 registered pairs at depths 3, 7, and 12 return the same ordered
record and identified word as the archived structured predicate runs.
The new observer uses fewer peak cells and interactions in each pair.
The hidden component is unchanged for each paired case. At depth 12,
three rounds of width four use 43,384 peak cells, down from 426,542.
Four rounds of width three use 20,670, down from 420,100. The respective
savings are 89.8% and 95.1%.

Block order still affects cost. At depth 3 the structured observer
uses 636 peak cells for widths `(1,2)` and 632 for `(2,1)`. Block
transfer reverses that ordering with 542 and 562 cells, respectively.
Both plans issue four probes in two logical rounds. Depth 7 shows the
same reversal when the two block widths are three and four.

## Optimal ordering for this compiler

For any fixed multiset of positive block widths, nondecreasing order
minimizes initial and peak cells. To see this, collect the
order-dependent terms of the exact count. The final block adjustment
is `m−2^b_r=−1`. The remaining terms that depend on order are

```text
Σ_{i<j} f(b_i)n_j,     f(b) = b(8·2^b−4).
```

Swapping adjacent widths `a` and `b` changes only their mutual term.
Placing `a` first minimizes it precisely when
`f(a)/(2^a−1) ≤ f(b)/(2^b−1)`. This ratio is
`8b + 4b/(2^b−1)` at width `b` and strictly increases with width.
Removing any strict inversion therefore strictly lowers the peak.
This gives a unique sequence up to permutation of equal widths and
preserves both the probe count and the number of logical rounds.

## Verification checks

The literal-reducer pilot compares exact traces, including the
consumed bundle anchors. One negative control physically swaps two
bundle roots. Additional controls alter the transfer step or bits in
the verifier input. The transcript reader recovers the word by
following replies along each complete block tree. It handles a
128-bit scalar fixture by visiting only local block prefixes.

A disagreement in the whole terminal graph, a transfer on the wrong
native pair, a query inconsistent with the scalar trace, or a mismatch
between the cell formula and graph size falsifies the corresponding
claim. A deadline yields an incomplete case. Each archive records the
exact cases, normalized source digests, reference archive digest, and
trace digests needed to locate a discrepancy during replay.

## Reproduce

Run from the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_stream_integrity -v
python -m observer_native.stream_campaign --verify results/observer_native/stream-pilot.json.gz --workers 1
python -m observer_native.stream_campaign --verify results/observer_native/stream-matrix.json.gz --workers 2
```

The archives retain accepted observations and cutoffs with their
stage digests, ordered native events, and resource ledgers. The verifier
rebuilds and compares every registered case. An optional
`--checkpoints DIRECTORY` retains finished cases. Use an empty directory
to replay them from scratch.

The subsequent [native batch experiment](OBSERVER_BATCH_RESULTS.md)
uses this archive as its serial reference. It adds a request
distributor and checks an all-reply barrier at physical activation.
