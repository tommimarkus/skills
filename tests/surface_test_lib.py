"""Shared helpers for the repo's surface tests (paths, file reads, per-stack packs)."""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from collections.abc import Mapping
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def read_jsonl(path: str) -> list[dict]:
    return [json.loads(line) for line in read(path).splitlines() if line.strip()]


def compact(text: str) -> str:
    return " ".join(text.split())


_HEADING_LINE = re.compile(r"^(#{1,6})\s")


def section(text: str, heading: str) -> str:
    """The span from the heading line to the next heading of the same or higher level.

    `heading` is the heading's leading text (`"## Gate"`, or `"### `gha.HC-1`"` for a
    heading that goes on to carry a title); a line matches when it equals `heading` or
    continues it after a space, so a closing backtick keeps `HC-1` from matching `HC-10`.
    Headings inside fenced code blocks are not headings. Raises AssertionError naming
    the heading when absent."""
    level = len(heading) - len(heading.lstrip("#"))
    assert level, f"not a Markdown heading: {heading!r}"
    lines = text.splitlines()
    start = None
    fenced = False
    for index, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        found = _HEADING_LINE.match(line)
        if start is None:
            if line == heading or line.startswith(heading + " "):
                start = index
        elif found and len(found.group(1)) <= level:
            return "\n".join(lines[start:index])
    if start is None:
        raise AssertionError(f"heading not found: {heading}")
    return "\n".join(lines[start:])


def assert_phrases(tc, text: str, phrases, *, heading: str | None = None) -> None:
    """Each phrase appears in `text` (or in its `heading` section) with whitespace
    compacted on both sides, one subTest per phrase; a failure names the phrase and
    heading rather than dumping the document."""
    scope = section(text, heading) if heading else text
    haystack = compact(scope)
    for phrase in phrases:
        with tc.subTest(phrase=phrase, heading=heading):
            tc.assertTrue(compact(phrase) in haystack, f"{phrase!r} missing from {heading or 'document'}")


def eval_ids(path: str) -> set[str]:
    """The set of case ids in an evals JSONL corpus. Shared by the synthetic
    eval-coverage checks here and in the per-stack surface tests."""
    return {record["id"] for record in read_jsonl(path)}


def load_script_module(name: str, path: Path):
    """Dynamically load a scripts/*.py file as an importable module, registering it
    in sys.modules under `name`. Shared by the tests that exercise repo scripts
    (version_stamp, lessons_issue, lessons_secret_scan, ...)
    directly rather than via a package import."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


LEAN_AUDIT_SCRIPTS = (
    REPO_ROOT / "souroldgeezer-audit" / "skills" / "lean-audit" / "references" / "scripts"
)


def load_leanaudit_module(name: str, path: Path):
    """Load a module that lives *inside* the lean-audit `leanaudit/` package (as
    opposed to one of the `references/scripts/*.py` shims). Every shim performs its
    own `sys.path.insert(0, .../scripts)` before importing, which is what lets
    `leanaudit`'s absolute `from leanaudit.X import Y` imports resolve — a package
    module loaded on its own skips that and raises `ModuleNotFoundError: leanaudit`
    unless some other test already happened to run first and leave the path
    inserted. This ensures `scripts/` is on `sys.path` (idempotently) before
    delegating to `load_script_module`, so callers are self-sufficient regardless of
    unittest discovery order. Shared by the tests that load a `leanaudit/*.py`
    module directly (lean_hook_cost, lean_guard, load_cost_guard, ...)."""
    scripts = str(LEAN_AUDIT_SCRIPTS)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return load_script_module(name, path)


def isolated_git_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a copy of `base` (default: os.environ) that hides the developer's global
    and system git config (commit.gpgsign, core.hooksPath, init.templateDir, ...), so
    fixture repos behave the same on every machine. Needs Git >= 2.32 for
    GIT_CONFIG_GLOBAL. Fixtures must set their own identity (local user.name/email)."""
    env = dict(os.environ if base is None else base)
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def run_git(cwd, *args: str) -> None:
    """Run a git command in cwd under isolated_git_env (no global/system git config),
    raising on failure. Shared by the tests that build throwaway git fixtures
    (version_stamp, lessons_issue, lean_engine, skill_architecture_report, ...)."""
    subprocess.run(["git", "-C", str(cwd), *args], check=True,
                    capture_output=True, text=True, env=isolated_git_env())


