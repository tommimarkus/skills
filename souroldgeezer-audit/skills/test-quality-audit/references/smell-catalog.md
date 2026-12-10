# Smell Catalog (core, framework-neutral)

Compact reference for cite-by-code usage in audit reports. Codes align 1:1 with [unit-testing.md §5](../../../docs/quality-reference/unit-testing.md) (unit rubric), [integration-testing.md §5](../../../docs/quality-reference/integration-testing.md) (integration rubric), and [e2e-testing.md §5](../../../docs/quality-reference/e2e-testing.md) (E2E rubric). The reference docs are the source of truth — this file exists so audit findings can cite codes like `HC-2`, `LC-3`, `I-HC-A4`, `I-LC-2`, `E-HC-F3`, `E-POS-5` instead of restating each smell.

Framework-specific smells are namespaced in their extension file (e.g. `dotnet.HC-1`). Each extension smell may declare an `Applies to:` field of `unit`, `integration`, `e2e`, or any combination; absent tag defaults to `unit` for backwards compatibility.

## Suite health (Deep mode only)

These cross-rubric codes assess the portfolio rather than one test. Test-count
growth alone is not a smell. Test count, test-to-code ratio, layer percentages,
and “never failed” history are context until tied to requirements, risk,
runtime, reliability, or effectiveness evidence.

### High-confidence smells (`SH-HC-*`)

`SH-HC-1` — A feedback lane breaches a project-declared runtime or cost budget on comparable current-run evidence.
`SH-HC-2` — A costly higher-layer test duplicates a contract already proved at a cheaper layer without a distinct higher-layer outcome or risk.
`SH-HC-3` — Selective execution can omit affected tests and has neither validated selection evidence nor a periodic full-suite safety net.
`SH-HC-4` — Quarantines, retries, skips, or flaky-test suppressions lack an owner, reason, exit criterion, or bounded review cadence.
`SH-HC-5` — Retirement policy treats coverage overlap, test count, test-to-code ratio, or “never failed” history as sufficient deletion evidence.
`SH-HC-6` — The configured current run fails, errors, or exits nonzero.
`SH-HC-7` — Measured lifecycle evidence attributes a declared-budget breach to unnecessarily repeated initialization or teardown of an immutable or safely resettable resource.
`SH-HC-8` — A test is skipped in every lane observed, because a tool or setting it needs is missing, and no lane is guaranteed to run it; evidence covers every lane that runs the suite.

### Low-confidence smells (`SH-LC-*`)

`SH-LC-1` — Sustained suite growth has no visible mapping to changed requirements or SUT risk; ask for context before judging waste.
`SH-LC-2` — Runtime is concentrated in a slow tail, but no project budget is breached or comparable regression is established.
`SH-LC-3` — An expensive feedback lane has no visible owner or execution cadence; ownership may exist outside inspected evidence.
`SH-LC-4` — Observed cost is material to the intended cadence but lacks a project-declared budget or comparable baseline; identify whether cost is tail-concentrated or broadly distributed.
`SH-LC-5` — The routine change path is one mixed full-suite lane with no faster lane or deliberately lower cadence.
`SH-LC-6` — No visible portfolio owner, overlap/gardening review, or retirement cadence.
`SH-LC-7` — Static lifecycle evidence suggests repeated expensive setup, but timing, baseline, budget, or safe-sharing evidence is incomplete.
`SH-LC-8` — Tests skip conditionally on a missing tool or setting, and whether some lane is guaranteed to run them, failing instead of skipping, is not visible in the inspected evidence.

### Positive signals (`SH-POS-*`)

`SH-POS-1` — Tiered feedback lanes have named purpose, cadence, ownership, and project-declared budgets.
`SH-POS-2` — Suite growth maps to requirements or risk while runtime and effectiveness-per-cost stay stable or improve.
`SH-POS-3` — Selective execution is validated against affected-test evidence and backed by periodic full-suite runs.
`SH-POS-4` — Quarantine has owned exits, and the portfolio receives frequent bounded maintenance rather than rare large cleanup campaigns.
`SH-POS-5` — Fast, full, and expensive lanes have distinct purposes and deliberate cadences.
`SH-POS-6` — Expensive immutable or safely resettable infrastructure is safely amortized while mutable data, users, sessions, and browser contexts remain per-test with failure-safe cleanup.

