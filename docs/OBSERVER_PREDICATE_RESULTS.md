# Structured replies for native prefix observation

The prefix interface asks whether a fixed hidden word `h` begins with
`p1` for an admissible query `p`. The [registered experiment](https://github.com/zhixuanlyu-beep/local-native-computing/commit/c54fe51dcd2026e135ef12f3d7cc87784d01b817)
compares the [compact-address layout](OBSERVER_COMPACT_RESULTS.md) with
a direct compiler for this structured reply function.
The [predicate compiler and pilot](https://github.com/zhixuanlyu-beep/local-native-computing/commit/20c6fb6e4defaf1af0d10ec4d038680c86c1cbad)
were published before the registered matrix.

## Meaning of a request

The new observer emits one three-way selector per coordinate. It asks
for equality to the bits of `p1`, then sends wildcard selectors up to the
declared depth. The observer builds these requests from the prefix
alone. The hidden component builds three control-packet alternatives
per coordinate. Their values are `[h_i = 0]`, `[h_i = 1]`, and `1`.
Primitive gamma–gamma rewrites select one alternative and route it to
the coordinate's control reader.

Each coordinate result selects between a success continuation and a
complete false reply. The last success continuation is the complete
true reply. By induction from the last coordinate, a suffix emits true
exactly when all its selected tests succeed. Its false branch erases
the abandoned success path. The released packet carries the same
ready line and Boolean control as the previous observer. This proves
the coordinate-level equivalence with the `p1` test. It uses existing
primitive selection, erasure, and reply conventions. [Lafont, *Interaction Combinators*](https://doi.org/10.1006/inco.1997.2643)

The response log binds each reply to its physical serial slot and
recovers the query ID from that slot's recorded native launch. This
preserves observed query identity with fewer response roots. The
terminal record is checked independently against the literal prefix
predicate. All terms are assembled into one graph before reduction.
The scheduler controls the order of enabled primitive rewrites.

## Exact initial cells and a work bound

Let `d` be the depth, `N = 2^d−1` the number of possible query IDs,
`q` the number of probes in the block plan, and `m` the number of probes
in its final block. The following counts are for the actual compiler
and existing one-cell ready gate.

| Part | Primitive initial cells |
| --- | ---: |
| One prewired coordinate request, before its outer observer packet | `6d−1` |
| Entire observer, including every prewired query and its control wiring | `(8d+4)N + 12q + 2m + 2` |
| Hidden reply component, including all `q` serial slots | `q(30d+6)` |

Each prewired request has `d` four-cell selectors, `d` binary argument
frames, and `d−1` gamma cells in its ordered envelope. Its tag adds
`2d−1` cells and its outer packet adds four. Across the request tree,
the trailing list erasers and empty proposal/default slots sum to
`2N+1`. A real child block replaces one empty proposal/default cell and
contributes a trailing list eraser, so those changes cancel. The
shared launch, record, continuation and ready wiring supplies the
remaining `12q + 2m + 1` cells.

In one hidden slot, the argument envelope takes `d−1` cells and the
terminal true reply uses seven. Each coordinate uses 29 further cells
for its argument reader, three five-cell control packets, three-way
menu, control reader, bit eraser, binary choice, and false reply.
The compact reference uses `q(8N+2)` cells in the hidden component. The
new coordinate representation trades larger dormant request envelopes
for a component that is linear in `d` per serial slot.

The initial graph uses gamma and epsilon cells. The rules reachable
from these two symbols create no gamma cells and never increase the
cell count. Hence the peak `P` equals the initial size `I` under every
primitive schedule. If the final size is `F`, each gamma–gamma or
epsilon–epsilon step removes two cells. Every other step erases a
gamma and can occur at most as often as there are initial gammas.
Consequently every reduction terminates within `3I/2` steps. The cell
formula at depth 12 gives 426,542 cells for `4+4+4` and 420,100 for
`3+3+3+3`. Both symbolic budgets therefore hold independently of the
wall-time limit.

The compact layout's reply tables alone take 605,986 cells at depth 11
with 37 requests. At depth 12 with 28 requests they take 917,336 cells.
Both counts exceed the 500,000-cell budget before any request packet or
observer wiring is added. The new bound also locates the next limit of
this compiler. At depth 13 the prewired observer contribution
`(8d+4)N` alone is 884,628 cells, even before adding its per-request
control or the hidden component.

An initial generic-reducer preflight reached the wall-time cutoff at
depth 12. The measured compiler uses an equivalent direct splice when
gamma/epsilon redex auxiliary ports lead outside the active pair. It
keeps the general primitive reducer for feedback wiring. The pilot
compares the two paths under all three schedules and requires exact
agreement on every ordered pair, event, terminal graph, and resource
counter. A local test also checks all 13 auxiliary-port matchings of
the gamma/epsilon redex rules against the unchanged reducer.

## Results

All 126 registered cases completed. They agreed with the literal prefix
contract and all 90 same-case references. The observer digest was
independent of hidden word and schedule. Each fixed graph had the same
primitive rule counts and `I`, `W`, `A`, and `F` under the three tested
schedules. [Matrix archive](../results/observer_native/predicate-matrix.json.gz)

| Depth | Cases passed | Probes per case | Peak live cells `P` | Primitive work `W` |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 48/48 | 4 | 632–636 | 515–522 |
| 7 | 24/24 | 22 | 12,652–12,668 | 12,446–12,469 |
| 10 | 18/18 | 29 | 95,170–95,186 | 107,721–107,809 |
| 11 | 18/18 | 37 | 201,216–201,232 | 231,114–231,235 |
| 12 | 18/18 | 28 or 45 | 420,100–426,542 | 490,636–495,300 |

At depth 10 the hidden component fell from 237,394 to 8,874 cells.
The larger request envelopes absorb part of that saving. Every matched
case still saves 189,704 initial and peak cells and 240,788–241,078
primitive interactions. Depth 3 shows the opposite tradeoff. Every
matched case adds 214 initial and peak cells and 140–152 interactions.

At depths 11 and 12 the measured words cover the registered all-zero,
mixed, and all-one inputs. The primitive resource bounds follow from
the initial graph syntax for any hidden word and primitive schedule in
these plans. Wall-clock completion and whole-terminal equivalence are
empirically checked on the declared matrix.

## Reproduce

Run from the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_predicate_integrity -v
python -m observer_native.predicate_campaign --verify results/observer_native/predicate-pilot.json.gz --workers 1
python -m observer_native.predicate_campaign --verify results/observer_native/predicate-matrix.json.gz --workers 2
```

The literal reducer checks all 68 word/prefix pairs at depths 2 and 3.
The negative controls change an actual query operand and insert an
early native reply. The tests reject both. The matrix verifies the
whole terminal graph, interactions, query IDs, reply order, and
resource ledgers. Complete records can be checkpointed with
`--checkpoints DIRECTORY`. Use a fresh directory for an independent
rerun. Both layouts still issue serial requests inside each logical
round. The structured compiler still prewires all possible prefixes.

The subsequent [block-transfer experiment](OBSERVER_STREAM_RESULTS.md)
uses this same predicate with a different observer layout. Its registered
comparison binds the archive on this page as the reference.