def write_fixture(path: Path, content: str) -> None:
    """Write a dedented text fixture, creating parent directories as needed. Shared by
    the tests that build throwaway repo/skill fixtures on disk (runtime-metadata-parity,
    skill-architecture-report, ...)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")


def classify_tp_fp_fn(expect_positive: bool, fired: bool, tp: int, fp: int, fn: int) -> tuple[int, int, int]:
    """Fold one gold-ledger case's (expected, fired) pair into running true/false
    positive/negative counts. Shared accumulator step for the calibration loops in
    lean_code_lens and lean_engine."""
    if expect_positive and fired:
        return tp + 1, fp, fn
    if expect_positive and not fired:
        return tp, fp, fn + 1
    if not expect_positive and fired:
        return tp, fp + 1, fn
    return tp, fp, fn


def assert_precision_recall_at_least(tc, tp: int, fp: int, fn: int, threshold: float = 0.90) -> None:
    """Compute precision/recall from true/false positive/negative counts and assert
    both meet the threshold. Shared by the gold-ledger calibration tests
    (lean_code_lens, lean_engine, ...)."""
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    tc.assertGreaterEqual(precision, threshold, f"precision {precision:.2f}")
    tc.assertGreaterEqual(recall, threshold, f"recall {recall:.2f}")


def run_ledger_calibration(engine, ledger_path, *, scan, expect_key, min_cases=12):
    """Drive a lean-engine detector over a JSONL calibration ledger.

    Shared by the markdown-engine and verbosity calibration gates, which differ
    only in which detector they call and which expectation key they read.
    `scan(files, registry, expect_source) -> bool` reports whether the detector
    fired on the case's source file. Returns (tp, fp, fn)."""
    text = Path(ledger_path).read_text(encoding="utf-8")
    cases = [json.loads(line) for line in text.splitlines() if line.strip()]
    assert len(cases) >= min_cases, f"ledger too small to calibrate: {len(cases)}"

    tp = fp = fn = 0
    for case in cases:
        files = {f["path"]: f["content"] for f in case["files"]}
        registry = engine.load_registry(None)
        if case.get("registry"):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / ".lean-audit.toml"
                path.write_text(case["registry"], encoding="utf-8")
                registry = engine.load_registry(path)
        fired = scan(files, registry, case["expect_source"])
        tp, fp, fn = classify_tp_fp_fn(case[expect_key], fired, tp, fp, fn)
    return tp, fp, fn


def assert_test_quality_stack_pack(tc, stack: str, core_markers: tuple[str, ...]) -> None:
    """The per-stack test-quality extension pack contract (index row, four files,
    stack-namespaced codes) shared by the java/rust/... surface tests."""
    index = read("souroldgeezer-audit/skills/test-quality-audit/extensions/index.md")
    for name in ("core", "unit", "integration", "e2e"):
        tc.assertIn(f"references/extensions/{stack}/{name}.md", index)
        rel = f"souroldgeezer-audit/skills/test-quality-audit/references/extensions/{stack}/{name}.md"
        tc.assertTrue((REPO_ROOT / rel).exists(), rel)
    core = read(f"souroldgeezer-audit/skills/test-quality-audit/references/extensions/{stack}/core.md")
    for marker in core_markers:
        tc.assertIn(marker, core)
    tc.assertIn(f"{stack}.HC-", core)
    tc.assertIn(f"{stack}.POS-", core)


def assert_stack_pack_grounding(tc, stack: str, display_name: str) -> None:
    """The index mentions the stack's display name and the unit/integration/e2e files
    carry the stack-namespaced HC-/I-HC-/E2E-HC- markers. Companion check to
    assert_test_quality_stack_pack shared by the java/rust/... surface tests."""
    index = read("souroldgeezer-audit/skills/test-quality-audit/extensions/index.md")
    tc.assertIn(display_name, index)

    unit = read(f"souroldgeezer-audit/skills/test-quality-audit/references/extensions/{stack}/unit.md")
    integration = read(f"souroldgeezer-audit/skills/test-quality-audit/references/extensions/{stack}/integration.md")
    e2e = read(f"souroldgeezer-audit/skills/test-quality-audit/references/extensions/{stack}/e2e.md")
    tc.assertIn(f"{stack}.HC-", unit)
    tc.assertIn(f"{stack}.I-HC-", integration)
    tc.assertIn(f"{stack}.E-HC-", e2e)


