---
name: tdd-policy
description: "Use when loaded repo guidance initializes tdd-policy, or when asked to inspect, adopt, or enforce test-driven development — test-first ordering, RED→GREEN→REFACTOR, the observable-behavior seam, behavioral-change vs refactor classification, RED test level and placement, execution scope, suite feedback budget, coverage floor, exceptions — before or while writing implementation code. Not for test-quality auditing or general code/module design."
---

# TDD Policy

Apply TDD when a repository initializes it or the user explicitly asks for it.
The repository's standing rule carries the invariant and is sufficient for
routine implementation when the observable behavior, test scope, and applicable
options are settled. Installation alone is passive under the shared
[policy posture](../../docs/policy-reference/policy-posture-core.md).

Inputs are the requested change, repository rules, existing tests, and the
commands and options that govern verification.

## Routine implementation

Before launching checks, including ad hoc verification and diagnostics outside
the test tree, plan their setup. When several checks share expensive setup, use
the maintained batch runner or fixture at the narrowest safe scope. Give setup
and teardown one owner. Keep mutable state isolated per check and clean up on
failure. Use a fresh lifecycle when the check exercises startup, admission,
recovery, tampering, or isolation itself. When introducing or changing shared
setup, verify the expected setup count and failure cleanup with a focused check.

1. Inspect existing tests. For new or changed observable behavior, reuse or
   extend a cohesive test where possible. Observe it fail for the intended
   reason at the cheapest level that proves the change. Use existing passing
   tests for covered refactors and trivial wiring with no observable change.
2. Implement and rerun the focused test. Run affected checks after convergence
   and broader gates at the repository's declared cadence.
3. Resolve temporary scaffold tests before landing. Remove coverage for retired
   behavior. A development test may retire against an unchanged test that
   demonstrably catches the same wrong result at the required step.

Use `enforce-initialized` for this path and `lookup` for questions. Report
evidence from the checks that ran, material limits, and meaningful exceptions
in the normal result. Discover routine facts and continue when they settle the
decision. Ask the user when a material decision remains unresolved. Stop if
essential verification fails. If it cannot run, land only with a documented or
explicitly authorized substitute.

## When to read more

- Use [the core workflow](references/core-workflow.md) for bare initialization,
  an explicit enforce request without a standing rule, or a decision the local
  rule leaves open. Open the relevant section for seam or scope ambiguity,
  missing protection, pinned expectations, retirement, feedback budgets,
  delegated work, or exceptions. Existing suite debt alone does not block a
  focused change. Honor explicit hard ceilings and landing requirements.
- For `adopt-guidance`, use the [standing block template](references/core-workflow.md#standing-block-template).
  For `preflight`, use [TDD preflight](references/core-workflow.md#tdd-preflight).
  `model` is the supported enforcement setting. Surface and resolve any
  explicit `model+gate` requirement before taking a governed action.
- For suite-wide adequacy or retirement based on similarity or history, use
  `test-quality-audit`. Use `software-design` for language-specific test idioms
  when they matter to the change.
- Before editing guidance, read the core workflow. For trigger, behavior,
  grounding, or eval edits, also read `references/evals` and
  [source grounding](references/source-grounding.md). After editing, run
  structured-file checks, `git diff --check`, and the repo's skill validation.
