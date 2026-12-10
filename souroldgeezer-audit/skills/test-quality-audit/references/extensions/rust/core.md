# Rust Core Extension

Loaded when Rust test signals are present. This file owns Rust detection,
rubric routing, Rust test-double semantics, shared smells, and carve-outs.
Deep-mode procedures (SUT surface enumeration, determinism verification, and
the cargo-mutants mutation-tool declaration) live in [`deep.md`](deep.md).
Load the matching rubric addon after `SKILL.md` selects the rubric.

## Sources

Use these sources for platform facts:

- Cargo tests guide: https://doc.rust-lang.org/cargo/guide/tests.html
- `cargo test` command: https://doc.rust-lang.org/cargo/commands/cargo-test.html
- rustc/libtest harness: https://doc.rust-lang.org/rustc/tests/index.html
- cargo-nextest: https://nexte.st/ and https://nexte.st/docs/running/
- cargo-mutants: https://mutants.rs/, https://mutants.rs/mutants-out.html,
  and https://mutants.rs/mutants.html

Cite core quality rubrics for test-quality judgments.

## Detection Signals

- Rust project files: `Cargo.toml`, `Cargo.lock`, `rust-toolchain*`,
  `.cargo/config.toml`, `src/**/*.rs`, `tests/**/*.rs`, `benches/**/*.rs`, or
  `examples/**/*.rs`.
- Runner/config signals: `cargo test`, `cargo nextest`, `.config/nextest.toml`,
  `nextest.toml`, CI jobs invoking Cargo test commands.
- Test attributes/macros: `#[test]`, `#[should_panic]`, `#[ignore]`,
  `#[tokio::test]`, `#[async_std::test]`, `#[actix_web::test]`, `#[rstest]`,
  `proptest!`, or `quickcheck!`.
- Test/support crates: `proptest`, `quickcheck`, `rstest`, `mockall`,
  `mockito`, `wiremock`, `serial_test`, `testcontainers`, `assert_cmd`,
  `predicates`, `insta`, `wasm-bindgen-test`, `cargo-mutants`.

## Test Type Detection Signals

Cargo runs tests from `src` files and top-level `tests/`; `cargo test` also
builds examples and runs library doctests by default. The `cargo test`
reference defines `--all-targets` as `--lib --bins --tests --benches
--examples`, while `--doc` is a separate target option. Do not assume a
rerun that uses `--all-targets` has exercised doctests.

### E2E rubric signals

- Browser automation crates or APIs: `thirtyfour`, `fantoccini`,
  `chromiumoxide`, `headless_chrome`, or browser WebDriver sessions.
- `wasm-bindgen-test` configured for a browser or tests tagged/named `e2e`,
  `browser`, `journey`, `a11y`, `perf`, or `security` that drive a browser.

### Integration rubric signals

- Files under top-level `tests/` that import the public crate and exercise a
  real process, network, filesystem, database, queue, or CLI boundary.
- Web/service harnesses: Axum/Rocket/Warp/Actix test clients, `reqwest` calls
  to a local/deployed URL, or TCP listeners bound during a test.
- Real adjacent dependencies: `sqlx::test`, Diesel/SeaORM connections,
  Redis/Kafka clients, `testcontainers`, or migrations.
- CLI black-box tests using `assert_cmd` / `Command::cargo_bin` with assertions
  on exit status, stdout/stderr, files, or process side effects.

### Unit rubric signals

- `#[cfg(test)] mod tests` beside the SUT or tests that call functions/types
  directly with in-memory values, fakes, stubs, or generated cases.
- Property tests whose generated values exercise an in-process invariant.
- No real browser, service process, network, database, or CLI process boundary.

## Test Double Classification

- Hand-written in-memory implementations of a trait are fakes, not mocks, when
  assertions target returned values or published side effects.
- `mockall`, custom recording fakes, or call counters are mocks only when the
  test verifies call counts, call order, or received arguments.
- `mockito` / `wiremock` are boundary stubs for outbound HTTP. They become a
  coverage smell only when the test claims provider-contract coverage.
- `serial_test` is a runner constraint, not a test double; inspect the global
  state it protects.

## Shared Smells (unit + integration)

