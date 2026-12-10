# Extensions

Per-stack smell packs for the `test-quality-audit` skill. The core rubric in [../../SKILL.md](../../SKILL.md) is deliberately framework-neutral; extensions add the framework-specific detail that would otherwise bloat the core or cause false positives when applied to the wrong stack.

## Purpose

Extensions **augment** the core rubric. They can:

- Add framework-specific smells (high-confidence and low-confidence) for both the unit and integration rubrics.
- Add framework-specific positive signals to reward.
- **Carve out** core smells that would produce false positives on idiomatic framework patterns.
- Declare **test type detection signals** that route a test to the integration rubric instead of the unit rubric. Consumed by [../../SKILL.md § 0b (Rubric selection)](../../SKILL.md).
- Declare the mutation-testing tool for that stack, with a detection command, run command, install instructions, and a known-unsupported SUT list. The core skill uses this declaration to run mutation testing conditionally in deep mode (see [../../SKILL.md § Mutation testing (conditional)](../../SKILL.md)).

Extensions **never override** core rules. A carve-out suppresses a specific core smell only for the exact pattern it describes. When in doubt, prefer the core rule.

## File layout

One directory of `.md` files per stack, named after the language or ecosystem — not after a single test framework — because one stack usually supports multiple frameworks. A stack extension uses one of two shapes:

### Single-file

Everything lives in `<stack>/core.md`. Use when the stack's smells and procedures fit under the per-file size target. Example candidates:

- `javascript/core.md` — would cover Jest, Vitest, Mocha, and the Testing Library family.
- `python/core.md` — would cover pytest and unittest.
- `java/core.md` — would cover JUnit 5, TestNG, Mockito.
- `go/core.md` — would cover the standard `testing` package and testify.

### Core + rubric addons

One `<stack>/core.md` file shared across **all three** rubrics, plus rubric-scoped files carrying only the content that path needs:

| File | Loaded when |
|---|---|
| `<stack>/core.md` | always, once the stack is detected |
| `<stack>/unit.md` / `<stack>/integration.md` / `<stack>/e2e.md` | step 0b selects that rubric |
| `<stack>/unit-integration.md` | step 0b selects the unit **or** integration rubric |
| `<stack>/deep.md` | Deep mode only, for any rubric |

`core.md` earns its always-loaded status by carrying only genuinely **rubric-neutral** content: detection signals, test-type detection signals, test-double classification, carve-outs, and smells marked `Applies to: unit, integration, e2e`. Anything narrower belongs in a rubric-scoped file.

`<stack>/unit-integration.md` exists because a strict three-way split would duplicate the large shared unit+integration smell body across two files. It is the home for smells that apply to two rubrics but not the third — the common case. Putting them in `core.md` instead is the mistake this file prevents: `core.md` loads on the E2E path too, so E2E audits would pay for a smell body of which none applies.

**Small-core exception.** Splitting is not free: a separate file costs a header and a load-map entry on the paths that *do* load it. Measured on the `nodejs` split, the unit path paid about +400 tokens to save about −3,500 on the E2E path. Below roughly 2,000 tokens of `unit, integration` smell body, that trade stops paying — keep those smells inline in `core.md` under a **`## Shared Smells (unit + integration)`** heading, which states the scope honestly without implying they are rubric-neutral. The `java`, `python`, and `rust` packs use this exception; `dotnet` and `nodejs` are over the threshold and split. Never label a two-rubric section "rubric-neutral".

The shipped core + addon extensions use this shape:

