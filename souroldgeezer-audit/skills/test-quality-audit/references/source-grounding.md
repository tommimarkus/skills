# Source Grounding

- Source: [issue #142](https://github.com/tommimarkus/skills/issues/142) and the
  local shared scaled-audit procedure.
  Handling: the existing slice reconciliation lacked an independent population
  source. The shared procedure now requires runner-enumerated test identities
  and counts; glob-based partitioning remains permitted. Synthetic behavior
  cases cover omissions, equal-count substitutions, and unavailable collection;
  no issue or session text is bundled.

This skill's behavioral evals are synthetic, repo-authored cases derived from
the local test-quality workflow, bundled quality references, and existing
golden-corpus maintenance process. They do not copy external prompt text, code,
examples, fixtures, schemas, diagrams, logos, or screenshots.

- Source: `../../../docs/quality-reference/unit-testing.md`,
  `../../../docs/quality-reference/integration-testing.md`,
  `../../../docs/quality-reference/e2e-testing.md`, and
  `references/`.
  Handling: local bundled references owned by this repo; eval prompts are
  original synthetic scenarios for rubric selection, scope, and evidence limits.
- Source: [`golden-corpus/index.md`](golden-corpus/index.md) and
  `golden-corpus/test-quality-audit-cases.jsonl`.
  Handling: local maintenance evidence; behavioral evals are separate synthetic
  cases and do not copy corpus prompts or expected outputs.
- Source: `../../../docs/audit-reference/audit-craft.md`,
  `../../../docs/audit-reference/materiality.md`, and
  `../../../docs/audit-reference/sampling-projection.md`.
  Handling: local bundled references owned by this repo; eval cases exercise
  audit craft, materiality, and sampling projection output contracts and do not
  reproduce rubric prose.
- Source: Rust Project docs at `https://doc.rust-lang.org/cargo/guide/tests.html`,
  `https://doc.rust-lang.org/cargo/commands/cargo-test.html`, and
  `https://doc.rust-lang.org/rustc/tests/index.html`; cargo-nextest docs at
  `https://nexte.st/` and `https://nexte.st/docs/running/`; and cargo-mutants
  docs at `https://mutants.rs/`, `https://mutants.rs/mutants-out.html`, and
  `https://mutants.rs/mutants.html`.
  Handling: linked for Rust test-runner and mutation-tool facts; extension
  rules are original repo-authored quality heuristics and do not copy examples
  or prose.
- Source: JUnit User Guide at `https://docs.junit.org/6.0.3/overview.html`,
  Apache Maven Surefire JUnit Platform docs at
  `https://maven.apache.org/surefire/maven-surefire-plugin/examples/junit-platform.html`,
  Gradle Java testing docs at
  `https://docs.gradle.org/current/userguide/java_testing.html`, TestNG docs at
  `https://testng.org/`, Mockito javadoc at
  `https://site.mockito.org/javadoc/current/org/mockito/Mockito.html` and
  `https://www.javadoc.io/static/org.mockito/mockito-core/5.12.0/org/mockito/MockedStatic.html`,
  Testcontainers for Java JUnit 5 docs at
  `https://java.testcontainers.org/test_framework_integration/junit_5/`,
  Playwright Java JUnit docs at `https://playwright.dev/java/docs/junit`, and
  PIT docs at `https://pitest.org/quickstart/maven/`.
  Handling: linked for Java runner, test-double, container lifecycle, browser
  fixture, and mutation-tool facts; extension rules are original repo-authored
  quality heuristics and do not copy examples or prose.
- Source: Python `asyncio` task and structured-concurrency documentation at
  `https://docs.python.org/3/library/asyncio-task.html`, asynchronous context
  manager semantics at
  `https://docs.python.org/3/reference/datamodel.html#asynchronous-context-managers-and-async-with`,
  pytest-asyncio guidance at `https://pytest-asyncio.readthedocs.io/`, and the
  ASGI lifespan specification at `https://asgi.readthedocs.io/en/latest/specs/lifespan.html`.
  Handling: linked for task completion/cancellation, async resource ownership,
  and application startup/shutdown facts; Python extension rules are original
  repo-authored quality heuristics and do not copy examples or prose.
- Source: Node.js test-runner documentation at `https://nodejs.org/api/test.html`
  and React Effect documentation at `https://react.dev/reference/react/useEffect`.
  Handling: linked for Node detached-work/subtest lifecycle and React Effect
  cleanup facts; rules require observable outcomes for detached work, Effect
  cleanup, and application lifecycle ownership, and use original repo-authored
  examples rather than copied source material.
- Source: Baldassarre et al., “Studying Test-Driven Development and its
  Retainment Over a Six-month Time Span,” at
  `https://arxiv.org/abs/2105.03312`.
  Handling: linked for the observed combination of more tests and stronger
  fault-detection capability in that study; it grounds the rule that test-count
  growth alone is informational, not a smell.
- Source: Memon et al., “Taming Google-Scale Continuous Testing,” at
  `https://research.google/pubs/taming-google-scale-continuous-testing/`.
  Handling: linked for continuous-testing workload scale, latency, and cost
  pressures; guidance remains project-budgeted rather than importing Google's
  operating thresholds.
- Source: local `audit-craft.md` and `sampling-projection.md` Deep-audit
  contracts.
  Handling: management evidence precedes sampling; current execution and
  runtime distribution are reported from available project evidence, while
  one-shot execution remains read-only, bounded, and opt-in by safety.
- Source: local JUnit snapshot helper and its tests.
  Handling: timing coverage distinguishes finite nonnegative measurements,
  including measured zero, from missing or invalid values; partial observed
  distributions remain explicitly scoped and cannot support complete totals,
  shares, or budget judgments.
- Source: local `audit-craft.md` read-only audit stance and explicit user
  authorization for actions beyond the audit's granted scope.
  Handling: test reruns and mutation remain read-only audit evidence activities
  only when the user's authorization covers the action and scope; successful
  observations inform separate skill maintenance and never edit installed
  guidance during an audit.
- Source: local Next.js and Node.js rubric references, integration and E2E
  quality references, and the golden corpus.
  Handling: consumed setup, exercised process/deployment boundaries, declared
  test seams, suite purpose, and accessibility scan scope are repo-authored
  criteria; paired golden cases exercise accepted and rejected scenarios.
- Source: Koochakzadeh and Garousi, “A Tester-Assisted Methodology for Test
  Redundancy Detection,” at `https://doi.org/10.1155/2010/932686`.
  Handling: linked for coverage-based redundancy false-positive risk and the
  use of mutation evidence plus review; no source prose or examples are copied.
- Source: Alégroth, Feldt, and Kolström, “Maintenance of Automated Test Suites
  in Industry: An Empirical study on Visual GUI Testing,” at
  `https://arxiv.org/abs/1602.01226`.
  Handling: linked for the study's finding that frequent maintenance was less
  costly than infrequent large maintenance in its visual GUI-suite setting;
  guidance treats this as qualitative, scoped evidence, not a universal cadence.
- Source: local `audit-craft.md` §2 read-only stance, the lean-audit
  propose-only minify lens, the local JUnit snapshot helper's slow-case and
  share evidence, and the Memon et al. continuous-testing source linked above.
  Handling: the suite recovery program is propose-only — it orders and gates
  work but edits, deletes, quarantines, or reschedules nothing, mirroring the
  minify precedent; suite run time is treated as a slow-tail problem rather
  than a count problem, from this repository's own observation that a tenth of
  a suite's tests can hold more than half its time; the ratchet is proposed as
  the project's declared `feedback-budget` so tdd-policy's existing budget step
  applies unchanged; tdd-policy executes in-cycle while this audit proposes.

- Compact per-test reporting retains the detailed classifications for explicit
  consumers. Local-confirmation cases distinguish known-safe task execution
  from binding no-rerun limits and separately authorized mutation. The
  structure-coupled consumer accepts ordinary named exception records while
  retaining verify-then-retire evidence. These scenarios are original and do
  not claim measured productivity improvements.

- A maintainer's complete-run retention exercise exposed a conflict with the
  mandatory lane split. The synthetic two-worker case checks both directions
  of overlap and separates avoided work from measured elapsed time. Its times
  are scenario inputs. The project owns its processor limits and time targets.

## Pin-maintenance clarification (2026-10-29)

Source: maintainer request reporting repeated Fivee acceptance/re-pin cycles.
The motivating Dispel report mentions 18 failures at `1544ed1f`; that report
remains unverified and was not reproduced here. Fivee owns its concrete
dependency map in `docs/TESTING.md`; no Fivee tests are changed or pruned by
this clarification. Handling: idea-only, original guidance and synthetic
evaluations; no copied report, fixtures, or third-party text. These are
maintainer policy decisions, not measured improvements in runtime or quality.

## Testing guidance alignment (2026-10-29)

Source: maintainer-approved eight-finding review of conflicting testing advice
and feedback cost. Handling: original policy prose and synthetic cases; no
third-party examples or source text copied. Preserve project authority, configured
execution, observable obligations and uncertainty. No measured runtime savings
are claimed. Small timing increases without declared tolerance or comparable
repeat evidence remain informational, with no default benchmark runs.

Technical source pointers: pytest-forked's upstream README
(https://github.com/pytest-dev/pytest-forked) describes per-test subprocesses;
Hypothesis settings (https://hypothesis.readthedocs.io/en/latest/settings.html)
describe generated evaluations and shrinking; Lighthouse variability guidance
(https://github.com/GoogleChrome/lighthouse/blob/main/docs/variability.md)
recommends controlled local measurement when stability matters. Links ground
facts; this repository owns the policy choices.

## Environment and synchronization pitfalls (2026-12-10)

Source: maintainer report that tests relying on waits, polling, and host-installed
binaries passed both tdd-policy and Deep audits; the repository's own suite
shows each pattern. Handling: original policy prose, codes, and synthetic
golden and behavior cases; no third-party examples or text copied. Martin
Fowler's "Eradicating Non-Determinism in Tests"
(https://martinfowler.com/articles/nonDeterminism.html) grounds the preference
of callbacks over bounded polling over sleeps and the wrapped clock; Bazel's
hermeticity page (https://bazel.build/basics/hermeticity) grounds host binaries
and leaked environment as hidden inputs. The deterministic-completion level,
race-interleaving rule, skip-when-missing coverage loss, and changed-condition
runs are this repository's policy choices, not measured improvements.