Retirement requires a distinct-contract review plus mutation, failure-attribution,
or controlled-removal evidence. Coverage-only similarity can produce false
positives, so it supports a `verify-then-retire` candidate, never deletion by
itself; a `structure-coupled` record is weighed per
[deep-mode-output-format.md](procedures/deep-mode-output-format.md). Frequent
bounded gardening is a qualitative maintenance practice; the supporting
empirical evidence concerns visual GUI suites and is not a universal numeric
cadence.

## Unit rubric

Applies when `SKILL.md` step 0b selects the unit rubric. Cite as `HC-N`, `LC-N`, `POS-N`.

### High-confidence smells (HC-*)

`HC-1` — No assertions; body calls SUT but asserts nothing (or only "no exception thrown").
`HC-2` — Tautological assertion; expected value is computed by duplicating SUT logic in the test.
`HC-3` — Pasted-literal assertion; oddly specific expected value with no spec, fixture, or comment provenance.
`HC-4` — Logic in the test; `if`, `for`, `while`, try/catch with conditional assertion.
`HC-5` — Mock-return-then-mock-called-with; test sets up a mock to return X then asserts the mock was called with Y derived from X.
`HC-6` — Over-specified interaction assertions; `verify(..., times(N))` where count/args reflect loop structure, not observable outcome.
`HC-7` — Name describes HOW, not WHAT; e.g. `Calls_Repository_Save_With_Entity` vs `Persists_Order_When_Checkout_Succeeds`.
`HC-8` — Test depends on execution order; static mutable state, shared fixtures without reset, alphabetical ordering reliance.
`HC-9` — Disabled or stubbed-out assertions; `assertTrue(true)`, commented-out asserts, `skip()` with no linked issue.
`HC-10` — Snapshot tests pinning unspecified output; `toMatchSnapshot()` on rendered output with no accompanying spec.
`HC-11` — Mocks of clock/fs/network returning hardcoded "real" values; signals the test was calibrated against a specific run.
`HC-12` — Result depends on the machine; the SUT formats, parses, compares, or reads time under the runner's locale, timezone, encoding, line endings, path separators, or message language, which the test never sets.
`HC-13` — Assertions that may never run; unawaited async work, an assertion in a callback never proved invoked, a loop over a possibly empty collection, or an assertion after the expected throw. Dominant over `HC-4` when the loop's risk is running zero times.
`HC-14` — Waiting instead of completing; polls, waits with a timeout, or sleeps for in-process work that offers a completion handle, join, controllable scheduler, or injectable clock, or sleeps to widen a race window instead of forcing the interleaving.
`HC-15` — Host tool in a unit test; runs a host binary to compute an expected value or do work the SUT does in process.

### Low-confidence smells (LC-*)

