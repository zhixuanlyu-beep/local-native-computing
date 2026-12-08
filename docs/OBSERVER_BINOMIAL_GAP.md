# A stronger two-batch lower bound for prefix queries

Let `T(d)` be the least worst-case total for deterministic prefix queries
on words of length `d`, with two batches and at most one adversarial flip
across the two batches. The general tree bound has leading constant four
when costs are divided by the square root of the number of targets. The
binomial trees of the prefix model satisfy the stronger bounds

$$
\liminf_{m\to\infty}\frac{T(2m)}{\sqrt{2^{2m}}}\ge \frac{827}{200},
\qquad
\liminf_{m\to\infty}\frac{T(2m+1)}{\sqrt{2^{2m+1}}}
\ge \frac{287}{50\sqrt 2}.
$$

The two lower bounds are `4.135` and approximately `4.05879`. The
double-prefix strategy gives respective upper bounds `5` and
$7/\sqrt{2}$ in the same normalization. The exact leading constants
and the all-depth optimality of that strategy remain open.
[Prefix queries, exact continuation formula and general-tree bound](OBSERVER_ONE_LIE.md)

## A finite bound at a fixed second-batch cap

Fix a first batch of cost `k` and a second-batch cap `H >= 9`. As in the
continuation formula, contract all unqueried edges, count targets with
component sizes `s(C)`, and keep just the weight-one edges to form a
forest on the components. The full contracted graph is still a tree.
Let `g` be the number of groups in the weight-one forest, `n0` the
combined mass of its isolated components, and `deg(C)` the degree in
that forest. Put `M = H+3`. The slack in the truthful branch for `C`
is $M-3s(C)-\sum_{D\sim C}(s(D)+1)\ge 0$.
Write `Delta` for the sum of these slacks, `Z` for
$\sum_{C:\deg(C)\ge 2}(\deg(C)-1)s(C)$, and `R` for
`(H+1)(k+2)-4n`, where `n = 2^d`. Summing the slacks and using the
first-batch bound `k+2 >= c+g` for `c` contracted components gives

$$ R\ge \Delta+Z+(H-1)g-n_0. $$

Partition the binomial tree into equal blocks by fixing the leading
bits, with each block of size `S <= n` for a power of two `S`. The
root in each block is the word with a zero suffix. All edges between
blocks join their roots, and those roots form a connected subtree.
Consequently, the contracted components containing at least one block
root induce a connected subtree. A component without any block root
has size at most `S/2`, since it lies in one child subtree of a block
root. A component containing exactly one block root has size at most
`S`.

Define `P` as the combined mass of the following disjoint collections.

- Isolated components of the weight-one forest.
- Both components in each group of size two.
- The sole component containing any block root in a group of size at
  least three, when that component is a leaf.

The expression `(H-1)g-n0` covers all of `P`. For an isolated
component the contribution `H-1-s(C)` is at least `s(C)` because
`s(C) <= (H+3)/3` and `H >= 9`. In a group of size two, adding both
truthful inequalities bounds their combined mass by `(H+2)/2`. In the
last case the leaf's truthful bound gives mass at most `(H+2)/3`.
Both are at most `H-1`. Thus `R >= Delta+Z+P`.

All mass outside `P` and the internal components of the forest lies
in leaves of groups of size at least three. For such a leaf of mass
`s` with parent mass `s'`, put `b = (H+2)/3`. Its truthful slack is
exactly `3(b-s)-s'`. In particular `s <= b`. Across the remaining
leaves the sum of the terms `3(b-s)` is at most `Delta+2Z`. Each
parent has degree at least two and can occur at most `deg(C)` times,
and `deg(C) <= 2(deg(C)-1)` there.

Take $t=bM/(2M+b)$ and $\alpha=t/M$. Use any power of two satisfying
`t < S < b` and `S <= n`. Define

$$
q=\max\left\{\frac{S}{3(2b-S)},\,
             \frac{(1-\alpha)S-t}{3(b-S)}\right\}.
$$