### `rust.HC-1` -- expected value mirrors the SUT iterator pipeline

Applies to: unit, integration

Detection: expected values are built with the same `iter().map/filter/fold`,
parser, serializer, or collection transform visible in the SUT.

Rewrite: derive expected values from the requirement example, domain invariant,
fixture, or property-based invariant.

### `rust.HC-2` -- mock expectation is the only proof

Applies to: unit, integration

Detection: the only assertion verifies `mockall` expectations, call count,
call order, or recorded arguments on an owned collaborator.

Rewrite: assert the public result, state transition, emitted event, persisted
record, or boundary output.

### `rust.HC-3` -- spawned async work is not observed

Applies to: unit, integration. Specializes core `HC-13` / `I-HC-A13`.

Detection: a `tokio::spawn`, `async_std::task::spawn`, channel receiver, or
join handle is dropped while the test asserts before completion.

Rewrite: await the handle, assert the message/result, or expose a deterministic
completion signal. Also flag assertions inside a `std::thread::spawn` closure
whose `JoinHandle` is never `join()`ed, and an `async` test body whose future is
created but not `.await`ed.

### `rust.LC-1` -- broad `#[should_panic]`

Applies to: unit, integration. Specializes core `LC-13`.

Detection: `#[should_panic]` has no expected message or the test arranges many
possible panic sites before the assertion point.

Rewrite: assert the typed `Result` / error variant, or narrow the panic test to
one contract and expected panic message.

### `rust.LC-2` -- ignored or serial tests hide required conditions

Applies to: unit, integration. Specializes core `HC-15` / `I-HC-A14` when the condition is a host tool, and `SH-LC-8` when an early `return` silently skips.

Detection: `#[ignore]`, `serial_test`, or a runner profile is needed for the
test to pass but the opt-in command, global resource, or isolation reason is
not documented near the test or runner config.

Rewrite: name the required resource and command, or isolate the state so the
test can run with the normal suite.

### `rust.HC-7` -- sleeping or host-dependent unit test

Applies to: unit, integration (integration uses `I-HC-A12` / `I-HC-A14` / `I-LC-7`). Specializes core `HC-12`, `HC-14`, `HC-15`.

Detection:
- `std::thread::sleep` or `tokio::time::sleep` before an assertion on in-process
  work, or between racing operations to widen the window. Good forms:
  `tokio::time::pause()` / `advance(...)` (under `#[tokio::test(start_paused = true)]`),
  `std::sync::Barrier`, channels, or awaiting the `JoinHandle`.
- `std::process::Command::new("git"|"jq"|"docker"|...)` in a unit test, or a test
  that returns early (`if which::which("x").is_err() { return; }`) so it passes
  without running; prefer a provisioned fixture or an explicit failure.
- `chrono::Local`, `Local::now()`, `std::env::var("TZ"|"LANG")`, `std::env::current_dir()`,
  or `std::path::MAIN_SEPARATOR` / `std::path::Path::display()` built into an
  expected value; use `chrono::Utc` / a fixed offset, an injected clock, and
  literal expected separators per the contract.

Low confidence for `MAIN_SEPARATOR` and `current_dir()` when the SUT itself
exposes platform paths as its contract.

### `rust.POS-1` -- contract-derived table or property cases

Applies to: unit, integration

Detection: table-driven cases or `proptest`/`quickcheck` invariants name the
boundary, equivalence class, or algebraic property they prove.

### `rust.POS-2` -- fake over interaction mock

Applies to: unit, integration

Detection: a trait fake, temporary directory, fake clock, in-memory repository,
or channel receiver lets the test assert an observable result.

## Carve-Outs

- Do not flag `#[cfg(test)] mod tests` or `use super::*` by itself; in-module
  tests are idiomatic. Flag only when the asserted behavior is private-helper
  coupling rather than a public contract.
- Do not flag `assert!(result.is_ok())` when the entire documented contract is
  "operation completes without error" and there is no value-bearing output.
- Do not route doctests to integration solely because they are outside
  `#[cfg(test)]`. Cargo/rustdoc doctests are documentation examples; classify
  them by the behavior and boundary they exercise, and report compile-only
  examples as weak evidence for value-bearing behavior.