- `dotnet/core.md` — detection signals, test-type dispatch, test-double taxonomy, three-rubric smells, and carve-outs. Always loaded when .NET is detected.
- `dotnet/unit-integration.md` — `Applies to: unit, integration` smells (`dotnet.HC-*`, `dotnet.LC-*`, `dotnet.POS-*`). Loaded when step 0b selects the unit or integration rubric; never on the E2E path.
- `dotnet/deep.md` — SUT surface enumeration, determinism verification, and the Stryker mutation tool declaration. Deep mode only.
- `dotnet/unit.md` — `Applies to: unit` smells only (`dotnet.HC-4`, `dotnet.LC-1`, `dotnet.LC-3`, `dotnet.LC-5`). Loaded when step 0b selects the unit rubric.
- `dotnet/integration.md` — `dotnet.I-*` smells, auth matrix enumeration, migration upgrade-path enumeration. Loaded when step 0b selects the integration rubric.
- `dotnet/e2e.md` — E2E sub-lane refinements and `dotnet.E-*` smells / positive signals (Playwright idioms — accessible-name locators, web-first assertions, per-test `IBrowserContext`, axe-builder wiring, Web Vitals performance assertions; cloud-runner / bUnit routing notes). Loaded when step 0b selects the E2E rubric.
- `java/core.md` / `java/unit.md` / `java/integration.md` / `java/e2e.md` — Java detection, JUnit / TestNG / Mockito routing, Maven Surefire / Failsafe and Gradle test-task signals, Testcontainers integration boundaries, Playwright Java / Selenium E2E signals, SUT surface enumeration, determinism verification, and PIT mutation declaration.
- `nodejs/core.md` / `nodejs/unit.md` / `nodejs/integration.md` / `nodejs/e2e.md` — Node.js / TypeScript detection, test-double taxonomy, route/schema/migration enumeration, determinism verification, Stryker JS mutation, and rubric-specific Jest / Vitest / Mocha / Testing Library / Playwright / Cypress / WebdriverIO patterns.
- `nextjs/core.md` / `nextjs/unit.md` / `nextjs/integration.md` / `nextjs/e2e.md` — Next.js-specific overlays loaded after `nodejs/core.md`.
- `python/core.md` / `python/unit.md` / `python/integration.md` / `python/e2e.md` — Python detection, pytest / unittest / Hypothesis / async-test patterns, web-framework integration routing, Python browser-runner E2E signals, SUT surface enumeration, determinism verification, and Mutmut mutation-tool declaration.
- `robotframework/core.md` / `robotframework/unit.md` / `robotframework/integration.md` / `robotframework/e2e.md` — Robot Framework detection, keyword/library boundary classification, keyword-layer SUT enumeration, determinism verification, Robot-level mutation skip, and rubric-specific keyword/API/browser/mobile patterns.
- `rust/core.md` / `rust/unit.md` / `rust/integration.md` / `rust/e2e.md` — Rust detection, Cargo/libtest/nextest routing, trait fake and mock semantics, CLI/service/browser boundary classification, SUT surface enumeration, determinism verification, and cargo-mutants mutation-tool declaration.

**Loading rule for core + addon extensions:** always load the stack's `core.md` file (it owns detection and test-type dispatch). After step 0b selects the rubric(s), load the addon that matches each selected rubric. Load multiple addons for mixed-rubric audit targets.

## Required sections

Every extension file must include these sections, in this order:

1. **Detection signals** — how the audit agent knows this extension applies. Glob patterns, manifest files, package references, file extensions.
2. **Test type detection signals** — patterns that route a test to the integration rubric instead of the unit rubric (step 0b of the audit workflow). Split into: **integration rubric signals** (project-level, using-directive-level, construction-level, real-infrastructure-helper-level, and emulator-endpoint-level patterns that route the test to integration) and **unit rubric signals** (the default — typically "SUT constructed directly with mocked dependencies"). Extensions without this section default all tests to the unit rubric — explicit and backwards compatible.
3. **Framework-specific high-confidence smells** (`<ext>.HC-N`, `<ext>.I-HC-A-N`, `<ext>.I-HC-B-N`) — each entry has a short description, an `Applies to:` field, a detection hint (grep pattern, AST shape, or semantic signal), an example of the smell, and an intent-preserving rewrite. Entries with core-unit codes `<ext>.HC-N` apply to the unit rubric (or both rubrics, see *Applies-to field* below); entries with integration codes `<ext>.I-HC-A-N` / `<ext>.I-HC-B-N` apply only under the integration rubric and refine the core `I-HC-A*` / `I-HC-B*` codes with framework-specific detection hints.
4. **Framework-specific low-confidence smells** (`<ext>.LC-N`, `<ext>.I-LC-N`) — same shape; flagged as warnings that need context.
5. **Framework-specific positive signals** (`<ext>.POS-N`, `<ext>.I-POS-N`) — patterns to reward explicitly.
6. **Framework-specific integration smells section** (optional grouping) — extensions may group their integration-only smells (`<ext>.I-HC-A-N`, `<ext>.I-HC-B-N`, `<ext>.I-LC-N`, `<ext>.I-POS-N`) in a dedicated section after the unit-rubric smells for readability. Required content is the same as sections 3–5; only the grouping is optional.
7. **Carve-outs** — explicit list of core smells suppressed for idiomatic patterns in this stack. Each carve-out references the core code it suppresses and describes the exact pattern.
7a. **Core-code idioms** (optional) — `## Core-code idioms (<rubric>)` bullets
   keyed by the core code they detect, with good forms and low-confidence
   notes. Use them when a core code needs only stack detection; cite the core
   code, never a new `<ext>.*` code. The stack's `deep.md` carries the matching
   grep patterns under `Static environment inventory`.
8. **Mutation tool** — the mutation-testing tool appropriate for this stack. This section is consumed by the core skill's deep-mode workflow; it must include these subsections in this order:
   1. **Tool name and link.**
   2. **Install instructions** — the exact commands a user should run to install the tool. These are printed verbatim in the audit output when the tool is not installed, so that the user can enable mutation testing for a future audit.
   3. **Detection command** — a cheap, side-effect-free shell command the audit agent runs to check whether the tool is installed. Must exit non-zero when not installed. Example: `dotnet tool list | grep -q <tool-name>`.
   4. **Run command** — the exact command the audit agent runs when the tool is available, including the recommended reporters for machine-readable output.
   5. **Known SUT limitations** — a bulleted list of SUT shapes the tool cannot handle, each with: (a) how to detect the shape, (b) the root cause of the incompatibility, and (c) the recommended workaround. The audit agent uses this list to decide whether to skip the mutation run with a documented reason rather than attempting a doomed run. Example: "Blazor WebAssembly SUTs — the Razor source generator does not run inside Stryker's internal Roslyn compiler, so `App` and similar generated types are unresolvable during mutation recompilation. Workaround: extract pure-C# logic to a separate class library and mutate that library instead."
   6. **Output parser notes** — where the tool writes its JSON/HTML report and which fields the audit agent should extract (overall score, per-file killed/survived/no-coverage, surviving-mutant locations).

## Naming codes

Extension codes are namespaced as `<ext>.HC-N`, `<ext>.LC-N`, `<ext>.POS-N` for unit-rubric smells, and `<ext>.I-HC-A-N`, `<ext>.I-HC-B-N`, `<ext>.I-LC-N`, `<ext>.I-POS-N` for integration-rubric smells, where `<ext>` is the stack directory name. Example: `dotnet.HC-1` is the first high-confidence .NET unit-rubric smell; `dotnet.I-HC-A1` is the first high-confidence .NET integration-rubric smell in sub-lane A.

Core codes stay unnamespaced (`HC-1`, `LC-3`, `POS-2`, `I-HC-A1`, `I-HC-B5`, `I-LC-4`, `I-POS-7`).

## Cross-extension composition

Extensions may represent different layers of the same audit target. Do not make them compete for a single winner:

- **Test-artifact extensions** own file syntax, runner behavior, and test-layer idioms. Robot Framework is a test-artifact extension because `.robot` / `.resource` files, keywords, tags, templates, and Robot result artifacts have their own semantics.
- **SUT-stack extensions** own product-code surface enumeration, language-specific mutation tools, and source-level gaps. .NET, Node.js / TypeScript, and Next.js are SUT-stack extensions when Robot, Cucumber, or another external runner drives their public boundary.
- **Platform-superset extensions** extend a base stack and may carve out base-stack findings only for exact platform boundaries. Next.js is the current example.