A remaining leaf without a block root satisfies `s <= q 3(b-s)`
by `s <= S/2`. A remaining leaf with `r` block roots satisfies

$$ s\le tr+\alpha s+q\,3(b-s). $$

For `r = 1`, this uses `s <= S` and the second term defining `q`.
For `r >= 2`, it uses `(1-alpha)b = 2t`. Every remaining leaf
containing a block root belongs to a group with at least one other
such component. Its unique forest neighbor therefore also contains a
block root. Indeed the path to that other component stays both in the
group and in the subtree induced by components containing block roots.
The neighbor is internal to the group. Its truthful bound makes the
sum of the masses of its adjacent rooted leaves at most `M`, so their
total `alpha s` terms can be charged to one of its block roots at
cost `t`.

The block roots charged for internal components and those charged to
leaves are disjoint, totaling at most `n/S`. The total internal mass
is at most `Z`. Summing the preceding bounds gives

$$
n\le P+Z+t\frac nS+q(\Delta+2Z)
 \le t\frac nS+(1+2q)R .
$$

Every feasible first batch must consequently satisfy

$$
(H+1)(k+2)\ge
n\left(4+\frac{1-t/S}{1+2q}\right).
$$

This finite inequality is used for each applicable block size in the
exact sparse search. It improves both earlier bounds in 69 of the 224
cap cases in the full exact profiles through depth eight. For example,
with depth eight and second-batch cap fifteen, the general tree bound
requires at least 62 first queries, the rank bound requires 63, the
block-root bound requires 67, and the exact first optimum is 94.

## From the finite bound to the constants

Write `d = 2m+p` with `p` equal to zero or one and put `z = H/2^m`.
For an optimizing sequence of strategies, the constructive upper bound
keeps `z` and `k/2^m` bounded. The generic product bound keeps `z`
away from zero. Caps below three already require first cost of order
`2^d`. Therefore we can pass to convergent subsequences of the normalized
caps when taking a liminf.

Use the three block sizes `2^m/4`, `2^m/2`, and `2^m`. At a
limiting normalized cap `z > 0` the corresponding limiting ratios
`y = b/S` are `4z/3`, `2z/3`, and `z/3`. For `1 < y < 7/3`,
`t/S` tends to `3y/7` and `alpha` tends to `1/7`. Define

$$
\rho(y)=\frac{1-3y/7}
 {1+2\max\left\{1/(6y-3),\ (2-y)/(7(y-1))\right\}}
\quad\text{for }1<y<7/3
$$

and use zero elsewhere. At any limiting cap this gives a lower bound
on the subsequential limit of the total cost divided by `2^m).

$$
z+\frac{2^p}{z}\left(4+
  \max\{\rho(z/3),\rho(2z/3),\rho(4z/3)\}\right).
$$

The certificate bounds this expression over all `z > 0`. Outside
`[3/2,3]` for even depths and `[2,4]` for odd depths, the function
`z + 4*2^p/z` alone proves the stated constant in units of `2^m`.
Inside each range the certificate uses intervals of width `1/2048`.
On an interval `[l,h]` wholly inside `1 < y < 7/3`, the numerator
of `rho` is bounded below at `h` and the denominator above at `l`.
Both denominator terms decrease there. An interval touching either
endpoint can use zero. For each cap interval use its left endpoint in
the additive term and right endpoint in the reciprocal term. Exact
rational arithmetic verifies positive margins for all 3,072 even and
4,096 odd intervals. This gives `827/200` and `287/50` in units of
`2^m`, with an additional division by `sqrt(2)` at odd depths in the
display at the beginning.

## Reproduction and falsification

```sh
python -m ic_observer_one_lie asymptotic
python -m ic_observer_one_lie verify results/observer_one_lie.json
```

The first command reproduces the interval certificate with Python's
standard library. The second also rechecks the finite cost profiles
and replays explicit strategies. A feasible first batch with a verified
continuation cost that violates the finite inequality would refute the
structural bound. The asymptotic certificate fails if any of its
recomputed interval enclosures falls below the corresponding claimed
constant. [Audit archive](../results/observer_one_lie.json)
