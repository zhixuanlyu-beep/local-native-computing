# Simultaneous readiness in a native prefix observer

The [registered protocol](OBSERVER_BATCH_PROTOCOL.md) asks whether a
whole logical batch can be ready in the same primitive graph, while
every later batch waits for the preceding replies. The hidden-word
predicate, block plans, and retained query format are those of the
[serial reference](OBSERVER_STREAM_RESULTS.md).
The [protocol was published first](https://github.com/zhixuanlyu-beep/local-native-computing/commit/95b77a08ba42b5497797839d937d11e76a1a0f0c).
The [compiler and pilot were frozen](https://github.com/zhixuanlyu-beep/local-native-computing/commit/86640f3f8c8efbc79fb4ca91d0aef82228df499c)
before the registered matrix ran.

## Network and causal claim

Every request in the first block is directly connected to its hidden
component reader. A later block is stored in a balanced binary request
frame. A gate holds that frame until the previous block's selected
bundle supplies the launch token. At each node the two mirrored frames
contract and expose their children. These reductions require no reply
from the block they are distributing. For a batch of `n` requests the
frame uses `n−1` pairs of gamma cells and has height `ceil(log2(n))`.
Each node uses the two-port case of Lafont's matched multiplexors.
[Lafont, *Interaction Combinators*, §2.2 and Fig. 4](https://doi.org/10.1006/inco.1997.2643)

Each reply carries a ready token. A join node uses the right child's
token as the gate control and the left child's token as data. With
either arrival order, its output has a token only after both inputs
arrive. Induction therefore gives an all-reply join. The join controls
the gate between the chosen bundle and its receiver, or the completion
gate in the final block. Consequently no principal request pair of a
later block is exposed before all replies of the preceding block.
The barrier orders the reply and request anchors. Cleanup of unused
branches can overlap that boundary. Each slot has its own native
predicate over the same encoded word, and the retained frame records
the queries in canonical slot order regardless of firing order.

The proof also constructs a simultaneous-readiness witness. Hold new
request pairs and reduce only the launch and distributor until every
leaf has been reached. Principal pairs in an interaction net are cell
disjoint. Each pair remains active until it is itself contracted.
Thus at that cut all the block's request pairs are active at once.
This is an existence claim about the graph. A schedule may contract
a request as soon as its part of the distributor opens.

## What the evidence checks

An activation cut is the number of completed reductions when the
request's two principal ports are first connected. The monitor
records the exact connection emitted by the reducer. Independently,
the literal-reducer pilot checks the adjacency of every request pair
before every reduction. If request `j` activates at cut `a_j` and
contracts at step `t_j`, its active interval is `[a_j, t_j)`. The
witness exists exactly when `max(a_j) < min(t_j)`. The verifier also
compares each later activation with the preceding reply and bundle
transfer, even when the request contracts much later.

The serial observer stalls under the witness scheduler in the pilot.
Another control wires one later request directly to its reader. The
witness schedule still delays the early request, and the terminal
record and contraction order remain valid. The activation ledger
rejects this case because the physical barrier was bypassed.

## Added cells

For block `i` let `n_i = 2^b_i−1`. Its `n_i−1` join gates replace the
same number of serial progression gates. In each nonfinal block, the
bundle gate replaces the eraser on the final ready token. The next
launch gate still costs one cell. Each noninitial request distributor
adds `2(n_i−1)` gamma cells, so the initial and peak increases are
exactly `2 Σ_{i>1}(n_i−1)`. The graph still uses the terminating
gamma/epsilon fragment. The cell bound applies to supported plans of
depth at least two, including the unused bundle alternatives.

For a fixed graph, the primitive rule counts are schedule-independent.
Two distinct active pairs commute by the local interaction diamond.
The residual of either pair has the same rule kind because its two
cells survive the other reduction. Induction over the finite reductions
then preserves the complete rule census. Activation cuts can still
vary with the order. [Lafont, *Interaction Combinators*, Proposition 1](https://doi.org/10.1006/inco.1997.2643)

## Registered results

All 168 trials passed. The full terminal record agreed with the
scalar contract in every case and with the serial observer in all
126 same-schedule pairs. Every later request activated after the
preceding all-reply and transfer boundary. Each block in all 42
witness trials had a common activation cut. Common readiness in the
ordinary schedules depended on their choice of active pair.
[Matrix archive](../results/observer_native/batch-matrix.json.gz)

| Schedule | Multi-request blocks with a common cut |
| --- | ---: |
| FIFO | 122/122 |
| LIFO | 34/122 |
| Seeded (17) | 38/122 |
| Witness | 122/122 |

| Depth 24 plan | Trials | Requests per block | Peak cells | Extra peak cells | Primitive work |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six rounds | 12/12 | 15 | 194,910 | 140 | 197,241–198,165 |
| Eight rounds | 12/12 | 7 | 87,122 | 84 | 82,065–82,677 |

The cell count matched the prediction in every case. Across all
126 matched records the observed work difference was `s−(r−1)`,
where `s = Σ_{i>1}(n_i−1)` and `r` is the round count. Each matched
case had `r−1` fewer gamma–epsilon interactions. In this fragment,
the identity `W = (I−F)/2 + ge` relates those observations because
every other interaction removes two cells. The work-difference
formula here is an observation on the registered pairs.

The archive SHA-256 is
`2db7407e3f93a10837bf6284328ef42c0a3898385ec55e602d9305084c7f9e46`.
The matrix measures graph readiness and symbolic work on the same
deterministic, noiseless prefix interface. The witness scheduler
executes individual primitive rewrites.

## Reproduce

Run these commands from the repository root with Python 3.11 or later.

```sh
python -m pip install -r requirements.txt
python -m unittest tests.observer_batch_integrity -v
python -m observer_native.batch_campaign --verify results/observer_native/batch-pilot.json.gz --workers 1
python -m observer_native.batch_campaign --verify results/observer_native/batch-matrix.json.gz --workers 2
```

Use an empty directory with `--checkpoints DIRECTORY` to reconstruct
the cases from scratch while retaining finished records. The archive
binds the frozen cases, the serial reference and compiler sources,
each request and reply anchor, each activation cut, and primitive
trace digests.

The subsequent [span experiment](OBSERVER_SPAN_RESULTS.md) uses
this observer as a frozen reference. It tests how two graph layouts
with identical work can differ in whole-graph dependency time.
