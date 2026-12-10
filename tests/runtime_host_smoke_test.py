# lean-audit:dup-intentional — host-profile fixtures intentionally mirror the
# two runtime command surfaces; each literal command and payload is test evidence.
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from tests.surface_test_lib import REPO_ROOT, isolated_git_env, load_script_module

SCRIPT = REPO_ROOT / "scripts" / "check-runtime-host-smoke.py"
smoke = load_script_module("runtime_host_smoke", SCRIPT)


class FakeCliRunner:
    """In-process CLI double that materializes realistic isolated install trees."""

    def __init__(self, repo: Path, *, aliased_paths: bool = False, native_copilot: bool = False) -> None:
        self.repo = repo
        self.aliased_paths = aliased_paths
        self.native_copilot = native_copilot
        self.calls: list[tuple[tuple[str, ...], dict[str, str]]] = []
        self.codex_installs: dict[str, Path] = {}
        self.claude_installs: dict[str, Path] = {}
        self.copilot_installs: dict[str, Path] = {}

    @staticmethod
    def completed(argv, stdout: str = "", stderr: str = "", returncode: int = 0):
        return subprocess.CompletedProcess(list(argv), returncode, stdout, stderr)

    def install(self, host: str, name: str, root: Path) -> tuple[Path, str]:
        if host == "copilot":
            manifest_path = self.repo / name / "plugin.json"
        else:
            manifest_dir = ".codex-plugin" if host == "codex" else ".claude-plugin"
            manifest_path = self.repo / name / manifest_dir / "plugin.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        version = manifest["version"]
        if host == "copilot":
            destination = root / "installed-plugins" / smoke.MARKETPLACE / name
        else:
            destination = root / "plugins" / "cache" / smoke.MARKETPLACE / name / version
        shutil.copytree(self.repo / name, destination)
        return destination, version

    def __call__(
        self,
        argv,
        *,
        cwd: Path,
        env,
        input_text=None,
        timeout=120,
    ):
        del cwd, input_text, timeout
        args = tuple(str(value) for value in argv)
        child_env = dict(env)
        self.calls.append((args, child_env))

        if args == ("codex", "--version"):
            return self.completed(args, "codex-cli 99.0.0\n")
        if args == ("claude", "--version"):
            return self.completed(args, "99.0.0 (Claude Code)\n")
        if args == ("copilot", "--version"):
            return self.completed(args, "GitHub Copilot CLI 99.0.0\n")

        if args[:4] == ("codex", "plugin", "marketplace", "add"):
            root = Path(child_env["CODEX_HOME"])
            (root / ".tmp" / "marketplaces").mkdir(parents=True, exist_ok=True)
            return self.completed(
                args,
                json.dumps(
                    {
                        "marketplaceName": smoke.MARKETPLACE,
                        "installedRoot": str(self.repo),
                        "alreadyAdded": False,
                    }
                ),
            )
        if args[:3] == ("codex", "plugin", "add"):
            name = args[3].split("@", 1)[0]
            path, version = self.install("codex", name, Path(child_env["CODEX_HOME"]))
            self.codex_installs[name] = path
            return self.completed(
                args,
                json.dumps(
                    {
                        "pluginId": f"{name}@{smoke.MARKETPLACE}",
                        "name": name,
                        "marketplaceName": smoke.MARKETPLACE,
                        "version": version,
                        "installedPath": str(path),
                    }
                ),
            )
        if args == ("codex", "plugin", "list", "--json"):
            records = []
            for name, path in self.codex_installs.items():
                version = path.name
                records.append(
                    {
                        "pluginId": f"{name}@{smoke.MARKETPLACE}",
                        "name": name,
                        "marketplaceName": smoke.MARKETPLACE,
                        "version": version,
                        "installed": True,
                        "enabled": True,
                        "source": {"source": "local", "path": str(self.repo / name)},
                    }
                )
            return self.completed(args, json.dumps({"installed": records}))
        if args[:3] == ("codex", "debug", "prompt-input"):
            lines = []
            for index, (name, path) in enumerate(self.codex_installs.items()):
                if self.aliased_paths:
                    lines.append(f"- `r{index}` = `{path / 'skills'}`")
                for skill_path in sorted((path / "skills").glob("*/SKILL.md")):
                    displayed = (
                        f"r{index}/{skill_path.parent.name}/SKILL.md"
                        if self.aliased_paths else str(skill_path)
                    )
                    lines.append(f"- {name}:{skill_path.parent.name}: fake (file: {displayed})")
            payload = [
                {
                    "type": "message",
                    "content": [{"type": "input_text", "text": "\n".join(lines)}],
                }
            ]
            return self.completed(args, json.dumps(payload))
        if args == ("codex", "plugin", "--help"):
            return self.completed(args, "Commands:\n  add\n  list\n  marketplace\n  remove\n")

        if args[:4] == ("claude", "plugin", "marketplace", "add"):
            root = Path(child_env["CLAUDE_CONFIG_DIR"])
            root.mkdir(parents=True, exist_ok=True)
            (root / ".claude.json").write_text("{}\n", encoding="utf-8")
            return self.completed(args, "Successfully added marketplace\n")
        if args[:3] == ("claude", "plugin", "install"):
            name = args[3].split("@", 1)[0]
            path, _ = self.install("claude", name, Path(child_env["CLAUDE_CONFIG_DIR"]))
            self.claude_installs[name] = path
            return self.completed(args, "Successfully installed plugin\n")
        if args == ("claude", "plugin", "list", "--json"):
            records = []
            for name, path in self.claude_installs.items():
                records.append(
                    {
                        "id": f"{name}@{smoke.MARKETPLACE}",
                        "version": path.name,
                        "scope": "user",
                        "enabled": True,
                        "installPath": str(path),
                    }
                )
            return self.completed(args, json.dumps(records))
        if args[:4] == ("claude", "plugin", "validate", "--strict"):
            return self.completed(args, "Validation passed\n")
        if args[:3] == ("claude", "plugin", "details"):
            name = args[3].split("@", 1)[0]
            path = self.claude_installs[name]
            skills = sorted(item.parent.name for item in (path / "skills").glob("*/SKILL.md"))
            agents = sorted(item.stem for item in (path / "agents").glob("*.md"))
            details = (
                f"{name} {path.name}\n"
                "Component inventory\n"
                f"  Skills ({len(skills)})  {', '.join(skills)}\n"
                f"  Agents ({len(agents)})  {', '.join(agents)}\n"
            )
            return self.completed(args, details)

        if args[:4] == ("copilot", "plugin", "marketplace", "add"):
            root = Path(child_env["COPILOT_HOME"])
            root.mkdir(parents=True, exist_ok=True)
            (root / "config.json").write_text("{}\n", encoding="utf-8")
            return self.completed(args, f'Marketplace "{smoke.MARKETPLACE}" added successfully.\n')
        if args[:3] == ("copilot", "plugin", "install"):
            name = args[3].split("@", 1)[0]
            path, _ = self.install("copilot", name, Path(child_env["COPILOT_HOME"]))
            self.copilot_installs[name] = path
            return self.completed(args, f'Plugin "{name}" installed successfully. Installed 1 skill.\n')
        if args == ("copilot", "plugin", "list"):
            lines = ["Installed plugins:"]
            for name, path in self.copilot_installs.items():
                manifest = json.loads((path / "plugin.json").read_text(encoding="utf-8"))
                lines.append(f"  • {name}@{smoke.MARKETPLACE} (v{manifest['version']})")
            return self.completed(args, "\n".join(lines) + "\n")
        if args == ("copilot", "mcp", "list", "--json"):
            architecture = self.copilot_installs["souroldgeezer-architecture"]
            manifest = json.loads((architecture / "plugin.json").read_text(encoding="utf-8"))
            mcp_path = architecture / manifest["mcpServers"].removeprefix("./")
            server = json.loads(mcp_path.read_text(encoding="utf-8"))["dediren"]
            if self.native_copilot:
                server = json.loads((architecture / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["dediren"]
                data = Path(child_env["COPILOT_HOME"]) / "plugin-data" / smoke.MARKETPLACE / "souroldgeezer-architecture"
                server["env"] = {key: str(data) for key in (
                    "PLUGIN_DATA", "COPILOT_PLUGIN_DATA", "CLAUDE_PLUGIN_DATA"
                )}
            server["env"] = {
                **server.get("env", {}),
                "CLAUDE_PLUGIN_ROOT": str(architecture),
                "COPILOT_PLUGIN_ROOT": str(architecture),
                "PLUGIN_ROOT": str(architecture),
            }
            server["sourcePlugin"] = "souroldgeezer-architecture"
            server["sourcePluginVersion"] = manifest["version"]
            server["source"] = "plugin"
            server["enabled"] = True
            return self.completed(args, json.dumps({"mcpServers": {"dediren": server}}))

        return self.completed(args, stderr=f"unexpected fake CLI call: {args}", returncode=64)


class RuntimeHostSmokeTest(unittest.TestCase):
    def test_plugin_validator_preserves_host_specific_commands(self) -> None:
        calls = []

        def fake_runner(argv, **kwargs):
            calls.append((tuple(argv), kwargs))
            return subprocess.CompletedProcess(list(argv), 0, "", "")

        plugin_dir = REPO_ROOT / "souroldgeezer-audit"
        smoke.validate_plugin(
            fake_runner,
            plugin_dir,
            host="Codex",
            cwd=REPO_ROOT,
            env=os.environ,
        )
        smoke.validate_plugin(
            fake_runner,
            plugin_dir,
            host="Claude",
            cwd=REPO_ROOT,
            env=os.environ,
        )

        self.assertEqual(
            [argv for argv, _ in calls],
            [
                ("codex", "plugin", "validate", str(plugin_dir)),
                ("claude", "plugin", "validate", "--strict", str(plugin_dir)),
            ],
        )

    def test_fresh_host_orchestration_uses_only_isolated_cli_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "fresh-state"
            state.mkdir()
            normal_codex = root / "normal-codex"
            normal_claude = root / "normal-claude"
            normal_copilot = root / "normal-copilot"
            normal_codex.mkdir()
            normal_claude.mkdir()
            normal_copilot.mkdir()
            (normal_codex / "config.toml").write_text("model = 'unchanged'\n", encoding="utf-8")
            (normal_claude / ".claude.json").write_text("{}\n", encoding="utf-8")
            (normal_copilot / "config.json").write_text("{}\n", encoding="utf-8")

            fake = FakeCliRunner(REPO_ROOT, aliased_paths=True)
            mcp_calls = []

            def fake_mcp(argv, *, cwd, workspace_root, env, label):
                mcp_calls.append((tuple(argv), cwd, workspace_root, dict(env), label))
                return set(smoke.REQUIRED_DEDIREN_TOOLS)

            base_env = os.environ.copy()
            original_home = base_env.get("HOME")
            poisoned_roots = {
                "DEDIREN_HOME": str(normal_claude / "dediren-home"),
                "CLAUDE_PLUGIN_DATA": str(normal_claude / "plugin-data"),
                "COPILOT_PLUGIN_DATA": str(normal_copilot / "plugin-data"),
                "PLUGIN_DATA": str(normal_codex / "plugin-data"),
                "DEDIREN_COMMAND": "/explicit/bin/dediren",
            }
            base_env.update(poisoned_roots)
            summary = smoke.run_host_smoke(
                REPO_ROOT,
                state,
                base_env=base_env,
                runner=fake,
                mcp_runner=fake_mcp,
                normal_profile_paths=(
                    normal_codex / "config.toml",
                    normal_codex / "plugins",
                    normal_claude / ".claude.json",
                    normal_claude / "plugins",
                    normal_copilot / "config.json",
                    normal_copilot / "installed-plugins",
                ),
            )

            self.assertEqual(summary.plugins, 5)
            self.assertEqual(summary.skills, 16)
            self.assertEqual(summary.dediren_tools, 7)
            self.assertEqual(summary.copilot_skills, 1)
            self.assertIn("no plugin validate command", summary.codex_validator)
            self.assertEqual((normal_codex / "config.toml").read_text(), "model = 'unchanged'\n")
            self.assertEqual((normal_claude / ".claude.json").read_text(), "{}\n")
            self.assertEqual((normal_copilot / "config.json").read_text(), "{}\n")

            for argv, child_env in fake.calls:
                self.assertEqual(child_env.get("HOME"), original_home, argv)
                for key in (
                    "DEDIREN_HOME",
                    "CLAUDE_PLUGIN_DATA",
                    "COPILOT_PLUGIN_DATA",
                    "PLUGIN_DATA",
                ):
                    self.assertNotIn(key, child_env, argv)
                self.assertEqual(child_env.get("DEDIREN_COMMAND"), poisoned_roots["DEDIREN_COMMAND"])
                if argv[0] == "codex":
                    self.assertEqual(child_env["CODEX_HOME"], str(state / "codex-home"), argv)
                    self.assertNotIn("CLAUDE_CONFIG_DIR", child_env, argv)
                if argv[0] == "claude":
                    self.assertEqual(
                        child_env["CLAUDE_CONFIG_DIR"], str(state / "claude-config"), argv
                    )
                    self.assertNotIn("CODEX_HOME", child_env, argv)
                if argv[0] == "copilot":
                    self.assertEqual(child_env["COPILOT_HOME"], str(state / "copilot-home"), argv)
                    self.assertEqual(
                        child_env["COPILOT_CACHE_HOME"], str(state / "copilot-cache"), argv
                    )
                    self.assertNotIn("CODEX_HOME", child_env, argv)
                    self.assertNotIn("CLAUDE_CONFIG_DIR", child_env, argv)

            self.assertEqual([call[4] for call in mcp_calls], ["Codex", "Claude", "Copilot", "Antigravity"])
            self.assertTrue(mcp_calls[0][0][0].endswith("/dediren-mcp.sh"))
            self.assertTrue(mcp_calls[1][0][0].endswith("/dediren-mcp.sh"))
            self.assertTrue(mcp_calls[2][0][0].endswith("/dediren-mcp.sh"))
            self.assertEqual(mcp_calls[3][0][0], "bash")
            self.assertTrue(mcp_calls[3][0][1].endswith("/dediren-mcp.sh"))
            self.assertEqual(mcp_calls[0][1], fake.codex_installs["souroldgeezer-architecture"])
            self.assertEqual(mcp_calls[1][1], fake.claude_installs["souroldgeezer-architecture"])
            self.assertEqual(mcp_calls[2][1], fake.copilot_installs["souroldgeezer-architecture"])
            self.assertEqual(mcp_calls[3][1], state / "agy-plugins" / "souroldgeezer-architecture")
            for _, cwd, workspace_root, _, _ in mcp_calls:
                self.assertEqual(workspace_root, REPO_ROOT)
                self.assertNotEqual(cwd.resolve(), workspace_root.resolve())
            for _, _, _, child_env, label in mcp_calls:
                self.assertEqual(child_env.get("DEDIREN_COMMAND"), poisoned_roots["DEDIREN_COMMAND"])
                self.assertNotIn("CLAUDE_PLUGIN_DATA", child_env, label)
                self.assertNotIn("COPILOT_PLUGIN_DATA", child_env, label)
                if label == "Codex":
                    self.assertEqual(child_env["PLUGIN_DATA"], str(state / "runtime-data" / "codex" / "souroldgeezer-architecture"))
                    self.assertNotIn("DEDIREN_HOME", child_env)
                elif label == "Claude":
                    self.assertEqual(child_env["DEDIREN_HOME"], str(state / "runtime-data" / "dediren"))
                    self.assertNotIn("PLUGIN_DATA", child_env)
                elif label == "Copilot":
                    self.assertEqual(child_env["DEDIREN_HOME"], str(state / "runtime-data" / "copilot" / "souroldgeezer-architecture" / "dediren"))
                    self.assertNotIn("COPILOT_PLUGIN_DATA", child_env)
                    self.assertNotIn("PLUGIN_DATA", child_env)
                else:
                    self.assertEqual(child_env["DEDIREN_HOME"], str(state / "runtime-data" / "agy" / "souroldgeezer-architecture" / "dediren"))
                    self.assertNotIn("PLUGIN_DATA", child_env)

    def test_native_copilot_runtime_home_stays_inside_isolated_host_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "state"
            state.mkdir()
            calls = {}

            def fake_mcp(argv, *, cwd, workspace_root, env, label):
                calls[label] = dict(env)
                return set(smoke.REQUIRED_DEDIREN_TOOLS)

            smoke.run_host_smoke(
                REPO_ROOT, state, base_env=os.environ.copy(),
                runner=FakeCliRunner(REPO_ROOT, native_copilot=True),
                mcp_runner=fake_mcp,
                normal_profile_paths=(),
            )
            expected = state / "copilot-home" / "plugin-data" / smoke.MARKETPLACE / "souroldgeezer-architecture" / "dediren"
            self.assertEqual(smoke.runtime_module(REPO_ROOT).data_home(calls["Copilot"]), expected)
            self.assertNotIn("DEDIREN_HOME", calls["Copilot"])

    def test_managed_runtime_home_rejects_external_and_symlink_escapes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state"
            allocated = state / "runtime-data" / "plugin"
            external = root / "normal-plugin-data"
            allocated.mkdir(parents=True)
            external.mkdir()

            with self.subTest(kind="external"):
                with self.assertRaisesRegex(smoke.SmokeFailure, "outside the smoke state"):
                    smoke.assert_managed_runtime_home(
                        REPO_ROOT,
                        {"DEDIREN_HOME": str(external / "dediren")},
                        state,
                        label="test",
                    )

            (allocated / "dediren").symlink_to(external / "dediren", target_is_directory=True)
            with self.subTest(kind="symlink"):
                with self.assertRaisesRegex(smoke.SmokeFailure, "outside the smoke state"):
                    smoke.assert_managed_runtime_home(
                        REPO_ROOT,
                        {"DEDIREN_HOME": str(allocated / "dediren")},
                        state,
                        label="test",
                    )

    def test_claude_plugin_set_ignores_only_host_builtins(self) -> None:
        expectations = smoke.load_expectations(REPO_ROOT)
        installed = [
            {
                "id": f"{item.name}@{smoke.MARKETPLACE}",
                "version": item.claude_version,
                "enabled": True,
            }
            for item in expectations
        ]
        builtin = {
            "id": "host-tool@builtin",
            "version": "unknown",
            "enabled": True,
            "installPath": None,
        }
        smoke._verify_plugin_records([*installed, builtin], expectations, host="Claude")

        unexpected = {
            "other marketplace": {**builtin, "id": "host-tool@elsewhere"},
            "installed from disk": {**builtin, "installPath": "/plugins/host-tool"},
        }
        for label, record in unexpected.items():
            with self.subTest(label):
                with self.assertRaisesRegex(smoke.SmokeFailure, "plugin set differs"):
                    smoke._verify_plugin_records([*installed, record], expectations, host="Claude")
        with self.assertRaisesRegex(smoke.SmokeFailure, "plugin set differs"):
            smoke._verify_plugin_records([*installed[1:], builtin], expectations, host="Claude")

    def test_codex_discovery_checks_the_named_skill_resolved_path(self) -> None:
        root = Path("/isolated/plugin")
        expected = root / "skills/audit/SKILL.md"
        expectations = [smoke.PluginExpectation("plugin", "1", "1", None, ("audit",), ())]
        cases = {
            "absolute": (f"- plugin:audit: fake (file: {expected})", True),
            "alias": ("- `r2` = `/isolated/plugin/skills`\n"
                      "- plugin:audit: fake (file: r2/audit/SKILL.md)", True),
            "undeclared alias": ("- plugin:audit: fake (file: r2/audit/SKILL.md)", False),
            "wrong root": ("- `r2` = `/normal/plugin/skills`\n"
                           "- plugin:audit: fake (file: r2/audit/SKILL.md)", False),
            "conflicting alias": ("- `r2` = `/isolated/plugin/skills`\n"
                                  "- `r2` = `/normal/plugin/skills`\n"
                                  "- plugin:audit: fake (file: r2/audit/SKILL.md)", False),
            "relative root": ("- `r2` = `skills`\n"
                              "- plugin:audit: fake (file: r2/audit/SKILL.md)", False),
            "unrelated expected path": (f"Mention elsewhere: {expected}\n"
                                        "- plugin:audit: fake (file: /wrong/SKILL.md)", False),
            "missing skill": (f"- plugin:other: fake (file: {expected})", False),
        }
        for name, (prompt, accepted) in cases.items():
            with self.subTest(name=name):
                if accepted:
                    smoke.verify_codex_prompt_skills(prompt, {"plugin": root}, expectations)
                else:
                    with self.assertRaises(smoke.SmokeFailure):
                        smoke.verify_codex_prompt_skills(prompt, {"plugin": root}, expectations)

    def test_profile_control_plane_mutation_fails_even_when_hosts_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "fresh-state"
            state.mkdir()
            normal = root / "normal-config.toml"
            normal.write_text("unchanged\n", encoding="utf-8")
            fake = FakeCliRunner(REPO_ROOT)

            def mutating_mcp(argv, *, cwd, workspace_root, env, label):
                del argv, cwd, workspace_root, env
                if label == "Claude":
                    normal.write_text("changed\n", encoding="utf-8")
                return set(smoke.REQUIRED_DEDIREN_TOOLS)

            with self.assertRaisesRegex(smoke.SmokeFailure, "normal profile control plane changed"):
                smoke.run_host_smoke(
                    REPO_ROOT,
                    state,
                    runner=fake,
                    mcp_runner=mutating_mcp,
                    normal_profile_paths=(normal,),
                )

    def test_json_rpc_session_requires_the_core_tool_surface(self) -> None:
        requests = []

        def fake_runner(argv, *, cwd, env, input_text=None, timeout=120):
            del cwd, env, timeout
            requests.extend(json.loads(line) for line in input_text.splitlines())
            responses = [
                {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05"}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {
                        "tools": [
                            {
                                "name": name,
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {"workspaceRoot": {"type": "string"}},
                                    "required": ["workspaceRoot"],
                                },
                            }
                            for name in sorted(smoke.REQUIRED_DEDIREN_TOOLS)
                        ]
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "result": {"supportedVersions": ["2026-07-28"]},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "result": {
                        "content": [{"type": "text", "text": "Guide index"}],
                    },
                },
            ]
            return subprocess.CompletedProcess(
                list(argv), 0, "\n".join(json.dumps(item) for item in responses), ""
            )

        actual = smoke.run_mcp_session(
            ["fake-dediren"],
            cwd=SCRIPT.parent,
            workspace_root=REPO_ROOT,
            env=os.environ,
            runner=fake_runner,
            label="fake",
        )

        self.assertEqual(actual, smoke.REQUIRED_DEDIREN_TOOLS)
        self.assertEqual(
            [request.get("method") for request in requests],
            [
                "initialize",
                "notifications/initialized",
                "tools/list",
                "server/discover",
                "tools/call",
            ],
        )
        self.assertEqual(
            requests[-1]["params"],
            {"name": "dediren_guide", "arguments": {"workspaceRoot": str(REPO_ROOT)}},
        )

    def test_json_rpc_session_accepts_newer_dediren_tools(self) -> None:
        def fake_runner(argv, *, cwd, env, input_text=None, timeout=120):
            del cwd, env, input_text, timeout
            responses = [
                {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05"}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {
                        "tools": [
                            {
                                "name": name,
                                "inputSchema": {
                                    "type": "object",
                                    "properties": {"workspaceRoot": {"type": "string"}},
                                    "required": ["workspaceRoot"],
                                },
                            }
                            for name in sorted(smoke.REQUIRED_DEDIREN_TOOLS | {"new_tool"})
                        ]
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "result": {"supportedVersions": ["2026-07-28"]},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "result": {"content": [{"type": "text", "text": "Guide index"}]},
                },
            ]
            return subprocess.CompletedProcess(
                list(argv), 0, "\n".join(json.dumps(item) for item in responses), ""
            )

        actual = smoke.run_mcp_session(
            ["fake-dediren"],
            cwd=SCRIPT.parent,
            workspace_root=REPO_ROOT,
            env=os.environ,
            runner=fake_runner,
            label="fake",
        )
        self.assertIn("new_tool", actual)

    def test_json_rpc_session_surfaces_tools_list_errors(self) -> None:
        def fake_runner(argv, *, cwd, env, input_text=None, timeout=120):
            del cwd, env, input_text, timeout
            responses = [
                {"jsonrpc": "2.0", "id": 1, "result": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "error": {
                        "code": -32000,
                        "message": "download failed: temporary failure in name resolution",
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "result": {"supportedVersions": ["2026-07-28"]},
                },
                {"jsonrpc": "2.0", "id": 4, "result": {"content": []}},
            ]
            return subprocess.CompletedProcess(
                list(argv), 0, "\n".join(json.dumps(item) for item in responses), ""
            )

        with self.assertRaisesRegex(
            smoke.SmokeFailure,
            "tools/list JSON-RPC error.*temporary failure in name resolution",
        ):
            smoke.run_mcp_session(
                ["fake-dediren"],
                cwd=SCRIPT.parent,
                workspace_root=REPO_ROOT,
                env=os.environ,
                runner=fake_runner,
                label="fake",
            )

    def test_json_rpc_session_rejects_invalid_guide_responses(self) -> None:
        invalid_responses = {
            "JSON-RPC error": {"error": {"code": -32000, "message": "guide failed"}},
            "isError": {"result": {"isError": True, "content": [{"type": "text", "text": "x"}]}},
            "empty content": {"result": {"content": []}},
        }

        for expected, guide_response in invalid_responses.items():
            with self.subTest(expected=expected):
                def fake_runner(
                    argv, *, cwd, env, input_text=None, timeout=120, guide_response=guide_response
                ):
                    del cwd, env, input_text, timeout
                    responses = [
                        {"jsonrpc": "2.0", "id": 1, "result": {}},
                        {
                            "jsonrpc": "2.0",
                            "id": 2,
                            "result": {
                                "tools": [
                                    {
                                        "name": name,
                                        "inputSchema": {
                                            "type": "object",
                                            "properties": {"workspaceRoot": {"type": "string"}},
                                            "required": ["workspaceRoot"],
                                        },
                                    }
                                    for name in sorted(smoke.REQUIRED_DEDIREN_TOOLS)
                                ]
                            },
                        },
                        {
                            "jsonrpc": "2.0",
                            "id": 3,
                            "result": {"supportedVersions": ["2026-07-28"]},
                        },
                        {"jsonrpc": "2.0", "id": 4, **guide_response},
                    ]
                    return subprocess.CompletedProcess(
                        list(argv), 0, "\n".join(json.dumps(item) for item in responses), ""
                    )

                with self.assertRaisesRegex(smoke.SmokeFailure, expected):
                    smoke.run_mcp_session(
                        ["fake-dediren"],
                        cwd=SCRIPT.parent,
                        workspace_root=REPO_ROOT,
                        env=os.environ,
                        runner=fake_runner,
                        label="fake",
                    )

    def test_command_requires_both_safety_flags(self) -> None:
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                smoke.parse_args(["--fresh", "."])
        parsed = smoke.parse_args(["--fresh", "--assert-profile-isolation", "."])
        self.assertTrue(parsed.fresh)
        self.assertTrue(parsed.assert_profile_isolation)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        check=True,
        capture_output=True,
        env=isolated_git_env(),
    )


ARCH_SCRIPTS = "souroldgeezer-architecture/skills/architecture-design/references/scripts"


class ChangedSinceSelectorTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name)
        _git(self.repo, "init", "-q", "-b", "main")
        for rel in (
            "plug/skills/s/SKILL.md",
            "plug/skills/s/references/note.md",
            "plug/agents/s.md",
            "plug/.claude-plugin/plugin.json",
            f"{ARCH_SCRIPTS}/dediren-mcp.sh",
            "README.md",
        ):
            self.write(rel, "base\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "base")
        _git(self.repo, "branch", "base")

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit_change(self, rel: str, *, delete: bool = False) -> None:
        if delete:
            _git(self.repo, "rm", "-q", rel)
        else:
            self.write(rel, "changed\n")
            _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "change")

    def select(self, revision: str = "base") -> tuple[bool, str]:
        return smoke.select_run(self.repo, revision)

    def test_references_only_change_skips(self) -> None:
        self.commit_change("plug/skills/s/references/note.md")
        run, reason = self.select()
        self.assertFalse(run)
        self.assertIn("no host-relevant surface changed since base (1 changed paths)", reason)

    def test_relevant_changes_run(self) -> None:
        for rel in (
            "plug/skills/s/SKILL.md",
            "plug/agents/s.md",
            "plug/.claude-plugin/plugin.json",
            f"{ARCH_SCRIPTS}/dediren-mcp.sh",
        ):
            with self.subTest(rel=rel):
                _git(self.repo, "reset", "-q", "--hard", "base")
                self.commit_change(rel)
                self.assertTrue(self.select()[0])

    def test_deleted_relevant_path_runs(self) -> None:
        self.commit_change("plug/agents/s.md", delete=True)
        self.assertTrue(self.select()[0])

    def test_bad_base_runs(self) -> None:
        self.assertTrue(self.select("no-such-rev")[0])

    def test_option_shaped_base_runs_without_reaching_git_diff(self) -> None:
        self.commit_change("plug/skills/s/references/note.md")
        with tempfile.TemporaryDirectory() as elsewhere:
            target = Path(elsewhere) / "diff-output"
            self.assertTrue(self.select(f"--output={target}")[0])
            self.assertEqual(list(Path(elsewhere).iterdir()), [])

    def test_not_a_git_repo_runs(self) -> None:
        with tempfile.TemporaryDirectory() as plain:
            self.assertTrue(smoke.select_run(Path(plain), "main")[0])

    def test_dirty_tree_runs_even_for_irrelevant_change(self) -> None:
        self.commit_change("README.md")
        self.write("plug/skills/s/references/note.md", "dirty\n")
        self.assertTrue(self.select()[0])

    def test_untracked_file_runs(self) -> None:
        self.write("scratch.txt", "x\n")
        self.assertTrue(self.select()[0])

    def test_patterns_cover_load_expectations_surface(self) -> None:
        expected = [".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"]
        for expectation in smoke.load_expectations(REPO_ROOT):
            plugin = next(
                manifest.parent.parent.name
                for manifest in REPO_ROOT.glob("*/.claude-plugin/plugin.json")
                if json.loads(manifest.read_text(encoding="utf-8"))["name"] == expectation.name
            )
            expected += [
                f"{plugin}/.claude-plugin/plugin.json",
                f"{plugin}/.codex-plugin/plugin.json",
                *(
                    [f"{plugin}/plugin.json", f"{plugin}/mcp_config.json"]
                    if (REPO_ROOT / plugin / "plugin.json").is_file()
                    else [f"{plugin}/.antigravity-plugin/plugin.json"]
                ),
                *(f"{plugin}/skills/{skill}/SKILL.md" for skill in expectation.skills),
                *(f"{plugin}/agents/{agent}.md" for agent in expectation.agents),
            ]
        scripts = REPO_ROOT / ARCH_SCRIPTS
        expected += [path.relative_to(REPO_ROOT).as_posix() for path in scripts.iterdir() if path.is_file()]
        self.assertGreater(len(expected), 40)
        for path in expected:
            with self.subTest(path=path):
                self.assertTrue(smoke.host_relevant(path))

    def test_main_skips_before_cli_presence_check(self) -> None:
        self.commit_change("plug/skills/s/references/note.md")
        out = StringIO()
        with redirect_stdout(out), mock.patch.object(smoke.shutil, "which", return_value=None):
            code = smoke.main(
                ["--fresh", "--assert-profile-isolation", "--changed-since", "base", str(self.repo)]
            )
        self.assertEqual(code, 0)
        self.assertIn("SKIP: no host-relevant surface changed since base (1 changed paths)", out.getvalue())
        self.assertIn("Runtime host smoke OK (skipped)", out.getvalue())


if __name__ == "__main__":
    unittest.main()