`LC-1` — Heavy mocking of same-layer code; mocking classes owned by the same module as the SUT.
`LC-2` — Assertions only on structural shape; `hasProperty('id')` without asserting what the id should be.
`LC-3` — Fixture passed through unchanged and asserted equal to the fixture; possible valid identity, possible tautology.
`LC-4` — One test per public method, all named `MethodName_Works`; ceremony over behavior thinking.
`LC-5` — Dates, GUIDs, or random values in the expected position; usually masks non-determinism.
`LC-6` — Zero negative tests for a function with documented error modes.
`LC-7` — Excessive setup (>20 lines) for a single assertion; either too-many-dependencies SUT or test reconstructs production state instead of isolating behavior.
`LC-8` — Parameterized cases lack distinct obligations or failure modes after contract-partition review; equal expected values alone are not redundancy.
`LC-9` — Skipped / ignored / quarantined test with no linked justification (`Skip=""`, `[Ignore]` with no reason, or reason string containing no issue number, URL, or ticket reference). A quarantine without an exit criterion becomes the permanent home for the flake.
`LC-10` — Non-trivial assertion with no failure message; a complex or non-obvious expected value asserted without a `Because(...)` reason, xUnit message argument, or inline comment tying the expectation to a requirement. On failure, the message tells a future debugger nothing.
`LC-11` — Parameterized test missing contract-derived boundary values. A `[Theory]` / `[TestCase]` / `it.each` exercises a finite set of numeric, string, collection, parser, validation, state, or time-window inputs while visible partitions or constraints have uncovered boundary coverage items. Generic sentinels (`0`, `1`, `-1`, `null`, empty, max) count only when they are actual boundaries for the visible contract; otherwise record `sentinel-only` or `partial-boundary`.
`LC-12` — Positive or interior-only test with no sibling negative / partition test. A test named `..._Returns_...` / `..._Succeeds` / `..._Persists` on a method that has at least one documented or inferable failure mode (throws, returns error, returns null / `Result.Fail`, validates input), and no sibling test on the same behavior whose name or assertions cover `..._Throws_...` / `..._Fails_...` / `..._Rejects_...` / `..._Returns_Error_...` / `..._Validates_...`. The test covers only the happy path or only the interior of a valid partition.
`LC-13` — Catch-all error assertion; expects any exception or error where the contract names a specific one, so an unrelated failure satisfies it.

### Positive signals (POS-*)

`POS-1` — Test name reads as a requirement sentence.
`POS-2` — Expected value has an external source (spec, RFC vector, sample file, domain invariant, linked ticket).
`POS-3` — Assertions on return value or published side effect (not on internal mock invocations).
`POS-4` — Parameterized tests covering distinct contract-derived boundaries / equivalence classes, including equal expected values for different obligations. Boundary rows must map to a stated or inferable domain partition; arbitrary sentinel rows do not earn this signal by themselves.
`POS-5` — Separate tests for happy path and each distinct sad path.
`POS-6` — Comments citing a requirement, spec, or invariant on non-obvious expected values.
`POS-7` — Test expresses an invariant (round-trip, idempotency, commutativity, associativity, bounds).
`POS-8` — Meaningful failure message on a non-trivial assertion; FluentAssertions `.Because(...)` or xUnit/NUnit message argument explains *what should be true and why*, not just that the assertion is present.
`POS-9` — Property-based test with a named invariant, suitable generators, and explicit contract-boundary examples where relevant. Tool syntax alone is not positive evidence; generated tests do not override other findings or automatically replace examples. Assess actual evaluation and fixture/reset cost under testing-core.

### Gap codes (deep mode only)

Emitted by the deep-mode workflow's SUT surface enumeration step; see
[procedures/sut-surface-enumeration.md](procedures/sut-surface-enumeration.md).
Unlike `HC-*` / `LC-*` / `POS-*` which rate tests that exist, gap codes name
tests that *don't* exist — probable misses found by grep cross-reference from
the SUT to the test project. Each entry in the gap report is a probable gap, not
a confirmed one; extensions own the grep patterns and confidence level.

`Gap-API` — public type or method in the SUT lacks strong test coverage. *Confidence: medium* — may be covered indirectly via a caller; weak identifier-only references do not suppress the gap without an observable oracle.
`Gap-Route` — HTTP route, function handler, or message-queue handler lacks strong coverage for its route template / queue name / topic. *Confidence: high* — routes are registered by string identity; status-only happy-path references are `referenced-weak`.
`Gap-Migration` — database migration class lacks strong upgrade or migration-path coverage. *Confidence: high*.
`Gap-Throw` — exception throw site lacks a test that both reaches the behavior and asserts the published error contract. *Confidence: medium* — may be covered by a generic error-path test, but identifier-only references are weak evidence.
`Gap-Validate` — validation attribute (e.g. `[Required]`, `[StringLength]`) or schema rule on an input type lacks a test that sends a bad value for that field and asserts the validation contract. *Confidence: high* on serialization-layer input types.
`Gap-AuthZ` — protected endpoint has one or more uncovered cells in the auth / authorization / session matrix (minimum: anonymous / token-expired / token-tampered / insufficient-scope / sufficient-scope / cross-user; scheme-specific cells may include wrong issuer, wrong audience, wrong token type, not-before, revoked token, logout-invalidated, timeout, session rotation, fixation, CSRF). Emitted by deep-mode step 2.6. *Confidence: high* — auth cells require explicit test setup, so indirect coverage is rare.
`Gap-MigUpgrade` — database migration class has no test that arranges non-empty seed data before invoking the migration. An empty-database test (`I-HC-A7`) does not count. Emitted by deep-mode step 2.7. *Confidence: high* for repos with an expand-only migration rule.

