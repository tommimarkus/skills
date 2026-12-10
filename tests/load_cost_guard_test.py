# lean-audit:dup-intentional — parallel per-case test bodies kept literal for readability
import contextlib, io, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

from tests.surface_test_lib import isolated_git_env, load_leanaudit_module, run_git

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = (
    REPO_ROOT / "souroldgeezer-audit" / "skills" / "lean-audit" / "references" / "scripts"
)

GUARD_LOAD_COST = SCRIPTS / "leanaudit" / "guard_load_cost.py"
guard = load_leanaudit_module("leanaudit_guard_load_cost", GUARD_LOAD_COST)

GUARD_SCRIPT = str(SCRIPTS / "load_cost_guard.py")


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _run_guard_raw(payload):
    """Run the guard script as a subprocess, return the CompletedProcess."""
    return subprocess.run(
        [sys.executable, GUARD_SCRIPT],
        input=json.dumps(payload),
        capture_output=True, text=True,
    )


def _run_guard(payload):
    """Run the guard script as a subprocess, return (exit_code, stdout_lines)."""
    result = _run_guard_raw(payload)
    lines = [l for l in result.stdout.splitlines() if l.strip()]
    return result.returncode, lines


def _init_git_repo(root: Path):
    """Initialise a git repo in root, add all files, and make one commit."""
    for cmd in [
        ["git", "init"],
        ["git", "config", "user.email", "test@test.com"],
        ["git", "config", "user.name", "Test"],
        ["git", "add", "-A"],
        ["git", "commit", "-m", "init"],
    ]:
        subprocess.run(cmd, cwd=str(root), check=True,
                       capture_output=True, text=True, env=isolated_git_env())


# ---------------------------------------------------------------------------
# post_edit_content
# ---------------------------------------------------------------------------

class PostEditContentTest(unittest.TestCase):
    def test_write_returns_full_content(self):
        self.assertEqual(guard.post_edit_content("Write", {"content": "X"}, "old"), "X")

    def test_edit_applies_replacement(self):
        self.assertEqual(
            guard.post_edit_content("Edit", {"old_string": "a", "new_string": "b"}, "a c"),
            "b c")

    def test_unknown_tool_returns_none(self):
        self.assertIsNone(guard.post_edit_content("Bash", {"command": "ls"}, ""))

    def test_multiedit_applies_edits_sequentially(self):
        edits = [
            {"old_string": "foo", "new_string": "bar"},
            {"old_string": "baz", "new_string": "qux"},
        ]
        result = guard.post_edit_content("MultiEdit", {"edits": edits}, "foo baz")
        self.assertEqual(result, "bar qux")

    def test_multiedit_empty_edits_returns_current(self):
        result = guard.post_edit_content("MultiEdit", {"edits": []}, "unchanged")
        self.assertEqual(result, "unchanged")

    def test_antigravity_write_and_edit_file_return_expected_content(self):
        self.assertEqual(
            guard.post_edit_content("write_file", {"Content": "new"}, "old"), "new"
        )
        self.assertEqual(
            guard.post_edit_content(
                "write_file", {"Content": " suffix", "Append": True}, "base"
            ),
            "base suffix",
        )
        self.assertEqual(
            guard.post_edit_content(
                "edit_file", {"Target": "foo", "Replacement": "bar"}, "foo and foo"
            ),
            "bar and bar",
        )


# ---------------------------------------------------------------------------
# decide() — unit tests
# ---------------------------------------------------------------------------