A finding from one layer should not force a fix that makes another layer fail on the same root cause. If a Robot API test covers a .NET route with a stable status / body / auth / domain assertion, the .NET `Gap-Route` check should count that as coverage; it should not require a C# test unless the gap is specifically source-level. If two extensions identify the same issue, report one owner and cite the other as evidence.

### Applies-to field

Every extension smell entry must declare an `Applies to:` field on its own line directly under the smell heading, before the detection / smell / example / rewrite blocks. Write it in the canonical form `**Applies to:** \`<value>\``; the plain `Applies to: <value>` form used by the `java`, `python`, and `rust` packs is accepted and equivalent, but new entries should use the canonical form so a single pattern finds every declaration.

There are **three rubrics** — unit, integration, and E2E — so the field takes one of these values:

- `unit` — only when step 0b selects the unit rubric.
- `integration` — only when step 0b selects the integration rubric. Typically used by `<ext>.I-*` codes.
- `e2e` — only when step 0b selects the E2E rubric.
- `unit, integration` — both, but **not** E2E. The most common value. These belong in `<stack>/unit-integration.md`, not `core.md`.
- `unit, integration, e2e` — **genuinely rubric-neutral**: the smell is a real concern however the test is written. Only these belong in `core.md`'s smell sections.

"Rubric-neutral" means all three rubrics, not "more than one". A `unit, integration` smell is rubric-*scoped*, and parking it in the always-loaded `core.md` charges every E2E audit for guidance that cannot fire.

When deciding between `unit, integration` and `unit, integration, e2e`, ask whether the smell describes a defect a browser-driven or process-level test can actually commit. Async-lifecycle, clock, and detached-work smells usually can; module-mocking and test-double-shape smells usually cannot.

Smells that omit the field entirely default to `unit`. That default is a backwards-compatibility fallback for pre-integration-rubric packs only — it is **not** a way to declare neutrality, and a section headed "rubric-neutral" whose entries omit the field is self-contradictory. Declare the field explicitly on every new entry.

## When to add a new extension

Add an extension when the audit agent's static analysis on a stack produces obvious false positives or negatives because the core rubric lacks framework context. Signs it's time:

- A recurring pattern in that stack trips a core smell but is actually idiomatic.
- A common anti-pattern in that stack has no core smell to match it.
- The audit keeps recommending a generic mutation tool when a stack-specific one would be more useful.

## Keep extensions small

A few hundred lines per file is the target. If an extension grows beyond that, split the file. Two split shapes are supported:

- **By rubric (preferred when content is rubric-partitioned).** Extract `<stack>/core.md` for three-rubric content, `<stack>/unit-integration.md` for the shared unit+integration smell body, and `<stack>/unit.md` / `<stack>/integration.md` / `<stack>/e2e.md` addons for rubric-exclusive content. See the `dotnet` extension for the current reference implementation. The skill loads only what the selected rubric needs.
- **By mode.** Extract `<stack>/deep.md` for content only Deep mode reaches — SUT surface enumeration, determinism verification, and the mutation tool declaration. Quick audits never load it. Every core + addon extension should have one; leaving this content in `core.md` charges every Quick audit for it.
- **By test framework (preferred when content is framework-partitioned).** For stacks whose smells cluster around specific frameworks with little shared content, split into `<stack>/<framework>.md` files, such as `dotnet/xunit.md` or `dotnet/bunit.md`. Each file stays focused on one framework's idioms.

Pick the split that minimises duplication. If most of the stack's smells declare `Applies to: unit, integration` (rubric-neutral), the by-rubric split with a core file avoids duplicating those smells across addon files. If most of the stack's smells are framework-specific with little rubric overlap, the by-framework split is cleaner.

Concise extensions load cheaply — the audit agent may load several at once for polyglot repos.
