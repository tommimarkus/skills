# Determinism verification

**When this runs:** optional determinism verification in [../../SKILL.md](../../SKILL.md). Deep may compare two non-E2E suite runs. Quick may confirm only its bounded target using a known project command; it does not load the whole Deep extension or establish suite-level stability. A pass/fail divergence under comparable inputs is observed inconsistency, stronger evidence than a static smell; diagnose its cause before attributing it to the product.

## Why two runs is worth the cost

Static smells `HC-11`, `HC-12`, `HC-14`, `LC-5`, `I-HC-A5`, `I-HC-A11`, `I-HC-A12`, `I-HC-A14`, `I-LC-7`, `E-HC-F3`, `E-HC-F12` all flag *suspected* determinism problems. Two runs convert suspicion into evidence. The cost is a second test-suite execution. Gate on:

- **Suite size** — a test project with < 500 methods and known-fast execution (< 60 s) reruns cheaply. Larger suites take proportionally longer; the audit agent should recommend but not run.
- **Task authority and safety** — apply [testing-core's local-confirmation rule](../../../../docs/quality-reference/testing-core.md#local-confirmation-and-task-authority). A cheap known-safe local confirmation within the requested audit can proceed under existing task authority; explicit no-rerun, existing-results-only, count, and scope limits remain binding. Ask before work whose safety, cost, side effects, or authority is unclear.
- **Command evidence** — use a known project-configured command or the selected extension's documented cheap-rerun command. If neither establishes safe scope, skip or ask; do not load a whole Deep pack merely for a Quick confirmation.
- **Existing findings** — if prior steps already produced five or more static determinism smells, the marginal value of the second run is lower. Run only if the user explicitly asks.

## Static environment inventory

Before any run, and also when no run is authorized, inventory what the suite
takes from its host. Use the selected extension's patterns for sleeps, polling
helpers and timeouts, host-binary lookups and subprocess calls, skip-when-missing
conditions, and reads of ambient locale, timezone, encoding, or path settings.
Classify each hit under [testing-core's synchronization order and hermetic
environment rule](../../../../docs/quality-reference/testing-core.md#hermetic-environment):
valid at its level, a finding with its code, or unknown pending lane evidence.
For each skip-when-missing condition, record whether some lane is guaranteed to
run the test (`SH-HC-8` / `SH-LC-8`). The inventory is static evidence; it does
not need either run.


1. **Apply the shared execution rule** before either run. Use the configured target command or selected extension's determinism-verification section; if neither is known, skip. Keep a Quick confirmation within its named target without claiming Deep suite coverage.
2. **Run the test project(s) once** via the extension's cheap-rerun command, within the authorized scope. Capture the pass / fail list — prefer test-result XML (`.trx` for .NET, JUnit XML for most other stacks) for structured parsing.
3. **Repeat the configured command** in a fresh suite invocation, preserving normal workers, parallelism, target, selection, seeds, and fixture lifecycle. Only output artifact paths differ. Do not introduce per-test forking or substitute a serial runner. Altered isolation is a separately labeled diagnostic requiring authority for that scope.
4. **Compare executed identities and outcomes**, recording comparable inputs:
   - Passing twice means **no divergence observed**, not proof of stability or a flake rate.
   - Failing twice means **failure observed twice**, not proof of determinism.
   - A pass/fail divergence under comparable conditions is observed inconsistency.
   - Missing, skipped, or unexecuted tests (including fail-fast omissions) are unknown, not flakes.
   - Changed selection, seeds, dependencies, or execution modes make the affected comparison **incomparable**. Do not infer normal-run stability from a serial or forked diagnostic.
5. **Emit a `## Determinism findings` subsection** in the step-5 suite assessment listing each flake, its test name, the failure messages from both runs, and the suspected cause (cross-reference to any static smell that fired on that test).

## Changed-condition runs

Two runs on the same machine cannot expose dependence on that machine. When the
inventory names a suspected dependence and task authority covers it, a bounded
run of the affected tests under one changed condition can confirm it: a
different locale or non-UTC timezone with daylight saving, a reduced `PATH`
without the suspected tool, or added parallelism or CPU load for a suspected
timing dependence. Change one condition at a time and record it. Report the
result as observed under changed conditions, never as a flake rate or as
evidence about normal-run stability. A failure under a changed condition
confirms the dependence; a pass rules out only the condition tried.

## Output (appended to the step-5 suite assessment)

```markdown
### Determinism findings (runtime-proven)

- **`OrderServiceTests.GetOrders_Returns_Seeded_Rows`** — passed run 1, failed run 2 with `assert HaveCount(1), was 2`. Matches static smell `dotnet.I-HC-A1` (shared `WebApplicationFactory` with no per-test data scoping). Suspected cause: prior test left rows in the container; confirm from lifecycle evidence.
- **`TokenCacheTests.Expires_After_Ttl`** — passed run 1, passed run 2 with different elapsed time (490 ms vs 512 ms). No divergence; not flagged.
```
```markdown
### Determinism findings (skipped)

- **Reason:** suite size (827 test methods) exceeds the 500-method threshold for automatic rerun. Recommend: rerun a bounded sample from the slow tail recorded in `## Suite health`, or opt in explicitly for a full rerun.
```
```markdown
### Determinism findings (environment inventory)

- **`wait_for_log_line`** (`tests/router_test.py:42`) — polls a log file every 50 ms for up to 5 s while the router writes the same readiness line to its stdout pipe. `I-LC-7`; wait on the pipe.
- **`CommitGuardTest`** — `skipUnless(shutil.which("jq"))`; skipped in both observed lanes and no lane installs jq. `I-HC-A14`, `SH-HC-8`.
- **Changed condition:** `LANG=de_DE.UTF-8` for `ReportTests` — `test_total_line` failed (`'1.234,50' != '1,234.50'`). Confirms `HC-12`; observed under a changed condition, not a flake rate.
```
