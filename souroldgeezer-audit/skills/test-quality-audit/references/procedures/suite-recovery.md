# Suite recovery program

**When this runs:** after the prioritized remediation worklist of
[deep-mode-output-format.md](deep-mode-output-format.md), under the Deep-only
load condition stated in the Load Map of [../../SKILL.md](../../SKILL.md). When
all five Suite health dispositions are `supported-positive`, emit no program.

## Stance

Propose-only. The audit edits, deletes, quarantines, or reschedules nothing,
and runs nothing beyond the Deep evidence ladder's already-authorized runs. The
program is an output section that orders the work and states what evidence
closes each item; executing it is ordinary work, under `tdd-policy`'s in-cycle
rules when that policy is initialized in the target repository. This is the
read-only principle of
[../../../../docs/audit-reference/audit-craft.md](../../../../docs/audit-reference/audit-craft.md)
§2, in the same shape as lean-audit's propose-only minify lens.

## Inputs

Reuse the Deep evidence already in hand; never re-derive it here:

- the Suite health lane table, runtime distribution, and lifecycle table from
  [deep-mode-output-format.md](deep-mode-output-format.md);
- per-test durations, slow cases, and timing coverage from the JUnit snapshot
  helper when a report was available;
- the SUT risk-tier map from
  [../../../../docs/audit-reference/materiality.md](../../../../docs/audit-reference/materiality.md);
- any `structure-coupled` records found in accessible history, weighed as
  [deep-mode-output-format.md](deep-mode-output-format.md) states;
- the portfolio candidates with their dispositions and the `SH-*` codes they
  cite from [../smell-catalog.md](../smell-catalog.md).

## Program steps

Use the requested objective to select the applicable steps. Every item carries the action or
disposition, an evidence gate (what must be shown before the item counts as
done), an acceptance command (the project's own configured command, never an
invented one), expected impact in seconds or share of lane time (`unknown`
when timing coverage is partial), effort, and owner when one is known.

### 1. Baseline

Record each lane's elapsed feedback time separately from summed testcase
durations, p50, p95, slow-tail share, and timing coverage from the snapshot.
Summed testcase times are work distributions, not wall time in parallel runs.
When elapsed time is unavailable, mark it unknown rather than derive it from a sum. When timing is partial or absent, say so under program limits:
item ordering then falls back to static level classification, and the program
names the configured runner's own report flag as the project command that
would supply timing on the next run. Never a request for new instrumentation.

### 2. Choose the recovery objective

For faster routine feedback, classify cases by level and resource use. Where
cadence can change, propose the fast, pre-merge and scheduled lanes first
(`SH-LC-5` → `SH-POS-5`). For a cheaper complete run, start with work that
can disappear while all required behavior stays covered. Moving a case to
nightly still pays its cost on each complete run. If both objectives matter,
report the effect on each.

### 3. Ratchet budget

Use the project-declared tolerance, budgets, targets, and hard ceilings. A
single last-run duration never creates a new breach or automatically tightens a
budget. Small increases without a declared tolerance or comparable repeat
evidence remain informational. No default benchmark runs are required.
`SH-HC-1` still requires comparable evidence of a declared-budget breach.
Existing explicit hard ceilings remain authoritative; this rule does not waive them.

Propose a baseline or ratchet change only from accepted, comparable evidence.
The project encodes an accepted value in `tdd-policy` `feedback-budget`, runner
or CI configuration, or repository guidance. The audit proposes the value, the
project declares it. Missing evidence is a limit, not a new numeric tolerance.

### 4. Slow tail first

Use time share to find candidates. Rank by removable work, verified overlap
and risk. Deduct setup still needed by other cases and the cost of replacement
checks. Count avoided operations when durations are unknown. For a full-run
speedup claim, compare complete runs under matched runner and resource settings.
Worker time off the critical path can shrink with no change in elapsed time.
Report total CPU time separately when available.

- `move down` — gate: the lower-level test fails for the same regression the
  higher-level test caught, shown by failure attribution or a deliberate
  break, before the higher-level test is demoted or retired.
- `consolidate` — gate: the lifecycle invariant holds — amortize only
  immutable or safely resettable infrastructure, never from matching setup
  text, with mutable data staying per-test.
- `schedule later` — gate: a lane move with a stated cadence, owner, exit
  criterion for returning to the fast lane, and a full-run safety net.
- `verify-then-retire` — gate: distinct-contract review plus controlled
  removal, mutation, or failure attribution evidence; similarity alone never
  closes this item.
- `strengthen` — gate: the weak assertion or scope named in the per-test
  finding is closed and the test still fails for the contract it claims; each
  assertion the rewrite drops keeps a successor that still fails under a
  controlled break of its clause (a parsed-payload check cannot see static
  template text).
- `keep` — recorded with its reason so the next Deep run does not re-judge it.

### 5. Runner levers

After the items above: parallelization or sharding, validated selective
execution with a full-suite safety net (`SH-HC-3` → `SH-POS-3`), and
fail-fast for the pre-commit lane. Each lever is runner work with its own
evidence gate (a timed run before and after), never a substitute for the
items in step 4.

### 6. Cadence and exit

Batch items by area or owner. After each batch, re-measure with the snapshot
helper on an already authorized new report and re-rank the remaining tail.
Change a baseline or budget only from accepted evidence under step 3, never
automatically after each batch. Stop when the requested target is met, or
report the observed result and remaining candidates if the target is open. State when
to re-run Deep: after the last batch, or when comparable evidence shows a declared-budget breach. Do not rerun
Deep merely because an unqualified duration increased.

## Output block

Append after the worklist. Include the lane proposal and ratchet only when applicable.

```markdown
## Suite recovery program

### Baseline

| Lane | Tests | Elapsed feedback | Testcase sum | p50 | p95 | Slow-tail share | Timing coverage |
|---|---:|---:|---:|---:|---:|---:|---|

### Lane proposal

| Lane | Selection | Command | Cadence | Expected total |
|---|---|---|---|---:|

### Ratchet

| Lane | Baseline | Target | Step | Encoded as |
|---|---:|---:|---:|---|

### Ordered items

1. <disposition> `<test or group>` — gate: <evidence>; accept: `<project command>`;
   impact: <seconds / share / unknown>; effort: <S / M / L>; owner: <name or unknown>

### Program limits

- <timing coverage, unknowns, static-only ordering, evidence not available>

Propose-only: this program edits, deletes, quarantines, or reschedules nothing;
the project executes it as ordinary work.
```

## Forbidden

- Deleting or retiring from similarity, count, test-to-code ratio, or
  “never failed” history; those support `verify-then-retire` only.
- Demanding instrumentation; missing timing is a program limit plus a named
  runner flag.
- Emitting a program for a healthy suite, or padding one with items the
  evidence does not rank.
- Treating test count or a pyramid shape as a target. Use project-declared targets.
- Editing, deleting, quarantining, or rescheduling tests, or running anything
  beyond the authorized Deep evidence ladder.
