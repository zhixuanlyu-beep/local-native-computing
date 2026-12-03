# Exact primitive span for native prefix observation

The [registered experiment](OBSERVER_SPAN_PROTOCOL.md) measures time
in waves of already-active primitive pairs. It compares the serial
observer, the batch observer with left-comb prefix frames, and a
batch observer that only balances those frames and their readers.
The [protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/4ec86f450f352a7492fd1aaecf810c195ba79876)
was published before the [compiler and pilot](https://github.com/zhixuanlyu-beep/local-native-computing/commit/9339fe64007e34b8d16ab557c56c1ebad69cb967)
were frozen. The registered matrix ran after both freezes.

## Minimum wave count

At the start of a wave an active pair has the two principal ports
connected. Distinct active pairs have disjoint cells. Each stays
active until it contracts, and applying the two contractions in
either order gives the same graph up to fresh names. These are the
local properties behind strong confluence. [Lafont, *Interaction Combinators*, Proposition 1](https://doi.org/10.1006/inco.1997.2643)

In the wave model each pair takes one time unit and pairs created
during a wave become eligible at the next cut. Consider a legal
schedule ending at a normal form. Every initially active pair must
occur somewhere because otherwise it would remain active at the
end. Move each such pair into the first wave. It was already active
at the initial cut. To move a pair earlier past a wave, apply it
first and replace the wave by the residuals of its pairs. They are
active at the new cut, and commutation preserves the graph after
both operations up to fresh names. The pair can join the first wave
because it was already active there. Deleting it at its old position
leaves a legal schedule with no additional wave.
Repeating the argument after each cut yields the policy that takes
the entire frontier in every wave. Its wave count is therefore the
minimum for the fixed graph. Exchanging the order within a frontier
preserves the next graph up to fresh names and thus every wave width.

The campaign snapshots the active frontier before dispatch. The
pilot independently scans the literal graph at each cut, compares
the complete primitive traces, and repeats with reverse dispatch
within each wave. Tests also enumerate partial waves on small nets
where two initially active pairs jointly enable a third.

## Shorter transfer with the same cells

At block `i`, let `b_i` be its width and `Q_i` its number of later
requests. The transferred bundle holds one ready token followed by
argument and tag atoms for every downstream use. It has
`L_i = 1+2b_i Q_i` ordered leaves. A gamma in the pack and its
mirrored reader splice corresponding child ports in one interaction.
This is the binary case of Lafont's matched multiplexors.
[Lafont, *Interaction Combinators*, §2.2 and Fig. 4](https://doi.org/10.1006/inco.1997.2643)

Both pack and reader use `L_i−1` gamma cells for any full binary
tree with `L_i` leaves. The transform rewires their auxiliary ports
using recursive halving and retains the original roots and ordered
leaves. On the left comb, the path to the first leaf has length
`L_i−1`. In the balanced tree it has length `floor(log2(L_i))`,
because the left subtree always has `floor(L_i/2)` leaves. Each
link on this path becomes ready only after the parent pair fires,
so the difference in wave indices between the root contraction
and consumption of the ready loop by the launch gate is exactly
the first-leaf depth. Any leaf in the balanced frame has depth at
most `ceil(log2(L_i))`.

For bounded block widths the sum of these ready-token lags is
quadratic in depth with the comb and at most `O(d log d)` with the
balanced transfer. Indeed, the comb sum is `2 Σ_i b_i Q_i`, bounded
below by `d²−Σ_i b_i²` since `2^b−1≥b`. For bounded widths each
balanced lag is at most logarithmic and there are at most `d` blocks.
The predicate still unpacks a depth-`d` comb of coordinate arguments
and folds their controls. On the all-one word, the empty-tail probe
of every block is positive. Its reply must wait for the leftmost
coordinate, which has path length `d−1` from its request root. The
all-reply barrier holds the next block's request behind a launch gate
until those replies are available. The spans of these paths are
disjoint across blocks. Width at most `B` gives at least `ceil(d/B)`
blocks, so the lower bound is quadratic at fixed `B`. The existing
`W≤3I/2` bound on primitive work is a quadratic upper bound on span.
Thus this balanced-transfer graph has quadratic whole-graph span on
the all-one input family.

The [subsequent predicate experiment](OBSERVER_LOGIC_SPAN_RESULTS.md)
changes the coordinate frames and tests whether the control chain itself
needs to be balanced in the unit-wave model.

## Registered results

All 126 trials completed and all 42 matched triples returned the
same full record. Every transfer matched its predicted ready-token
lag. In all 42 batch-to-balanced comparisons the observed whole-graph
span saving equalled the sum of the measured reductions in those
lags. The per-case initial cells, peak cells, total work and rule
census were identical for the two layouts.
[Matrix archive](../results/observer_native/span-matrix.json.gz)

| Depth | Matched triples | Serial span | Batch span | Balanced-transfer span |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 16 | 50–52 | 30–34 | 28–30 |
| 7 | 8 | 370–404 | 95–130 | 44–46 |
| 12 | 6 | 796–1,224 | 352–439 | 92–117 |
| 16 | 6 | 1,616–2,112 | 760–843 | 144–175 |
| 24 | 6 | 2,936–4,608 | 1,476–2,035 | 273–346 |

At depth 24, each plan produced the same spans for all three words.
The six-round plan took 4,608, 2,035 and 273 waves across the three
layouts. Its first transfer's ready-token lag fell from 600 to 9
waves. The batch and balanced versions both peaked at 194,910 cells
and used at most 198,165 primitive interactions. The eight-round plan took
2,936, 1,476 and 346 waves. Its two batch versions both peaked at
87,122 cells and used at most 82,677 primitive interactions. The frozen
depth-24 prediction held in all six matched cases.

The archive SHA-256 is
`bc742fd64bb69fdece942f81ba7beb530c760aac9b20e42c562e7662c7978601`.

## Reproduce

From the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_span_integrity -v
python -m observer_native.span_campaign --verify results/observer_native/span-pilot.json.gz --workers 1
python -m observer_native.span_campaign --verify results/observer_native/span-matrix.json.gz --workers 2
```

The report records every wave width, the terminal record, each
request, reply, transfer and launch, and digests of the exact trace
and sources. Use a fresh `--checkpoints DIRECTORY` to reconstruct
the cases while retaining completed rows. The scope is abstract
dependency time and work on the noiseless oracle. Hardware execution
also assigns costs to communication and dispatch. [Jiresch, *Towards a GPU-based implementation of interaction nets*](https://doi.org/10.4204/EPTCS.143.4)
