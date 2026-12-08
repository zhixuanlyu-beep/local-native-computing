# How many rounds does the prefix observer need?

[M21](M21_INTERNAL_OBSERVER.md) implements response-driven probing in primitive
interaction nets. [M22–M25](M22_M25_SCALE_BENCHMARK.md#observation-results)
compares fully adaptive and fixed probing. This result determines the exact
worst-case query cost for the same observation interface at every depth and
round budget. For `d = ar + t` with `0 ≤ t < r`, the optimum with at most `r`
rounds is **`(r−t)(2^a−1) + t(2^(a+1)−1)`**.

## Observation contract

The hidden rule is a binary word `x` of length `d ≥ 1`. The admissible probes
are binary prefixes `p` shorter than `d`. `Q_p` returns 1 exactly when `x`
starts with `p1`. This is the reply function in `ic_scale.observation`.
Probes are deterministic and stateless. A round chooses all its probes before
seeing any reply from that round. Subsequent rounds may depend on all earlier
replies. A valid strategy must identify every word. Its cost is the maximum,
over hidden words, of the total number of individual probes on that path.

## The tree gives a lower bound for every round budget

Put the `2^d` words at the vertices of a rooted tree `B_d`. The root is the
all-zero word. The parent of any other word clears its rightmost 1. Each
probe `Q_p` cuts the edge whose child is `p1` padded with zeros. The subtree
below that edge contains exactly the words that start with `p1`. This maps
the observer to the known tree-edge search model. [Onak and Parys, *Generalization of Binary Search*](https://onak.pl/papers/generalization_of_binary_search.php)

For any queried edge subset, vertices have identical reply vectors exactly
when they remain in the same connected component. Indeed, a queried edge
separates two vertices exactly when it lies on the unique path between
them. This holds after any earlier rounds, whose replies already restrict
the candidates to one connected component. A batch of `k` probes therefore
has at most `k+1` outcomes at each stage. Damaschke proves the corresponding
bound for laminar test sets and gives a general algorithm for the two-round
tree case. [Damaschke, *Combinatorial Search in Two and More Rounds*, Corollary 4 and Theorem 20](https://www.cse.chalmers.se/~ptr/tcr.pdf)

With `q` total probes and at most `r` rounds, define
`F(q,r) = max ∏(k_i+1)` over nonnegative integers `k_i` that sum to `q`.
The transcript tree has at most `F(q,r)` leaves. A first batch of size `k`
has at most `k+1` children, each with at most `F(q-k,r-1)` leaves. Starting
with one leaf at zero rounds gives the claim inductively, even if subsequent
batch sizes differ across branches. At the maximum, the `k_i` differ by at
most 1. Moving one probe from a larger batch to a smaller one increases
the product whenever their sizes differ by at least two. Thus `q` must be
large enough that the balanced integer product reaches `2^d`.

For an upper bound, divide the `d` bit positions into `r` blocks as evenly
as possible. To read a block of length `b`, query the entire binary
continuation tree of the prefix already identified. The `2^b−1` replies
are available together, and following them from the known prefix reads
the next `b` bits. This gives the claimed cost as an upper bound. If `r`
divides `d`, it is already exact by the transcript lower bound. One round
costs `2^d−1`, and `d` or more rounds cost `d`.

## Every batch leaves a hard instance

A rooted copy of `B_h` uses actual edges directed away from the original
root. Its own root can be any vertex of a surviving component. Call the
largest index of a copy rooted at a given vertex its rank. A root of rank
at least `h` must have `h` distinct children that can provide rooted copies
of `B_0, …, B_(h−1)`. Increasing a child's rank or adding a child can only
increase the parent's rank.

Fix `h ≥ 1` and let `C_h(j)` be the fewest cuts to remove every rooted
copy of `B_h` from `B_j`. Among optimal cut sets, minimize the residual
rank at the root of `B_j`. If `j < h`, no cuts are needed and the residual
rank is `j`. Suppose `j ≥ h` and apply the optimal child partitions to
the `j` children, whose original trees are `B_0, …, B_(j−1)`.

This restriction to optimal child partitions preserves the optimum. If
a child already detached from the parent uses extra cuts, replace its
partition by an optimal one. If a child still attached to the parent uses
extra cuts, replace its partition by an optimal one and cut its edge to
the parent. This removes the child from the parent and uses no more cuts.
For all remaining attached children, choose an optimal child partition
with the smallest residual rank. This cannot create a copy at the parent.
These replacements preserve validity, never increase the number of cuts,
and never increase the root's rank.

By induction, the residual ranks of the child trees are `min(i, h−1)`
for `i = 0, …, j−1`. In any selection of `h` children, the `s`th smallest
index is at least `s−1`, so the child at that index can supply `B_(s−1)`.
With `h−1` attached children the same argument gives rank at least `h−1`,
and the number of children bounds it above by `h−1`. Thus an optimum
uses each child's internal optimum and detaches `j−h+1` children at the
root. This proves the rank induction and the recurrence
`C_h(j) = ∑_(i<j) C_h(i) + j−h+1` for `j ≥ h`. Starting at `C_h(h) = 1`,
consecutive terms satisfy `C_h(j+1) = 2 C_h(j) + 1`. Therefore
`C_h(j) = 2^(j−h+1)−1` for `j ≥ h`.

Consider a first batch of `k` distinct probes. Write `b = floor(log2(k+1))`.
If `b < d`, the batch uses fewer than `2^(b+1)−1` cuts, so some reply
component still contains a rooted `B_(d−b)`. If `b = d`, any singleton
serves as `B_0`. Restrict the adversary's hidden word to the surviving
copy. Any later probe outside the copy gives a constant reply on it.
Every internal probe is an edge test of that copy. Hence the remaining
cost on this branch is at least the optimum for depth `d−b` with one
fewer round.

The first batch therefore costs at least `2^b−1` and leaves a problem at
least as hard as depth `d−b`. Querying the first `b` bits as a complete
batch attains both bounds, since every reply component is then a copy of
`B_(d−b)`. For `r ≥ 2`, this gives the exact recurrence
`T(d,r) = min_(0≤b≤d) [2^b−1 + T(d−b,r−1)]`, with `T(0,r) = 0` and
`T(d,1) = 2^d−1`. Equivalently, minimize the sum of `2^b−1` over `r` bit
blocks with total length `d`. Transferring a bit from a longer block to
a shorter one lowers the sum whenever the lengths differ by two or more.
This proves that balanced blocks are optimal for every round budget.

## The exact two-round cost

If the largest component after the first batch has `s` vertices, the
worst second batch needs `s−1` probes. The lower bound follows from the
component count. For the matching upper bound, probe every internal edge
of the component selected by the first replies.

To choose the first batch, fix the maximum allowed component size `s`.
The minimum number of cuts can be found by the known bottom-up rule that
detaches the largest remaining child components until each root component
fits. Its exchange argument applies because each child component already
fits before processing its parent. A cut further below that parent can
be moved to the root edge of the same child without increasing the number
of cuts or violating capacity. Among root edges, removing the largest
child reduces the load most. [Kundu and Misra, *A Linear Tree Partitioning Algorithm*, Lemmas 1–2](https://www.cs.utexas.edu/~misra/scannedPdf.dir/TreePartition.pdf)

The prefix observer permits a closed form for this known partition
procedure. Set `b = min(d, floor(log2(s)))`. The children of the root of
`B_h` have subtrees `B_0, B_1, …, B_(h−1)`, according to the position of the
first 1 from the left in a child. For `h ≤ b` the entire tree fits, so its
residual size is `2^h`. For `h > b` the children with index below `b`
and the root have total size `2^b`. Inductively, each remaining child
has residual size `2^b`. Keeping any one of these children in addition
would raise the load to `2^(b+1) > s`. The greedy rule cuts exactly those
remaining children. It follows that every final part has size `2^b`, so
the minimum cut count is `2^(d−b)−1`. The case `s ≥ 2^d` requires zero cuts.

The resulting minimum of `2^(d−b)−1 + s−1` occurs at a power-of-two capacity
`s = 2^b`. Minimizing `2^(d−b) + 2^b − 2` gives an exact two-round cost of
**`2^floor(d/2) + 2^ceil(d/2) − 2`**. At depth 7, transcript counting alone
allows 21 probes, since a hypothetical split of 10 then 11 could have 132
leaves. The tree permits no such strategy. An optimal first batch can use
7 probes and leave groups of 16, or use 15 and leave groups of 8. Both
strategies cost 22 in the worst case.

At depth 10 with three rounds, transcript counting allows 28 probes, but
the structural bound forces 29. Blocks of lengths 3, 3, and 4 attain 29.

## Reproduce and challenge the result

Run from the repository root with Python 3.11 or later.

```sh
python -m ic_observer_rounds --verify results/observer_rounds.json
python -m pip install -r requirements.txt
python -m unittest tests.observer_round_integrity -v
```

The [archived report](../results/observer_rounds.json) enumerates all 32,906
possible first batches across depths 1 through 4, including empty batches.
The enumerator groups literal answer vectors and checks the minimum first
batch size at every possible capacity, as well as the smallest surviving
rank for each first-batch size. A dynamic program retains every possible
residual root rank and verifies the exclusion threshold at depths 7 and
10. A separate dynamic program checks the two-round capacity formula at
depths 7 and 9. The report also checks 3,586 path replays of the constructive
strategy over every word and round budget through depth 8, and records
the exact costs through depth 12. An integration test compares the
literal reply predicate against the existing M22 oracle.

The [per-round quota theorem](OBSERVER_ROUND_QUOTAS.md) extends the
rooted-copy argument to a different cap in each round. Its stand-alone
literal minimax solver and strategy checker provide another way to
challenge the exact cost independently of the tree proof.

An independent implementation can challenge the depth-7 result by
finding a set of `k` valid first-round prefixes whose largest reply
group has at most `22−k` words. This would give a strategy costing at most
21. To challenge the capacity formula directly at any depth, report the
depth, capacity, queried prefix list, and largest reply-group size. A
smaller first batch under the same capacity would refute the formula.
To challenge the general lower bound, give fewer than `2^(d−h+1)−1`
distinct first-round prefixes at depth `d` for which no reply component
contains a rooted copy of `B_h`. The prefixes and reply groups suffice
for a reviewer to check the rooted-copy claim independently.

The deduction and the finite report apply to worst-case noiseless
identification in the declared interface. The [native batched observer
experiment](OBSERVER_NATIVE_RESULTS.md) measures the cost of storing and
erasing prewired alternatives in a particular compiler. Third-party
replication and measurements of physical latency remain open.
