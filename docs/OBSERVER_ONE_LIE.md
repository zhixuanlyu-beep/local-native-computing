# Two batches of prefix queries with one adversarial reply flip

An unknown word has `d` binary coordinates. The query indexed by a prefix `p`
asks whether the word starts with `p1`. A deterministic strategy chooses all
queries in each batch before seeing its replies and uses at most two batches.
It may repeat queries. An adversary may flip at most one individual reply
across the entire strategy. The cost is the maximum total number of queries
over all words and admissible replies. These are the prefix queries of the
[noiseless model](OBSERVER_ROUND_COMPLEXITY.md). The one-lie and two-batch
restrictions also appear in Rényi–Ulam search with freely chosen subsets.
[Ellis, Ponomarenko and Yan on the one-lie game](https://doi.org/10.1016/j.disc.2007.09.052) · [Ellis and Nyman on two-batch bounded-channel games](https://arxiv.org/abs/0903.4866)

## Exact second-batch cost

Join each nonzero word, viewed as an integer, to the word obtained by clearing
its rightmost `1`. This gives a tree on the words. Each allowed query separates
the two sides of exactly one edge. Give every edge its first-batch multiplicity
and contract the zero edges. Write `s(C)` for the number of words in a
contracted component `C` and `m(C,D)` for the weight of an edge between two
components. For any first batch the least worst-case second-batch cost is

$$
L = \max\left\{
\max_C\left[3(s(C)-1)+\sum_{D\colon m(C,D)=1}(s(D)+1)\right],
\max_{CD\colon m(C,D)=2}[s(C)+s(D)-1]
\right\}.
$$

The maximum over weight-two edges is zero when there are none. The optimal
total minimizes the first-batch cost plus `L`. Multiplicities above three can
be reduced to three for that minimization, since the displayed expression only
distinguishes zero, one, two and three or more.

The same formula holds for any finite tree whose vertices are the possible
targets and whose queries test membership in one chosen side of an edge.
The proof uses only these edge cuts.

### Proof

The first-batch truthful signatures of two words differ on exactly the query
occurrences on their tree path. Their Hamming distance is therefore the
weighted distance of their components. After receiving the first transcript,
each feasible word has a remaining flip budget of either one or zero. A second
batch distinguishes two feasible words exactly when their second-batch
signature distance exceeds the sum of their remaining budgets. If the distance
is at most that sum, a shortest Hamming path contains a common feasible reply.
If it exceeds the sum, the triangle inequality rules out such a reply.

**First transcript truthful for a component `C`.** Words in `C` still have
one possible flip. Words in neighboring components joined to `C` by weight-one
edges have used their flip. This is the full candidate set because all other
components have truthful signatures at distance at least two. Candidate words
form a connected subtree. Two adjacent candidate words have different truthful
replies only at their joining edge, so edges inside `C` need three second-batch
copies, edges inside each weight-one neighbor need one, and the joining edges
need two. Those copies also satisfy the distance condition for every more
distant pair. Along a path between distinct candidate words the edge lengths
are at least one plus the sum of the budgets of their incident words. Adding
these lengths gives a distance greater than the sum of the endpoint budgets.
The resulting count is the first term inside the outer maximum.

**First transcript inconsistent with every truthful signature.** Every
remaining word has used its flip. Two distinct feasible components must have
truthful signatures at distance two, which is their weighted tree distance.
There can be at most two such components. If three components had pairwise
distance two, their tree median would be one unit from each. Their signatures
would differ from the median's in three distinct coordinates. The only binary
transcript at distance one from all three would then be the median's truthful
signature, contradicting inconsistency.

For one feasible component, its internal edges suffice to identify the word.
For two feasible components, query their internal edges and any one edge
between them on the tree path. In both cases the count is the number of
candidate words minus one. This count is necessary because `q` edge queries
produce at most `q+1` different truthful signatures on any set of words. A
single feasible component costs at most its truthful branch. Two feasible
components connected by two weight-one edges cost less than the truthful
branch of the middle component, which contains both neighbors. For a
weight-two edge, the two-copy reply block can be made inconsistent by flipping
one reply. This gives a first transcript feasible for both endpoints' words,
so their combined size minus one is attained. This proves the second term.

## Optimal costs and a constructive bound

One batch requires exactly `3(2^d - 1)` queries. Adjacent words are separated
by only one available query, which must have three copies, and those copies
suffice. In two batches a simple strategy queries all prefixes shorter than
`b = ceil(d/2)` twice in the first batch. Its contracted components all have
size `s = 2^(d-b)` and every cut edge has weight two. For `d >= 1` the strategy
gives the following upper bound.

$$ 2(2^b-1) + \max\{3(s-1),\,2s-1\}. $$

At depth two, ask the empty prefix twice. Equal replies fix the first bit and
leave a possible flip, so ask the query for the second bit three times. Split
replies leave all four words feasible and use up the flip, so ask each of the
three distinct prefixes once. The worst total is five. Tripling each query
of the balanced noiseless two-batch strategy uses six. At depth four the
costs are fifteen and eighteen, respectively.

To compute the minimum total at a given depth, let `K(H)` be the smallest
first-batch cost with `L <= H`. A tree dynamic program computes `K(H)`. At each
node it tracks the final size `s` of the component open to the parent, the
current size of its processed part, and the load already contributed by cuts
of weight one. This load must stay at most `H - 3(s-1)`. Merging across a zero
edge adds the two partial sizes and loads for the same target `s`. Closing a
child component of size `t` with an edge of weight one adds `s+1` to the
child's load and `t+1` to the parent's. Closing with weight two requires
`s+t-1 <= H`. Weight three adds no further constraint. A closed component
must reach its target size. These choices enumerate all edge assignments
after capping multiplicities at three. At fixed target and partial size a
smaller load at no higher cost dominates because all future load additions
are nonnegative. Subtrees of each binomial rank share tables. The minimum of
`H + K(H)` over integer caps from zero through the constructive upper bound
is the optimum.

| Depth | Exact two-batch minimum | Tripling the noiseless two-batch optimum |
| ---: | ---: | ---: |
| 1 | 3 | 3 |
| 2 | 5 | 6 |
| 3 | 9 | 12 |
| 4 | 15 | 18 |
| 5 | 23 | 30 |
| 6 | 35 | 42 |
| 7 | 51 | 66 |
| 8 | 75 | 90 |

The double-prefix strategy attains the optimum at these eight depths. Its
optimality at greater depths is open here. The proof concerns a single flip
of one binary reply. The archive concerns finite combinatorial costs. Native
interaction-net costs and physical fault rates require separate experiments.

## Reproduction and falsification

The [archive](../results/observer_one_lie.json) records three checks. A literal
minimax solver generates binary replies with the string prefix predicate,
enumerates zero or one flips, and minimizes second-batch length by testing
signature distances for the remaining words. At depths one through three it
compares all 16,452 capped first batches with the formula. Through depth four,
a cut-support search exhausts the supports and prunes partial assignments by
lower bounds on their first cost plus `L`. The dynamic program checks every
integer cap through the constructive upper bound at depths one through eight.
Its profiles agree with the literal profiles where both run, and its minima
agree with the cut-support search on their common depths.

```sh
python -m ic_observer_one_lie verify results/observer_one_lie.json
python -m ic_observer_one_lie batch 2 0 2 0
python -m ic_observer_one_lie audit rebuilt-one-lie.json
```

The verifier requires Python 3.11 or later and uses its standard library. The
`batch` command accepts multiplicities ordered by the edge's child word as an
integer, from `1` through `2^d - 1`. It prints the corresponding prefixes and
the predicted worst-case cost. A different exact second-batch cost for a
specified depth and first-batch vector falsifies the formula. A correct
strategy of smaller cost at any tabulated depth falsifies the corresponding
global optimum. A strategy witness lists the first batch and a second batch
for each reachable first transcript. The checker constructs a decoder from
literal replies over every word and allowed flip, rejects any ambiguity, and
reports the actual worst-case cost. Save the depth-two example as
`one-lie-example.json` to verify its cost of five.

```json
{
  "first": ["", ""],
  "second": {"00": ["0", "0", "0"], "01": ["", "0", "1"],
             "10": ["", "0", "1"], "11": ["1", "1", "1"]}
}
```

```sh
python -m ic_observer_one_lie check 2 one-lie-example.json
```
