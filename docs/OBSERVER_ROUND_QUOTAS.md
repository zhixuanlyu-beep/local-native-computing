# Exact queries with a cap for each round

The hidden word `x` has `d` bits. Before receiving a round's replies,
the observer chooses up to `c_i` prefixes in round `i`. The reply for
prefix `p` is one precisely when `x` starts with `p1`. The caps are
fixed in advance and apply on every transcript. An observer may leave a
round empty or finish early. Minimize the worst-case total number of
queries among observers that identify every word.
[Uncapped round theorem and rooted-copy lemma](OBSERVER_ROUND_COMPLEXITY.md)

Edge queries are the underlying tree search model. The budget here is
one cap per batch plus the objective of guaranteed identification at
minimum worst-case total. Damaschke's work on multiround combinatorial
search includes laminar tests and a general two-round algorithm for tree
hypergraphs. [Onak and Parys, *Generalization of Binary Search*](https://onak.pl/papers/generalization_of_binary_search.php) · [Damaschke, *Combinatorial Search in Two and More Rounds*](https://www.cse.chalmers.se/~ptr/tcr.pdf)

## Capped theorem

Let `u_i = floor(log2(c_i+1))`. A strategy exists exactly when
`Σ_i u_i ≥ d`. In that case the optimal worst-case total is

```text
minimize  Σ_i (2^b_i − 1)
subject to  Σ_i b_i = d,    0 ≤ b_i ≤ u_i,    all b_i integers.
```

The minimization can be solved by allocating the cheapest available
bit increments first. An increment from width `j` to `j+1` costs
`2^j`. Each round contributes an increasing list of `u_i` marginal
costs. The `d` cheapest entries can be selected as prefixes of these
lists, since entries within any one list are strictly increasing.
Ties between rounds can be broken in their declared order. Equivalently,
fill each round to a common level or its cap, then put any remaining
bits in one further level of the unsaturated rounds. This also shows
that permuting the caps preserves the optimal total.

To prove the lower bound, map words to vertices of the rooted
binomial tree `B_d`. Each distinct prefix query cuts one edge. For a
first batch of `k` distinct queries, put `b = floor(log2(k+1))`. The
rooted-copy lemma gives a reply component containing a `B_(d−b)`
using actual tree edges. A query on any other edge is constant on
that copy. Drop such queries from the continuation. It must still
identify every vertex of the copy, under the remaining caps and at no
greater total cost. Since `k ≥ 2^b−1` and `b ≤ u_1`, the worst-case
cost is at least the minimum of `2^b−1` plus the optimum for the copy
under the suffix of the cap vector. Repeated probes can also be removed
without changing the available information or increasing any cap use.

For the upper bound, the complete continuation batch for the next
`b` bits uses `2^b−1` queries and leaves an ordinary prefix problem of
depth `d−b` in every branch. Choose `b` from the same admissible set
and apply this argument at each remaining round. The only feasible
instance with zero rounds has depth zero. These two recurrences give
the theorem, including caps of zero and caps above the total number of
distinct queries. It covers noiseless replies with caps fixed before
the search and cost measured along the worst transcript.

For example, `d=4` and caps `(2,2,2)` allow 27 nominal transcript
outcomes by the product of the three laminar outcome bounds. The
capped theorem gives capacity of only three bits, so no strategy
can identify all 16 words. Changing the caps to `(2,2,3)` permits
widths `(1,1,2)` and gives exact total cost five.

## Independent executable check

The literal solver uses only an explicit Boolean answer table. At each
state it enumerates the answer partitions of all possible batches.
For duplicate partitions it retains the smallest batch, since the
same candidate sets remain and a higher first cost provides no benefit.
It recursively minimizes the batch cost plus the maximum continuation
cost over all nonempty answer groups. The only pruning uses the ordinary
binary answer capacity and the incumbent total. It uses no binomial
rank, block lengths, or laminar outcome formula.

The [audit archive](../results/observer_quotas.json) covers 5,786 cases,
including 322 infeasible cap vectors. It tries every vector of up to
four rounds at depths zero through three. Each cap ranges from zero
through the number of different available prefixes. At depth four it
checks all two-round cap vectors up to 15, all triples over
`{0,1,2,3,7,15}`, and all quadruples over `{0,1,2,3}`. For each feasible
case the checker separately walks the minimax strategy and verifies
the worst-case cost. The archive hashes each ordered set of literal
costs, including the infeasible cases.

```sh
python -m ic_observer_quotas verify results/observer_quotas.json
python -m ic_observer_quotas plan 4 2 2 2
python -m ic_observer_quotas solve 4 2 2 3 --output quota-example.json
python -m ic_observer_quotas check 4 quota-example.json 2 2 3
```

The tool uses Python 3.11 or later and its standard library. A reviewer
can submit a strategy as JSON with `{"word":"..."}` at leaves and
`{"batch":[...],"branches":{...}}` at internal nodes. Prefixes in a
batch are in issue order. Each branch key is the corresponding string
of `0` and `1` replies. The checker validates all reachable replies,
caps and output words, and reports the observed worst-case total. A
verified strategy for a predicted infeasible vector, or a verified
strategy with a smaller total than the allocation formula, is a
counterexample. A proof error or a mismatched independently enumerated
reply partition can also be reported with the depth, caps and witness.

The [one-flip extension](OBSERVER_ONE_LIE.md) treats two batches with at
most one adversarial reply flip and minimizes worst-case total cost.