## Integration rubric

Applies when `SKILL.md` step 0b selects the integration rubric. Codes are prefixed `I-` to distinguish from unit-rubric codes above. Sub-lane A is in-process; sub-lane B is out-of-process contract. See [integration-testing.md §5](../../../docs/quality-reference/integration-testing.md) for the full rationale.

### High-confidence smells, sub-lane A / in-process (I-HC-A*)

`I-HC-A1` — Every dependency mocked; no real seam exercised. Belongs in the unit lane.
`I-HC-A2` — Shared seed data mutated across tests; cross-test pollution by construction.
`I-HC-A3` — Test depends on migration ordering without declaring it.
`I-HC-A4` — Shared container with no per-test data scoping; first test's writes are the second test's preconditions.
`I-HC-A5` — Fixed sleeps, elapsed-time success conditions, retries concealing failed operations, or sleeps widening a race window; a bounded state wait is valid only for out-of-process state with no notification.
`I-HC-A6` — Test asserts on log text that is not a published audit event.
`I-HC-A7` — Migration test runs against an empty database and asserts nothing about row state.
`I-HC-A8` — Snapshot of a full entity graph with no schema source; characterization at the integration layer.
`I-HC-A9` — Test writes data and never cleans up, or only cleans up on the happy path.
`I-HC-A10` — Incidental coverage; test sweeps a large amount of code into execution but the only assertion is "no exception thrown."
`I-HC-A11` — Fragile setup; arrange block depends on state it cannot guarantee (retries concealing failed operations, seed data it did not create, live third-party boundary without a stub, shared mutating factory). Bounded setup readiness waits are valid synchronization.
`I-HC-A12` — Result depends on the machine; locale, timezone, encoding, line endings, path separators, or message language left to the runner.
`I-HC-A13` — Assertions that may never run; a handler never proved to fire, a loop over results that can be empty, or unawaited async work.
`I-HC-A14` — Undeclared or unprovisioned host tool; a `PATH` binary the SUT does not declare or no lane installs at a declared version, or a skip-when-missing that no lane is guaranteed to run; contributor docs are not a lane, and a skip guard is never a positive.

### High-confidence smells, sub-lane B / out-of-process contract (I-HC-B*)

`I-HC-B1` — Assertion on an implementation-detail response field with no spec reference.
`I-HC-B2` — Test hits a test-only endpoint that does not exist in production.
`I-HC-B3` — Snapshot of a full response body with no OpenAPI / JSON Schema / Protobuf source.
`I-HC-B4` — Hardcoded port, container name, hostname, or environment URL.
`I-HC-B5` — A transport double replaces the deployed subject or adapter/seam the test claims to prove; controlled external dependencies remain allowed when the real subject and claimed seam are exercised.
`I-HC-B6` — A transport double bypasses the retry behavior under test; a declared downstream double is allowed when requests still pass through the real retrying subject and its retry contract is asserted.
`I-HC-B7` — Auth test with only a happy-path valid token; no negative cases.
`I-HC-B8` — Contract test whose "expected" payload was pasted from a recorded run with no consumer behind it.

### Low-confidence smells, shared across sub-lanes (I-LC-*)

