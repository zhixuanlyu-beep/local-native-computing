# Primitive interaction costs of batched prefix observation

This protocol tests whether minimizing queries also predicts primitive
resource use when the [prefix observer](OBSERVER_ROUND_COMPLEXITY.md)
is compiled into an interaction net. The query theorem specifies how
many probes an observer must issue for a given number of reply batches.
It leaves the cost of implementing those choices open.

## Frozen design

The [case design](../observer_native/protocol.json) is fixed before the
main and holdout measurements. The main suite uses every word at depths
3 and 4 and six specified words at depth 5. The holdout transfers the
comparison to eight specified words at depth 6 and four at depth 7.
The holdout is a fixed engineering test, with its inputs public from
the outset. Both suites use FIFO, LIFO, and the seeded reducer with seed
17. The separate 13-case FIFO pilot covers initial implementation checks.

Each word and schedule is measured with the fully fixed and fully
adaptive M22 implementations, plus the declared intermediate block
orders. At depths 3, 5, and 7, two balanced orders use the same query
count. At depths 4 and 6, the suite also includes unequal blocks as
higher-query comparisons with the same number of rounds. The cases
are conditional on those particular compilers and schedules. Work and
peak space are paired by word and schedule, and the fully fixed and
fully adaptive implementations provide endpoint references with
different round budgets.

## Pass criteria and claims to test

Each run uses one initial graph with a frozen topology and separate
hidden-component encoding. The observer graph must be identical across
hidden words and schedules at a given depth and block order. All probes
of a block must follow from the prefix identified at the previous block.
The selected requests for the next block must use native replies, and
the next block must start after the previous block's last reply. A
naturally serialized implementation can satisfy this logical contract.
This protocol has no latency or physical parallelism criterion.

Completion requires agreement on the transcript, the identified word,
the `DONE` marker, and the complete terminal graph. Retain every cutoff
or failure as evidence with its case and resource status. The maximum
allowed interactions, live cells, and time per run are declared in the
design. Time is a cutoff only. Report initial live cells `I`, interaction
count `W`, cumulative allocation `A`, peak live cells `P` and final live
cells `F` under [the existing accounting convention](M22_M25_SCALE_BENCHMARK.md#accounting-and-replay).
This includes the initial cells and cleanup of prewired alternatives.

Two propositions are tested exactly over the declared pairs, holding
the word and schedule fixed.

1. Permuting the same multiset of optimal block lengths preserves both
   `W` and `P`. Any nonzero paired difference
   refutes the proposition on that suite.
2. Every measured query-optimal intermediate plan uses no more `W` or
   `P` than the complete fixed observer for the same input and schedule.
   Any strict excess in either metric refutes the proposition on that
   suite. A cutoff leaves that pair unresolved unless another completed
   pair has already refuted the proposition.

For unequal block plans with the same round count, report the resource
differences against the balanced plan regardless of their direction.
Report the main and holdout separately. A finite match or counterexample
speaks to these implementations and declared cases. An independent
reimplementation should construct a separate observer and component and
recompute the requests and cost ledger from the same protocol.
