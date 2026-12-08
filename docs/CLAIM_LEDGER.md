# Claim ledger and proof boundaries

This ledger separates results with executable evidence from conditional accounting, mathematical arguments, and open goals. It is the sole source for detailed test sizes, coverage counts, and proof boundaries. The research route and terminology are defined in [RESEARCH_FRAMEWORK.md](RESEARCH_FRAMEWORK.md); this file records what the current code does and does not establish.

## Evidence classification

The entries below use six evidence classes to distinguish the scope of results. An entry can belong to more than one class; classification does not add coverage.

| Class | Meaning | Current entries |
|---|---|---|
| Structural representation | A source object is stored losslessly as IC data, with an explicit decoder and copying or erasing behavior. | [F](#f-lossless-source-net-storage-in-primitive-ic-structural-bridge), [R](#r-program-code-bridge-e_code) |
| Primitive mechanism | Literal gamma/delta/epsilon cells execute the six Lafont rules; no source-rule meaning is implied by this alone. | [B](#b-actual-primitive-lafont-ic-experiments), [H-M](#h-pure-ic-signed-unary-cancellation-observable-before-global-quiescence) |
| Coherent typed fragment | One typed sublanguage has a consistent operational refinement and contextual checks; alternate encodings of the same rules add no distinct rule coverage. | [G](#g-four-source-rules-operationally-refined-to-primitive-ic), [J](#j-tagged-unary-local-zerosuccessor-discrimination) |
| Isolated projection | A typed source redex has a local IC certificate, without a globally coherent encoding. | [N](#n-typed-isolated-source-entry-rule-certificates-not-coherent-compiler-coverage) |
| Restricted-consumer composition | Components compose with declared consumers under explicit interface preconditions; tests retain their recorded scope. | [I](#i-composable-signed-difference-with-native-ic-consumers), [J-M](#j-tagged-unary-local-zerosuccessor-discrimination), [N](#n-typed-isolated-source-entry-rule-certificates-not-coherent-compiler-coverage), [R](#r-program-code-bridge-e_code), [S](#s-safe-program-activation-e_activation) |
| Full program execution | A complete source program is compiled to IC and executed with a decoded result. | [Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution), [S](#s-safe-program-activation-e_activation), [W](#w-result-controlled-complete-programs-e_result_controlled) |

Source-level results in §A and §C and conditional static accounting in §D are not themselves IC execution evidence. In particular, the coherent fragment in §G and the isolated projections in §N use different typing assumptions and cannot be added into the separate unified compiler coverage in §Q. Finite consumer tests do not establish equivalence in arbitrary contexts, and randomized schedules do not establish all executions.

The bounded semantics-driven search in [§O](#o-bounded-semantic-synthesis-of-ic-carriers-and-gates) and the retained-artifact workflow in [§P](#p-runtime-produced-structure-archive-and-independent-reuse) add primitive-mechanism and restricted-consumer evidence. They do not add source-rule coverage and are separate from the unified compiler in [§Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution). Section [§R](#r-program-code-bridge-e_code) records the finite bridge from those verified gates to the compiler's real !Gamma code; it is restricted-consumer evidence, not new source-rule coverage or full-program activation. Section [§S](#s-safe-program-activation-e_activation) adds finite whole-program activation and native continuation evidence without adding source-rule coverage.

## A. Source interaction system

The source model has 14 node symbols and 15 unordered interaction rules. Its implementation is in `source_feedback_audit.py`.

The audit in `source_rule_audit_v3.py` checks:

- every RHS port is used exactly once;
- the rule interface matches the LHS auxiliary ports;
- source port types are preserved;
- RHS nets contain no internal active pair;
- RHS nets contain no principal-path cycle;
- the source RHS forest decomposition is consistent.

The unary square-checking feedback is tested for inputs 0 through 200. The source-level result for 81 is `SQ(9)` in 279 source interactions. This is not an IC execution count.

## B. Actual primitive Lafont IC experiments

`ic_primitive_port_verifier.py` implements the six original interaction rules over explicit port graphs. It checks the six rules and **1160 two-redex local diamonds** (paired port contexts, with cyclic-wire handling).

The remaining IC demo scripts provide the following primitive-mechanism evidence:

- The gamma-tree copier checks balanced full binary trees to depth six and **200 random ordered irregular trees**. Copying an original delta-free gamma/epsilon constructor tree with `n` cells takes exactly `n` IC interactions and yields two disjoint copies. For full balanced trees, the maximal parallel redex layers have sizes `1,2,4,...,2^depth`; no clock is needed to perform the transitions.
- The reduced-package copier checks a gamma node with a self-wire, a 3-gamma package with two non-tree internal wires, and **200 randomly generated delta-free wired reduced packages**. For these packages, IC copying takes exactly `#gamma + #epsilon + #internal_wiring_pairs` interactions and reproduces two disjoint, structurally identical copies. The deltas at internal wiring pairs annihilate via the original delta-delta rule.
- The tree eraser checks **200 random gamma/delta/epsilon trees**. One epsilon on the principal root erases the tree in exactly `n` interactions for a tree with `n` cells.

These are actual gamma/delta/epsilon reductions. They are not a compilation of the 14-symbol source system.

## C. Source-level Lafont decomposition

`lafont_phi_psi_split.py` constructs 15 noncanonical source-level phi/psi/sigma splits. It reconstructs each original RHS exactly. The sigma widths are 0 in 10 rules, 1 in 4 rules, and 2 in 1 rule, for six crossing strands total.

The JSON output is a source-level split specification, not an IC target graph.

## D. Conditional macro budget

`lafont_macro_budget_v2.py` counts one specified set of Figure-10 macro expansions and epsilon fillers for undefined rule entries. Its current conditional budget is:

- decoded Gamma: 1549 gamma + 147 delta + 1241 epsilon = 2937 cells;
- delta-cut Gamma-prime: 442 free ports;
- encoded delta-free package: 1990 gamma + 1241 epsilon = 3231 cells.

The script checks all 30 single-port subpackage parity conditions. These counts are conditional static accounting, not a generated or reduced complete IC graph. Alternative macro conventions or a different valid decomposition may change the budget.

**Historical correction:** the earlier `ic_feedback_audit_bundle.zip` figures of **197 delta** in decoded Gamma and **592 exposed ports** after the delta cut are obsolete. They used the source interaction interface width `arity(A)+arity(B)` for `T_sigma`. In the supplied noncanonical Figure-6 split, sigma acts only on cross-half wiring strands, whose widths are recorded in §C. This changes the `T_sigma` contribution from 52 delta to **2 delta**. The revised totals above use epsilon fillers for 166 undefined entries and the specified standard macro choices. The cut package has `3*147 + 1 = 442` free ports and no delta; the encoded package is also delta-free. The static script remains conditional accounting. Independently generated graphs in [section Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution) confirm these same inventories under the explicit port conventions in the [compiler guide](COHERENT_IC_COMPILER.md).

## E. Not yet established

The project does **not** yet contain:

1. an automatic compiler from polynomial-term structure to the source rule package;
2. a derivation of the three-cycle or `J^2 = -I` from the polynomial's initial IC graph;
3. a contextual-equivalence theorem for the unified compiler under arbitrary source contexts and schedules;
4. a physical finite-inventory implementation of symbolic IC allocation.

The former gaps concerning literal macros, genetic-package coding, rule simulation, coherent source lowering, and concrete feedback execution are discharged for this fixed source system by [§Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution); the remaining items are different research goals.

Sections F-P retain the earlier component evidence and its original representations. Their fragment coverage and missing adapters describe those components; the separate unified compiler is evaluated in section Q. Section R records the M1 bridge between the bounded-discovery survivors and that compiler's program code.

## F. Lossless source-net storage in primitive IC (structural bridge)

`source_ic_structure_encoding.py` provides a concrete, injective **ordered representation** of finite, fully paired source port nets using only primitive `gamma`/`epsilon` nodes and wires. The representation records source symbol tags (not source evaluator functions), ordered ports, boundary positions, and the complete wire matching. It does not consult source rewrite rules or output values to encode a net. A structural decoder recovers the source snapshot exactly.

One primitive IC `delta` attached to the root of that *closed, delta-free reduced package* duplicates the encoding, and one `epsilon` erases it, using **only primitive IC reductions**. Tests exercise the 15 source-rule RHS nets, initial source nets for `N=0..200`, and 60 arbitrary typed port matchings (including cycles and disconnected components). For copying/erasing this particular representation, the observed count is `payload_IC_cells + original_internal_wire_pairs`; this is an encoding/copy resource count, **not** a source square-checker reduction count.

For `N=81`, the initial source structure encodes as **533 gamma/epsilon IC cells**, containing **83 original source wire pairs**. Copying or erasing it takes **616 primitive IC reductions**. These numbers represent the encoded **initial problem data only**; they do not imply an IC computation of `SQ(9)`, a runtime rule compiler, or an output decoder. The representation's node order and boundary order are part of its chosen syntax, not canonical graph-isomorphism invariants. Source symbolic types are represented as unary data tags, not active IC node kinds.

**Historical bridge:** source program graphs can exist *as data* inside literal 3-symbol IC nets and be copied/erased locally. That storage bridge is distinct from executing source rules; the unified compiler and full `81 to SQ(9)` trace are now established in [§Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution).

## G. Four SOURCE rules operationally refined to primitive IC

`ic_unary_operational_fragment.py` defines a separately typed, closed-net operational refinement for source symbols `Z,S,DUP,ERA`. The representation is `Z -> epsilon`, `ERA -> epsilon`, `DUP -> delta`, and `S(x) -> gamma(x,epsilon-tag)`. The source type/polarity context distinguishes `Z` and `ERA`; **the raw target graph alone does not injectively distinguish them**, and the translation is restricted to well-typed source nets of this fragment.

All four source rules (`ERA-Z`, `ERA-S`, `DUP-Z`, `DUP-S`) have independently translated IC LHS and RHS structures and primitive reduction certificates of length **1, 2, 1, and 2** respectively. A local certificate checks colored-free-port graph isomorphism. In addition, the test checks **400 randomly wired well-typed closed source contexts**, independently computes their expected source one-step result, and compares it with primitive IC reduction. Complete unary copy and erase programs `S^n(Z)` are tested for `n=0..200`; an entire closed copy-then-erase program also reduces without invoking any source rules at runtime.

This is genuine historical operational-refinement evidence for **4 of 15 source rules under its own representation**. It is not the unified 14-symbol compiler in [§Q](#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution), and its raw target graphs do not establish arbitrary-context simulation for that compiler. Source-level success and compiled IC success must remain separately distinguished.

## H. Pure IC signed unary cancellation; observable before global quiescence

`ic_signed_unary_comparator.py` constructs two independently specified gamma/epsilon unary chains oriented in opposite directions, each with a gamma/epsilon *zero sentinel*. The two outer principal ports are connected to form one gamma-gamma active pair. The builder uses `m` and `n` **only as independent chain lengths**; it neither compares them nor constructs an answer-specific result. The original six IC rewrite rules are the only runtime operations.

**Inductive mechanism.** While both chains have an unmatched gamma, a gamma-gamma collision splices the two continuation ports (left auxiliary 1 to right auxiliary 2) into the next collision and separately connects their two epsilon tags. Each collision thus creates exactly one independent epsilon-epsilon garbage redex. With `k=min(m,n)+1`, including the two zero sentinels, exactly `k` gamma-gamma collisions take place. The two observation boundaries then connect directly when `m=n`, otherwise via an oriented chain of `|m-n|` surviving gamma/epsilon pairs. Entering from boundary A through gamma auxiliary 1 means `m>n`; entering through gamma principal 0 means `m<n`. The residual chain length is exactly `|m-n|`. The output path contains no active pairs, and epsilon-tag garbage is disconnected from it. All remaining `k` epsilon-epsilon redexes may be reduced in any order without affecting the observation.

Therefore the **complete** IC reduction count is `2*(min(m,n)+1)`; if the causal gamma frontier is reduced first, the result becomes readable after `min(m,n)+1` interactions, *strictly before total quiescence*. This is an observer-extracted fact, not a signal propagated to a source `GATE` or `CMP`. The observer traverses a possibly long output path: it is a read-only macro observation, **not** a constant-time local cell detecting the sign or magnitude.

Tests run all `0<=m,n<25` under three reduction policies (1,875 runs), plus eight larger edge cases with randomized schedules and explicit early-read audits. These are finite tests backed by the elementary inductive wiring argument; they are not exhaustive model checking of arbitrary IC contexts. The comparison encodings are distinct from the typed four-rule embedding in section G; no adapter or `CMP` simulation using these comparison chains is implemented. This component adds no coverage to the historical **4/15** fragment; the separate unified representation is evaluated in section Q.

## I. Composable signed difference with native IC consumers

`ic_composable_signed_difference.py` uses two oppositely ordered copies of the previous gamma/epsilon comparator component, but **does not wait for or branch on any external observation**. The input builder allocates separate chains from the supplied natural numbers. Both channels have a fixed epsilon probe on the left and a fixed delta probe on the right, with the unused delta output connected to epsilon. One channel compares `m,n`, and the other `n,m`.

The independently decoded final output graphs are canonical rooted unary values `P=max(m-n,0)` and `N=max(n-m,0)`, with `S(x)=gamma(x,epsilon)`, `Z=epsilon`, and one fixed boundary per result. They are **real nets rather than an observer-calculated sign or magnitude**. The test also statically connects one output to a primitive `delta` duplicator and the other to an `epsilon` eraser. Then it executes *only primitive IC* active pairs; the final two output boundaries contain two exact copies of the chosen truncated difference. The choice of which output to consume is fixed before evolution and is not an if-statement driven by the answer.

The construction uses two copies of each input and may allocate additional garbage and cleanup work. It does **not** establish an optimal comparator, a runtime three-way branch/GATE selector, or a compiler for any of the remaining 11 source rules. The initial network contains no hard-coded result or comparison. It does not use the source `apply` evaluator during execution. CI tests randomized schedules and subsequent copy/erase interaction in genuine IC. The equivalence for arbitrary natural numbers follows from the complementary-chain cancellation mechanism and native IC duplication/erasure rules; finite tests are not exhaustive proof of arbitrary contexts.

## J. Tagged-unary local zero/successor discrimination

`ic_tagged_unary_case.py` introduces a **different**, visibly tagged unary encoding: `Z=e`, `S(x)=g(x,T)` with `T=g(e,e)`. A fixed, input-independent gamma *case* destructor connected to the input principal port reduces in **one primitive IC interaction** to a Boolean token and a predecessor. For input `Z`, the outputs are `(false=e, predecessor=e)`; for `S(x)`, they are `(true=T, predecessor=x)`. The Boolean token is a genuine, independently copyable/erasable IC constructor, not a result of external graph traversal controlling an interaction. Its meaning is still verified with read-only test observers.

All four original `{ERA,DUP} x {Z,S}` source interactions were independently translated into this new tagged representation, with boundary-labeled target isomorphism certificates of lengths **1, 4, 1, 4** for `ERA-Z`, `ERA-S`, `DUP-Z`, `DUP-S` respectively. These demonstrate the new tag does not destroy the operational unary copy/erase fragment; they do **not** count as four additional distinct source rules. A case can be pre-wired to `delta` to produce two Booleans or to `epsilon` to erase the Boolean while preserving the predecessor; tested on `n=0..200` under three schedulers. End-to-end copying and erasing of tagged unary values uses `4*n+1` primitive IC interactions.

This is **not** an IC implementation of a total Boolean-controlled two-branch selector, the source `CMP` family or the original `GATE`; it does not accept the previous canonical `S(x)=g(x,e)` encoding. A converter between the signed-comparator output and this tagged case protocol remains an independent missing component. This component leaves its historical source fragment at **4/15**; section Q evaluates the separate unified encoding. The new discriminator is a useful local subroutine but does not solve the complete square checker.

## K. Signed comparison controls native IC branch pruning (restricted interface)

`ic_signed_branch_pruning.py` adds gamma probes to opposite ends of the signed unary collision network. These probes each guard a delta fanout connected to two **opaque reduced gamma/epsilon packages**, which may have non-tree internal wiring. The compiler creates both families for all inputs. During primitive IC reduction only, the local wiring is enough to **erase all negative-family packages if m>n, erase all positive-family packages if m<n, and erase both families if m=n**. Every winning package remains cell-for-cell and wire-for-wire unchanged, verified against its original ports. A winning family is **still attached to its passive guarded fanout**, not converted to a canonical output or made automatically executable. This is conditional pruning, not a complete switch or the original source GATE.

For `k=min(m,n)+1` and `W_P,W_N` the per-family sums of `number of package cells + number of paired internal wires`, the verified native IC step count is `2*k + 4 + W_loser` if unequal, and `2*k + 4 + W_P + W_N` if equal. With `d=abs(m-n)`, surviving cell count is `(size_of_winning_family + 3 if unequal else 0) + max(0, 2*d-1)`. The family overhead 3 is gamma guard + delta fanout + epsilon tag. These are bounds for this exact representation and specified closed package inputs, not universal IC runtime results.

Tests cover all `m,n<18` under five schedules (1,620), 480 random multi-package wiring trials, and nine additional large edge cases. A deliberately adversarial test attaches epsilon to the **exposed control port** and erases what would otherwise be the winning family. Consequently, the preservation theorem has an essential interface precondition: control ports must remain passive/free, and the branch packages must be fully reduced, closed except at their designated root. This does NOT prove retention under arbitrary contexts, guarantee unexecuted computation in selected branches, supply an equality payload, or compile new source rules. The historical fragment associated with these components remains **4/15**; section Q evaluates the separate unified encoding.

## L. Single-port tagged sum and downstream IC consumers (compositional improvement)

`ic_signed_sum_selector.py` uses a modified *left-side unary encoding*: each predecessor/sentinel gamma carries the self-paired one-port gamma token `Loop = gamma(aux1--aux2)`, while right-side predecessor tags are epsilon. Matching gamma-gamma collisions connect these complementary tags; `Loop` against epsilon erases in a local IC interaction without producing wire-cycle garbage. The residual positive difference becomes a native tagged unary `S(x)=gamma(x,Loop)`, `Z=epsilon`. The opposite channel produces the negative truncated difference by swapping m and n. Both inputs are built independently, without precomputed order or result.

Each truncated-difference root is consumed by a fixed gamma case destructor and a gamma probe guarding an opaque, reduced, fully paired gamma/epsilon candidate package. Zero sends epsilon to the designated option slot and erases the package; positive sends a self-paired loop token which the probe turns into a connection preserving the package inside an explicit `Tagged(payload)=gamma(payload,Loop)` wrapper, while the remaining predecessor is erased. Two slots form one rooted `gamma(positive_option,negative_option)` at a **single fixed output boundary**. The output normal form is:

- `m>n`: `gamma(Tagged(A),epsilon)`;
- `m=n`: `gamma(epsilon,epsilon)`;
- `m<n`: `gamma(epsilon,Tagged(B))`.

A selected package consisting of one epsilon remains distinguished from an absent branch by its explicit wrapper and Loop tag. The unselected package is completely erased through primitive IC interactions, including internal paired wires. The initial graph always contains both candidate packages; the builder uses `m,n` only to allocate separate unary chains, never to choose the branch.

The new code independently constructs the exact target nets and checks labeled-interface graph isomorphism under five IC redex schedules, with finite wire-graph test cases, 800 randomized opaque packages, larger input pairs including `81:80`, `80:81`, and `81:81`, and real downstream `delta` copying and `epsilon` erasure. A static gamma deconstructor can additionally deliver four **fixed, typed output ports** (`POS_FLAG,POS_DATA,NEG_FLAG,NEG_DATA`), where absent flags and absent data are epsilon and present flags are Loop. These consumer ports are ordinary graph interfaces, not observer-issued rewrite commands.

**Limitations:** the result is a *tagged sum*, not an unwrapped bare payload or an equality payload. The code validates structural normal forms under tested reduction schedules but does not prove full contextual equivalence under arbitrary hostile consumers. The self-paired Loop token is distinguishable from epsilon by a specific gamma probe, whereas the old `gamma(epsilon,epsilon)` token is *not* distinguishable from epsilon by that probe. This corrects any implication that the old token alone was already a usable branch-control signal. This selector adds no source-rule certificates to the historical **4/15** fragment and does not implement source `CMP` or `GATE` in its own protocol. The separate Figure-10 compiler and concrete square-checking execution are established in section Q.

## M. A three-way single-port tagged-sum selector with an equality payload

`ic_three_way_selector.py` independently builds **three** gamma/epsilon cancellation channels: a left-positive difference for `m>n`, a right-positive difference for `m<n`, and a new zero-sentinel equality channel. All three candidate gamma/epsilon packages (including opaque non-tree wired packages) are present before reduction. The equality channel uses two special gamma sentinels: when both zero sentinels meet, their gamma-gamma interaction connects the prebuilt equality package to the equality option; if one unary chain terminates first, a gamma-epsilon interaction erases the equality package and fills that option with epsilon. This construction does not contain a conditional on the relationship between the two input sizes. All runtime computation calls the original six `Net.reduce` primitives only.

The **single fixed output** is an ordered tagged sum `gamma(Option(A), gamma(Option(B), Option(C)))`, where `Option(X)=gamma(X,Loop)` and `Loop` is a gamma whose two auxiliary ports are wired together. Exactly one option contains a candidate, with `A` for greater, `B` for equal, `C` for less; the other two options are epsilon. A chosen epsilon-valued candidate remains distinguishable from an absent option because of the wrapper. The exact final network is compared to an independently constructed normal form by labeled-boundary graph isomorphism.

The component also supports **prewired native IC consumers**: copy the tagged sum with delta, erase it with epsilon, unpack all three typed option flags/data into six output ports via gamma interactions, or immediately delta-copy each unpacked payload into two result ports (including epsilon for inactive branches). On `sum` outputs the test additionally checks that every original node and every port pairing of the winning opaque package survives unaltered and both losing packages are absent. Reduction policies only select which *already active* IC pair to reduce and do not inspect the answer.

The regression test includes separate zero-sentinel equality certificates, all `0<=m,n<8` under five schedules and five modes, 800 randomized three-package inputs, and larger representative cases including `81:80`, `80:81`, `81:81` and `200:200`. Tested normal-form agreement is not exhaustive proof of arbitrary IC contexts. Importantly, this remains a **tagged-union output**, not a bare-root payload switch; it uses independent copies of numeric inputs and no source-system `CMP`, `GATE` or source-level `SQ` semantics. **This selector leaves the historical fragment at 4/15; unified compiler evidence is in section Q.**

## N. Typed isolated source-entry rule certificates (NOT coherent compiler coverage)

`ic_typed_entry_rules.py` adds two independently checked **isolated-redex typed projections** tied directly to the literal source RHS definitions: `INIT-Z -> SQ(Z)` and `CMP0-Z -> EQ, Z`. For `CMP0-Z`, represent the source `CMP0` as a gamma with its two auxiliary outputs and `Z` as epsilon; one gamma-epsilon reduction yields epsilon at both boundary ports, which are distinguished as `EQ:T` and `Z:N` only by source interface typing. For `INIT-Z`, represent `INIT` as a gamma with one output auxiliary and one private epsilon tag; gamma-epsilon then epsilon-epsilon yields a single epsilon at the O-typed output. The target `SQ(Z)` is represented by *erasing the independent SQ wrapper* and treating the Z child as a transparent O-typed output. These are genuine primitive IC reductions against independently checked source rule shapes, with respectively **2** and **1** IC steps, but are **not full representations of the source nodes**.

The test checks exact port-labeled IC target graph isomorphism and enumerates passive/free, epsilon eraser, and delta copier contexts on every output boundary (three possibilities for `INIT-Z`; nine for `CMP0-Z`), with three active-redex schedules and five seeds each. These are IC target contexts, **not arbitrary typed source contexts**, and are no substitute for a contextual simulation theorem. In particular an isolated transparent `SQ(Z)` cannot safely represent arbitrary `SQ` embedded in the feedback loop, and `EQ` encoded as epsilon is **not a discriminating T-valued signal** when combined with `GT`, `LT`, or `GATE`. These isolated projections provide no compiler for `INIT-S`, `CMP-S`, `CMPS-S`, `GATE-EQ` or the remaining rules. The conservative **coherent operational source-language fragment** still has certificates for **4/15** source rules, while two more **separately typed isolated-redex patterns** have local certificates. Adding 2 to 4 would incorrectly imply a single globally coherent 6-rule encoding for those historical representations. The separate full encoding in section Q is independently constructed and verified.

## O. Bounded semantic synthesis of IC carriers and gates

[ic_bounded_synthesis.py](../ic_bounded_synthesis.py) searches literal primitive IC port graphs against a declared conditional retain/erase observation contract. False is fixed to epsilon. True carriers are connected reduced gamma/epsilon graphs with one principal-root boundary and at most three cells. The generator considers **162 raw carrier matchings**, yielding **52 distinct representatives** up to exact port-labeled isomorphism. The gate family consists of **33 complete port matchings** with one epsilon, gamma, or delta cell and three boundaries `CTRL`, `DATA`, and `OUT`. All **1,716 joint candidates** are accounted for; the successful probe wiring is not imposed by the generator.

The fixed finite environment contains four payloads (epsilon, a self-paired gamma Loop, a constructor tree, and an internally cross-wired package) and four prewired consumers (retain, copy, erase, unpack), with both Boolean inputs: **32 cases per candidate**. Initial discovery uses only four coordinates: two training payloads and both inputs with passive output. It leaves **8 candidates**. Expanded probes within the same environment refute **6** of those with concrete counterexamples, leaving **2 verified candidates**. These are the two auxiliary-port orientations of a gamma gate whose principal port receives the control, paired with the one-cell Loop true carrier. The report extracts these shared predicates after verification and records the forgetting map from full observations to the initial probe signature.

The complete accounting is **33 storage-distinction rejections**, **1,675 initial concrete execution rejections**, **6 additional context counterexamples**, and **2 verified candidates**. All **1,681 concrete rejection traces** are replayed and checked against independently rebuilt inputs and task postconditions. Expanded checking performs **186 cases** (180 passing cases and 6 refutations); failed candidates stop at their first counterexample. Only the final candidates pass the entire fixed environment. Initial success is not reported as contextual correctness.

[ic_bounded_execution.py](../ic_bounded_execution.py) explores every enabled primitive active pair, merging only exact labeled-port isomorphism including cyclic wires. A successful case requires complete exploration, an acyclic reachable quotient, and the correct independent normal form at every terminal. This establishes all-schedule termination and correctness for those concrete small nets, without a fairness filter. The material bound is **64 peak live cells**; initial search budgets are **256 states / 2,048 attempted transitions** per case, and expanded-context budgets are **4,096 / 32,768**. A cutoff is incomplete verification, not success or evidence of divergence. The exploration tests include commuting independent redexes, trace replay, cyclic-wire preservation, and deliberate state/transition/material cutoffs.

The [instance description](BOUNDED_IC_INSTANCE.md) and [saved compressed JSON report](../results/native_ic_research.json.gz) specify the grammar, every candidate and outcome, counterexamples, and case-level execution summaries. This is automatic synthesis within an explicit small prior, not general discovery from arbitrary semantics, a compiler, a proof about every rooted IC package, or an adapter between the earlier numeric protocols. This synthesis adds no source-rule coverage to the historical **4/15** fragment or the separate unified compiler in section Q.

## P. Runtime-produced structure archive and independent reuse

[ic_research_pipeline.py](../ic_research_pipeline.py) prewires a native delta consumer to a discovered gate. For both inputs and the four declared payloads, primitive IC produces two exact, disjoint copies. All original payload cells have been consumed in each recorded producer run. The pipeline archives one actual runtime-created output component, giving **8 specimens**, and then checks each with an independent Boolean input and the four fixed consumers: **64 reuse cases**. Producer and reuse output correctness are checked by complete finite all-schedule exploration against independent expected graphs; the original-cell identity check applies to the recorded concrete runs.

[ic_research_artifacts.py](../ic_research_artifacts.py) serializes literal port-graph syntax and ROOT-connected reduced gamma/epsilon artifacts. Capture preserves internal wires and rejects connection to another exposed boundary. Import validates the full component's matching, connectedness, cell kinds, and absence of active pairs. The artifact records the producer's initial graph, primitive trace, source fingerprint, interface, invariants, measured costs, and explicit replacement conditions. Metadata is descriptive; the pipeline independently replays provenance, checks the whole producer result, and compares the recaptured component. The saved-report verifier also replays rejection evidence and rechecks native reuse.

The original producer network remains unchanged during subsequent reconstruction and use. Import constructs a **fresh specimen** from the recorded topology; it is build-time tooling, not a new runtime IC operation or a reset of physical matter. The archived components have **1, 3, or 5 cells**. The largest producer peak is **10 live cells**. Adding the retained original's fixed size to the exhaustively measured fresh-net peak gives a largest **derived combined peak of 20**, within the declared bound. Both allocations are charged; this sum is a compositional resource bound, not a physical co-residency measurement.

The evidence establishes this finite archive/reconstruction/consumer workflow. It does not establish autonomous discovery of a general auxiliary-structure library, arbitrary-context replacement, physical material reuse, or complete source feedback execution. The original implementations, isolated-certificate distinction, missing component adapters, and historical **4/15** fragment evidence are preserved. The separate unified compiler is evaluated in section Q. The new audits are included in [tests/run_all.sh](../tests/run_all.sh), which is run by the existing CI workflow.

## Q. Coherent 14-symbol compiler and 81 to SQ(9) feedback execution

`source_ic_coherent_compiler.py` constructs the actual Figure-10-style primitive-IC program for all 14 source symbols and 15 unordered source rules. The implementation is a unified representation: each source symbol has one consistent primitive-IC footprint, and `Gamma` uses the column construction required by the Lafont transpositor/selector mechanism. The program itself has **2,937 decoded cells** (1,549 gamma, 147 delta, 1,241 epsilon); its delta-free `!Gamma` encoding has **3,231 cells** (1,990 gamma and 1,241 epsilon). These are generated and validated graphs, not conditional budget estimates.

The same report verifies native `!Gamma` decoding in **441 interactions** (peak 3,235 cells), and native copying followed by two decodes in **4,488 interactions** (peak 5,880 cells). All **14 symbol extractions** reduce to independently built templates, and all **91 unordered distinct-symbol template pairs** are distinguished. `ic_package_codec.py` additionally checks **70 package decode/copy cases** across the declared packages and schedules. `ic_fast_reducer.py` checks every primitive rule, **1,160 two-redex contexts** in both bounded orders, **200 randomized bounded prefixes**, terminal detection, and explicit cutoffs against the original reducer.

`ic_coherent_certificates.py` certifies every one of the 15 source rules by independently compiling the literal LHS and RHS, executing only primitive IC reductions, and checking exact labeled-boundary graph isomorphism. The stored certificate trace contains **427,134 primitive interactions** and is replayed record-by-record under the recorded FIFO policy. The 15 rule ranges are:

| Measurement | Range |
|---|---|
| Initial compiled cells | 6,834-7,517 |
| Primitive interactions | 7,948-84,179 |
| Peak live cells | 6,968-28,878 |

`ic_coherent_contexts.py` adds **26 finite typed-context cases**. Every free source input is asserted to have declared type `N`; selected cases fill those inputs with independently constructed unary sources `S^n(Z)` using two distinct length vectors modulo 3. LHS and literal RHS are compiled independently with `FastNet`, normalized only by primitive reduction, and compared as complete labeled-boundary graphs. This is evidence for the declared passive-output/bounded-input contract, **not** an arbitrary-context equivalence theorem.

`ic_coherent_feedback.py` compiles the complete source input graph for 81 and executes it with only primitive IC interactions. The stored FIFO trace contains **4,810,050 primitive interactions**. The run starts with **305,111 primitive cells**, peaks at **338,399 live cells**, terminates with **40,207 cells and no cyclic wires**, and yields the decoded result `SQ(9)`. Peak means `max(initial, cells after each completed primitive interaction)`; it excludes transient host bookkeeping inside a reducer call and host byte memory. The terminal graph is saved before readout and independently matches a separately compiled source-result encoding. The trace digest is re-scanned and equals the recorded digest `bdd811551ad838b8f2a29a608655d27f4b5ddb8e13e27cc2b943bf4e9ca8da62`.

Additional reports archive [input 0 yielding SQ(0)](../results/coherent_feedback_0.json.gz) and [input 2 yielding BR(1,2)](../results/coherent_feedback_2.json.gz); these are additional concrete cases, not an all-input theorem. The structural decoder checks all source symbol round trips and rejects malformed or uncovered graph structure. [Artifact-integrity tests](../tests/coherent_artifact_integrity.py) replay a valid witness and reject **13 evidence-tampering cases**.

The [rule report](../results/coherent_rule_certificates.json.gz), [rule trace](../results/coherent_rule_certificates.ictrace.gz), [context report](../results/coherent_context_cases.json.gz), [feedback report](../results/coherent_feedback_81.json.gz), [feedback trace](../results/coherent_feedback_81.ictrace.gz), and [terminal graph](../results/coherent_feedback_81.final.json.gz) are archived together. The [compiler guide](COHERENT_IC_COMPILER.md) specifies port, trace, decoder, and verification contracts.

Full verification commands are:

```sh
python ic_coherent_certificates.py --verify-report results/coherent_rule_certificates.json.gz --trace results/coherent_rule_certificates.ictrace.gz
python ic_coherent_feedback.py --verify-report results/coherent_feedback_81.json.gz --replay-trace results/coherent_feedback_81.ictrace.gz --verify-final results/coherent_feedback_81.final.json.gz
python ic_coherent_contexts.py
```

These results do not establish arbitrary-context equivalence, all possible schedules, optimality, or a physical implementation. The 81 run uses the recorded FIFO schedule and an explicit structural readout. Symbolic allocation by the Python reducer is not physical inventory. Automatic constraint discovery from arbitrary task semantics remains a separate open research line.

## R. Program-code bridge (E_code)

[ic_program_code_bridge.py](../ic_program_code_bridge.py) imports every gate/carrier pair marked verified in the frozen bounded-discovery report and checks that report's file digest, graph fingerprints, candidate accounting, and survivor list. The bridge environment E_code-v1 does not modify that report or the earlier payload environment. It adds the delta-free package codes for epsilon, gamma(epsilon,epsilon), delta(epsilon,epsilon), and the compiler-generated real Gamma program. The four consumers are retain_code, copy_code, decode, and copy_decode; true inputs retain/copy/decode the code or original object, while false inputs produce the declared epsilon outputs. Reference graphs are constructed independently from the original objects and compared as complete labeled port graphs, including all components and cyclic-wire counts.

The acceptance matrix covers both frozen gate/carrier survivors, both Boolean inputs, all four payload codes, and all four consumers: **64 FIFO bridge cases**. Every case passed under the fixed per-case bounds of **100,000 interactions** and **20,000 live cells**. Initial sizes range from **7 to 3,242 cells**, peak live cells from **7 to 6,468**, and primitive interactions from **1 to 4,489**. The 64 bridge cases use **46,496 primitive interactions** in total; every final graph had zero cyclic wires. Peak means the maximum of the initial cell count and the count after each completed atomic interaction.

For the real Gamma program with copy_code, the run archives one actual program-code product for each survivor and each first Boolean input: **4 artifacts**. The false-input artifacts each contain one epsilon cell. Each true-input artifact contains the **3,231-cell** delta-free !Gamma code. The corresponding producer starts with 3,234 cells, peaks at 6,468, and terminates with 6,462 cells; the original payload cells are absent from the terminal producer.

Each artifact is reconstructed as a fresh specimen and exercised with a new Boolean input and both decode consumers, giving **16 reuse cases**. Every case passed and used **24,416 primitive interactions** in total. Fresh-instance initial sizes range from **7 to 3,242 cells**, fresh peaks from **7 to 5,880 cells**, and interactions from **7 to 4,489**. The retained producer contributes between **2 and 6,462 cells**; the largest combined retained-plus-fresh peak is **12,342 cells**, within the declared 20,000-cell bound. This is offline archive/import evidence, not continuous reuse in one network.

The epsilon-code and delta-object-code cases are also explored over every enabled active-pair choice: both survivors, both Boolean inputs, both payload families, and both decode consumers, giving **16 complete all-schedule cases**. Each exploration is bounded by **4,096 states**, **32,768 attempted transitions**, and **128 live cells**. Every exploration was complete and acyclic, with one correct terminal state. State counts range from **5 to 408**, attempted transitions from **4 to 1,409**, peak live cells from **11 to 22**, and maximum interaction-path lengths from **4 to 21**. The real !Gamma network is checked only under FIFO; no exhaustive schedule claim is made for it.

Four durable boundary probes are archived with the same trace. Directly decoding epsilon succeeds in **6 interactions** and yields one epsilon cell. A wrong control token fails in **13 interactions**, yielding one cell instead of the three-cell delta(epsilon,epsilon) target. Swapping the gate's CTRL and DATA boundaries fails in **4 interactions**, yielding the wrong three-cell normal form. Supplying epsilon to the code input of an INIT extension takes **33 interactions** and leaves **32 residual cells**, refuting the inference that D(epsilon)=epsilon clears the whole source-symbol extension. The probes are also replayed by the original Net reducer.

The archived report is [program_code_bridge.json.gz](../results/program_code_bridge.json.gz) and its replayable trace is [program_code_bridge.ictrace.gz](../results/program_code_bridge.ictrace.gz). The trace contains **70,968 primitive pair records** with pair-record digest **6a7c3815544980bfda7eb988b373587b9533865984d1307999c62a9ed75404bd**. Full verification reconstructs the frozen inputs, replays every pair under FIFO, independently reproduces archived products, and compares every report field. The report file digest is **624976b188e7659a52a32e92fcd1c46db95a18f639c41909ddaf17eaac29ecf7**. [Artifact-integrity tests](../tests/program_code_bridge_integrity.py) reject mutated reports and traces, malformed inputs, cutoffs, incomplete graph observations, and edits to the frozen discovery report. Their mutation plumbing substitutes a small Gamma code for speed; the real Gamma program is independently covered by the archived CLI verification.

The existing source audits, primitive and component checks, discovery/report verification, macro and codec checks, coherent certificates and contexts, and feedback executions and full archived feedback replay continue to pass. The new integrity test and bridge report verification are included in [the existing CI runner](../tests/run_all.sh).

This section establishes restricted-consumer composition of frozen discovered gates with the compiler's real program code. It does not add source-rule coverage or arbitrary-context equivalence; full-program activation is now recorded separately in section S. It does not establish all-schedule behavior for the full !Gamma network, continuous native reuse, physical material reuse, or a general structure library.


## S. Safe program activation (E_activation)

[ic_safe_program_activation.py](../ic_safe_program_activation.py), [ic_program_suspension.py](../ic_program_suspension.py), and [ic_native_result_reader.py](../ic_native_result_reader.py) implement the M2 activation environment. They suspend each complete feedback program using the compiler bare extension symbols, collect the initial principal-cut endpoints, output, and every code input into one principal package, encode that package, and activate it only after the prewired grant/delivery gates. One initial literal !Gamma supplies every extension through native copying and is carried forward natively in continuation packets. The bounded native reader recognizes the original SQ/BR and unary Z/S constructors; Z supplies readiness, and BR separately joins readiness of both arguments before advance. Readiness is local constructor recognition, while later reconstruction and cleanup may overlap later stages.

The contract representation bounds are max_input = 4, max_tasks = 3, and unary_reader_depth = 5. These are builder/grammar bounds, not coverage claims. The accepted finite case list is:

- singles for inputs 0,1,2,4, each with both Boolean flags;
- two-task sequence (2,1) with all four flag patterns;
- three-task sequence (1,2,0) with flag patterns TTT,TFT,FFT;
- both frozen M1 gate/carrier survivors.

This gives 30 positive FIFO cases containing 50 task stages (28 enabled, 22 disabled). Every positive case terminated, matched its independently constructed complete labeled port graph, had no protocol violations, consumed the initial program-code cells, retained exactly the 3,231-cell !Gamma at LIBRARY, produced DONE as Loop, and had zero cyclic wires. Positive interactions total 8,661,430. Per-case initial sizes range 6,174-12,264, peaks 6,664-69,302, interactions 17,608-818,593, and final sizes 3,234-43,208. The peak is the maximum of the initial count and the count after each atomic interaction, across the entire prewired network, including future tasks, overlapping cleanup and retained code. Every case is bounded by 2,000,000 interactions and 250,000 live cells.

The independent source references are 0 -> SQ(0), 1 -> SQ(1), 2 -> BR(1,2), and 4 -> SQ(2). Enabled outputs are compiled independently from those source results; disabled outputs and statuses are epsilon. The report records native grant, delivery, and advance events. For enabled stages, advance requires the terminal-Z readiness emitter and any required BR argument join has already occurred; for disabled stages, advance requires the constant skip token.

Two durable negative probes are archived in the same trace. Reader depth 0 on enabled input 1 takes 215,876 interactions, peaks at 26,356 live cells, ends with 3,292 cells, and is rejected as a wrong normal form. Miswiring an enabled stage ready selector to the immediate skip token takes 119,599 interactions, peaks at 19,120 live cells, ends with 17,516 cells, still matches the expected whole output graph, and is rejected as a protocol violation. The second probe shows why whole-graph output alone is insufficient for activation-phase evidence.

The archived report is [safe_program_activation.json.gz](../results/safe_program_activation.json.gz) and its replayable trace is [safe_program_activation.ictrace.gz](../results/safe_program_activation.ictrace.gz). The trace contains 8,996,905 primitive pair records, including the two negative probes, with pair-record digest 50b837020764ff260a26ef1a655a1174e779fb171c5c82ec6e4ddc5348f3f940. The report file digest is 589c1a3e49411e8304d31ee2790eaab414dcb1ba5da1bb1d51183c1760efcb50. Full verification rebuilds the frozen bindings and replays every pair under FIFO. [tests/safe_program_activation_integrity.py](../tests/safe_program_activation_integrity.py) uses a reduced real-input fixture, performs one actual raw replay, mutates report fields against that replay, and checks tiny raw traces for order, truncation, and trailing records; it is not the full frozen matrix. The full matrix is replayed separately by the CLI in [the existing CI runner](../tests/run_all.sh).

Local acceptance passed the complete M2 raw replay and all 6 integrity-test groups. All 34 commands from the frozen M1 runner also passed, including the original input-81 primitive replay, coherent contexts and certificates, and frozen discovery and bridge evidence. Both new M2 entry points are included in the existing CI runner. No original report or trace was changed.

This section establishes finite FIFO evidence for safe activation, explicit disabled state, skip-and-continue behavior, one shared native program supply, and prewired native continuations. It does not claim arbitrary-context equivalence, all-schedule behavior, exhaustive coverage of the representation bounds, physical inventory, optimality, or a cost benefit. The M1 archive/reuse boundary remains unchanged.

## T. Composition arguments and schedule evidence (E_composition)

[COMPOSITION_LEMMAS.md](COMPOSITION_LEMMAS.md) gives written mathematical arguments for associative port gluing including closed wire cycles, contextual trace lifting with explicit fresh-cell maps, commuting distinct active pairs, and uniform normalization with preserved primitive-rule census. It also gives macro cancellation, principal-package copy/erase and delta-cut decode arguments, conditional compiler forward simulation, restricted constructor-forest readout, and staged/projected resource bounds. These are arguments about the specified abstract calculus. Their application to Python assumes faithful implementation of that calculus; the finite audits do not prove universal implementation conformance. The local-witness assumption binds the existing complete rule certificates. No reverse simulation, divergence reflection, arbitrary observational-context equivalence, or universal source termination result is claimed.

[ic_composition_certificates.py](../ic_composition_certificates.py) defines E_composition-v1 separately from the frozen discovery, bridge, and activation environments. Its report binds the contract and policies, primitive-rule syntax, compiler code fingerprint, discovery metadata, original rule-certificate report/trace digests, M2 report digest, finite grammar bounds and AST case list, activation inputs, and independently constructed macro initial/expected graph fingerprints. Runtime selects primitive active pairs and calls the original IC reducer. Source evaluation, constructor references, structural readout, and witness verification are separate research/verification work; their host costs are not included in native-network resource counts.

The new [finite typed grammar](../ic_typed_programs.py) admits Nat constructors with depth at most 2, nonempty Parallel width at most 2, at most 12 AST nodes, and AST depth at most 6. Validation checks complete source port matchings, the existing semantic type/polarity table, exact serialization schemas, malformed ports, aliases, and all bounds before execution. These are representation bounds, not an exhaustive-coverage claim. The selected ASTs are Check(0), Check(1), Check(2), Copy(0), Copy(2), Erase(2), Compare(0,0), Compare(0,1), Compare(1,0), Compare(1,2), Compare(1,1), Fanout(1,check,erase), Fanout(0,check,check), and Parallel(Check(0),Copy(1)). Fanout is actual source DUP-to-INIT/ERA dataflow. The independent comparison result is the EQ/GT/LT tag and abs(n-m); check results use the mathematical square-root interval.

Whole normalizations use FIFO, LIFO, and seeded selection with seed 17. The seeded policy specifies SplitMix64, rejection sampling, and swap-with-last live-pair indexing; it does not use Python's random library. Every case is bounded by 2,000,000 primitive interactions and 250,000 live cells. Peak means max(initial cells, cells after each atomic interaction). All accepted terminal graphs match independently constructed complete labeled port graphs, with zero cyclic wires and no extra components. Budgets and failures retain distinct statuses; incomplete cases are not accepted.

| Finite evidence family | Cases | Recorded primitive interactions | Initial cells | Peak live cells | Final cells |
|---|---:|---:|---:|---:|---:|
| Macro/package normalizations | 96 | 35,610 | 0–3,240 | 0–6,468 | 0–6,462 |
| Context-lifted frozen rule prefixes | 15 | 427,134 | 6,838–7,518 | 6,972–28,882 | 0–28,320 |
| Typed-program normalizations | 42 | 3,988,125 | 7,208–22,022 | 7,597–69,449 | 0–22,402 |
| Selected native activation normalizations | 12 | 3,165,222 | 6,174–12,264 | 11,254–92,752 | 10,374–32,392 |

The macro family has 32 independent constructors under each policy: M_n/M_n* for n=0..6; every selector index for widths 1..3; primitive copies of epsilon, gamma(epsilon,epsilon), Loop, and the real !Gamma code; primitive erasure of epsilon, gamma(epsilon,epsilon), delta(epsilon,epsilon), Loop, and the real Gamma; and one/two-output code decoding for those five original packages. Every declared exact interaction formula matched. M0 cancellation produces the empty graph in one interaction, with no pure wire cycle; M1 is a zero-cell identity wire with zero interactions. Copy/erase cost n+w uses auxiliary-to-auxiliary wire pairs w, not all internal wires. Real !Gamma copying costs 3,606 interactions; decoding real Gamma costs 441, and copying its code then decoding both products costs 4,488.

[ic_rule_trace_lifting.py](../ic_rule_trace_lifting.py) replays all 15 frozen source-rule certificates with a gamma frame at each original boundary, translating each newly allocated cell ID explicitly. The frame contributes 0–4 constant cells. Every prefix matches the independently constructed entire C[RHS], and measured contextual peak equals isolated peak plus frame size. Of these prefixes, 14 deliberately end with active context redexes; the empty ERA-Z case is terminal. These are selected finite C[LHS] ->* C[RHS] witnesses, not contextual normalization or arbitrary-context equivalence experiments. No rule certificate or original trace was changed.

The 14 source programs produce 42 primitive normalizations. Every source reference agrees with its independently constructed mathematical result. Its source trace supplies counts and pre-step source-symbol footprints; summing the frozen local witness lengths and censuses predicts the observed total primitive interactions and every primitive-rule count under all three policies. Their source traces collectively use every source-rule kind, without adding to or replacing the compiler coverage already recorded in section Q. Every terminal primitive graph is additionally decoded structurally without consulting source rules, checked for semantic port typing, and compared with the complete expected source output graph.

| Typed program | Source steps | Predicted native interactions per policy | Constructive staged peak bound | FIFO peak | LIFO peak | Seeded peak |
|---|---:|---:|---:|---:|---:|---:|
| Check(0) | 1 | 21,912 | 7,597 | 7,597 | 16,225 | 8,373 |
| Check(1) | 7 | 165,346 | 29,211 | 22,559 | 41,351 | 24,111 |
| Check(2) | 20 | 450,840 | 51,413 | 49,697 | 69,449 | 52,889 |
| Copy(0) | 1 | 20,964 | 7,724 | 7,724 | 16,046 | 8,320 |
| Copy(2) | 3 | 70,136 | 22,420 | 22,930 | 26,946 | 24,700 |
| Erase(2) | 3 | 30,360 | 14,552 | 14,552 | 14,552 | 14,552 |
| Compare(0,0) | 2 | 32,629 | 11,000 | 11,000 | 18,608 | 11,000 |
| Compare(0,1) | 2 | 32,557 | 14,674 | 14,674 | 22,456 | 14,674 |
| Compare(1,0) | 2 | 32,345 | 14,674 | 14,674 | 22,396 | 14,674 |
| Compare(1,2) | 4 | 54,957 | 22,022 | 22,022 | 23,820 | 22,022 |
| Compare(1,1) | 4 | 55,029 | 18,348 | 18,348 | 20,146 | 18,348 |
| Fanout(1,check,erase) | 11 | 230,050 | 36,775 | 26,301 | 55,959 | 27,505 |
| Fanout(0,check,check) | 3 | 64,788 | 15,114 | 14,536 | 24,066 | 15,350 |
| Parallel(Check(0),Copy(1)) | 3 | 67,462 | 22,213 | 22,393 | 31,279 | 24,999 |

The staged peak column is a constructive upper bound for the mathematical witness obtained by consecutively lifting source-rule certificates. That staged full-program trace is not executed here. Other interleavings can exceed it, as the table shows; that is not a failed bound on those other traces. A separate per-trace census bound, I+2*c_gd, is checked for every recorded interval. Exact final cells equal I+sum_r c_r*(rhs_cells(r)-2), native allocations equal sum_r c_r*rhs_cells(r), and total symbolic allocations include I. Runtime cells can be allocated only inside a primitive interaction. These count symbolic cells, not Python interpreter bytes or a finite physical stock.

The Parallel example tracks lineage in its actual global trace. Both components are disjoint, all their initial template cells are accounted for, and fresh cells inherit their interacting pair's owner. Each policy records the same 21,912 Check interactions and 45,550 Copy interactions. FIFO projected peaks are 7,597 and 15,252, whose sum 22,849 bounds global peak 22,393. LIFO projected peaks are 16,225 and 19,934, whose sum 36,159 bounds global peak 31,279. Seeded projected peaks are 8,019 and 17,242, whose sum 25,261 bounds global peak 24,999. These are actual projections, not separately scheduled component peaks; the seeded Check projection differs from the standalone seeded Check peak. The global final graph has 22,195 cells; native runtime allocations are 138,720 and total symbolic allocations are 157,119 under each policy. Shared M2 activation networks use one network owner and are not falsely partitioned into independent tasks.

The selected activation matrix uses the first frozen gate/carrier survivor and these prewired inputs under each policy:

| Numbers and flags | Interactions per policy | FIFO peak | LIFO peak | Seeded peak |
|---|---:|---:|---:|---:|
| (0), T | 59,800 | 11,254 | 16,466 | 12,608 |
| (2,0), TT | 597,843 | 58,556 | 92,752 | 61,424 |
| (1,0), FT | 84,696 | 11,640 | 16,526 | 12,842 |
| (1,2,0), TFT | 312,735 | 34,894 | 57,818 | 37,784 |

Every activation normalization passes the original complete-graph and native protocol checks: enabled/disabled outputs and statuses, constructor-readiness and required BR joins, grant/delivery/advance order, original program-code consumption, retained exact !Gamma at LIBRARY, and DONE as Loop. The FIFO observations agree with the earlier implementation; the added policies expand only this declared finite case list. They do not exhaust M2's input/flag/grammar bounds or prove all-schedule readiness ordering. Constructor recognition still permits later reconstruction/cleanup to overlap subsequent work.

Three negative boundaries are durable. Primitive copying deliberately bypasses the delta-free precondition on delta(epsilon,epsilon): a single delta/delta interaction yields two epsilon outputs rather than two original delta trees, and is recorded as wrong-normal-form with the entire counterexample. The public valid-copy constructor separately rejects that payload. The fresh-ID probe executes a valid contextual INIT-Z prefix of 34 interactions, then rejects stale pair (c7497,c7517); the required renamed pair is (c7497,c7518). No rejected pair is executed, and the prefix is explicitly nonterminal. Finally, the activation input-zero records have the same complete reference normal form and 59,800 interactions but different peaks, refuting the inference that equal work and result imply schedule-independent peak space. This last probe derives from existing positive records and adds no interactions.

The archive is [composition_certificates.json.gz](../results/composition_certificates.json.gz), with [composition_certificates.ictrace.gz](../results/composition_certificates.ictrace.gz). It contains 150 passing whole normalizations, 15 matched contextual prefixes, the one-interaction negative copy, and the 34-interaction fresh-ID prefix: 167 trace intervals and 7,616,126 raw pair records. The pair-record SHA-256 is c390074ec62c3cf042451d9007e4c65fb0b76f25992cd88d479e92d2ffc61a09; the compressed report SHA-256 is dab2c7cac04220b8d2719e8e2eb812d41a6d4ebf2fb0c98350736aa100e35a33. Full CLI verification reconstructs the same bindings and policies, independently checks source/reference results, replays every pair, repeats allocation/census/projection checks, and compares every report field. Policy descriptors are included in the contract covered by the trace header's bindings digest.

Local acceptance passed generation and a complete independent CLI replay of all 7,616,126 pair records with exact report equality. No positive case exhausted its fixed budget, and no frozen input, report, or trace was modified.

The integrity suites are [typed_programs_integrity.py](../tests/typed_programs_integrity.py), [schedule_audit_integrity.py](../tests/schedule_audit_integrity.py), and [composition_evidence_integrity.py](../tests/composition_evidence_integrity.py), with 14, 8, and 5 test groups respectively. They include invalid AST/interface/type rejection, source-evaluator-free builders, original-rule comparisons, representative commuting redex contexts, FIFO fidelity and seeded reproducibility, runtime-policy/contract mismatch rejection, ownership/host-allocation rejection, wrong complete graphs, cutoffs, report/resource mutations, and header/order/truncation/trailing trace corruption. Small fixtures are actual native executions and replays; the complete new archive is replayed separately. All 36 commands in the frozen M2 regression runner passed, including the original input-81 primitive replay and all frozen discovery, bridge, activation, coherent-rule and context evidence. The existing CI runner appends the three new integrity suites and full M3 replay, without an external solver or new compute dependency.

This section establishes explicit abstract-model composition arguments and finite implementation evidence with resource records. Large-network execution remains a selected-policy experiment, not exhaustive schedule exploration. The conditional abstract uniform-normalization theorem does not retroactively relabel historical FIFO archives as universally verified Python executions. M1 offline archive reconstruction, M2 local readiness, physical inventory, arbitrary-context equivalence, optimality, general semantic discovery, polynomial/complex-structure derivation, and a demonstrated reuse benefit retain their separate boundaries.

## U. Multiple observation contracts and discovered composition (E_multitask)

[ic_multitask_discovery.py](../ic_multitask_discovery.py) implements M4 with a frozen finite prior and independently specified Boolean, copying, erasure, and representation-adapter contracts. [MULTITASK_DISCOVERY.md](MULTITASK_DISCOVERY.md) describes construction and replay; [COMPOSITION_LEMMAS.md](COMPOSITION_LEMMAS.md) supplies the abstract-model lifting basis. The program architecture is a declared consumer environment, not an automatically synthesized architecture. Components are enumerated, observed, selected, and loaded as their original graph syntax; no successful gate is manually substituted after search.

Representation A has false=epsilon and true=gamma with its auxiliaries joined as Loop. B is the ordered package gamma(epsilon,A). Both have exactly 2 admitted values and are delta-free principal packages. The 36 contracts comprise every 2-input Boolean function A×A→A (16 masks), every unary Boolean function for every ordered source/target A/B pair (16 contracts), and copy/erase on A and B (4 contracts). Binary mask bits correspond to inputs 00,01,10,11; unary mask bits correspond to 0,1. Mask 8 is AND; unary mask 2 preserves the Boolean value across the declared representation change.

[ic_component_candidates.py](../ic_component_candidates.py) enumerates all complete port matchings for ordered cell-kind tuples over epsilon/gamma/delta. There is no semantic, connectedness, reducedness, or isomorphism filter. Initial detached wire cycles are excluded (`cycles=0`), while cyclic principal wiring and all subsequently produced pure wire cycles remain represented. Literal syntax duplicates under cell renaming are deliberately retained. The input-only weak observation is the first all-false tuple; the remaining fixed tuples refine the same contract.

| Interface family | Interface | Declared cells | Literal candidates | Contracts | Candidate/contract assignments |
|---|---|---:|---:|---:|---:|
| Binary Boolean | LEFT, RIGHT, OUT | 0–1 | 33 | 16 | 528 |
| Unary Boolean / adapter | IN, OUT | 0–2 | 484 | 16 | 7,744 |
| Copy | IN, OUT1, OUT2 | 0–1 | 33 | 2 | 66 |
| Erase | IN | 0–1 | 7 | 2 | 14 |
| Total | | | 557 | 36 | 8,352 |

Port parity makes some requested cell counts empty; the ledger retains the complete grammar rather than privileging known wiring. Native observation is shared only when candidate, input representation, and supplied tuple are identical. Thus the assignment matrix uses 2,228 distinct FIFO observations rather than calling a reducer separately for every expected function. Their entire initial/final graphs, trace intervals, primitive censuses, allocation counts, and resource outcomes are retained. Initial sizes range 1–5 cells, observation interactions 0–128, and observed atomic-state peaks 1–129 cells. These observations contain 10,804 recorded interactions.

The observation bounds are 128 interactions and 128 live cells. Of the observations, 2,148 reach normal forms, 64 demonstrate material violations at 129 live cells, and 16 stop incomplete at the interaction budget. The latter are replayable unfinished prefixes, not divergence or impossibility certificates and not passing cases. Nevertheless every candidate/contract assignment has a decided outcome: the affected assignments also have a different concrete wrong-normal-form or material-violation case. Rejection selects that concrete case and never uses an incomplete observation as its counterexample. No assignment remains incomplete, and no elementary budget was enlarged after search.

The weak observation leaves 586 compatible candidate/contract assignments. Full input refinement and verification reject 416 of those. Overall, 170 assignments are verified and 8,182 have concrete rejection evidence. These are literal candidate/contract pairs, not 170 semantically distinct components. In the actual archive every rejection has its first concrete counterexample; all verified input instances additionally pass exhaustive scheduling. The report exposes every individual case status, so FIFO compatibility and subsequent all-schedule outcomes can be distinguished without treating a weak observation as a certificate.

The complete function coverage is:

| Contract group | Verified literal candidates |
|---|---|
| Binary A×A→A masks 0..15 | 0,0,0,0,0,0,0,0,4,0,1,0,1,0,0,0 |
| Unary A→A masks 0..3 | 14,0,38,2 |
| Unary A→B masks 0..3 | 0,0,2,0 |
| Unary B→A masks 0..3 | 32,0,14,10 |
| Unary B→B masks 0..3 | 0,0,44,0 |
| Copy A, Copy B | 2,2 |
| Erase A, Erase B | 1,3 |

Exactly 15 contracts have verified candidates; the other 21 have no verified candidate in this fixed syntax and resource environment. Binary masks 10 and 12 are the right and left projections. In particular, no candidate is verified for OR or NOT in this prior. This is a finite-prior result, not an IC expressiveness limitation. The contracts, syntax, inputs, and graph postconditions were not narrowed to relabel those outcomes as success.

All 352 distinct verified elementary input instances are explored over every active pair under fixed limits of 4,096 quotient states, 32,768 attempted transitions, and 128 live cells. Every exploration is complete and acyclic, with the independent complete normal form at every terminal. State counts range 1–63, transitions and attempted transitions 0–136, atomic peaks 1–13 cells, and longest interaction paths 0–13. Total attempted transitions are 3,980. This is concrete all-schedule evidence for those elementary instances, not exhaustive exploration of the later composed/compiler networks.

The selected library uses the lowest verified literal fingerprint per required contract. The roles are AND on A, Copy A, A→B identity adaptation, Copy B, Erase B, and B→A identity adaptation. Copy A and Copy B select the same literal delta graph but retain separate representation contracts and witnesses. The selected AND is a gamma whose principal receives RIGHT, with LEFT at auxiliary 1 and OUT at auxiliary 2. The selected A→B adapter has gamma/epsilon cells; the selected B→A adapter has epsilon/gamma cells. These descriptions are observations of selected graph specimens, not generator restrictions. Full literal graphs, fingerprints, and source witness IDs are in the report.

Every verified B eraser is a variant: delta with its auxiliaries joined, epsilon, and gamma with its auxiliaries joined. Their fingerprints in variant order are 1bcd655e9ff66a6b1d2095cf9ab76559166b66b0010eb1200bef19df9bccb8fe, 96046a32808f434fc25b2c19280aca7b3eb65e833f03fccf11d1824694856b0d, and eea142ff5908bfd482c8d58d5a915fa2082428f6dcb327ae4ef45062cb08c63b. Selection is by fingerprint, not by post hoc cost optimization.

[ic_discovered_programs.py](../ic_discovered_programs.py) builds one fixed linear DAG. It copies a, computes AND(a,b) and AND(a,c), ANDs their results, adapts A→B, copies B, erases one copy, and adapts the other B→A. Its complete reference output is A(a AND b AND c). All component instances precede the three supplied input tokens in construction, and no constructor evaluates an answer. Missing/wrong representations, incorrect truth masks or interfaces, stale graph fingerprints, repeated consumers including reused external outputs, and forward/cyclic dependencies are rejected. Runtime only selects primitive pairs in the one prewired graph.

[ic_component_witnesses.py](../ic_component_witnesses.py) constructs actual staged global traces by matching input-value footprints, binding each original candidate instance, and translating the discovered local pair sequence with fresh-cell renaming. Local and context cell sets are disjoint. It checks every ordered port and wire, fresh-allocation counts/kinds, unchanged outside cells and non-interface wiring, exact local outputs, and disjoint output packages. These are recorded primitive interactions of the global initial graph; separate reference instances are verifier tools. Constant outside size makes each stage's global cell count equal its local count plus that exterior size, so the maximum of those local peaks plus context equals the measured staged global peak. Other schedules have their own peaks.

| Positive execution family | Cases | Recorded interactions | Initial cells | Peak live cells | Final cells |
|---|---:|---:|---:|---:|---:|
| M1 ready-input code baselines, false/true | 2 | 8,109 | 3,242 | 3,242–5,880 | 2–5,874 |
| Discovered DAG staged witnesses | 24 | 381 | 13 | 13–15 | 1 |
| Discovered DAG FIFO/LIFO/seeded joint runs | 72 | 1,143 | 13 | 13–17 | 1 |
| Compiler-facing staged witnesses | 8 | 29,976 | 3,254 | 3,254–5,880 | 2–5,874 |
| Compiler-facing FIFO/LIFO/seeded joint runs | 24 | 89,928 | 3,254 | 3,254–6,470 | 2–5,874 |

The small matrix covers all 8 triples and all 3 B-eraser variants. The native step/live-cell bounds are 4,096/256 for each whole small case. Its 24 staged witnesses comprise 192 local-stage prefixes. The joint policies are FIFO, LIFO, and SplitMix64 seeded selection with seed 17. Every joint run matches the entire independent A output and exactly the staged sum of primitive-rule censuses and interactions. No host stage transition or runtime rebuild occurs.

| B-eraser variant | Interactions per small case | Staged peak | Joint-policy peak |
|---|---:|---:|---:|
| Delta auxiliary self-wire | 16–21 | 13–15 | 13–17 |
| Epsilon | 13–18 | 13–15 | 13–17 |
| Gamma auxiliary self-wire | 12–17 | 13–15 | 13–17 |

These same-contract local cost differences do not establish a net benefit of structure reuse. Search, compilation, exploration, proof/reference construction, and host memory are outside these symbolic native counts. Runtime allocations range 12–30 cells per small case; total symbolic cells allocated, including the initial network, range 25–43.

For the compiler-facing extension, the selected delta-eraser variant's computed A output controls the first frozen M1 gate and the real !Gamma copy_decode consumer. There is one original 3,231-cell code payload. A staged witness first lifts the complete small-DAG trace through that prewired body, then requires an exact whole-graph boundary map to an independently constructed M1 ready-input instance before replaying its code-consumer witness. All 8 staged compiler cases and 24 independent joint runs pass. Every joint run consumes all original code-payload cells. True produces two exact original Gamma objects (5,874 cells total); false produces two epsilons. No extra component or pure wire cycle remains.

Each complete compiler case has bounds of 100,000 interactions and 20,000 live cells; staged parts share the remaining whole-case interaction budget. Each joint native count/census matches the sum of the discovered-DAG witness and the appropriate M1 ready-input baseline. Native runtime allocations range 4,020–11,638 and total symbolic allocations 7,274–14,892. The two standalone M1 baseline costs are 3,620 interactions for false and 4,489 for true. Their code-consumer behavior is reused under its frozen representation contract, without inferring new source-extension activation/erasure semantics.

| Input abc | Interactions per compiler case | Staged peak | FIFO peak | LIFO peak | Seeded peak |
|---|---:|---:|---:|---:|---:|
| 000 | 3,638 | 3,254 | 3,256 | 3,256 | 3,256 |
| 001 | 3,637 | 3,254 | 3,254 | 3,256 | 3,256 |
| 010 | 3,637 | 3,254 | 3,254 | 3,256 | 3,256 |
| 011 | 3,636 | 3,254 | 3,254 | 3,256 | 3,256 |
| 100 | 3,641 | 3,256 | 3,258 | 3,256 | 3,256 |
| 101 | 3,638 | 3,256 | 3,256 | 3,256 | 3,256 |
| 110 | 3,640 | 3,256 | 3,256 | 3,256 | 3,256 |
| 111 | 4,509 | 5,880 | 5,880 | 6,470 | 5,998 |

Exact primitive resource balances and the per-trace I+2*c_gd peak bound are checked throughout. The staged peak is not applied as a bound to the other policy traces; the table contains counterexamples to doing so. The counts refer to initial and post-atomic-interaction symbolic cells, including every future component and code consumer, not interpreter bytes or a physical stock of parts.

Two durable negative boundaries reuse existing observation intervals. The selected delta B eraser, applied without an adapter to A(true), performs 3 interactions and leaves zero cells but one closed wire cycle, not the empty graph; its interval is [10786,10789). The weak-observation survivor with fingerprint 01ae8b67c5ed06aa6bce79395039e535c5ea9c97f84bbe0cc90632fdf06b5648 agrees with the first false-input observation for unary A→A constant false, but returns Loop on true in 4 interactions, interval [5437,5441). Neither is counted as a valid component in the refuted contract. These also show why node counts, weak probes, and interface shape alone are insufficient replacement evidence.

The archive is [multitask_discovery.json.gz](../results/multitask_discovery.json.gz) with [multitask_discovery.ictrace.gz](../results/multitask_discovery.ictrace.gz). The raw stream has 140,341 pair records: 10,804 search-observation interactions and 129,537 positive baseline/composition interactions. Pair-record SHA-256 is 0894dea99e03f1cf8f34837c30ee61b08841fce7ed2b2d4e08051ea146afd04c. Compressed report SHA-256 is 10b65298e08c366e4a5da7ba00a14caf03e7fd6115fc2e818d77c8e42b64b08e. Generation and a complete independent CLI replay passed with exact report equality, including every rejected, resource-limited, and unfinished search prefix. No incomplete observation is a passing computation, and no candidate/contract assignment is accepted on incomplete evidence.

The new integrity suites are [component_candidates_integrity.py](../tests/component_candidates_integrity.py), [observation_contracts_integrity.py](../tests/observation_contracts_integrity.py), [discovered_programs_integrity.py](../tests/discovered_programs_integrity.py), [component_witnesses_integrity.py](../tests/component_witnesses_integrity.py), and [multitask_discovery_integrity.py](../tests/multitask_discovery_integrity.py). Their respective test-group counts are 9,11,11,10,6. They test syntax completeness and literal identity, strict interfaces/values, oracle-free builders, linear typed DAG wiring, stale specimen fingerprints, actual discovered local-trace imports and reduced staged replay, exact boundary matchings and context preservation, fresh-name shifts, allocation/budget handling, and tampered contracts, policies, traces, graphs, and resource fields. The reduced fixture is not the full matrix; the CLI independently replays that matrix in the existing CI runner.

The unchanged M3 baseline, including all 40 original runner commands, completed successfully on GitHub Actions for both main and its research branch before M4 acceptance (commit 67b7b608d6888af0da7bcd932fa1d06a97e34193). M4 changes no prior reducer, implementation, report, or trace; it appends its integrity suites and complete replay to the existing runner. No new dependency, external solver, or compute service was added.

This establishes bounded discovery under distinct observation contracts and explicit composition of selected discovered specimens into native computation and real compiler-code consumers. The written abstract-model arguments remain conditional on faithful implementation; selected-policy composed execution is not exhaustive large-network implementation verification. Arbitrary semantic synthesis/context equivalence, full source activation extensions, physical inventory, and polynomial/complex-structure derivations remain separate objectives. The finite evidence-indexed library and common-cost rebuilding/copying/reuse comparison are delivered in section V; general libraries and universal benefit claims remain open.


## V. Evidence-indexed structure library and native reuse (E_structure_library)

M5 freezes M4's verified assignments and adds a representation/interface/evidence-scoped library and a common-cost experiment. The implementation is [ic_structure_library.py](../ic_structure_library.py), [ic_structure_capsules.py](../ic_structure_capsules.py), [ic_reuse_benchmarks.py](../ic_reuse_benchmarks.py), and [ic_structure_reuse.py](../ic_structure_reuse.py). The [guide](EVIDENCE_INDEXED_STRUCTURE_LIBRARY.md) states the contract, conditional census derivation, acquisition convention, and remaining boundaries. This is a new environment, not a revision of the earlier experimental environments or their budgets.

The immutable raw catalog contains all **170** verified M4 graph/contract pairs over **115** distinct graph specimens. Verification freshly compares every field against the frozen report and replays the union of **352** referenced FIFO observations, **1,204** primitive interactions. Finite all-schedule summaries are imported from the unchanged, previously verified M4 evidence; M5 does not rerun that entire exploration or extend its scope to packaging. Exact input/output representations, ordered interface, task, and minimum evidence tier govern retrieval. Shared physical graphs retain separate semantic entries. Nested state is immutable and exported JSON is detached. The catalog uses a linear exact filter: the six workload queries examine 1,020 entries, with no claimed lookup speedup.

Every graph is assessed without normalization or hand rewriting. There are **108 eligible and 62 unsupported logical entries**, corresponding to **82 eligible and 33 unsupported distinct specimens**. Unsupported original graphs remain in the raw library with reasons; a valid task implementation can still fail the passive principal-package representation needed by this capsule mechanism. Declared free interfaces, including disconnected bodies joined by the outer frame, are allowed. Internal active/private cuts, vicious principal cycles, and detached wire cycles cannot be silently removed to make a package eligible.

The selected workloads use the actual frozen M4 AND, copy, eraser and adapter specimens, plus erasure of the original real Gamma object from M1. The latter is data erasure, not a new full source-feedback activation claim. Source graph, capsule, code and packet sizes are:

| Workload | Original cells | READY capsule cells | Code C cells | Packet P cells |
|---|---:|---:|---:|---:|
| and_A | 1 | 5 | 11 | 13 |
| copy_A | 1 | 5 | 7 | 9 |
| box_AB | 2 | 5 | 11 | 13 |
| copy_B | 1 | 5 | 7 | 9 |
| erase_B | 1 | 3 | 5 | 7 |
| unbox_BA | 2 | 5 | 11 | 13 |
| Gamma_erase | 2,937 | 2,939 | 3,233 | 3,235 |

Each packet P is gamma(C, GO Loop). Native delta copying followed by erasing one product produces a ROOT-connected archive specimen equal to P as a complete labeled port graph. **Six distinct FIFO producer traces** supply **seven typed artifact entries**; copy_A and copy_B share one physical producer but keep distinct source contracts. These prior native episodes cost **7,372 interactions and 18,034 total symbolic allocations**, recorded separately as shared acquisition for every strategy. Original source cells are consumed. Capture/import is an offline tool operation; the original archive network is not continued inside a benchmark. The artifact query also matches storage representation, storage interface, original activation interface and typed source contract. Seven queries examine 49 entries. Production evidence is FIFO only; requesting all-schedule production returns no match even when the raw component has finite all-schedule evidence.

The fixed acceptance matrix is **7 workloads ? 3 task counts (1,2,4) ? 3 strategies ? 2 reserve dispositions ? 3 schedules = 378 executions**. Schedules are FIFO, LIFO and the fixed SplitMix64/rejection seeded policy with seed 17. Inputs cycle through the declared truth table in fixed order; this is not a claim over all task sequences. Each execution has a budget of **200,000 interactions and 50,000 live cells**. All future inputs, tasks, dispatch gates, decoders, copy routers and reserve consumers are charged in its initial graph. Within each benchmark, a fresh native packet copy/erase producer and packet unpacker are included for every strategy. Literal reconstruction uses independently built copies of the same known raw capsule, not repeated discovery or compiler execution. Native fanout uses a balanced delta tree; retained_chain grants each reservoir before copying it to the current task and next stage. Both native strategies allocate exactly N code-copy routers. The final reserve is C without its GO packet wrapper, or no reserve under dispose_all.

All **378 executions and six producers passed** complete independent terminal-graph matching, exact rule-census prediction, primitive kind/allocation balances, budgets, original-source consumption and event checks. Targets include independent functional output values, every STATUS Loop, the precise reserve, all boundaries, all cells and cyclic-wire accounting. Each READY event occurs after all original unpack-frame spine cells have been consumed, and controls the next native grant. READY does not establish task completion: delta restoration, functional work and erasure may overlap. The explicit eraser-lineage count is a union of primitive events involving epsilon descendants of named consumers, not every decoder cleanup event. Every event remains charged once in the whole interaction count regardless of that attribution.

Resources are reported as I (whole initial cells), T (primitive interactions), A (total symbolic allocations including I), and P (peak after atomic interactions), alongside RHS allocations by kind, exact census, final retained versus nonreserve cells and erasure attribution. For fixed final size F, A=F+2T; A and T are consequently correlated rather than independent prices. The Pareto calculation does not attach a scalar monetary or physical-stock cost.

No native strategy dominates literal reconstruction on the full declared vector in any of the **126 comparison groups**. For every small-component group (**108 groups**), literal is the sole Pareto-front strategy. Native per-use interaction overhead over literal is **20** for and_A, **14** for either copy, **19** for either adapter and **11** for erase_B. Initial native cells equal literal for the AND/copy/adapters; erase_B needs two additional native initial cells per use. Native peaks for these small cases never improve on literal in the executed policies. These are concrete no-benefit results under the fixed protocol, not impossibility results for other representations or constructions.

Gamma trades initial/peak cells for work and total allocation. Both native strategies add **4,050 interactions and 8,100 total allocations per use** over literal. For FIFO, the complete measured vectors are:

| Disposition | Tasks | Strategy | I | T | A | P |
|---|---:|---|---:|---:|---:|---:|
| retain1 | 1 | literal | 6,182 | 10,395 | 24,024 | 6,284 |
| retain1 | 1 | native_fanout | 3,248 | 14,445 | 32,124 | 3,836 |
| retain1 | 1 | retained_chain | 3,248 | 14,445 | 32,124 | 3,836 |
| retain1 | 2 | literal | 9,125 | 13,564 | 30,363 | 9,193 |
| retain1 | 2 | native_fanout | 3,257 | 21,664 | 46,563 | 4,283 |
| retain1 | 2 | retained_chain | 3,257 | 21,664 | 46,563 | 4,239 |
| retain1 | 4 | literal | 15,011 | 19,902 | 43,041 | 15,073 |
| retain1 | 4 | native_fanout | 3,275 | 36,102 | 75,441 | 5,477 |
| retain1 | 4 | retained_chain | 3,275 | 36,102 | 75,441 | 5,029 |
| dispose_all | 1 | literal | 6,183 | 14,004 | 28,009 | 6,257 |
| dispose_all | 1 | native_fanout | 3,249 | 18,054 | 36,109 | 3,601 |
| dispose_all | 1 | retained_chain | 3,249 | 18,054 | 36,109 | 3,595 |
| dispose_all | 2 | literal | 9,126 | 17,173 | 34,348 | 9,190 |
| dispose_all | 2 | native_fanout | 3,258 | 25,273 | 50,548 | 3,974 |
| dispose_all | 2 | retained_chain | 3,258 | 25,273 | 50,548 | 3,896 |
| dispose_all | 4 | literal | 15,012 | 23,511 | 47,026 | 15,074 |
| dispose_all | 4 | native_fanout | 3,276 | 39,711 | 79,426 | 5,438 |
| dispose_all | 4 | retained_chain | 3,276 | 39,711 | 79,426 | 4,446 |

These figures include production, decoding, consumers and cleanup in each prewired run, in addition to the separately listed shared archive acquisition. Under retain1 Gamma leaves 3,233 reserve cells plus one STATUS cell per task; under dispose_all only the STATUS cells remain. The original Gamma erasure costs 3,165 interactions per task. Formula counts add native copy(C), decoder(capsule) and explicit reserve erasure to the original task census, and are independently checked against every actual rewrite.

Equal rule censuses do not fix peak: for Gamma with four tasks and retain1, LIFO peaks are **15,013 / 14,859 / 14,859** for literal / fanout / chain; seeded peaks are **15,127 / 6,049 / 5,755**, compared with the FIFO row above. Across all groups, retained_chain has a lower peak than native_fanout in **96**, the same in **21**, and a higher peak in **9**; it is not uniformly the best schedule arrangement. For the **18 Gamma groups**, the Pareto front contains all three strategies in **7**, literal plus chain in **8**, and literal plus fanout in **3**. All original groups and vectors remain in the report, including the counterexamples to a universal preferred strategy.

Two durable negative probes alter the common fixture: epsilon in place of GO terminates in a wrong complete graph after **63** interactions, and swapped gate control/data wiring does so after **56**. Their exact initial/reference/actual graphs and raw intervals are retained. Unit tests separately cover incomplete and resource-violation statuses, invalid representations and interfaces, false evidence-tier escalation, changed resource/graph/provenance/report fields, and changed trace records. Earlier source-expansion/epsilon counterexamples remain unchanged evidence; this milestone does not infer a full disabled source state merely from absence of code.

The archive is [structure_library.json.gz](../results/structure_library.json.gz), [structure_reuse.json.gz](../results/structure_reuse.json.gz), and [structure_reuse.ictrace.gz](../results/structure_reuse.ictrace.gz). The stream contains **1,260,852 raw pair records**: 7,372 producer interactions, 1,253,361 benchmark interactions and 119 negative-probe interactions. Pair-record SHA-256 is `e5a893d95ac18a5e49a0a39b499d5a7e7d6c1ad1f08e5c6dac153620be4f8409`. Compressed-file SHA-256 values are respectively `0c5ed5643cfb73d0d17ee688a80b33296c3818394a59a561ae80b62082b71255`, `8c7d797a5ec3109cf2d5d4af724963367fa9914f0ad6613f8932450bab953f1b`, and `887a827c0a55718c894828626c2972c88d0a395f765aa30e14296842993caf10`. Generation and a complete independent CLI reconstruction/replay passed with exact semantic report and manifest equality, every primitive pair, resource record, event, graph fingerprint and EOF accounted for.

The four new integrity suites contain **9, 8, 8 and 7** groups respectively: [catalog](../tests/structure_library_integrity.py), [capsules](../tests/structure_capsules_integrity.py), [constructors](../tests/reuse_benchmarks_integrity.py), and [reuse/report](../tests/structure_reuse_integrity.py). All passed locally. Capsule checks include the real Gamma complete graph round trip and two separately activated native code copies, with independent references, disjoint full outputs and consumed source cells. The original M4 baseline's **46 runner commands** were already green on main and its research branch at commit `491faa9292727cb42ee90456ccb830d4829901d6`; M5 changes no earlier reducer, implementation, report or trace, and appends its suites and complete replay to the same existing CI runner. No dependency, external solver, proof tool, or compute service was added.

This establishes a finite reusable structure catalog, native storage production, prewired staged code use and measured resource tradeoffs. The arithmetic remains conditional on the abstract proper-package/composition hypotheses and faithful implementation. Larger program activation, arbitrary-context replacement, all-schedule composed execution, general semantic discovery, a general runtime-formed structure library, physical finite inventory and universal or optimal reuse benefit remain independent research obligations.

## W. Result-controlled complete programs (E_result_controlled)

M6 connects whole feedback tasks through their actual SQ/BR results. The first
task is enabled; SQ enables the next task, BR skips it, and a skipped task emits
epsilon and restores enable for its successor. Numerical inputs and every
connection remain prewired. The constructor accepts no per-task flags and
neither construction nor the primitive scheduler evaluates a source result.
Independent `isqrt` references are checked against the source simulator, then
used only to construct postconditions and validate observations.

Implementation: [control packets](../ic_native_control_packets.py),
[execution](../ic_result_controlled_execution.py),
[library source](../ic_result_controlled_library.py),
[local lifts](../ic_result_controlled_composition.py),
[events/resources](../ic_result_controlled_evidence.py),
[report/replay](../ic_result_controlled_report.py),
[local experiment workers](../ic_result_controlled_parallel.py), and
[lossless trace storage](../ic_result_controlled_trace.py).
The [guide](RESULT_CONTROLLED_EXECUTION.md) states the protocol and proof
boundary. The [frozen matrix](M6_ACCEPTANCE_MATRIX.json) retains input/task bounds
4/3, reader depth 5, per-execution budgets of 2,000,000 interactions and 250,000
live cells, and small exploration budgets of 4,096 states, 32,768 attempted
transitions and 128 live cells. No case or budget was narrowed after execution.

The control protocol passed **8 concrete all-schedule explorations**: either
Boolean with epsilon, Loop, B(false), or B(true) payloads. These comprise **47
quotient states and 42 attempted transitions**, with complete exploration,
termination and exact whole-terminal agreement in every case. Their saved FIFO
intervals contain **38 interactions**. This exhaustive claim concerns those
small networks only.

The **8 independent local contracts** use inputs 0,1,2,4 and either incoming
control. Their FIFO interactions are respectively **17,640 / 59,830**,
**24,929 / 220,781**, **32,218 / 538,075**, and **46,796 / 510,734**, in
disabled/enabled order. Each preserves the complete task observation and the
outgoing program/GO/control packet. For each whole sequence, actual local
witnesses are plugged into the original prewired graph by an explicit port map,
forced supplied-graph matching and fresh RHS node renaming. Every mapped pair
must be active; context cells and internal context wires remain intact. Native
source production/distribution precedes the lifts and final cleanup follows
them. Normal FIFO/LIFO/seed-17 execution chooses its own interactions.

The whole matrix contains **24 sequences**: four singles, every ordered pair
over 0,1,2,4, and the four fixed triples. All **72 policy executions and 24
independent staged certificates passed generation**. Whole targets include
every task output, every A status, NEXT_ENABLE, exact **3,231-cell compiler
`code_spec`** at LIBRARY, exact **7-cell copy_A code** at CONTROL_LIBRARY, and
DONE, with no extra components or cyclic wires. Passing terminals are rebuilt
completely during replay and bound by whole-graph digests; counterexamples
retain full initial/reference/actual graphs.

The copy source is the exact M5 retained `copy_A` artifact, with its FIFO
production interval **[34,62)** and source component's finite all-schedule tier
preserved separately. Each full run charges a fresh native copy/erase producer,
code distribution, per-stage decoding, Boolean copying, the program supply,
every future task/reader, both reserves and cleanup. M5's Gamma data-erasure
entry, including its capsule code, cannot satisfy the compiler-program code
interface. No earlier archive is rewritten or promoted to a stronger scope.

Capsule extraction READY and original unary-result recognition are distinct
observations. Enabled handoff must follow recognition of all original unary
constructors (both BR arguments joined), consume the selected result progress
token, and precede the next grant. Skip handoff consumes its recovery token.
Each grant consumes its predecessor's actual packet. Reconstruction and
cleanup may overlap subsequent work; these events do not assert quiescence.

Across the 72 policy runs, initial cells range **6,230–12,734**, interactions
**59,879–1,123,017**, total symbolic allocation **130,140–2,293,312**, measured
peak **11,276–131,036**, and final cells **10,382–47,278**. All positive runs
remain within the original budgets. All four schedules have identical exact
primitive rule censuses for each sequence; their peaks can differ. For the
triples, I/T/A/F are common to all schedules:

| Inputs | Enables | I | T | A | F | FIFO peak | LIFO peak | seed-17 peak | staged peak |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0,1,4 | 111 | 12,524 | 791,416 | 1,618,520 | 35,688 | 79,140 | 131,036 | 80,314 | 79,140 |
| 1,2,4 | 110 | 12,664 | 805,723 | 1,647,522 | 36,076 | 69,634 | 112,234 | 71,072 | 69,718 |
| 2,1,0 | 101 | 12,384 | 622,905 | 1,278,212 | 32,402 | 61,642 | 95,838 | 64,810 | 61,670 |
| 2,4,2 | 101 | 12,734 | 1,123,017 | 2,293,312 | 47,278 | 77,664 | 119,078 | 78,716 | 77,664 |

I includes the entire prewired network. A includes I and every primitive RHS
allocation; per-kind balances, the rule-census final-size equation and
`A=F+2T` are checked. P is the initial/post-atomic-interaction peak of the whole
symbolic graph. Isolated witness shadow replay and worker orchestration are
host verification work, not extra interactions in the designated whole net.
These are measured costs, with no profitability condition or universal saving.

The shallow-reader probe reaches an incorrect terminal in **215,966**
interactions. The required enabled-input-1 fault connects readiness selection
to skip: after **220,830** interactions its final graph is correct, but the
selected result progress token did not authorize handoff and its event order
is invalid. It is preserved as **protocol-violation**. Invalid control encoding
and Gamma-data-as-program probes are preserved as precondition rejections.
Unit fixtures also retain incomplete/resource-violation outcomes and reject
changed graphs, resources, source representations/evidence, maps, contracts,
raw pairs, truncation, trailing records and shard metadata.

Archive: [report](../results/result_controlled_execution.json.gz) and
[trace manifest](../results/result_controlled_execution.ictrace.gz), with ten
gzip sibling shards. The stream contains **58,292,477 original pair records**:
38 control, 1,451,003 local, 42,303,480 policy, 14,101,160 staged and 436,796
negative-probe interactions. Raw-pair SHA-256 is
`f002ea2b6bbe08cbbe6c84252735da68e5573973d705e4bc75f2ec674bbd77ca`.
The manifest's semantic SHA-256 is
`4e46056771676ce266143b9e3665a86926785c6eec71db6c4081f3753a76e785`;
it binds every part's name, exact record count, raw digest, compressed-file
digest and common metadata. Compressed report/manifest SHA-256 values are
`87a922208dc9a23a0cbcab2917fea71dbdec9dae85e0b08674ae5032eb6e36be`
and `acbc921c178f3370566400a72c357812e0649482a0f33bca3468619afdd1d544`.
Complete independent CLI reconstruction/replay passed with exact report and
manifest equality. Every saved primitive pair, event, resource field, complete
terminal digest, shard boundary and whole-stream EOF was accounted for.

The seven new integrity suites contain **3,5,4,6,7,1,2** groups respectively:
[control](../tests/native_control_packets_integrity.py),
[library](../tests/result_controlled_library_integrity.py),
[events](../tests/result_controlled_evidence_integrity.py),
[maps/cutoffs](../tests/result_controlled_composition_integrity.py),
[execution/report](../tests/result_controlled_execution_integrity.py),
[parallel chunks](../tests/result_controlled_parallel_integrity.py), and
[shards](../tests/result_controlled_trace_integrity.py). All **28 groups passed
locally**. The existing **51
M1–M5 runner commands passed locally**, including full input-81 replay. The
same runner now appends these suites and complete M6 replay, for **59 commands**.
The primitive reducers, historical interfaces, reports and traces are preserved;
the unary reader receives an optional backwards-compatible progress adapter.
No dependency, external compute service, solver or proof tool was introduced.

This establishes the listed finite result-controlled whole computations and
actual local-trace composition under the existing abstract-model and faithful
implementation hypotheses. It does not establish arbitrary contextual
equivalence, all-schedule large-network execution, physical finite stock or
general reuse benefit. Result numerals as subsequent inputs remain a future
extension of this execution line. The current problem-to-transform research
route starts with the [M7 chain optimization contract](LOCALIZATION_OPTIMIZATION.md).

## X. Size-parametric construction and tree-copy audit

[The size/uniformity guide](SIZE_AND_UNIFORMITY.md) defines separate fixed
descriptions, size-generated instances and runtime evolution. Its `Build(P_f,n)`
contract requires an effective common generator independent of input values;
a size bound alone establishes neither uniformity nor efficient construction.
These are definitions and reporting obligations, not new compiler coverage.

[ic_size_family_audit.py](../ic_size_family_audit.py) adds a finite native
experiment using the unchanged literal reducer and existing ordered tree
builder/decoder. A fixed generator produces a balanced or comb-shaped full
gamma/epsilon tree from its epsilon-leaf count `n`. One delta copier and two
labeled outputs complete the initial graph. The report selects leaf counts
**1,2,3,4,8,16,32,64**, both shapes, and both **first-active** and
**snapshot-rounds** policies: **32 cases**, totaling **1,008 primitive
interactions**. It binds the audit, primitive reducer, tree helper and strict
JSON reader by SHA-256 and stores every
selected primitive pair.

Construction records **2n cell calls, 2 boundary calls and 2n+1 link calls**,
with **zero primitive interactions**. These are graph API counts, not total
host build time: shape generation, invariant checking, scheduler scans and
other Python work are not included. No host time is added to native work.

The tree's combinatorics give `n-1` gamma and `n` epsilon cells. Its copy has
one gamma/delta interaction per internal node and one delta/epsilon interaction
per leaf. Conditional on the primitive rules and correct tree construction,
this yields the following accounting, checked in every recorded execution:

| Quantity | Formula |
|---|---:|
| Input tree cells | `2n-1` |
| Whole initial cells `I`, including copier | `2n` |
| Primitive work `W` | `2n-1` |
| Runtime RHS allocation | `6n-4` |
| Total symbolic allocation `A` | `8n-4` |
| Final cells `F` | `4n-2` |
| Initial/post-atomic-state peak `P` | `4n-2` |
| Balanced synchronous rounds | `ceil(log2(n))+1` |
| Comb synchronous rounds | `n` |

The census is exactly `gd=n-1`, `de=n`, with every other rule count zero.
The balance `A=F+2W` holds. Live size grows by two on `gd` and stays constant
on `de`, so the final size is also the recorded atomic-state peak. Readout
visits every final cell across two ordered copies; both match the generated
input, with no extra components, shared output cells, or cyclic wires.

For **n=64**, either tree has **128 initial cells**, **127 interactions**,
**508 total allocated cells**, and **254 peak/final cells**. The balanced
snapshot execution has **7 rounds**, while the comb has **64**. Each snapshot
reduces all pairs present at round start and defers newly created pairs. The
host executes those rewrites sequentially; rounds model unlimited simultaneous
disjoint interactions, not wall time or a general minimum causal depth.
The sequential policy records no parallel-depth value.

Archive: [size_family_audit.json](../results/size_family_audit.json), SHA-256
`b0bf269aa005cedc1ab2f07a66a40b0c20aa185ad68182d5c1f61c829a5bf682`.
Generation and independent CLI reconstruction passed: every field, source
binding, primitive pair, census, resource count and complete output is checked.
[The integrity suite](../tests/size_family_integrity.py) passed **5 groups**,
including non-power-of-two sizes, sequential/round distinction, rejected
parameters, wrong outputs, and nine report mutations (resource/round changes,
altered pairs, source hashes, JSON types, missing cases, extra fields/records).
The unchanged primitive verifier's **1,160 two-redex contexts**, the existing
balanced-tree randomized trials and **200 irregular-tree copy checks** also
passed locally. The CI runner adds the integrity suite and full report
reconstruction; the entire historical compiler/archive suite was not rerun
locally for this change.

This demonstrates growing structure/work and different dependency rounds under
a fixed primitive rule table. Both generators choose the complete input tree;
all leaves are epsilon. It does not test a single framework on arbitrary
same-length bitstrings, native decompression of a size descriptor, full-compiler
unfolding, all-schedule execution, general time/space optimality, physical
stock, or reuse benefit. Algebraic arguments, finite implementation checks and
future family-level obligations retain their separate scopes.

## Y. Input-bearing uniform AND frameworks

The [Boolean-family guide](BOOLEAN_SIZE_FAMILY.md) and
[implementation](../ic_boolean_size_family.py) extend the size-family question
to actual variable input values for one task. `build_framework(n, shape)` takes
only size and shape, returning immutable literal syntax with `n-1` gamma gates,
`n+1` boundaries and `2n-1` wires. It performs zero native reductions.
`plug_inputs` separately encodes each supplied Boolean using the existing M4
A representation: one epsilon for false, or one gamma with an auxiliary
self-wire for true. The original primitive reducer supplies every execution
step. Neither builder consults the scalar reference or chooses wiring from
the answer. This literal gate is directly specified, not claimed as a new
discovery or frozen-library retrieval.

The **16 framework configurations** cover sizes **1,2,3,4,8,16,32,64** and
balanced/left-comb shapes. They contain **14 distinct literal framework
digests**: shape configurations coincide at widths 1 and 2 and are retained
explicitly. Every input tuple through width **4** is executed. At widths
**8,16,32,64**, the fixed five tuples are all-false, all-true, alternating
false-first, only-first-false and only-last-false. Each uses first-active,
last-active and snapshot-rounds policies. All **300 positive executions**
passed, totaling **6,810 primitive interactions**. For each input/configuration,
the three policies agree on the complete output and exact resource/census
record; their snapshot-round measure is recorded separately.

The fully plugged instance has `I=2n-1` cells regardless of values; with `t`
true values its wire count is `2n-1+t`. The framework digest therefore stays
fixed while input encoding changes the instance. At width **2**, the same
framework uses **2,3,1,1** interactions for inputs **00,01,10,11**, respectively.
All four begin with **3 cells**. This directly distinguishes size-only
construction from value-dependent work.

The gamma gate's LEFT/RIGHT/OUT ports are 0/1/2. True LEFT annihilates the gate
and passes RIGHT through the Loop wiring. False LEFT produces an OUT epsilon
and an eraser for RIGHT; erasing true RIGHT needs the extra gamma/epsilon and
epsilon/epsilon cleanup. The complete four-input local behavior is checked
inside the matrix, including complete terminal graphs rather than scalar
readout alone. Every passing terminal is exactly one A value at OUT, with no
extra components or detached cyclic wires.

In this gamma/epsilon fragment live size never increases under an atomic
rewrite, so `P=I=2n-1`. Runtime allocation is `2*count(ge)`, and passing
terminals satisfy `A=I+2*count(ge)=1+2W`, hence `W=n-1+count(ge)`.
These equations are checked against actual graphs and primitive inventories.
The following are measured snapshot executions at **n=64**, all with **127
initial/peak cells** and one terminal cell:

| Input | Shape | Interactions | Total allocation | Synchronous rounds |
|---|---|---:|---:|---:|
| All true | Balanced | 63 | 127 | 6 |
| All true | Left comb | 63 | 127 | 63 |
| All false | Balanced | 126 | 253 | 7 |
| All false | Left comb | 126 | 253 | 64 |
| Only first false | Balanced | 75 | 151 | 8 |
| Only first false | Left comb | 189 | 379 | 65 |

Each snapshot reduces all pairs already active at its start, with new pairs
deferred. These are simulated local-rewrite rounds, including cleanup, not
host time, hardware delay or general minimum circuit depth. In particular,
an AND gate may annihilate before its RIGHT subtree finishes. The all-true
balanced recurrence yields `floor(log2(n))`, not the ordinary circuit-depth
formula for non-power sizes. The all-true left comb uses `n-1` rounds.

Exact bounded exploration covers **28 concrete small configurations**: every
input through width **3**, under both shapes, retaining coincident shape cases.
It visits **122 quotient states** and attempts **125 transitions**. Every
exploration is complete and acyclic and all its terminal whole graphs match
the independent output. Bounds are **256 states, 2,048 transitions and 16
live cells** per exploration. This is exhaustive scheduling evidence only
for these concrete small graphs. Larger executions retain their three-policy
scope, even though abstract composition arguments are available.

The guide gives a conditional abstract staged-normalization argument by tree
induction using the local truth table and existing linear-context lifting
assumptions. It also records the strictly decreasing potential `2G+E`, initially
`3n-2+t <= 4n-2`. This separates a mathematical termination argument from
finite implementation checks. Positive execution bounds were fixed at **512
interactions and 127 live cells** before the matrix; none was adjusted after
failure. No unbounded Python conformance or new arbitrary-context theorem is
claimed.

Five negative fixtures preserve zero-step and partial-snapshot cutoffs, an
initial material violation, a quiescent incorrect whole graph, and an incomplete
schedule exploration. The partial snapshot contains **one additional primitive
pair**, so the report retains **6,811 policy/probe pairs** in total. An unfinished
round has no complete synchronous-depth claim; a quiescent wrong graph is not
successful computation, and truncated exploration is not all-schedule evidence.

Archive: [boolean_size_family.json](../results/boolean_size_family.json), SHA-256
`f3abcc3953b417a58814dd78117903c0a3730ab9f595f39b076b59d6278769df`.
It binds the implementation and six helper modules, retains
literal framework specs, exact input/policy records, complete final graphs,
primitive pairs, exploration summaries and all negative fixtures. Generation
and independent reconstruction, including a different Python hash seed, passed.
Every semantic field and source binding is compared.

[The integrity suite](../tests/boolean_size_family_integrity.py) passed **10
groups**: oracle-free construction/unchanged internal wiring, all width-5
inputs under both shapes and three policies, value-dependent work, non-power
all-true round counts, strict preconditions, bounded execution classifications,
incorrect terminals, incomplete exploration, nine changed-report probes and
fixed-seed randomized schedules across all supported widths (details in Z).
The unchanged GraphSpec, bounded-exploration and observation-contract audits,
the original **5-group** size-family suite and its full report reconstruction
also passed locally. The earlier PR's full historical CI was green before
this extension; the local extension checks do not replace a fresh full CI run.
The existing runner appends the new integrity suite and complete reconstruction.

This establishes the recorded finite value-bearing AND families and separates
framework size from input-dependent native work. Arbitrary-function generation,
full-feedback unfolding, native decompression of a size descriptor, physical
inventory, optimality and net reuse benefit remain separate obligations.

## Z. Evidence input validation and regression audit

The [input-validation guide](EVIDENCE_INPUTS.md) records host-side preconditions
and malformed-input behavior. A review reproduced these previously untested
failures:

- Direct `GraphSpec` construction accepted Boolean cell/port indices through
  Python's numeric equality, but decoding the same serialized graph rejected
  it. Runtime bindings also accepted Boolean or float aliases for integer ports.
- Graph decoding treated scalar strings as node/boundary arrays and ignored
  undeclared fields instead of enforcing its literal schema.
- The Boolean-family executor accepted a delta/epsilon framework on a false
  singleton input and reported success, despite the declared gamma-only
  framework fragment.
- JSON readers silently discarded earlier duplicate fields. The default
  decoder also admitted nonfinite numeric values.
- M4 interval validation failures after header parsing and M6 shard-header
  failures could leave their opened stream unclosed.

The fixes reject those precondition violations before graph allocation or
native execution, centralize strict JSON decoding in **14 production modules**,
and close the affected streams on failure. The literal graph decoder validates
array fields, two-endpoint wires, integer endpoints excluding Booleans, and its
declared keys. Valid generic empty boundary labels and omitted zero `cycles`
remain supported. The Boolean input interface checks width 1..64, `n-1` gamma
cells and zero detached wire cycles. Its deliberately incorrectly wired
gamma fixture still reaches an incorrect terminal; it is not hidden by the
fragment check.

[evidence_input_integrity.py](../tests/evidence_input_integrity.py) contains
**12 regression groups**, covering constructor/decoder consistency, schema
errors, valid round trips, allocation-free binding rejection, duplicate and
nonfinite JSON, actual plain/gzip report and trace-header entrypoints,
pre-reconstruction CLI rejection, stream cleanup and compatibility with the
existing rule/matrix JSON documents. The Boolean suite expands to **10 groups**:
its all-true round check now covers every width 1..64, and **128 fixed-seed
randomized executions** cover both shapes at every supported width. Each checks
the whole output, nonincreasing live size and strictly decreasing `2G+E`, then
compares work and primitive census with the independently selected snapshot
policy. These randomized runs do not extend the 28 recorded exhaustive
schedule explorations.

Both current size-family reports were regenerated to bind the updated source
and shared decoder. Removing only `source_sha256` from each old/new report
gives exact equality: inputs, frameworks, all primitive pairs, outputs, failure
fixtures, exploration summaries and resource records are unchanged. The
immediately preceding report digests were
`dec3033b8dfb79adf1db2d172d47d54088517de64e0521325c1d9cabc1c5f0ef`
(tree) and
`a9927a96697ab25bb899ff201e237cafa3070c87f7898401a8dafe8ed1a71ab4`
(Boolean); X/Y give the current digests. Earlier frozen reports and primitive
streams are unchanged.

The existing CI runner retains every historical audit, adds the input suite,
and independently reconstructs both size-family reports. Its complete archive
checks exercise the hardened readers on the actual frozen artifacts. Local
targeted checks and finite exploration support the specified contracts; they
do not prove that every possible input, implementation path or future context
is free of defects.

Follow-up review clarified the central cost table: `I` is the initial live-cell
count, and `A`, `F` and `P` likewise count cells. Boundary, wire and detached
wire-cycle inventories are separate structural measurements. This resolves
the mismatch between the original wording and `A=F+2W` without changing any
reported formula or execution evidence. The workflow also uses the verified
official Node-24 releases `actions/checkout@v7.0.1` and
`actions/setup-python@v7.1.0`, retaining Python 3.11 and all 64 audit commands.

## AA. M7 exact localization optimization

[Contract](LOCALIZATION_OPTIMIZATION.md) · [Pre-search freeze](M7_FREEZE.json) ·
[Report](../results/localization.json.gz) ·
[Primitive trace](../results/localization.ictrace.gz)

The finite experiment chooses one transform per chain size and minimizes its
maximum complete FIFO primitive work across all Boolean inputs. All **116 raw
descriptions** were retained. The full matrices had **18 x 64 = 1,152** and
**98 x 1,024 = 100,352** runs. Every run reached exactly the independent
reference A value at `OUT`, with no other cells or bare cycles. The reducer
audited every primitive rule and allocation. The matrices used 71,298 and
15,647,058 original interactions in total. The corresponding maxima for
initial, peak live and runtime allocated cells were (99, 105, 100) and
(275, 355, 452). Each run was within 2,000,000 interactions and 250,000 live
cells, including the initial graph.

All **32 foundation instances** passed FIFO, LIFO, seed 17 and exhaustive small
schedule exploration. The largest exploration had 311 states. Maxima across
the explorations were 996 attempted transitions and 23 live cells. The archived
negative cases reject a reversed truth branch, an incomplete interaction count,
an initial resource cutoff, an extra bare cycle, an inconsistent P package
and a port reused without copying. The 16 targeted integrity tests additionally
check visible output before cleanup, runtime resource growth, oracle isolation,
candidate omission, typed cost mutation, and trace truncation and append.

| Size | S direct | P direct | Class-optimal FIFO | Optimal raw descriptions | Archived representative (zero-based order, materialize bits) |
|---:|---:|---:|---:|---:|---|
| 2 | 54 | 99 | **34** | 4 | S variable elimination, `(1,0)`, `00` |
| 3 | 198 | 363 | **78** | 20 | S variable elimination, `(0,2,1)`, `000` |

All four size-2 winners have order `(1,0)` and arbitrary materialization
bits. At size 3, both `(0,2,1)` and `(2,0,1)` tie for all eight vectors.
`(2,1,0)` also ties for the four vectors with the first bit set. All winners
use S. The report retains every optimum and chooses the archive representative
by lexicographic order of the normalized description.

The observed savings over S direct are **20 (37.0%)** and **120 (60.6%)**
worst-input interactions. A matched change from S to P increases the worst
work by 29-45 at size 2 and 67-165 at size 3. At size 2, every isolated
materialization flag flip ties on worst work. At size 3, setting the
first flag with all other description fields fixed improves 8 of 24
comparisons for each representation and ties the other 16. The largest
reductions are 60 for S and 110 for P. Later flag flips tie throughout.
Across the tested materialization flips, every individual FIFO input ties
or improves. The observed flag benefit depends on elimination order.

The baselines and representatives each also ran every input under LIFO and
seed 17, for **6,528** additional executions. Each policy had the same
worst-input interactions as its corresponding FIFO run. Live-cell peaks can
differ. Each row reports the maximum over all inputs for each field.

| Size | Archived transform | Initial cells | Runtime allocated | FIFO peak | LIFO peak | Seed 17 peak |
|---:|---|---:|---:|---:|---:|---:|
| 2 | S direct | 59 | 50 | 65 | 61 | 63 |
| 2 | P direct | 99 | 100 | 105 | 101 | 105 |
| 2 | S optimum representative | 47 | 22 | 47 | 47 | 47 |
| 3 | S direct | 163 | 234 | 203 | 185 | 187 |
| 3 | P direct | 275 | 452 | 355 | 313 | 333 |
| 3 | S optimum representative | 91 | 66 | 95 | 91 | 91 |

The report counts algebra operations and measures host compilation,
construction, reference evaluation, native execution and validation separately.
The formal search and archiving took about **380 s** on the local machine with
five candidate workers. The wall times describe that run, while original IC
interaction counts determine the optimum.

The archive contains **1,938,878** primitive pair records. Its bindings digest
is `f5d84a7e781c3332a1302fb3c8e4bed20265f78f88f8506adaae1dfad5df603b`
and its raw-pair digest is
`a54348f73e6a2e378418914e48e4fbf79301557d25574e52734de91a833328d5`.
The gzip report and trace SHA-256 digests are
`562a9c5d48847ab01a24663b3ac3eba845346d60246bd89620751068fe897874` and
`2d6e17a102da3867f9fd741d2e4bd82d739147a967586444ed897320d5d0a950`.
Independent CLI verification rebuilt the manifests and graphs, reran all
101,504 FIFO cases, and replayed all stored pairs through the end of the stream.
The rebuilt report matched every deterministic evidence field.

The full 64-command upstream regression at `75e2201` passed, including M1–M6
and the complete M6 and input-81 trace replays. Two upstream size-family
verifiers initially reported source digest mismatches under a Windows CRLF
checkout. All other evidence fields matched. Both verifiers passed after
restoring the source bytes from Git in the isolated regression worktree.
The regression used the existing archives.

The `class-optimal` claim is scoped to the frozen grammar, the exhaustive
input domains of sizes 2 and 3, and fixed FIFO.

## AB. M8 bounded counting and concept induction

The two host paths agreed on all **101,504** candidate/input combinations.
The M7 complete Boolean terminal agreed with count positivity in every
case. The repeated operand witness produced a count of 2 under integer
addition and a value of 1 under Boolean OR.

Across **322** single-edit pairs, 130 improved the maximum FIFO cost,
176 tied, and 16 degraded it under the recorded edit orientations.
The concept library records support in distinct compiled IR pairs and
preserves negative observations. The validation scope is the frozen
chain grammar at sizes 2 and 3. The analyses of native costs use M7's
Boolean evaluation archive. The [M8 guide](COUNTING_AND_CONCEPTS.md)
gives the cost ranges and independent reconstruction command.

## AC. M11 and M12 exact FIFO optimization

[M11 proof](M11_EXACT_PROOF.md) · [M11 freeze](M11_FREEZE.json) ·
[M12 guide](M12_FULL_DOMAIN.md) · [M12 freeze](M12_FREEZE.json)

M11 established the exact minimum and complete tie set over the 64 frozen
search inputs for `star4` and `cycle4`. Its default-Python independent check
replayed **10,240** complete search cases, **1,380** exclusions, and **512**
holdout cases. The isolated verification used the bound M11 artifacts without
the M10 archive. The **19** short M11 integrity tests pass. Exact costs and
tied candidate IDs match the M10 archive.

M12 binds those accepted artifacts and extends the `star4` domain to all
**16,384** Boolean input vectors. Compiling all **770** candidates yields
**242** exact ordered-IR classes, of which **48** contain M11 winners. The
small-domain class check exhaustively replays all 770 candidates on the all
false and all true vectors and independently replays the corresponding
branch-and-bound class result. Both produce an optimum of **82** and the same
**96** ties, providing a check of class sharing on those two inputs.

The full-domain archive records **82** steps and the same **96** ties. Its 48
winner classes cover all 16,384 inputs with correct terminals, using **786,432**
complete class-input replays and **64,190,640** FIFO steps. The other 194
classes reuse M11 exclusions and no class is unresolved. The C build took
**631.139** wall seconds with eight workers and produced a **143,236-byte**
compressed archive. Independent verification reran all 786,432 cases and
passed in **1,395.536** wall seconds using four default-Python workers. Both
runs verified M11 first in a source tree without the M10 results archive.

The separate `cycle4` pilot measured 32 M11 winner classes over 4,096 new
inputs. All **131,072** cases completed correctly at or below 266 steps. The
pilot used **34,830,176** FIFO steps and took **374.099** replay seconds under
concurrent load. A direct projection over the 32 classes gives about
**6.65 hours** for the full 8,388,608-case domain. That figure is a load-based
estimate. The exact M12 claim remains scoped to `star4`, the frozen candidates,
the full input domain, FIFO, and the frozen resource budget.

## AD. M13 ordered-IR construction

The bounded construction-template check covered 131,072 cases on the M12
cycle4 pilot. All 512 replay batch digests matched the literal path and
the archived M12 pilot. Boundary checks compared ordered syntax and complete
FIFO terminal records on 968 cases across all 242 exact ordered-IR classes
and both representations. The 32 pilot classes use S templates. The 121
P classes have input-dependent layouts and use literal construction.

Under the matched four-worker Python run, construction through the template
path took **542.936 wall seconds** end to end, compared with **653.602**
seconds for the literal path. A separate 32-input timing sample measured
construction, execution, and digest separately. M14 uses the template for
construction with the measured Python configuration and verifies through
literal construction. [M13 acceptance archive](../results/m13_construction_template.json.gz)
· [Boundary FIFO evidence](../results/m13_boundary_fifo.json.gz)
· [Cost measurements](../results/m13_cost_breakdown.json.gz)

## AE. M14 cycle4 full-domain acceptance

The minimum worst-case FIFO cost is **266 interactions**, with
**64 tied raw candidates** among the 770 frozen candidates. Independent
default-Python verification began at an empty checkpoint in a source tree
without the M10 results archive. Each winning ordered-IR class reached the
correct terminal on all 262,144 inputs and attained a maximum of 266.
[Compressed proof and full tie set](../results/m14_cycle4_proof.json.gz) ·
[Measured replay report](../results/m14_cycle4_measurement.json)

The independent verifier accounted for all 770 raw
IDs and replayed 8,388,608 correct complete
cases in 32 classes, using
2,229,023,968 FIFO interactions. Build and independent
replay took 37,580.228 and 35,418.659
wall seconds across their resumable four-worker segments. The verified claim
applies to the frozen catalog, Boolean domain, FIFO schedule, and resource budget.

[M14 protocol and scope](M14_CYCLE4.md)

## AF. M15 native result-number transfer and termination

One external numeral starts each prewired chain. The native bounded reader
preserves every active-stage result and reconstructs the actual unary
argument of an `SQ` for the next INIT input. Its completion event precedes
the next activation. A completed `BR` retains its interval and triggers
native cleanup of later stages. The accepted complete terminal includes
the declared epsilon placeholders for skipped outputs.

All 54 cases passed over six initial inputs, three chain lengths, and
FIFO, LIFO, and seeded scheduling with seed 17. The matrix covers 84
activated stages, 30 numeric handoffs, and 24 skipped stages. Under all
three schedules, the chain starting at 9 with length three produced
`SQ(3)` then `BR(1,2)` and left the last stage unactivated. The trace
contains all 34,635,123 primitive interactions. A four-worker independent
replay checked every pair and matched the graph, event, and resource
evidence for all 54 cases. Archived counterexamples
cover premature handoff, a wrong unary constructor, missing cleanup
evidence, and a malformed terminal. [Matrix, commands, and scope](M15_NATIVE_DATAFLOW.md)

## AG. M16 native transfer versus host reconstruction

All 54 matched cases agreed on the observable result sequence and
termination stage. The host baseline executes every enabled stage and
installs the next input from that stage's decoded terminal. The measurements
include native program supply and continuation cleanup, and host graph
construction, decoding, and graph release.

Across the matrix, native dataflow used **34,635,123** primitive interactions
and **70,722,438** cumulative symbolic allocations. The host path used
**27,681,252** and **56,640,090**, respectively. Native dataflow started with
fewer symbolic cells in aggregate and had a larger sum of per-case live-cell
peaks. The measured case wall-time sums were 3,381.31 seconds for native and
2,738.87 seconds for host. These sums reflect the recorded runs. The
interaction and allocation results apply to the declared matrix and cost
boundary. [Measurements and replay](M16_END_TO_END.md)

## AH. M17 native cost attribution

The frozen M15 matrix isolates costs for single-stage runs, runs with actual
`SQ` handoff, and runs with cleanup after `BR`. Construction provenance and
primitive pair attribution describe where work falls within the native
graph. All 54 cases reproduced the full M15 pair streams, graphs, events,
and resources. Mixed origins accounted for **18,109,491** of **34,635,123**
interactions. The program-code and stage-activation pair accounted for
**14,746,062** of those. [Methods and replay commands](M17_M18_NATIVE_COST.md) ·
[Profile evidence](../results/m17_profile.json.gz)

## AI. M18 local changes to native dataflow

The direct assembly variant removes the first suspension codec. The prewired
distribution variant supplies stage-local gates through one `!Gamma` fanout.
Each variant keeps one external numeral, native result handoff, stage output,
cleanup, the retained library, and completion at the declared boundaries.
Both variants passed 54 matrix executions and 54 independent replays each.
Direct assembly qualifies against M15 with **3,006 fewer interactions**,
**6,012 fewer symbolic allocations**, and a peak of **123,580**. Prewired
distribution reduced interactions by six and raised the worst peak to
**130,042**, outside the resource criterion. [Methods and replay commands](M17_M18_NATIVE_COST.md) ·
[Cost evidence](../results/m18_cost_experiments.json.gz)

## AJ. Round complexity of the prefix observer

For the M22 stateless prefix reply function, deterministic identification
of every hidden depth-`d` word in at most `r` batches has an exact worst-case
cost. With `d = ar + t` and `0 ≤ t < r`, it is
`(r−t)(2^a−1) + t(2^(a+1)−1)` probes. A surviving rooted binomial subtree
gives the adversary's hard branch at each round. Literal enumeration covers
32,906 first batches through depth 4. Separate dynamic programs check the
rooted-copy exclusion threshold at depths 7 and 10, and the two-round
capacity criterion at depths 7 and 9. Depth 7 with two rounds requires 22
probes, while depth 10 with three rounds requires 29. These query counts
concern the declared observation interface. The native resource counts
are recorded separately. Third-party replication remains open.
[Proof and challenge protocol](OBSERVER_ROUND_COMPLEXITY.md) ·
[Recomputable evidence](../results/observer_rounds.json)

## AK. Primitive resources for batched prefix observation

A single primitive interaction net implements logically batched requests
using serialized ready gates and native continuation selection. The
protocol and implementation were published before the main and holdout
runs. All 408 main cases and 168 holdout cases passed under the declared
three schedules. Reversing equally query-optimal blocks changed both work
and peak cells in all 54 paired cases. In this compiler, plans with the
same depth, probe count, and round count have an exact difference in
initial size of `2(2^b' − 2^b)` for final block lengths `b` and `b'`.
The measured peak equals initial size in the archived runs. The evidence
concerns symbolic primitive resources for the specified implementations.
[Protocol](OBSERVER_NATIVE_PROTOCOL.md) · [Results and replay](OBSERVER_NATIVE_RESULTS.md)

## AL. Compact addressing for batched observation

Rewiring each request selector to its addressed path changes its initial
size from `2(2^d−2)` to `2d`. The balanced response table adds one gamma
and one epsilon per executed request. Exact initial-cell and work
differences match 72 same-contract cases at depths 3 and 7. All 108
compact cases pass, including 18 cases at depth 10 with 29 probes each,
at most 284,890 peak cells and 348,817 rewrites. A full-query depth-3
control shows that compact addressing can save initial cells and still
increase work. The result concerns the two declared layouts and primitive
resource budgets. The reply table is still replicated per request.
[Frozen protocol](OBSERVER_COMPACT_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_COMPACT_RESULTS.md)

## AM. Structured native prefix predicates

One coordinate menu for each hidden bit implements the `p1` test by
equality and a wildcard, with native conjunction and the existing
reply packet. The hidden-component size is `q(30d+6)` for `q` issued
probes at depth `d`. Initial size has a closed form. The gamma/epsilon
fragment gives `P=I` and guarantees termination within `3I/2` rewrites.
All 126 registered cases pass, including 90 exact output comparisons
with compact addressing. Depth 12 uses at most 426,542 peak cells and
495,300 rewrites across the declared three-round and four-round plans.
Depth 3 records a measured overhead for the structured compiler. The
remaining prewired observer scales with the number of admissible
prefixes. The matrix concerns deterministic noiseless observations
and symbolic primitive execution.
[Registered protocol](OBSERVER_PREDICATE_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_PREDICATE_RESULTS.md)

## AN. Native transfer of learned prefix blocks

A native bundle carries a learned block's coordinates into later query
arguments and retained tags. The consumed bundle also releases the
next logical round. The exact cell count gives `P=I=Θ(d²)` and
`W=O(d²)` for fixed maximum block width. For a given multiset of
widths, sorting them from smallest to largest minimizes peak cells.
All 126 registered cases pass, including 90 exact output comparisons
with the structured predicate observer. At depth 24, six rounds use
90 probes, 194,770 peak cells, and at most 198,100 rewrites. Eight
rounds use 56 probes, 87,038 peak cells, and at most 82,642 rewrites.
The resource result concerns the compiled gamma/epsilon fragment.
Terminal equivalence is checked over the registered noiseless matrix
with serial requests within logical rounds.
[Registered protocol](OBSERVER_STREAM_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_STREAM_RESULTS.md)

## AO. Native simultaneous readiness with an all-reply barrier

A balanced request distributor exposes independent principal pairs.
A joined reply token gates transfer to the next block. A witness
schedule reaches a cut at which every request in the current block
is active. The cut-level audit rejects premature activation even
when the resulting query record and contraction chronology agree
with the scalar contract. All 168 trials pass, including 126 matched
serial cases and 42 witness trials. Among the 122 multi-request
blocks per schedule, simultaneous readiness appears in 122 FIFO,
34 LIFO, 38 seeded, and 122 witness observations. Depth 24 exhibits
15 simultaneously ready requests in each round of its width-four
plan, whose peak is 194,910 cells. The result concerns the symbolic
graph and its primitive schedules. The witness reduces one pair at
a time.
[Registered protocol](OBSERVER_BATCH_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_BATCH_RESULTS.md)

## AP. Exact primitive span and balanced transfer frames

In a synchronous unit-wave model, every enabled principal pair can
be moved earlier by commutation. Taking the entire eligible frontier
therefore yields the minimum wave count of a fixed terminating graph.
The pilot compares literal wave snapshots and enumerates small
partial-wave schedules. Rebalancing a mirrored transfer frame changes
its ready-token lag from `L−1` to `floor(log2(L))` for `L` leaves.
Across all 42 matched triples, the two batch layouts have identical
initial cells, peak and primitive work. The depth-24 six-round plan
falls from 2,035 to 273 whole-graph waves, and the eight-round plan
from 1,476 to 346. The depth-24 prediction holds in all six comparisons.
Bounded-width plans still have quadratic span on all-one words due
to the predicate's argument comb. The results concern abstract
dependency time under the declared unit-wave model.
[Registered protocol](OBSERVER_SPAN_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_SPAN_RESULTS.md)

## AQ. Logarithmic predicate stages with complete retirement

Balancing the coordinate frames removes the remaining comb on the
critical path. Two compiled layouts have worst-case `Θ(d log d)`
whole-graph span for bounded block widths in the ideal wave model.
Their work remains quadratic. The frame layout retains the existing
control chain, whose selectors can resolve together because suffix
continuations occupy data ports. The strict layout adds a balanced
Boolean tree and requires both inputs at every node.
All 90 registered runs pass. The depth-24 speed prediction for
strict conjunction is falsified in all six pairs. Frame balancing
takes 164–165 waves for six rounds and 201–202 for eight rounds
while preserving work and peak. A delayed-input control confirms
the strict layout's stronger physical reply guarantee. At depth 48
this layout takes 1,463 waves, including complete graph retirement.
[Registered protocol](OBSERVER_LOGIC_SPAN_PROTOCOL.md) · [Proof, measurements and replay](OBSERVER_LOGIC_SPAN_RESULTS.md)

## AR. Simultaneous gamma/epsilon waves on a CPU

An immutable frontier snapshot allows workers to resolve the old
matching and rule bridges into paths before a single coordinator
commits their endpoints. Closed components contribute cyclic wires.
The Rust implementation matches all ordered frontiers and terminal
matchings for 18 registered graphs at one, two and four threads.
All five measured Windows workloads miss the 1.10× four-thread
speedup prediction, with paired ratios of 0.486× to 0.808×.
An independent Linux run reproduces the deterministic evidence and
also misses all five predictions, at 0.445× to 0.724×. The timing
result covers the declared implementation, workloads and two hosts.
The ideal wave model and the CPU timer measure different costs.
[Registered protocol](OBSERVER_CPU_WAVE_PROTOCOL.md) · [Record and replay](OBSERVER_CPU_WAVE_RESULTS.md)

## AS. Empty-dispatch intervention on the CPU wave reducer

The three arms reproduce all 15 exact workload-arm records on both
platforms. The empty arm keeps the four-thread dispatch count and visits
zero worker endpoints. On Windows it recovers 20.2%–49.6% of the median
resolution penalty, missing the preregistered 50% threshold in all five
workloads. On Linux the fraction is 74.4%–88.4%, reaching the same
threshold in all five. This intervention compares two host configurations
and includes different overlaps between worker wait and path traversal.
[Registered protocol](OBSERVER_CPU_DISPATCH_PROTOCOL.md) · [Record and replay](OBSERVER_CPU_DISPATCH_RESULTS.md)

## AT. Exact open-bridge saving with a single terminal traversal

In a single-thread wave, the first terminal walk marks every internal
port on its open path. The opposite terminal then skips the same path.
Every open bridge is traversed once, with the same edges and closed
cycles as the two-ended walk. Both arms reconstruct the complete
frontier trace on 18 graphs, and 2,966 waves pass the exact bridge-count
check. On Windows three of five workloads reach a resolution speed
ratio of 1.05×, below the registered target of four. The bridge result
counts structural work. The timing result includes memory access,
terminal checks and the other work in the measured phase.
[Registered protocol](OBSERVER_CPU_PATHS_PROTOCOL.md) · [Record and replay](OBSERVER_CPU_PATHS_RESULTS.md)

## AU. Counterbalanced CPU timing and a symbolic ranking reversal

The frame and strict layouts preserve the same probe sequence in six
matched depth-24 cases. Both one- and four-thread arms pass exact native
frontier and terminal reconstruction. Each case interleaves four arms
across eight position- and adjacency-balanced passes. On the registered
Windows host, strict is at least `1.05×` faster in two of three six-round
single-thread cases, even though it uses more primitive work and waves.
All six eight-round ratios favor frame. The result is scoped to these
compiled layouts, measurements and host configuration.
[Registered protocol](OBSERVER_CPU_LAYOUT_PROTOCOL.md) · [Raw samples and replay](OBSERVER_CPU_LAYOUT_RESULTS.md)

## AV. Exact prefix-query costs under per-round caps

Round caps `c_i` permit guaranteed identification at depth `d` exactly
when `Σ_i floor(log2(c_i+1)) ≥ d`. The optimal worst-case total takes
the `d` cheapest available marginal bit costs from the per-round
doubling sequences. The lower bound uses the rooted binomial copy that
survives a batch. A dependency-free literal minimax solver checks 5,786
finite cases, including 322 infeasible cases, and replays every feasible
strategy. Its separate checker accepts explicit counterexample trees.
The theorem covers the declared noiseless prefix queries and fixed caps.
[Proof, audit and counterexample format](OBSERVER_ROUND_QUOTAS.md)

## AW. Two-batch prefix queries with one adversarial reply flip

For any first batch, contracting unqueried edges gives an exact formula
for the minimum worst-case second-batch length. The proof accounts for
both truthful first transcripts and transcripts inconsistent with every
word's truthful replies. A literal solver checks all 16,452 capped first
batches at depths one through three. A cut-support search also verifies
the depth-four optimum. A threshold dynamic program gives exact totals
`3, 5, 9, 15, 23, 35, 51, 75` at depths one through eight. Querying the
first block twice attains all eight totals and gives an upper bound at
every depth. The scope is deterministic prefix queries, two batches, and
one flip across both batches. Entry AX extends the finite optimum range.
Implementation under native faults remains open.
[Proof and reproduction](OBSERVER_ONE_LIE.md) · [Finite audit archive](../results/observer_one_lie.json)

## AX. Universal one-flip lower bound and deeper prefix optima

For any tree on `n >= 2` possible targets, deterministic edge queries
in two batches with one adversarial flip cost at least
`ceil(4 sqrt(n))-3` in the worst case. A family of maximum degree five
attains the leading constant in the limit. The universal bound and the
binomial rank bound certify skipped intervals in an exact threshold
search. The sparse search matches the full cap profiles through depth
eight and gives prefix-query optima `107, 155, 219, 315` at depths nine
through twelve. The verifier decodes every target and allowed flip of
the upper-bound strategy at all twelve depths. The gap between the
universal asymptotic lower bound and the binomial-tree upper bound
remains open.
[Lower bound, tree family, and reproduction](OBSERVER_ONE_LIE.md#a-lower-bound-for-every-tree) · [Threshold certificates](../results/observer_one_lie.json)

## AY. The prefix lower bound strictly exceeds the general-tree constant

Edges between canonical dyadic blocks of the binomial tree join their roots.
Accounting for those roots and for the unused capacity in truthful reply
branches gives a stronger product lower bound on the two batch costs.
In units of the square root of the number of targets, the asymptotic
liminf is at least `827/200` for even depths and `287/(50 sqrt(2))`
for odd depths. Exact rational interval enclosures certify the constants.
The finite bound is checked against every full cost profile through
depth eight and is used in the sparse search through depth twelve. The
binomial-tree leading constants are still open.
[Proof, certificate, and falsification](OBSERVER_BINOMIAL_GAP.md)

## AZ. Hosted Linux checks of the one-walk and layout experiments

The hosted one-walk run reproduces all 18 graph records and the exact
bridge-visit reduction in all 2,966 waves. The Linux resolution ratios
reach the Windows numerical threshold in five of five workloads. The
registered Windows decision stays at three of five. The interleaved
layout run reproduces all 12 graph records at both thread counts and
favors frame in all 96 paired Linux comparisons. Its registered
six-round single-thread prediction holds in three of three words. The
registered strict-favoring Windows prediction holds in two of three.
These timing comparisons describe the two recorded host and build
configurations. The report hashes and artifact ZIP digests tie the
comparisons to the published raw records.
[One-walk observed results](OBSERVER_CPU_PATHS_RESULTS.md#linux-replication)
· [Layout observed results](OBSERVER_CPU_LAYOUT_RESULTS.md#linux-replication)
· [Artifact and archive verification](OBSERVER_CPU_REPLICATION.md)