`I-LC-1` — One giant test class covering unrelated features.
`I-LC-2` — Test name ends in `_Works` / `_Integration` / `_EndToEnd` with no requirement in the name.
`I-LC-3` — Expected values with no external provenance; may be fine, may be pasted from the SUT.
`I-LC-4` — Parameterized cases lack distinct obligations or failure modes after contract-partition review; equal expected values alone are not redundancy.
`I-LC-5` — Repeated fixture construction is not a smell by itself: cheap deterministic setup can protect isolation. Assess expensive repetition through Deep lifecycle evidence; recommend sharing only with immutable or safely resettable resources and failure-safe cleanup.
`I-LC-6` — Broad integration test where a narrow one would do; seam conflation.
`I-LC-7` — Polling where the SUT offers a completion handle or notification, or has already finished the effect before a response, return, or exit the test receives; bounded, but slower and load-sensitive.

### Positive signals (I-POS-*)

`I-POS-1` — Test name reads as a requirement sentence and names the seam being exercised.
`I-POS-2` — Expected value has external provenance (spec, OpenAPI, JSON Schema, RFC, consumer pact, ticket, domain invariant).
`I-POS-3` — Narrow by default; one seam per test. Broad tests carry a comment explaining why.
`I-POS-4` — Per-test data ownership; factory plus cleanup, no shared mutable fixture.
`I-POS-5` — Hermetic by construction; runs offline, runs in parallel with itself, produces the same result twice in a row.
`I-POS-6` — Asserts on a published contract (status code, error envelope shape, audit event schema, OpenAPI fragment) with a cited source.
`I-POS-7` — Test expresses an invariant (round-trip, idempotency, "publish only after commit") rather than a single point.

## E2E rubric

Applies when `SKILL.md` step 0b selects the E2E rubric. Codes are prefixed `E-` to distinguish from unit-rubric (`HC-*` / `LC-*` / `POS-*`) and integration-rubric (`I-HC-*` / `I-LC-*` / `I-POS-*`) codes. High-confidence smells are split by sub-lane because the failure modes are incompatible; low-confidence smells and positive signals are shared. See [e2e-testing.md §5](../../../docs/quality-reference/e2e-testing.md) for the full rationale.

Sub-lanes: **F** functional user journey, **A** accessibility audit, **P** performance budget, **S** security surface.

### High-confidence smells, sub-lane F / functional journey (E-HC-F*)

`E-HC-F1` — No user-observable assertion; clicks through a flow but asserts only a URL match or element presence.
`E-HC-F2` — Implementation selectors (CSS class, xpath, internal id, test-id without accessible-name fallback) instead of role/label/accessible-name locators.
`E-HC-F3` — Fixed sleeps, elapsed-time success conditions, retries concealing failed operations, or script-evaluated polling where a user-visible condition or network event signals the state; bounded state waits and auto-retrying assertions are valid synchronization.
`E-HC-F4` — A relevant browser-specific failure outcome is uncovered across the feature's applicable suite. Check sibling and cheaper-layer coverage; a focused happy-path journey alone is not a defect.
`E-HC-F5` — Shared browser context, cookies, localStorage, or sessionStorage across tests; cross-test pollution by construction.
`E-HC-F6` — Test name describes UI steps (`Clicks_Login_Button`) instead of user outcomes (`Anonymous_User_Signs_In`).
`E-HC-F7` — DOM snapshot / golden-file assertion against rendered markup with no published schema; characterization at the most expensive layer in the suite.
`E-HC-F8` — Pixel / visual regression against a baseline with no review gate, owner, or drift process.
`E-HC-F9` — Asserts against third-party widget internals the test does not own (OAuth provider DOM, payment iframe, analytics SDK).
`E-HC-F10` — Test exercises only what an integration test already proves (HTTP contract shape, status codes, response body); belongs in the integration lane.
`E-HC-F11` — Fragile setup; per-test arrange block depends on state it cannot guarantee (retries concealing failed operations, seed data not created by the test, UI-navigation to create preconditions a backend API could seed, live third-party boundary, shared mutating factory). Bounded readiness waits remain valid.
`E-HC-F12` — Result depends on the browser's or runner's locale, timezone, or language, which the browser context leaves to the machine.

