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
The proof uses only these edge cuts. Edge queries also occur in fully
adaptive graph search with reply errors. [Dereniowski et al. on noisy graph search](https://doi.org/10.4230/OASIcs.SOSA.2019.4)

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

## A lower bound for every tree

For a tree with `n >= 2` possible targets, every guaranteed two-batch
strategy costs at least $\lceil 4\sqrt n\rceil-3$ queries. This bound has
the best leading constant among bounds that hold for all finite trees.

Fix a first batch of cost `k` and a second-batch cap `H`. There are `c`
contracted components and `a` edges of weight one between them. The
weight-one edges form a forest with `g = c-a` connected groups. Let
`c0` be its number of isolated components and let `n0` count the
original vertices in those components. Every nonisolated component
contributes its mass to a neighboring truthful branch at least once.
Summing the truthful-branch inequalities gives

$$
4n \le (H+3)c + n_0 - 2a
    \le (H+3)(c+c_0/3) - 2a.
$$

The second inequality uses `3(s(C)-1) <= H` for the isolated components.
The first batch costs at least `a + 2(c-1-a) = c+g-2`, since every
other edge of the contracted tree has weight at least two. For `H >= 3`,
the difference between $(H+1)(c+g)$ and the last expression in the
display is $(H-1)g-(H+3)c_0/3 \ge 0$. It follows that

$$ 4n \le (H+1)(k+2). $$

The arithmetic–geometric mean inequality now gives
`k+H >= 4 sqrt(n)-3`. For `H = 0, 1, 2` all components are
singletons. Cap zero requires three copies of every edge. Cap one needs
two copies of every edge. At cap two, weight-one edges form a matching,
so the first cost is at least `2(n-1) - floor(n/2)`. These three cases
also give `k+H >= 4 sqrt(n)-3` for `n >= 2`.

For sharpness of the leading constant, join `3t` center vertices in a
path and attach three paths of `4t` new vertices to each center, for
positive integer `t`. In the first batch query the center-path edges and
the three attachment edges at each center once each. The first cost is
`12t-1`, and the continuation formula gives a second-batch cap of at
most `12t+7`. There are `3t(12t+1)` vertices. The ratio of the total to
the square root of the number of vertices tends to four even though the
maximum vertex degree is five. This construction applies to arbitrary
edge queries on this tree family. The binomial trees of the prefix
problem have a strictly higher leading lower bound at both depth
parities. [Structural bound and rational certificate](OBSERVER_BINOMIAL_GAP.md)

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

A sparse scan finds the same minimum. At cap `H`, any smaller cap has
first-batch cost at least `K(H)`. Therefore one calculation certifies a
whole interval of caps when their totals are at least the best feasible
cost. The scan uses the all-tree bound above, the binomial block-root
bound, and a rank bound. For the rank bound, let
`r = floor(log2(floor(H/3)+1))`. A feasible first batch must
leave no component larger than `floor(H/3)+1`. By the noiseless
binomial-tree lemma, fewer than `2^max(0,d-r)-1` distinct first queries
would leave an intact copy of the binomial tree of rank at least `r+1`
in some component. Each bound at a given cap also lower-bounds the
optimum first cost at all smaller caps.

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
| 9 | 107 | 138 |
| 10 | 155 | 186 |
| 11 | 219 | 282 |
| 12 | 315 | 378 |

The double-prefix strategy attains the optimum at these twelve depths. The
all-depth conjecture is that for every `d >= 2` the optimum is
$2(2^{\lceil d/2\rceil}-1)+3(2^{\lfloor d/2\rfloor}-1)$.
A valid two-batch strategy below this number at any depth refutes it. The
proofs concern a single flip of one binary reply. The archive concerns finite
combinatorial costs. Native interaction-net costs and physical fault rates
require separate experiments.

## Reproduction and falsification

The [archive](../results/observer_one_lie.json) records the original checks
and the deeper sparse search. A literal
minimax solver generates binary replies with the string prefix predicate,
enumerates zero or one flips, and minimizes second-batch length by testing
signature distances for the remaining words. At depths one through three it
compares all 16,452 capped first batches with the formula. Through depth four,
a cut-support search exhausts the supports and prunes partial assignments by
lower bounds on their first cost plus `L`. The dynamic program checks every
integer cap through the constructive upper bound at depths one through eight.
Its profiles agree with the literal profiles where both run, and its minima
agree with the cut-support search on their common depths. The sparse search
archives the intervals and their justifications through depth twelve. It
agrees with the complete cap scan through depth eight. A literal check of
the universal bound covers all 916 first batches on the seven unlabeled
tree shapes with two through five vertices. At each prefix depth through
twelve, an explicit upper-bound strategy is replayed for every target word
and every allowed flip to check both uniqueness and the worst-case cost.

```sh
python -m ic_observer_one_lie verify results/observer_one_lie.json
python -m ic_observer_one_lie batch 2 0 2 0
python -m ic_observer_one_lie optimum 10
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
