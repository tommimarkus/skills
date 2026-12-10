# Audit Rules And Common Mistakes

**When this runs:** read before finalizing audit findings. `SKILL.md` keeps
the short working set; this file carries the cross-rubric rules and common
auditor mistakes that prevent noisy or misrouted reviews.

## Rules Common To All Rubrics

- **Assume the code under test may be wrong.** Never use observed SUT output as
  ground truth for an expected value.
- **Test through public API and observable behavior.** Do not flag missing
  tests for private methods, framework code, or pure delegation glue.
- **Extensions augment, never override.** A carve-out suppresses a core smell
  only for the exact pattern it describes.
- **Respect extension `Applies to:` tags.** Only cite an extension smell when
  the selected rubric matches the tag; absent tags default to unit for
  backwards compatibility.
- **Be honest about static limits.** Git history, coverage, mutation, flake
  history, spec links, and contract pacts can change verdicts; name the limit
  instead of fabricating certainty.
- **Run mutation testing only when authorized, in deep mode, and applicable.**
  Tool installation alone does not grant authority. Use the extension's
  detection command first. If unavailable, unsupported, or failed,
  report state B/C and continue with static findings.
- **Mutation augments static audit.** A surviving mutant in a file rated strong
  by static audit is a reconciliation finding, not an automatic verdict
  downgrade.
- **Run SUT surface enumeration only in deep mode.** Gap detection is
  suite-level and noisy for single-file or PR-diff audits.
- **Gap findings are probable until verified.** Static-only gaps must carry
  confidence and a next verification step. Never convert a probable gap into an
  implementation-only work item; use mutation evidence or manual review before
  treating it as confirmed.
- **Judge synchronization by its order, not its timeout.** A bounded wait is
  valid only at the level testing-core assigns it; ask whether the subject
  offered a completion handle or notification before accepting a poll.
- **Treat the host as an input.** Machine settings, host tools, and
  skip-when-missing guards are hidden inputs until a test or lane fixes them;
  same-machine reruns cannot clear them.
- **One finding per test, under one rubric.** Cite all matched smells, but make
  the verdict reflect the dominant failure.
- **Reward positive signals explicitly.** A useful audit names what is working.
- **Stay read-only during audits.** Do not modify tests or production code
  unless the user explicitly asks for fixes.
- **Disclose independence.** If this session authored the tests under audit,
  report `self-review` and prefer a separate pass; else `independent`.
  (audit-craft.md §2)
- **Ground materiality; never guess it.** Risk tier comes from observable
  signals or an explicit declaration (materiality.md). Ungroundable → `unknown`.

## Unit-Specific Rules

- Mock invocation is a last resort. Flag mocks of same-layer code; do not flag
  process-boundary mocks unless an extension says otherwise.
- A test without a stateable requirement is characterization regardless of how
  polished it looks.
- Labeled characterization under `characterization/`, `legacy/`, or `golden/`,
  or with a clear characterization or scaffold name or comment, is not a
  characterization smell.

## Integration-Specific Rules

- Apply the integration-lane directives from
  [integration-testing.md §10 Directive principles](../../../../docs/quality-reference/integration-testing.md#10-directive-principles);
  that rubric is loaded for every integration-lane audit (SKILL.md Load Map).
  If the integration rubric is not loaded yet, load it before judging
  integration tests — do not re-derive the directives from this file.

## E2E-Specific Rules

- Every E2E test must state both its user outcome and why no cheaper lane can
  prove it.
- Default to no. Promote coverage to E2E only when the browser/user-agent seam
  is necessary.
- Name tests as user stories, not UI steps.
- Use accessible-name locators; implementation selectors are characterization
  in disguise.
- Use condition-based waits only.
- Each test owns its own browser context and session state.
- DOM snapshots and pixel baselines are valid only with a review gate, owner,
  and drift process.
- Performance budgets cite Web Vitals, RUM baselines, or team SLOs.
- Accessibility audits cite a WCAG conformance level and justify suppressions.
- Browser-security E2E tests exercise browser enforcement, not just response
  headers.
- Failure-only traces, screenshots, DOM snapshots, and console logs are
  diagnostics, not assertions.

## Common Auditor Mistakes

- Applying the unit rubric to a real host/server/container/emulator test.
- Applying the integration rubric to a direct-construction unit test.
- Applying the integration rubric to browser-driven tests.
- Applying the E2E rubric to HTTP/API contract tests that do not use a browser.
- Treating E2E security header checks as browser-security proof when they
  assert only server response values.
- Flagging heavy setup as a unit smell when the test was correctly routed to
  integration or E2E.
- Flagging failure diagnostics as snapshot assertions.
- Treating grep-based probable gaps as confirmed gaps. Public methods can be
  covered indirectly, interface methods can be exercised through
  implementations, and public-by-access methods can be private-by-intent.
- Running surface enumeration or mutation testing in quick mode.
- Running mutation testing against E2E targets.
- Flagging snapshots whose output is the published contract, such as RFC test
  vectors or schema-backed API responses.
- Treating `verify(mock...)` as a smell when the verified call is the published
  behavior, such as an outbound message, audit event, or process-boundary call.
- Calling a boundary-value assertion tautological just because it duplicates a
  simple case.
- Demanding intent for explicitly labeled characterization.
- Scoring quality from coverage alone.
- Accepting a bounded poll without checking for a completion handle or
  notification, or flagging a poll of out-of-process state that offers none.
- Accepting a sleep as harmless because it widens a race rather than waits.
- Counting skip-when-missing tests as covered, or flagging a declared tool
  dependency whose lane installs it and fails when it is missing.
- Treating two passing runs on the same machine as evidence against locale,
  timezone, or host-tool dependence.
- Fabricating certainty about expected-value correctness when provenance is
  unknown.
- Stacking findings instead of reporting the one finding that matters.
- Treating a high mutation score as proof that tests are specification tests.
- Running mutation tooling without the extension's detection command first.
- Treating mutation failure as audit failure.
- Guessing a risk tier from vibes instead of a cited signal.
- Letting test-quality severity, not subject risk, set worklist priority.