### High-confidence smells, sub-lane A / accessibility audit (E-HC-A*)

`E-HC-A1` — Axe rule suppressions with no linked justification; silently pins current violations.
`E-HC-A2` — Scans only at page load; dynamic content, modals, menus, focus traps never audited.
`E-HC-A3` — No keyboard-flow assertions (tab order, focus indicator, focus return, Escape behavior, Enter/Space activation).
`E-HC-A4` — Asserts total violation count rather than violation IDs; a new violation can hide a fix for an old one.
`E-HC-A5` — No WCAG conformance level cited; "passes axe" without declaring the target (2.1 AA, 2.2 AA, etc.) is not a contract.
`E-HC-A6` — Axe scoped to a container or subtree that excludes relevant rendered content. A `document.body` scan includes portals mounted under `body`; unopened, hidden, or excluded content needs separate coverage.

### High-confidence smells, sub-lane P / performance budget (E-HC-P*)

`E-HC-P1` — Perf budget with no external source (Web Vitals threshold, RUM baseline, team SLO); a pasted literal in performance clothing.
`E-HC-P2` — Single-sample assertion on a noisy metric (one LCP measurement, not p75/p95 across N runs with N and the percentile declared).
`E-HC-P3` — No cold-vs-warm distinction; a cached navigation is asserted at the same budget as a cold load.
`E-HC-P4` — Measurement environment does not support the claimed budget. Controlled local regression budgets are valid within their declared scope; production claims need representative environment evidence.
`E-HC-P5` — Perf test quarantined with a skip tag instead of having its flake root-caused.
`E-HC-P6` — Hardware or CI-shape assumption uncontrolled (CPU count, GPU, throttling profile, container CPU share); the test measures the hardware, not the code.

### High-confidence smells, sub-lane S / security surface (E-HC-S*)

`E-HC-S1` — Asserts a security header's value only; does not exercise the browser's enforcement of it. If a browser is not needed to prove the contract, move to integration sub-lane B.
`E-HC-S2` — XSS or injection payload test with one pasted-literal payload and no reference to OWASP, a payload list, or a fuzzing corpus.
`E-HC-S3` — Auth test with only a happy-path valid session; no expired token, missing token, tampered cookie, or cross-user access attempt.
`E-HC-S4` — CSP / CORS / frame-ancestors test asserts server response without verifying browser-side blocking; the contract under test is browser behavior, not the header.
`E-HC-S5` — Security test runs against a test-only endpoint, debug route, or build flavor that does not exist in production.

### Low-confidence smells, shared across sub-lanes (E-LC-*)

`E-LC-1` — One giant test class covering journey, a11y, perf, and security concerns at once.
`E-LC-2` — Test name ends in `_Works` / `_E2E` / `_Journey` / `_Integration` with no user outcome in the name.
`E-LC-3` — Parameterized cases lack distinct obligations or failure modes after contract-partition review; equal expected values alone are not redundancy.
`E-LC-4` — Full stack launched for a one-line DOM-text assertion; may be critical smoke, may be incidental coverage.
`E-LC-5` — Page Object with >20 methods covering multiple unrelated pages; likely a god-object carrying multiple lanes' concerns.
`E-LC-6` — Test's only wait is a navigation predicate with no subsequent content check; navigation completed but page state is unverified.

### Positive signals (E-POS-*)

`E-POS-1` — Test name reads as a user story (`Anonymous_User_Signs_In_And_Reaches_Authenticated_Home`).
`E-POS-2` — Locators derived from accessible role, accessible name, visible text, label association, or placeholder; no raw CSS or xpath in the test body.
`E-POS-3` — Bounded state waits, including setup readiness and auto-retrying assertions; no fixed sleeps, elapsed-time success conditions, or retries concealing failed operations.
`E-POS-4` — Perf budget cited against Web Vitals / RUM baseline / SLO with a link in the test or a peer comment.
`E-POS-5` — A11y audit cites a WCAG conformance level, runs after interaction as well as at load, and any rule suppression has a linked justification.
`E-POS-6` — Per-test data, user, and session ownership; each test creates its own fixtures and owns its own browser context.
`E-POS-7` — Traces, screenshots, DOM snapshots, console logs captured on failure *as diagnostics* — not consumed by any assertion.
`E-POS-8` — Hermetic stack bringup (containerized adjacent dependencies, dynamic ports, readiness waits, deterministic seed data).
`E-POS-9` — Security test exercises a browser-specific enforcement path (CSP blocks an injected script, cookie jar respects `SameSite`, cross-origin iframe blocked) rather than asserting a header value.