def assert_software_design_loads_stack_extension(tc, stack: str, display_name: str) -> None:
    """The software-design skill, extension-authoring procedure, and Claude agent all
    mention the stack's extension. Shared setup for the java/rust/typescript/...
    surface tests; stack-specific extension-content assertions stay in the caller."""
    skill = read("souroldgeezer-design/skills/software-design/SKILL.md")
    extension_authoring = read(
        "souroldgeezer-design/skills/software-design/references/procedures/extension-authoring.md"
    )
    claude_agent = read("souroldgeezer-design/agents/software-design.md")

    tc.assertIn(f"extensions/{stack}.md", skill)
    tc.assertIn(f"{stack}.md", extension_authoring)
    for text in (skill, claude_agent):
        tc.assertIn(display_name, text)


def assert_stack_has_synthetic_eval_coverage(
    tc,
    test_quality_trigger_id: str,
    test_quality_behavior_id: str,
    software_trigger_id: str,
    software_behavior_id: str,
) -> None:
    """The four-corpus (test-quality trigger/behavior, software-design trigger/behavior)
    synthetic eval coverage check shared by the java/rust/... surface tests."""
    test_quality_evals = "souroldgeezer-audit/skills/test-quality-audit/references/evals"
    software_evals = "souroldgeezer-design/skills/software-design/references/evals"

    tc.assertIn(test_quality_trigger_id, eval_ids(f"{test_quality_evals}/trigger-cases.jsonl"))
    tc.assertIn(test_quality_behavior_id, eval_ids(f"{test_quality_evals}/behavior-cases.jsonl"))
    tc.assertIn(software_trigger_id, eval_ids(f"{software_evals}/trigger-cases.jsonl"))
    tc.assertIn(software_behavior_id, eval_ids(f"{software_evals}/behavior-cases.jsonl"))


# --- devsecops-audit per-stack security packs ----------------------------
# Shared by the dotnet/python/jsts security-rules surface tests: each pins its
# own codes, cases, and URLs and leaves the reads and contracts to these helpers.

DEVSECOPS_EXTENSIONS = "souroldgeezer-audit/docs/security-reference/devsecops-extensions"
DEVSECOPS_REFERENCES = "souroldgeezer-audit/skills/devsecops-audit/references"


def devsecops_codes(prefix: str, first: int, last: int) -> list[str]:
    """The inclusive code run `prefix-first` .. `prefix-last`, e.g. ("pys.HC", 10, 14)."""
    return [f"{prefix}-{n}" for n in range(first, last + 1)]


def devsecops_pack_texts(pack: str) -> tuple[str, str, str]:
    """The (extension pack, smell catalog, source grounding) texts for one pack file."""
    return (
        read(f"{DEVSECOPS_EXTENSIONS}/{pack}"),
        read("souroldgeezer-audit/docs/security-reference/devsecops-smell-catalog.md"),
        read(f"{DEVSECOPS_REFERENCES}/source-grounding.md"),
    )


def assert_devsecops_codes_catalogued(tc, pack: str, catalog: str, codes, *, heading: bool = True) -> None:
    """Each code is defined in the pack — as a `### ` heading, or inline (`heading=False`)
    where the pack lists its positive signals as prose — and has its own catalog row."""
    for code in codes:
        tc.assertIn(f"### `{code}`" if heading else f"`{code}`", pack)
        tc.assertIn(f"| `{code}` |", catalog)


def assert_devsecops_golden_cases(tc, target: str, expected: dict) -> None:
    """Golden cases keep their target, codes, and severity. `expected` maps a case id
    to (expected_codes, forbidden_codes, expected_severity)."""
    cases = {
        case["id"]: case
        for case in read_jsonl(f"{DEVSECOPS_REFERENCES}/golden-corpus/devsecops-audit-cases.jsonl")
    }
    for case_id, (codes, forbidden, severity) in expected.items():
        case = cases[case_id]
        tc.assertEqual(target, case["target"])
        tc.assertEqual(codes, case["expected_codes"])
        tc.assertEqual(forbidden, case["forbidden_codes"])
        tc.assertEqual(severity, case["expected_severity"])


def devsecops_synthetic_behavior_case(tc, case_id: str) -> dict:
    """The named behavior eval case, asserted synthetic and free of third-party text."""
    case = next(
        item for item in read_jsonl(f"{DEVSECOPS_REFERENCES}/evals/behavior-cases.jsonl")
        if item["id"] == case_id
    )
    tc.assertEqual("synthetic", case["source_kind"])
    tc.assertFalse(case["contains_third_party_text"])
    return case


