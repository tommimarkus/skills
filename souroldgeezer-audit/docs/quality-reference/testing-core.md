# Test Quality — Shared Core

Shared discipline and shared sources for the three lane rubrics
([unit-testing.md](unit-testing.md), [integration-testing.md](integration-testing.md),
[e2e-testing.md](e2e-testing.md)). Lane rubrics cite this file; per-lane
adaptations stay in the lane rubric.

## Shared discipline

- **Scope statement common to all three rubrics.** These documents do not
  analyze any specific codebase; they state principles, smells, and rubrics.
- **Trustworthy, readable, maintainable** — Osherove's three pillars; the
  canonical definition lives in [unit-testing.md §2.6](unit-testing.md). A test
  failing these pillars removes coverage without visible cost. Each lane rubric
  keeps only its lane-specific consequence sentence (integration §2.8, e2e §2.8).

## Synchronization and execution cost

Prefer synchronization in this order:

1. **Deterministic completion.** Await the returned handle or future, join the
   worker, drain a controlled scheduler, advance an injected clock, or use a
   synchronous double. The test then never waits on wall time.
2. **Notification.** Wait on an event, callback, readiness line, or message
   the subject publishes when the state is reached.
3. **Bounded polling.** Poll only state that is out of process and publishes no
   notification, such as an external service's readiness. Take the interval
   and timeout from a project constant and report the last observed state on
   failure.

The timeout bounds failure only; success comes from the observed state. Readiness
polling and auto-retrying assertions are valid at level 3 when they observe the
actual required state, so do not flag them merely for using a timeout, including
in setup. Polling skips the order when the subject offers a completion handle or
notification, or when the polled state is in process; it is slower than the
signal it replaces and its timeout is a guess about load. Concurrency tests
force the interleaving under test with barriers, latches, or a controlled
scheduler. A sleep that widens a race window makes the test pass or fail by
timing. Fixed sleeps, success based only on elapsed time, and retries that repeat
failed operations until an error disappears conceal missing synchronization or
failure; those remain findings. Distinguish a contractually retrying SUT from a
test that masks its failure.

Evaluate parameterized and generated tests by the distinct obligations they
protect and their actual execution cost, not test-function count. Equal expected
values can exercise different contract partitions or failure modes. For generated
tests, include evaluations, filtering, shrinking, and actual fixture/reset
lifetimes when judging cost; generator syntax alone establishes neither coverage
nor superiority over examples. Use project evidence and budgets rather than
inventing limits or requiring new instrumentation.

## Hermetic environment

A test's outcome must not depend on the machine that runs it. This extends
hermeticity, which the lane rubrics define for data and network, to the runner
itself.

- **Machine settings.** Locale and culture, timezone, encoding, line endings,
  path separators, and message language. When the behavior depends on one, the
  test sets it explicitly, preferably in process, and checks that a setting
  made through the environment took effect, because missing locale data falls
  back silently. Machine-facing output must be the same under every setting;
  for human-facing output the setting is a test input. A test is
  machine-dependent when the subject formats, parses, compares, or reads time
  under an ambient setting the test never fixes; it passes on the author's
  machine and fails elsewhere.
- **Host tools.** Binaries resolved from `PATH`, their versions, and user-level
  configuration such as a home-directory config file. A tool the subject
  declares as a runtime dependency is legitimate in the lane that provisions it
  at a declared version and fails, not skips, when it is missing. A tool the
  test uses only for convenience, such as a host binary computing an expected
  value or doing work the language does in process, is a hidden input.
- **Skip when missing.** A test that skips because a tool or setting is absent
  has lost its coverage, not passed. That is acceptable only when some lane is
  guaranteed to run it, and that lane fails instead of skipping. A test that
  is skipped in every lane observed protects nothing.

A rerun on the same machine cannot expose these dependencies; only a changed
setting, a reduced `PATH`, or a different host can.

## Pinned expectations and re-pin review

Assess individual assertions, including mixed assertions in one test; filenames,
hash equality, snapshot syntax, repeated failures, or re-pin history alone do
not establish coupling. Before recommending an update, identify the protected
contract and expectation source: an accepted requirement, compatibility promise,
reviewed source/artifact, or justified baseline. Inspect the underlying source
and behavioral delta rather than accepting regenerated output.

- **Implementation regression:** preserve the expectation; recommend fixing the
  implementation.
- **Intentional contract change:** update the obsolete expectation with the
  contract rationale under the project's behavioral-change discipline.
- **Legitimate artifact-identity change:** after reviewing the changed artifact
  and provenance, update its identity expectation while retaining semantic and
  compatibility checks. Computing a digest of reviewed bytes establishes
  identity, not semantic correctness.
- **Incidental coupling:** recommend an assertion at the intended seam without
  silently discarding distinct regression protection.

Preserve justified exact hashes, wording, canonicalization, byte stability, and
replay checks. Missing contract or expectation provenance is an evidence limit,
not permission to re-pin or proof that an assertion is disposable. Apply these
rules before snapshot smells or structure-coupled history; retain existing
supersession and `verify-then-retire` gates for lost coverage.

For authorized remediation, use focused diagnosis and convergence, then affected
component checks using the consumer's documented dependency map when available,
then required acceptance gates at project cadence. Avoid repeated broad acceptance
attempts while focused failures remain unresolved; never waive required gates.
This is advice about execution scope, not authority for an audit to edit tests
or run a suite in Quick mode. Ordinary change rationale suffices: no new pin
registry, mandatory paperwork, or mutation run on every change.

## Local confirmation and task authority

Apply existing task authority to cheap, known-safe local confirmations,
including a bounded rerun needed to resolve a finding. Check the command,
target, known runtime, isolation, and side effects; installed tooling or a
short estimate alone does not establish safety. Explicit **no reruns**, **use
existing results only**, read-only-without-execution, and authorized-count or
scope limits are binding. Do not ask again for an already authorized action.
Ask before unknown, materially costly, browser, external-service, mutation,
or otherwise state-changing work that existing authority does not cover.
When execution is excluded or unsafe, continue from available evidence and
state the limit. Confirmation does not authorize edits, expand audit coverage,
or turn a bounded inspection into a suite-level verdict.

## Shared sources

These source entries appear in more than one lane rubric. The integration and
E2E rubrics cite this section and keep only their lane-specific annotation
lines.

### Google Testing
- Winters, Manshreck, Wright — *Software Engineering at Google*, ch. 11
  ("Testing Overview") — the small / medium / large test sizing taxonomy.
- [Just Say No to More End-to-End Tests](https://testing.googleblog.com/2015/04/just-say-no-to-more-end-to-end-tests.html)
- [Hermetic Servers](https://testing.googleblog.com/2012/10/hermetic-servers.html)

### Determinism and hermeticity
- Martin Fowler — [Eradicating Non-Determinism in Tests](https://martinfowler.com/articles/nonDeterminism.html) — ranks callbacks above bounded polling and both above fixed sleeps; wrap the clock.
- Bazel — [Hermeticity](https://bazel.build/basics/hermeticity) — host binaries and leaked environment as hidden inputs; pinned, declared tools.