## Meszaros xUnit Test Patterns cross-reference

For auditors trained on Gerard Meszaros's *xUnit Test Patterns* (xunitpatterns.com), the canonical smell names map to core codes as follows. Core codes remain authoritative for audit findings because they split the failure mode by rubric (unit / integration / E2E); these mappings exist so cross-taxonomy reviewers can look up equivalents.

| Meszaros name | Core equivalent(s) | Notes |
|---|---|---|
| Assertion-Free Test | `HC-1`, `HC-13`, `I-HC-A10`, `I-HC-A13`, `E-HC-F1` | No assertion, assertions that may never run, or incidental coverage with only "did not throw". |
| Obscure Test | `HC-7`, `LC-2`, `LC-4`, `LC-7`, `I-LC-2`, `E-HC-F6` | Intent not readable from the test; name, shape, setup, or vocabulary hides it. |
| Fragile Test | `HC-5`, `HC-6`, `HC-10`, `LC-1`, `I-HC-B1`, `I-HC-B3`, `E-HC-F7`, `E-HC-F8` | Breaks on refactors that don't change behavior — interaction pinning, snapshot pinning, sensitive equality. |
| Erratic Test | `HC-8`, `HC-11`, `HC-12`, `HC-14`, `LC-5`, `I-HC-A2`, `I-HC-A4`, `I-HC-A5`, `I-HC-A11`, `I-HC-A12`, `I-LC-7`, `E-HC-F3`, `E-HC-F5`, `E-HC-F11`, `E-HC-F12` | Nondeterministic, order-dependent, or machine-dependent — shared fixtures, hardcoded clocks, wall-clock waits, ambient locale or timezone. |
| Conditional Test Logic | `HC-4` | `if` / `for` / `while` / `try-catch` in the test body. |
| Hard-Coded Test Data | `HC-3` | Pasted literal with no external provenance. |
| Test Logic in Production | `I-HC-B2`, `E-HC-S5`, `I-HC-A6` (log-contract variant) | Test reaches a test-only endpoint, debug route, or production log-text coupling. |
| Eager Test | `LC-8`, `I-LC-4`, `E-LC-3` | Parameterized rows with no distinct contract obligation after partition review; a test bundling unrelated behaviors. Equal expected values alone do not establish either smell. |
| Test Code Duplication | `E-LC-5` | Page Object god-object with duplicated navigation / setup across pages. |
| Resource Optimism | `HC-11`, `HC-15`, `I-HC-A5`, `I-HC-A11`, `I-HC-A14`, `SH-HC-8` | Test assumes the clock, filesystem, network, shared fixture, or host toolchain is in a known state without verifying it. |
| Slow Test | `dotnet.LC-5` (slow unit), Suite health runtime evidence in deep-mode step 5 | Runtime outliers are reported against project budgets or as observed distribution facts. |

### Meszaros smells not directly captured as a core code

- **Mystery Guest** — a test references an external fixture file whose contents are not visible in the test source. `HC-3` covers pasted-literal expected values but does not flag external-file opacity as such. If the fixture is tied to a spec and versioned, it is `POS-2`; otherwise the auditor should review manually and may cite Mystery Guest in the finding's free text.
- **Assertion Roulette** — multiple unclearly-scoped assertions in one test such that a failure cannot be traced to one of them. The skill's "one finding per test" rule (see `SKILL.md` rules) reduces the impact but does not emit a dedicated code. `LC-10` (non-trivial assertion without a failure message) partially captures the symptom; a strict Meszaros auditor would flag multi-assert bundles separately.
