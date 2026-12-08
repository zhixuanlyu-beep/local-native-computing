# Logarithmic predicate stages and whole-graph span

The [registered comparison](OBSERVER_LOGIC_SPAN_PROTOCOL.md) tests
two changes to the [balanced-transfer observer](OBSERVER_SPAN_RESULTS.md).
The frame layout balances each query's coordinate pack and its reader.
The strict layout also replaces the control chain with a balanced
Boolean tree whose outgoing reply waits for both child packets.
The [protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/3f770f5f2ea9db61f578232c6456059c162007a1)
and [compiler with its pilot](https://github.com/zhixuanlyu-beep/local-native-computing/commit/3cad78b8d53d7637b9a5002f760d2b95862c1491)
were frozen before the registered matrix ran.

## Coordinate delivery and Boolean selection

A request is an ordered binary tree matched to a mirrored reader.
At each node the gamma rule connects corresponding child ports.
Balancing reuses the same pack and reader cells and keeps the leaves
in order. Recursive halving places every coordinate at depth at most
`ceil(log2(d))`. Under eager waves the handshake at each leaf occurs
exactly its depth after the request-root contraction. The archive
checks this at the actual coordinate reader for every probe.
[Lafont, *Interaction Combinators*, Fig. 4](https://doi.org/10.1006/inco.1997.2643)

In the frame layout, each coordinate obtains a literal Boolean
control packet. Its selector chooses the suffix continuation for
true, or a literal false reply for false. The selector can run while
the suffix continuation is still pending since its own control and
choice frame are local. The false eraser may reach a continuation
output connected to a selector's auxiliary port. It can wait there
until the selection finishes. It cannot consume the selecting cell
through that port. A chain of selected true connections can therefore
collapse to a wire during a constant number of synchronous waves,
even if the chain traverses many coordinates.

In the strict layout, every leaf returns a literal pair of a ready
loop and a Boolean control packet. An internal node unpacks both
children. It uses the left control to choose the right control or a
literal false control, then converts that choice to a literal reply.
A gamma gate joins the two child ready loops and a second gate holds
the reply until the join completes. The right-control eraser meets
the unpacker's auxiliary port while the right child is pending.
After arrival it erases a fixed-size control packet. The same
interface separates a parent's retirement from each child computation.

The strict component has `56d−32` initial cells per probe. There are
`d−1` reader cells, `24d` cells for the local coordinate menus, and
`31(d−1)` cells for the conjunction nodes. The frame layout retains
the original `30d+6` cells per probe. Both use gamma and epsilon.

## Span including retirement

Fix the maximum block width `B`. Its probe count is at most `2^B−1`
and is constant with respect to `d`. After the block's request
launches, a legal schedule can finish their matched frame levels
in `O(log d)` waves. In the frame layout, run the coordinate menus
and local selectors before running their output erasers. Their
control contractions require only a fixed number of waves, since
the suffix seen by each selector is a data port. The selected wires
then carry the first false reply or the final true reply. The unchosen
local replies are fixed-size packets, so their retirement finishes
in a fixed number of additional waves. In the strict layout, process
the conjunction tree one level at a time. Once both child packets
are available, the parent contains a fixed number of cells with
fixed-size payloads and can finish its internal work and retirement
in bounded time. These levels take `O(log d)` waves. A schedule can
hold an external reply pair until the predicate's internal work has
finished, because active principal pairs cannot be invalidated by
other reductions.

The all-reply join, local bundle choice and launch gates have costs
bounded in `B`. A transfer waits for at most `O(log d)` balanced frame
levels. Erasing an unchosen bundle traverses the same bounded-height
tree with fixed-size argument or tag leaves. The retained record is
already in normal form when its slots are filled. A legal schedule
can thus finish and retire each round in `O_B(log d)` waves. There
are at most `d` rounds. The eager schedule attains minimum wave count
on the fixed graph, so both layouts have whole-graph span `O_B(d log d)`,
including cleanup. Their work remains `Θ_B(d²)`. The initial graph
has `O_B(d²)` cells and the gamma/epsilon fragment gives `W≤3I/2`.
The component alone contributes at least `30d` cells per probe,
and the retained graph has `2d+2` cells per probe. A primitive step
removes at most two cells, giving the matching lower bound since
the number of probes is at least `d`.

For a matching lower bound, use the all-one word. Each round's
empty-tail query is positive. In the frame layout its native true
reply requires all coordinate gates to choose their continuations.
The strict barrier enforces the same dependency for either Boolean
result. In either layout at least one coordinate lies at depth
`ceil(log2(d))`. The all-reply join and transfer separate the chosen
probes in successive rounds. There are at least `ceil(d/B)` rounds,
which gives `Ω_B(d log d)` on this input family.

## Registered results

All 90 runs returned the required terminal graph, and all 42 matched
triples returned the same query transcript. Every coordinate
handshake matched its predicted wave. The frame layout preserved
peak and work in all 42 matched cases, reduced span in 34, and tied
in eight depth-three cases. The strict layout took more waves than
the frame layout in all 42 comparisons. This falsifies the frozen
depth-24 speed prediction in all six cases. The delayed-input
control isolates the separate sequencing guarantee of the strict
layout. [Full matrix archive](../results/observer_native/logic-span-matrix.json.gz)

| Depth | Rounds | Frozen baseline span | Frame span | Strict span | Frame peak | Strict peak |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 6 | 273 | 164–165 | 338–339 | 194,910 | 247,650 |
| 24 | 8 | 346 | 201–202 | 433–434 | 87,122 | 119,938 |
| 36 | 18 | | | 999 | | 148,818 |
| 48 | 24 | | | 1,463 | | 265,818 |

Only the strict layout was registered at depths 36 and 48. At depth
24 its request-to-reply delays were 38–40 waves, compared with 10–11
with frame balancing. At depth 48 the three strict cases used
227,829–229,533 interactions, with all observed request-to-reply
delays in the range 46–48 waves. The archive retains both the
completion wave and the full normalization span.

The matrix SHA-256 is
`016f32c99053df2ddc37031aeeaf58398819e1e06604292d30f64974481d3787`.

## Verification

The pilot checks strict conjunction on all 188 Boolean assignments of
five small tree sizes. A delayed-input control removes the physical
join, keeps the correct terminal Boolean, and lets the reply fire
before the delayed input. The strict version passes the check that
rejects the control. The pilot also compares literal graph waves
and reverse dispatch. Where the primitive pair trace is retained in
full, the verifier binds each anchor to the actual pair at its
claimed step. Larger cases are reconstructed for archive replay.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_logic_span_integrity -v
python -m observer_native.logic_span_campaign --verify results/observer_native/logic-span-pilot.json.gz --workers 1
python -m observer_native.logic_span_campaign --verify results/observer_native/logic-span-matrix.json.gz --workers 2
```

Use a fresh `--checkpoints DIRECTORY` to retain completed replay rows.
Waves are units of the ideal synchronous graph model. Wire composition
within a wave carries no separately charged distance or dispatch cost.

The [CPU experiment](OBSERVER_CPU_WAVE_RESULTS.md) implements that
wire composition and records its cost together with synchronization,
frontier discovery, and commit.