class GuardDecisionTest(unittest.TestCase):
    def _fixture(self, root: Path, skill_md: str, *, codes: list, sections: list,
                 patterns: list, linked: dict | None = None) -> tuple[Path, Path, Path]:
        """Write SKILL.md (+ any linked files), a base.json baseline, and a
        pat.json pattern list under root; return their paths."""
        (root / "SKILL.md").write_text(skill_md)
        for name, text in (linked or {}).items():
            (root / name).write_text(text)
        base = root / "base.json"
        base.write_text(json.dumps({"codes": codes, "sections": sections}))
        patterns_path = root / "pat.json"
        patterns_path.write_text(json.dumps(patterns))
        return root / "SKILL.md", base, patterns_path

    def test_advises_when_edit_retires_a_smell_code(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_md, base, patterns = self._fixture(
                root, "# S\n[c](c.md)\nHC-1 here\n",
                codes=["HC-1", "LA-PUC-1"], sections=["S", "Sec"],
                patterns=["\\bHC-\\d+", "LA-PUC-\\d+"],
                linked={"c.md": "## Sec\nLA-PUC-1 token\n"})
            decision = guard.decide(
                target=root / "c.md", new_content="## Sec\n(removed)\n",
                skill_md=skill_md, baseline=base, patterns=patterns)
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_allows_when_nothing_unreachable(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_md, base, patterns = self._fixture(
                root, "# S\n[c](c.md)\n",
                codes=["LA-PUC-1"], sections=["S", "Sec"], patterns=["LA-PUC-\\d+"],
                linked={"c.md": "## Sec\nLA-PUC-1 token\n"})
            self.assertIsNone(guard.decide(
                target=root / "c.md", new_content="## Sec\nLA-PUC-1 still here\n",
                skill_md=skill_md, baseline=base, patterns=patterns))

    def test_advises_when_edit_removes_a_load_route(self):
        """Removing a Load-Map link from SKILL.md must shrink the closure and
        cause codes in the orphaned file to become unreachable (Fix C)."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_md, base, patterns = self._fixture(
                root, "# S\n[c](c.md)\nHC-1 here\n",
                codes=["HC-1", "LA-PUC-2"], sections=["S", "Sec"],
                patterns=["\\bHC-\\d+", "LA-PUC-\\d+"],
                linked={"c.md": "## Sec\nLA-PUC-2 token\n"})
            # edit removes the link to c.md → LA-PUC-2 becomes orphaned
            decision = guard.decide(
                target=root / "SKILL.md",
                new_content="# S\nHC-1 here\n(no link to c.md)\n",
                skill_md=skill_md, baseline=base, patterns=patterns)
            self.assertIsNotNone(decision,
                "expected advisory when a load route is removed")
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_denies_when_edit_introduces_dangling_pointer(self):
        """An edit introducing a dangling pointer must deny (Fix C)."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_md, base, patterns = self._fixture(
                root, "# S\n", codes=[], sections=["S"], patterns=[])
            # edit adds a pointer to a non-existent file
            decision = guard.decide(
                target=root / "SKILL.md",
                new_content="# S\n[broken](does-not-exist.md)\n",
                skill_md=skill_md, baseline=base, patterns=patterns)
            self.assertIsNotNone(decision,
                "expected deny when edit introduces a dangling pointer")
            self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_external_link_target_is_not_read_for_fidelity(self):
        with tempfile.TemporaryDirectory() as d:
            parent = Path(d)
            root = parent / "repo"
            root.mkdir()
            skill_md, base, patterns = self._fixture(
                root, "# S\n[out](../outside.md)\n", codes=[], sections=["S"], patterns=[]
            )
            (parent / "outside.md").write_text("# OUTSIDE-GUARD-CANARY\n", encoding="utf-8")

            decision = guard.decide(
                target=skill_md,
                new_content=skill_md.read_text(encoding="utf-8"),
                skill_md=skill_md,
                baseline=base,
                patterns=patterns,
                source_root=root,
            )

        self.assertIsNotNone(decision)
        reason = decision["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("pointer", reason)
        self.assertNotIn("OUTSIDE-GUARD-CANARY", reason)


# ---------------------------------------------------------------------------
# cost_warn_decision
# ---------------------------------------------------------------------------

class GuardCostWarnTest(unittest.TestCase):
    def test_warn_payload_allows_and_names_scenario(self):
        out = guard.cost_warn_decision(["lookup-functions: per-use cost grew 900 tokens"])
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        self.assertIn("lookup-functions", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_no_warn_returns_none(self):
        self.assertIsNone(guard.cost_warn_decision([]))


# ---------------------------------------------------------------------------
# main() integration — subprocess-driven
# ---------------------------------------------------------------------------

class MainIntegrationTest(unittest.TestCase):
    """Integration tests driving main() via subprocess with real stdin JSON."""

    def _mk_skill(self, root: Path, skill_name: str = "myskill"):
        """Create a minimal skill structure under root/<skill_name>/."""
        skill_dir = root / skill_name
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text("# S\n[c](c.md)\nHC-1 here\n")
        (skill_dir / "c.md").write_text("## Sec\nLA-PUC-1 token\n")
        tests_dir = root / "tests" / "skill_load_cost"
        tests_dir.mkdir(parents=True, exist_ok=True)
        baselines_dir = tests_dir / "baselines"
        baselines_dir.mkdir(exist_ok=True)
        (tests_dir / "code_patterns.json").write_text(
            json.dumps(["\\bHC-\\d+", "LA-PUC-\\d+"]))
        (baselines_dir / f"{skill_name}.json").write_text(
            json.dumps({"codes": ["HC-1", "LA-PUC-1"], "sections": ["S", "Sec"]}))
        return skill_dir

    def _write_cost_data(self, root: Path, skill_name: str, snapshot: int | None = 1):
        tests_dir = root / "tests" / "skill_load_cost"
        (tests_dir / "scenarios.json").write_text(
            json.dumps([
                {
                    "id": f"{skill_name}-surface",
                    "skill": skill_name,
                    "files": [f"{skill_name}/c.md"],
                }
            ])
        )
        if snapshot is not None:
            (tests_dir / "cost-snapshot.json").write_text(
                json.dumps({f"{skill_name}-surface": snapshot})
            )

    def _run_guard_and_parse(self, payload: dict, *, exit_msg: str, lines_msg: str) -> tuple[dict, list]:
        code, lines = _run_guard(payload)
        self.assertEqual(code, 0, exit_msg)
        self.assertTrue(lines, lines_msg)
        return json.loads(lines[0]), lines

    def _assert_silent_fail_open(self, payload: dict, msg: str) -> None:
        """Run the guard and assert exit 0 with exactly empty stdout and stderr."""
        result = _run_guard_raw(payload)
        self.assertEqual(result.returncode, 0, msg)
        self.assertEqual(result.stdout, "", msg)
        self.assertEqual(result.stderr, "", msg)

    # -- PreToolUse: inventory changes are advisory --

    def test_pretooluse_inventory_change_is_advisory(self):
        """PreToolUse payload that drops a code → advisory decision on stdout, exit 0."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_dir = self._mk_skill(root)
            payload = {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": str(skill_dir / "c.md"),
                    "old_string": "LA-PUC-1 token",
                    "new_string": "(removed)",
                },
                "cwd": str(root),
            }
            out, lines = self._run_guard_and_parse(
                payload,
                exit_msg="guard must exit 0 (fail-open contract)",
                lines_msg="expected at least one output line")
            self.assertEqual(
                out["hookSpecificOutput"]["permissionDecision"], "allow",
                f"expected advisory, got: {lines}")

    # -- PreToolUse: non-skill path → no output --

    def test_pretooluse_non_skill_fail_open(self):
        """PreToolUse to a non-skill .md → no deny output, exit 0."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "README.md").write_text("# README\n")
            tests_dir = root / "tests" / "skill_load_cost"
            tests_dir.mkdir(parents=True)
            (tests_dir / "code_patterns.json").write_text(json.dumps([]))
            payload = {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": str(root / "README.md"),
                    "old_string": "# README",
                    "new_string": "# Changed",
                },
                "cwd": str(root),
            }
            # Must be fully silent: no deny decision and no stray output
            self._assert_silent_fail_open(payload, "non-skill path must stay silent")

    def test_pretooluse_cost_and_inventory_warnings_share_one_envelope(self):
        for retire_code in (False, True):
            with self.subTest(retire_code=retire_code), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                skill_dir = self._mk_skill(root)
                self._write_cost_data(root, "myskill", snapshot=None)
                replacement = "Rule deliberately retired" if retire_code else "LA-PUC-1 token"
                payload = {
                    "tool_name": "Edit",
                    "tool_input": {
                        "file_path": str(skill_dir / "c.md"),
                        "old_string": "LA-PUC-1 token",
                        "new_string": replacement + "\n" + ("extra " * 250),
                    },
                    "cwd": str(root),
                }
                result = _run_guard_raw(payload)
                self.assertEqual(result.returncode, 0, result.stderr)
                hook = json.loads(result.stdout)["hookSpecificOutput"]
                self.assertEqual(hook["permissionDecision"], "allow")
                self.assertIn("pending edit", hook["permissionDecisionReason"])
                self.assertNotIn("snapshot", hook["permissionDecisionReason"])
                if retire_code:
                    self.assertIn("inventory advisory", hook["permissionDecisionReason"])

    def test_pretooluse_neutral_edit_does_not_report_preexisting_snapshot_drift(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_dir = self._mk_skill(root)
            target = skill_dir / "c.md"
            target.write_text("## Sec\nLA-PUC-1 token\n" + ("existing " * 250))
            self._write_cost_data(root, "myskill", snapshot=1)
            payload = {
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": str(target),
                    "old_string": "LA-PUC-1 token",
                    "new_string": "LA-PUC-1 token",
                },
                "cwd": str(root),
            }

            code, lines = _run_guard(payload)

            self.assertEqual(code, 0)
            self.assertEqual(lines, [])

    # -- Stop: inventory and reference diagnostics cannot block completion --

    def test_stop_mode_inventory_and_broken_reference_notifications_never_block(self):
        """Inventory loss and reference defects remain visible without blocking completion."""
        for change in ("edit", "delete", "staged-delete"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                skill_dir = self._mk_skill(root, "lean-skill")
                _init_git_repo(root)
                target = skill_dir / "c.md"
                if change == "edit":
                    target.write_text("## Sec\n(code removed)\n", encoding="utf-8")
                else:
                    target.unlink()
                    if change == "staged-delete":
                        run_git(root, "add", "--", "lean-skill/c.md")

                payload = {"hook_event_name": "Stop", "cwd": str(root)}
                code, lines = _run_guard(payload)
                self.assertEqual(code, 0)
                notice = "\n".join(lines)
                self.assertIn("LA-PUC-1", notice)
                self.assertNotIn('"decision": "block"', notice)
                if change != "edit":
                    self.assertIn("dangling pointer", notice)

    def test_registered_host_stop_commands_report_without_blocking(self):
        # Successor to procedural Stop-hook tests: execute the actual retained wiring.
        for config in (".codex/hooks.json", ".claude/settings.json"):
            with self.subTest(config=config), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                skill = self._mk_skill(root)
                wrapper = root / "scripts/agent-hooks/stop-lean-cost.sh"
                wrapper.parent.mkdir(parents=True)
                shutil.copy2(REPO_ROOT / "scripts/agent-hooks/stop-lean-cost.sh", wrapper)
                bundled = root / SCRIPTS.relative_to(REPO_ROOT)
                shutil.copytree(SCRIPTS, bundled, ignore=shutil.ignore_patterns("__pycache__"))
                _init_git_repo(root)
                (skill / "c.md").write_text("# Deliberately renamed\n", encoding="utf-8")
                settings = json.loads((REPO_ROOT / config).read_text())
                commands = [hook["command"] for group in settings["hooks"]["Stop"]
                            for hook in group["hooks"]]
                for command in commands:
                    result = subprocess.run(
                        ["bash", "-c", command], cwd=root, text=True, capture_output=True,
                        input=json.dumps({"hook_event_name": "Stop", "cwd": str(root)}),
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("LA-PUC-1", result.stdout)
                    self.assertNotIn('"decision": "block"', result.stdout)

    def test_stop_mode_unrelated_deletion_is_silent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self._mk_skill(root)
            unrelated = root / "notes.md"
            unrelated.write_text("# Notes\n", encoding="utf-8")
            _init_git_repo(root)
            unrelated.unlink()
            code, lines = _run_guard({"hook_event_name": "Stop", "cwd": str(root)})
            self.assertEqual(code, 0)
            self.assertEqual(lines, [])

    # -- Stop-mode: fail-open when no git repo --

    def test_stop_mode_fail_open_no_git_repo(self):
        """Stop event in a non-git directory → no output, exit 0 (fail-open)."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            # No git init → git diff will fail → fail-open
            payload = {"cwd": str(root)}
            # Must be fully silent: no block decision and no stray output
            self._assert_silent_fail_open(payload, "no-git case must stay silent")

    def test_antigravity_pretooluse_and_stop_emit_valid_antigravity_json(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skill_dir = self._mk_skill(root, "lean-skill")
            _init_git_repo(root)
            pre_payload = {
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": str(skill_dir / "SKILL.md"),
                        "Target": "[c](c.md)",
                        "Replacement": "[c](missing-target.md)",
                    },
                },
                "workspacePaths": [str(root)],
            }
            pre_out, _ = self._run_guard_and_parse(
                pre_payload,
                exit_msg="antigravity PreToolUse must exit 0",
                lines_msg="expected JSON decision for broken pointer",
            )
            self.assertEqual(pre_out["decision"], "deny")
            self.assertIn("dangling pointer", pre_out["reason"])

            (skill_dir / "c.md").write_text("## Sec\n(code removed)\n", encoding="utf-8")
            stop_payload = {
                "terminationReason": "NO_TOOL_CALL",
                "workspacePaths": [str(root)],
            }
            stop_out, _ = self._run_guard_and_parse(
                stop_payload,
                exit_msg="antigravity Stop must exit 0",
                lines_msg="expected valid JSON object on stdout",
            )
            self.assertEqual(stop_out["decision"], "allow")
            self.assertIn("LA-PUC-1", stop_out["reason"])


class CommittedBaselinesStopModeTest(unittest.TestCase):
    """Guard/test closure parity on the real repo (issue #75): for every skill
    with a committed baseline, the guard's own Stop-mode check must stay silent
    (no block decision) on a clean tree. This is the whitespace-only-edit
    acceptance run as a test — if a baseline protects content the guard's link
    closure cannot reach, this fails with the permanent phantom regressions the
    guard would otherwise emit on every session. Cost advisories are allowed."""

    def test_stop_mode_silent_for_every_committed_baseline(self):
        baselines = sorted(
            (REPO_ROOT / "tests" / "skill_load_cost" / "baselines").glob("*.json")
        )
        self.assertTrue(baselines, "no committed baselines found")
        for bl in baselines:
            with self.subTest(skill=bl.stem):
                matches = sorted(
                    REPO_ROOT.glob(f"souroldgeezer-*/skills/{bl.stem}/SKILL.md")
                )
                self.assertEqual(
                    len(matches), 1,
                    f"baseline {bl.stem!r} must map to exactly one SKILL.md",
                )
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = guard._run_stop_mode_with_changed(
                        [str(matches[0])], REPO_ROOT
                    )
                self.assertEqual(rc, 0)
                out = buf.getvalue()
                self.assertNotIn(
                    '"decision": "block"', out,
                    f"guard blocks {bl.stem} on an unchanged tree:\n{out[:2000]}",
                )


if __name__ == "__main__":
    unittest.main()
