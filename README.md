# Local Native Computing

This repository studies how a task's observable meaning can be met by local constraints, constrained materials, local evolution, and stable readout. Its concrete vehicle is Lafont's Interaction Combinators (IC): finite port graphs whose gamma, delta, and epsilon cells interact through six local rewrite rules.

The current research route is **problem specification → generate localization
transforms → verify correctness → compare native costs → accumulate relations
between transforms and structures**. [M7](docs/LOCALIZATION_OPTIMIZATION.md)
implements finite-class exact optimization for Boolean chains of sizes 2 and 3.
The [evidence ledger](docs/CLAIM_LEDGER.md#aa-m7-exact-localization-optimization)
records the exhaustive comparison, schedule costs and replay artifacts.
M1–M6 remain its execution, audit and replay foundation.
[M8](docs/COUNTING_AND_CONCEPTS.md) verifies exact host-side counting on the
same finite class and reconstructs a versioned library of transformation
concepts from M7 FIFO costs. M9–M10 cover transfer experiments, alternative
search orders, and expanded transform spaces. [M11](docs/M11_EXACT_PROOF.md)
provides exact search-domain optima with independently replayable exclusions.
[M12](docs/M12_FULL_DOMAIN.md) extends the `star4` exact-optimum and tie-set
claim to all 16,384 Boolean inputs and measures a `cycle4` extension pilot.
[M13](docs/M13_ORDERED_TEMPLATE.md) checks ordered-IR construction templates.
[M14](docs/M14_CYCLE4.md) provides the full-domain `cycle4` proof workflow.
[M15](docs/M15_NATIVE_DATAFLOW.md) verifies native numeric handoff and
branch cleanup on 54 cases. [M16](docs/M16_END_TO_END.md) reports their
end-to-end comparison with host reconstruction. The [M15 baseline pack](docs/M15_BASELINE.md)
restores the original primitive trace from a clean checkout. The
[M17–M18 campaign](docs/M17_M18_NATIVE_COST.md) profiles that trace and measures
two native changes on the same matrix.
[M19](docs/M19_SINGLE_STAGE_COST.md) measures program supply, native readout,
and stage protocol costs on the 18 single-stage cases.
[M20](docs/M20_COMPILED_FIRST.md) measures the cost of compiling the first
stage in advance on the 54 native dataflow cases.
[M21](docs/M21_INTERNAL_OBSERVER.md) measures which component rules a native
observer can distinguish with passive, fixed, and response-driven probes.
[M22–M25](docs/M22_M25_SCALE_BENCHMARK.md) extends these measurements across
observer depth, reuse volume, and dataflow length with independent replay and
budget-based strategy selection.
[Observer round complexity](docs/OBSERVER_ROUND_COMPLEXITY.md) proves the
exact query cost of the prefix interface at every depth and round budget.
It archives finite checks of the proof and the batch strategy.
[Per-round query caps](docs/OBSERVER_ROUND_QUOTAS.md) give exact feasibility
and worst-case total cost, with a literal solver and a checker for
submitted counterexample strategies.
[One adversarial reply flip](docs/OBSERVER_ONE_LIE.md) gives the exact
second-batch cost for any first batch, a sharp asymptotic lower bound
over general trees, and exact prefix-query optima through depth twelve.
The [binomial-tree bound](docs/OBSERVER_BINOMIAL_GAP.md) improves the
leading lower bound for prefix queries at both depth parities.
[Native batched observation](docs/OBSERVER_NATIVE_RESULTS.md) compiles the
strategy into one primitive interaction net and measures how block order
affects work and live cells under the same query budget.
[Compact addressing](docs/OBSERVER_COMPACT_RESULTS.md) derives exact
changes in initial cells and primitive work and replay-tests the
29-query, three-round observer through depth 10.
[Structured reply predicates](docs/OBSERVER_PREDICATE_RESULTS.md) replace
the per-request table with coordinate tests, prove cell and work bounds,
and replay-test two round budgets at depth 12.
[Native block transfer](docs/OBSERVER_STREAM_RESULTS.md) carries learned
prefix coordinates between rounds in one primitive graph. Its exact cell
count gives a quadratic resource bound for fixed block widths, with
registered tests through depth 24.
[Native batch readiness](docs/OBSERVER_BATCH_RESULTS.md) checks when
every request of a block is simultaneously active and when the next
block becomes enabled. A physical all-reply barrier separates blocks.
[Native observer span](docs/OBSERVER_SPAN_RESULTS.md) compares whole-graph
dependency time and balances the prefix transfer frames without adding
cells to the batch observer.
[Balanced predicate span](docs/OBSERVER_LOGIC_SPAN_RESULTS.md) compares
balanced coordinate frames with a strict Boolean tree, measures complete
normalization through depth 48, and bounds the span for fixed block width.
[Native CPU wave execution](docs/OBSERVER_CPU_WAVE_RESULTS.md) checks
simultaneous gamma/epsilon contraction against Python reference traces
and measures one, two, and four threads on the same predicate graphs.
[Empty-dispatch control](docs/OBSERVER_CPU_DISPATCH_RESULTS.md) measures
the effect of preserving worker round trips while moving path traversal
back to the coordinator.
[Single-traversal splice paths](docs/OBSERVER_CPU_PATHS_RESULTS.md)
derive an exact bridge-visit saving and measure its effect on CPU time.
[Interleaved CPU layout rankings](docs/OBSERVER_CPU_LAYOUT_RESULTS.md)
compare the two predicate layouts at the same round and probe budgets.
[Published Windows and Linux replications](docs/OBSERVER_CPU_REPLICATION.md)
link both hosted runs and reproduce the registered timing comparisons.

The earlier route supplies the underlying obligations:

1. **Observation semantics** — state the information objects, boundary observations, visible and hidden state, allowed environments, and resource bounds.
2. **Local constraints** — derive port, type, capacity, and invariant conditions that materials must satisfy.
3. **Constrained materials** — construct or select IC representations that preserve information during the declared storage stage.
4. **Local evolution** — let only declared local IC interactions execute under the allowed environments and schedules.
5. **Readout and retained structure** — decode boundary results and record reusable components with their contracts and replacement conditions.

[docs/RESEARCH_FRAMEWORK.md](docs/RESEARCH_FRAMEWORK.md) defines this route and maps the existing implementations to it. The repository now includes a complete coherent source-to-IC compiler for the 14-symbol / 15-rule system, complete rule certificates, declared finite typed-context checks, the concrete 81 -> SQ(9) primitive-IC feedback execution, a program-code bridge from the discovered retain/erase gates to the compiler's !Gamma package, and finite safe-activation evidence for prewired program continuations.

These related lines retain separate obligations:

- **Constraint discovery from problem semantics** has a bounded carrier/gate graph-search instance with executable counterexamples and retained-artifact reuse. General derivation from arbitrary task semantics remains open.
- **Compilation of known source rules** has a unified primitive-IC compiler and concrete feedback execution. [Composition arguments](docs/COMPOSITION_LEMMAS.md) now connect local witnesses to finite source reductions under explicit abstract-model hypotheses; implementation evidence and remaining equivalence obligations are recorded separately.
- **Safe program activation** now provides finite FIFO evidence for enabled and disabled whole feedback programs, skip-and-continue transitions, one shared literal !Gamma supply, and prewired continuations. Arbitrary-context equivalence, all-schedule behavior, exhaustive bound coverage, and a cost-benefit claim remain open.
- **Composition and resources** adds bounded typed programs, lifted rule prefixes, alternative native schedules, source-predicted interaction costs, structural readout, and symbolic resource ledgers. See the [contract](docs/COMPOSITION_CONTRACTS.md) and [ledger](docs/CLAIM_LEDGER.md#t-composition-arguments-and-schedule-evidence-e_composition) for the distinction between written arguments and finite tests.
- **Multiple observation contracts** now drive a complete bounded graph search for Boolean functions, copying/erasure, and representation adapters. Selected literal specimens compose into native DAGs and real compiler-code consumers through replayed local witnesses. [The guide](docs/MULTITASK_DISCOVERY.md) separates verified components, concrete rejections, unfinished observations, and finite-prior absence results.
- **Evidence-indexed structure library and native reuse** now provides exact typed/evidence retrieval from the frozen M4 assignments, a raw catalog that retains unsupported capsule assessments, native packet source production with all future tasks prewired, and common-cost comparison of literal, native-fanout, and retained-chain strategies. [The guide](docs/EVIDENCE_INDEXED_STRUCTURE_LIBRARY.md) keeps measured results in the ledger and records finite tradeoffs and evidence boundaries.

The [claim ledger](docs/CLAIM_LEDGER.md) is the sole source for detailed evidence, test sizes, coverage counts, and proof boundaries. Read it before interpreting any result.

[Input size and uniform construction](docs/SIZE_AND_UNIFORMITY.md) separates
fixed descriptions/rules from generated graph size, primitive work, allocation,
peak space, synchronous rounds and readout. Its native tree-copy audit compares
size-generated balanced and comb families; see [ledger X](docs/CLAIM_LEDGER.md#x-size-parametric-construction-and-tree-copy-audit)
for exact finite evidence and limits.

The [Boolean-family follow-up](docs/BOOLEAN_SIZE_FAMILY.md) builds an AND
framework from length alone, plugs supplied values afterward and checks the
native computation. It adds input-dependent work records, whole-output checks,
small exhaustive schedule exploration and preserved cutoff/failure fixtures;
see [ledger Y](docs/CLAIM_LEDGER.md#y-input-bearing-uniform-and-frameworks).

[Evidence input validation](docs/EVIDENCE_INPUTS.md) rejects ambiguous JSON,
graph-schema and port-type aliases, and out-of-fragment Boolean frameworks.
The regression audit and valid-archive compatibility scope are recorded in
[ledger Z](docs/CLAIM_LEDGER.md#z-evidence-input-validation-and-regression-audit).

M6 connects complete tasks through their actual SQ/BR results: native control
enables or skips the next prewired program, and a skipped task restores enable.
The [result-controlled execution guide](docs/RESULT_CONTROLLED_EXECUTION.md)
describes the control packets, archived component supply, local interface
certificates and strict replay. Detailed acceptance evidence remains in
[ledger W](docs/CLAIM_LEDGER.md#w-result-controlled-complete-programs-e_result_controlled).

## Quick start

```sh
python -m pip install -r requirements.txt
bash tests/run_all.sh
```

The scripts are also runnable individually. The test suite uses Python 3.11+ and NetworkX 3.6.1.

## Research map

| Route stage | Current repository evidence |
|---|---|
| Observation semantics and contracts | The framework defines problem inputs, observation boundaries, environments, and resource bounds. |
| Structural representation | `source_ic_structure_encoding.py` stores finite source nets losslessly as primitive IC data. |
| Primitive local mechanisms | The IC verifier and copy/erase demos exercise the six Lafont rules on literal gamma/delta/epsilon graphs. |
| Coherent typed fragment | `ic_unary_operational_fragment.py` operationally refines a restricted typed source fragment. |
| Isolated projections | `ic_typed_entry_rules.py` certifies typed source-entry redexes separately from the coherent fragment. |
| Restricted-consumer components | The comparator provides path readout; difference, pruning, and selector scripts check native behavior under declared interfaces and consumers. |
| Bounded semantic synthesis and reuse | A finite literal-IC graph search refines candidates with counterexamples; native copy products are archived and reconstructed for independent-input consumer checks. |
| Program-code bridge | Frozen discovered gates control the compiler's real !Gamma code, with native copy, retain, decode, and copy-decode consumers. |
| Safe program activation | Suspended bare feedback programs use one shared !Gamma supply; enabled, disabled, and prewired continuation cases are verified as complete labeled graphs and native event sequences. |
| Composition and resources | Local source-rule witnesses lift through explicit contexts; finite typed programs and selected activation sequences have native schedule comparisons and exact symbolic cost records. |
| Multi-task component discovery | A frozen complete syntax ledger is refined by distinct observation contracts; verified specimens compose through typed linear wiring and actual lifted traces. |
| Evidence-indexed structure library and native reuse | Verified M4 assignments are retrieved by exact representations, interface, and evidence scope; literal, native-fanout, and retained-chain executions are compared under complete declared native cost vectors. |
| Full program execution | The unified compiler certifies the full source rule table and executes input 81 to `SQ(9)`; measurements and limits are in [ledger Q](docs/CLAIM_LEDGER.md#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution). |
| Result-controlled continuations | Complete program results generate native controls for subsequent prewired tasks; exact source outputs, status, retained code and handoff events are verified together. See [ledger W](docs/CLAIM_LEDGER.md#w-result-controlled-complete-programs-e_result_controlled). |

## Repository layout

### Research documents and audits

- `docs/RESEARCH_FRAMEWORK.md`: research route, terminology, component contracts, and evidence boundaries.
- `docs/SIZE_AND_UNIFORMITY.md`: size-family generation, uniformity requirements, stage costs, and native tree-copy reproduction.
- `docs/BOOLEAN_SIZE_FAMILY.md`: input-independent AND framework construction, separately encoded values, native execution and exact finite evidence boundaries.
- `docs/EVIDENCE_INPUTS.md`, `ic_evidence_json.py`, `tests/evidence_input_integrity.py`: strict input decoding, graph/port validation and failure-cleanup regressions.
- `docs/CLAIM_LEDGER.md`: executable evidence, conditional results, coverage boundaries, and open goals.
- `docs/COHERENT_IC_COMPILER.md`: unified compiler conventions, trace format, structural readout, and reproduction commands.
- `docs/BOUNDED_IC_INSTANCE.md`: a runnable finite observation-to-IC instance and its exact scope.
- `docs/PROGRAM_CODE_BRIDGE.md`: E_code contract, trace replay, offline artifact reuse, and the M1-M5 research route.
- `docs/SAFE_PROGRAM_ACTIVATION.md`: E_activation contract, prewired continuations, bounded result reader, native readiness events, and replay verification.
- `docs/COMPOSITION_LEMMAS.md`, `docs/COMPOSITION_CONTRACTS.md`: abstract composition arguments, implementation hypotheses, finite typed programs, schedule policies, and resource verification.
- `docs/MULTITASK_DISCOVERY.md`: fixed multi-task search prior, representation/interface contracts, candidate accounting, staged composition witnesses, and native code-consumer replay.
- `docs/EVIDENCE_INDEXED_STRUCTURE_LIBRARY.md`: exact evidence-indexed retrieval, native grant-packet storage, prewired strategies, complete native cost comparison, and M5 boundaries.
- `source_feedback_audit.py`, `source_rule_audit_v3.py`: source-level feedback simulator and rule audit.
- `lafont_sigma_width_audit.py`, `lafont_phi_psi_split.py`, `lafont_15_rules_phi_psi_split.json`: source-level rule decomposition data.
- `lafont_macro_budget_v2.py`: conditional static accounting for one proposed Figure-10 macro expansion.

### IC primitives and structural encoding

- `ic_primitive_port_verifier.py`: literal gamma/delta/epsilon port-graph reducer for the six Lafont rules.
- `ic_gamma_tree_copy_demo.py`, `ic_reduced_package_copy_demo.py`, `ic_tree_erase_demo.py`: primitive IC copy and erase experiments.
- `ic_size_family_audit.py`, `tests/size_family_integrity.py`, `results/size_family_audit.json`: construction/work/space/round accounting, whole-output checks, and reconstructible finite pair records.
- `ic_boolean_size_family.py`, `tests/boolean_size_family_integrity.py`, `results/boolean_size_family.json`: fixed frameworks across input values, native AND folds, small all-schedule explorations and reconstruction checks.
- `source_ic_structure_encoding.py`: lossless source port-net data encoding in primitive gamma/epsilon IC, with native delta copying and epsilon erasure.

### Operational fragments and components

- `ic_unary_operational_fragment.py`: coherent operational IC simulation for the typed source rules `ERA-Z`, `ERA-S`, `DUP-Z`, and `DUP-S`.
- `ic_signed_unary_comparator.py`: complementary unary-chain comparator using primitive IC annihilations.
- `ic_composable_signed_difference.py`: two native IC channels producing rooted unary data at fixed output ports.
- `ic_tagged_unary_case.py`: alternate tagged unary encoding with a one-step local zero/successor discriminator.
- `ic_signed_branch_pruning.py`: comparator-driven branch erasure with explicit interface restrictions.
- `ic_signed_sum_selector.py`: single-output native IC tagged sum with checked downstream consumers.
- `ic_three_way_selector.py`: three-way tagged selector with an equality payload and native consumers.
- `ic_typed_entry_rules.py`: isolated typed certificates for `INIT-Z` and `CMP0-Z`.

### Unified source-to-IC compiler and feedback execution

- `source_ic_coherent_compiler.py`: actual Figure-10-style construction for all 14 symbols and 15 rules.
- `lafont_ic_macro_builder.py`, `ic_package_codec.py`: Lafont macro builders, package encoder, and `!Gamma` decoder.
- `ic_fast_reducer.py`: FIFO-indexed native primitive-IC reducer.
- `ic_coherent_certificates.py`: complete rule certificates with a replayable primitive trace.
- `ic_coherent_contexts.py`: finite typed-context refinement cases.
- `ic_coherent_output_decoder.py`: structural source-graph and output decoder.
- `ic_coherent_feedback.py`: complete compiled feedback execution, trace replay, final-graph verification, and readout.
- `results/coherent_rule_certificates.json.gz`, `results/coherent_rule_certificates.ictrace.gz`, `results/coherent_feedback_81.json.gz`, `results/coherent_feedback_81.final.json.gz`, `results/coherent_feedback_81.ictrace.gz`, `results/coherent_context_cases.json.gz`: stored certificate and execution evidence.

### Bounded discovery and retained artifacts

- `ic_bounded_synthesis.py`: finite carrier/gate port-graph enumeration, semantic screening, counterexamples, and context refinement.
- `ic_bounded_execution.py`: complete small execution graphs over all active-pair choices, with exact isomorphism and explicit cutoffs.
- `ic_research_artifacts.py`: literal graph templates and validated ROOT-component archives.
- `ic_research_pipeline.py`: native production, provenance replay, fresh reconstruction, and independent reuse.
- `ic_program_code_bridge.py`: discovered gates controlling compiler program code, with report and trace verification.
- `ic_program_suspension.py`, `ic_native_result_reader.py`, `ic_safe_program_activation.py`: bare-program suspension, bounded native result reader, prewired activation/continuation sequence, and report/trace verification.
- `results/native_ic_research.json.gz`: complete candidate records and archived artifacts; replay with `python ic_research_pipeline.py --verify-report results/native_ic_research.json.gz`.
- `results/program_code_bridge.json.gz`, `results/program_code_bridge.ictrace.gz`: E_code bridge evidence and replayable primitive trace.
- `results/safe_program_activation.json.gz`, `results/safe_program_activation.ictrace.gz`: M2 activation evidence and replayable primitive trace.
- `ic_typed_programs.py`, `ic_schedule_audit.py`, `ic_composition_examples.py`, `ic_rule_trace_lifting.py`, `ic_composition_certificates.py`: bounded typed syntax, primitive scheduling/resource instrumentation, independent macro examples, contextual witness translation, and M3 evidence replay.
- `results/composition_certificates.json.gz`, `results/composition_certificates.ictrace.gz`: M3 finite composition evidence and primitive trace.
- `ic_component_candidates.py`, `ic_observation_contracts.py`, `ic_multitask_discovery.py`: complete finite component syntax, independent observation contracts, candidate ledgers and native discovery/replay.
- `ic_component_witnesses.py`, `ic_discovered_programs.py`: exact local embeddings, fresh-name witness lifting, and prewired programs built from selected graph specimens.
- `results/multitask_discovery.json.gz`, `results/multitask_discovery.ictrace.gz`: M4 discovery, counterexamples, composition evidence and primitive trace.
- `ic_structure_library.py`, `ic_structure_capsules.py`, `ic_reuse_benchmarks.py`, `ic_structure_reuse.py`: immutable M5 source catalog, native capsule eligibility and encoding, prewired reuse benchmarks, and report/library/trace verification.
- `results/structure_library.json.gz`, `results/structure_reuse.json.gz`, `results/structure_reuse.ictrace.gz`: M5 library, common-cost reuse evidence, and replayable primitive trace.
- `tests/program_code_bridge_integrity.py`: adversarial report/trace/input checks for the bridge.
- `tests/structure_library_integrity.py`: adversarial catalog, source-report/trace, schema, fingerprint, and replay checks.

### Continuous audit

- `.github/workflows/audit.yml`: runs all audits on pushes and pull requests.

## Running individual audits

```sh
python source_rule_audit_v3.py
python tests/evidence_input_integrity.py
python source_feedback_audit.py
python ic_primitive_port_verifier.py
python ic_gamma_tree_copy_demo.py
python tests/size_family_integrity.py
python -m tests.legacy_family_archive tree
python tests/boolean_size_family_integrity.py
python -m tests.legacy_family_archive boolean
python ic_reduced_package_copy_demo.py
python ic_tree_erase_demo.py
python source_ic_structure_encoding.py
python ic_unary_operational_fragment.py
python ic_signed_unary_comparator.py
python ic_composable_signed_difference.py
python ic_tagged_unary_case.py
python ic_signed_branch_pruning.py
python ic_signed_sum_selector.py
python ic_three_way_selector.py
python ic_typed_entry_rules.py
python ic_bounded_execution.py
python ic_research_artifacts.py
python ic_research_pipeline.py
python ic_program_code_bridge.py --verify-report results/program_code_bridge.json.gz --trace results/program_code_bridge.ictrace.gz
python tests/safe_program_activation_integrity.py
python ic_safe_program_activation.py --verify-report results/safe_program_activation.json.gz --trace results/safe_program_activation.ictrace.gz
python tests/typed_programs_integrity.py
python tests/schedule_audit_integrity.py
python tests/composition_evidence_integrity.py
python ic_composition_certificates.py --verify-report results/composition_certificates.json.gz --trace results/composition_certificates.ictrace.gz
python tests/component_candidates_integrity.py
python tests/observation_contracts_integrity.py
python tests/discovered_programs_integrity.py
python tests/component_witnesses_integrity.py
python tests/multitask_discovery_integrity.py
python ic_multitask_discovery.py --verify-report results/multitask_discovery.json.gz --trace results/multitask_discovery.ictrace.gz
python tests/structure_library_integrity.py
python tests/structure_capsules_integrity.py
python tests/reuse_benchmarks_integrity.py
python tests/structure_reuse_integrity.py
python ic_structure_reuse.py --report results/structure_reuse.json.gz --library results/structure_library.json.gz --trace results/structure_reuse.ictrace.gz
python ic_structure_reuse.py --verify-report results/structure_reuse.json.gz --library results/structure_library.json.gz --trace results/structure_reuse.ictrace.gz
python tests/native_control_packets_integrity.py
python tests/result_controlled_library_integrity.py
python tests/result_controlled_evidence_integrity.py
python tests/result_controlled_composition_integrity.py
python tests/result_controlled_execution_integrity.py
python tests/result_controlled_parallel_integrity.py
python tests/result_controlled_trace_integrity.py
python ic_result_controlled_execution.py --report results/result_controlled_execution.json.gz --library results/structure_library.json.gz --trace results/result_controlled_execution.ictrace.gz
python ic_result_controlled_execution.py --verify-report results/result_controlled_execution.json.gz --library results/structure_library.json.gz --trace results/result_controlled_execution.ictrace.gz
python lafont_ic_macro_builder.py
python ic_package_codec.py
python ic_coherent_output_decoder.py
python ic_fast_reducer.py
python tests/coherent_artifact_integrity.py
python ic_coherent_certificates.py --verify-report results/coherent_rule_certificates.json.gz --trace results/coherent_rule_certificates.ictrace.gz
python ic_coherent_contexts.py
python ic_coherent_feedback.py --verify-report results/coherent_feedback_81.json.gz --replay-trace results/coherent_feedback_81.ictrace.gz --verify-final results/coherent_feedback_81.final.json.gz
python lafont_sigma_width_audit.py
python lafont_phi_psi_split.py
python lafont_macro_budget_v2.py
```

## Budget correction

The earlier `ic_feedback_audit_bundle.zip` figures are obsolete. Its accounting used the source interaction interface width for the `T_sigma` macro, while the supplied noncanonical Figure-6 split applies sigma only to cross-half wiring strands. The corrected conditional budget is recorded in [claim ledger §D](docs/CLAIM_LEDGER.md#d-conditional-macro-budget). Actual generated graphs now confirm the same convention and inventories; measured rule certificates and the concrete feedback run are recorded in [claim ledger §Q](docs/CLAIM_LEDGER.md#q-coherent-14-symbol-compiler-and-81--sq9-feedback-execution).

## Remaining gaps

1. Strengthen the conditional forward-simulation arguments into broader contextual-equivalence results and implementation-conformance proofs.
2. Extend the declared finite program grammar and schedule comparisons while preserving their evidence boundaries.
3. Extend bounded multi-contract component discovery to broader task semantics and representations without inferring general synthesis from its finite prior.
4. Study synthesis from polynomial-term structure and the three-cycle or complex-structure claim.
5. Keep physical-inventory, optimality, and arbitrary-context claims separate from symbolic allocation and measured concrete runs.
6. Extend safe activation beyond its finite validated case list and representation bounds, and study structure reuse across continuous tasks without collapsing the E_code boundary into full-program semantics.
7. Extend the delivered, evidence-scoped structure library beyond its frozen sources and finite schedules without turning no measured benefit into a universal failure result; reuse may have no net benefit under the current contract.
8. Extend the M17–M18 cost analysis to broader representations, discovery workflows, and complete computation contracts. The frozen matrix establishes the measured effects of direct first-stage assembly and prewired code distribution.

## Source

Yves Lafont, *Interaction Combinators*, Information and Computation 137 (1997), 69-101, DOI: 10.1006/inco.1997.2643. Relevant figures: 2, 4-10.
