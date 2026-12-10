# Test Quality Audit Golden Corpus

This corpus realizes the self-measurement principle in
[audit-craft.md §8](../../../../docs/audit-reference/audit-craft.md).

This directory contains versioned seed cases for empirical `test-quality-audit`
accuracy checks. Run the procedure in
[../procedures/golden-corpus-evals.md](../procedures/golden-corpus-evals.md)
after changing rubric wording, dispatch, output contracts, smell catalogs, or
extensions.

The corpus must cover each high-risk rubric family that the skill changes. For
edge/gap/auth work, keep at least one positive and one negative case for:
contract-derived boundary coverage, too-narrow happy scenarios, weak SUT
references, auth/session matrix gaps, and static/delegated gap dismissals.
For suite-health work, cover healthy growth and managed lanes, costly
cross-layer overlap, failed current runs, missing history, unreadable result
formats, monolithic every-change execution, broad unbudgeted cost, ownership,
selective-execution safety, quarantine ownership, count-only neutrality, and
retirement evidence. A recovery-program case covers an hour-long mixed lane
expecting a propose-only program with a lane split, a measured-baseline
ratchet, and slow-tail-first `move down` items. Lifecycle cases cover a measured repeated immutable setup
budget breach, static repetition with incomplete attribution, safe
amortization, cheap isolated repetition with distinct assertions, and
success-only cleanup.

Environment and synchronization cases cover machine-dependent results,
assertions that may never run, waiting instead of completing, race-widening
sleeps, host tools, catch-all error assertions, polling despite a completion
signal, browser locale, and tests skipped in every lane. Each such code has a
case that expects it and a counterpart that must not raise it, such as a
bounded readiness poll on a container with no notification or a declared tool
in a lane that installs it and fails when it is missing. Two cases cover
judgments a live audit got wrong: a poll for an effect the subject finished
before its reply, and a skip guard for a tool listed only in contributor docs.

Every row is an original synthetic example written for this corpus; none
reproduces third-party code or text.

Add minimal original examples with expected routing, smells, positives,
boundary evidence, coverage strength, verdict, severity, and action;
optionally risk tier and worklist priority.
Suite-health cases may additionally declare `expected_suite_health_smells`,
`expected_suite_health_positives`, current/trend evidence-state fields, and
forbidden actions. Lifecycle cases additionally declare
`expected_cost_attribution` and `expected_lifecycle_safety`. Deep cases should
make the five-dimension disposition and
deterministic verdict derivation inspectable without changing Quick cases.

Testing-guidance alignment cases distinguish equal-output contract partitions
from repeated identical rows, bounded readiness from retries hiding failures,
focused browser journeys from missing browser-specific negative outcomes, scoped
local performance budgets from production overclaims, and meaningful generated
invariants from property syntax with a tautological oracle. Lifecycle case 55
explicitly rejects treating cheap isolated repetition as a fixture-sharing smell.