def assert_devsecops_rule_set(tc, spec: dict) -> None:
    """One per-stack rule set's contract, driven by a string-keyed `spec` so each
    stack's surface test declares data instead of repeating assertion logic:

    - `pack` (extension file name); `codes` defined as `### ` headings and optional
      `inline_codes` defined inline, each with its own smell-catalog row;
    - optional `pack_text` / `pack_absent` / `grounding_text` strings;
    - optional `urls`, cited in the grounding and, unless `urls_in_pack` is false,
      in the pack;
    - optional `golden_target` + `golden_cases` (see assert_devsecops_golden_cases);
    - `behavior_case`, with optional `source_url`, exact `required_checks`,
      substring `check_mentions`, and exact `forbidden_behaviors`."""
    pack, catalog, grounding = devsecops_pack_texts(spec["pack"])
    assert_devsecops_codes_catalogued(tc, pack, catalog, spec["codes"])
    assert_devsecops_codes_catalogued(tc, pack, catalog, spec.get("inline_codes", ()), heading=False)
    pack_compact, grounding_compact = compact(pack), compact(grounding)
    for text in spec.get("pack_text", ()):
        tc.assertIn(compact(text), pack_compact)
    for text in spec.get("pack_absent", ()):
        tc.assertNotIn(compact(text), pack_compact)
    for text in spec.get("grounding_text", ()):
        tc.assertIn(compact(text), grounding_compact)
    url_texts = (grounding_compact, pack_compact) if spec.get("urls_in_pack", True) else (grounding_compact,)
    for url in spec.get("urls", ()):
        for text in url_texts:
            tc.assertIn(url, text)
    if "golden_cases" in spec:
        assert_devsecops_golden_cases(tc, spec["golden_target"], spec["golden_cases"])
    case = devsecops_synthetic_behavior_case(tc, spec["behavior_case"])
    if "source_url" in spec:
        tc.assertEqual(spec["source_url"], case["source_url"])
    for check in spec.get("required_checks", ()):
        tc.assertIn(check, case["required_checks"])
    for mention in spec.get("check_mentions", ()):
        tc.assertTrue(any(mention in check for check in case["required_checks"]), mention)
    for behavior in spec.get("forbidden_behaviors", ()):
        tc.assertIn(behavior, case["forbidden_behaviors"])


def assert_devsecops_rule_sets(tc, *specs: dict) -> None:
    """Check each rule-set spec in its own subTest, labelled by its behavior case."""
    for spec in specs:
        with tc.subTest(rule_set=spec["behavior_case"]):
            assert_devsecops_rule_set(tc, spec)


# --- ip-hygiene criterion/corpus authority -------------------------------
# The skill's reference files are the single authority for which criteria
# exist. Several surfaces restate that set or the corpus size; each one is
# checked against these helpers rather than carrying its own copy.

IP_HYGIENE_REFERENCES = REPO_ROOT / "souroldgeezer-audit/skills/ip-hygiene/references"
IP_CRITERION_DEFINITION = re.compile(r"^- \*\*`(IP-[A-Z]+-\d+) ", re.MULTILINE)

# Deliberate tripwire against silent corpus truncation, stated once.
# Cases 043-052 carry the source-code lane.
IP_CORPUS_SIZE = 52


def ip_defined_criteria() -> set[str]:
    """Every criterion the ip-hygiene reference files define, parsed from the
    canonical `- **`IP-FAM-N Title`:**` bullet each definition uses."""
    codes = {
        code
        for path in sorted(IP_HYGIENE_REFERENCES.glob("*.md"))
        for code in IP_CRITERION_DEFINITION.findall(path.read_text(encoding="utf-8"))
    }
    assert codes, "no criterion definitions parsed — the bullet form has changed"
    return codes


def capability_binding_document(plan, evidence):
    """The planning-capability-binding-v1 document for `plan`: one codex binding per leaf."""
    return {
        "schema": "planning-capability-binding-v1",
        "plan_sha256": hashlib.sha256(
            json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "bindings": [
            {
                "step_id": leaf["id"],
                "host": "codex",
                "executor": "gpt-5.6-terra",
                "requirements": leaf["capability_requirements"],
                "evidence": [evidence],
            }
            for leaf in plan["leaves"]
        ],
    }


def worktree_result(action, repo_root, branch, worktree):
    """The planning-worktree-result-v1 document of an integrate or cleanup, fixed commits."""
    integrated = "b" * 40
    value = {
        "schema": "planning-worktree-result-v1",
        "ok": True,
        "action": action,
        "repo_root": str(repo_root),
        "target": "main",
        "branch": branch,
        "worktree": str(worktree),
        "source_commit": "a" * 40,
        "rebased_commit": integrated,
        "parent_before": "c" * 40,
        "parent_after": integrated,
    }
    if action == "cleanup":
        value["parent_commit"] = integrated
    return value
