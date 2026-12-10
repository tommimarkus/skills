import json
import os
import signal
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.surface_test_lib import REPO_ROOT

SCRIPTS = (
    REPO_ROOT
    / "souroldgeezer-architecture"
    / "skills"
    / "architecture-design"
    / "references"
    / "scripts"
)
LAUNCHER = SCRIPTS / "dediren-mcp.sh"


def write_fake_java(root: Path) -> Path:
    """A stand-in `java` so the runtime's Java 21 probe does not depend on the host."""
    java = root / "java"
    java.write_text(
        "#!/usr/bin/env bash\nprintf 'openjdk version \"21.0.2\" 2024-01-16\\n' >&2\n",
        encoding="utf-8",
    )
    java.chmod(0o755)
    return java


def run_router(messages: list[dict], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(LAUNCHER)],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        input="".join(json.dumps(message) + "\n" for message in messages),
        capture_output=True,
        timeout=30,
        env=env,
    )


def responses_by_id(result: subprocess.CompletedProcess[str]) -> dict[object, dict]:
    responses = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    return {response.get("id"): response for response in responses if "id" in response}


def close_process(process: subprocess.Popen[str]) -> None:
    if process.stdin is not None and not process.stdin.closed:
        process.stdin.close()
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
    for stream in (process.stdout, process.stderr):
        if stream is not None and not stream.closed:
            stream.close()


class ArchitectureDedirenMcpRouterTest(unittest.TestCase):
    @staticmethod
    def _write_fake_backend(root: Path) -> Path:
        fake_backend = root / "fake-backend.py"
        fake_backend.write_text(
            textwrap.dedent(
                """\
                #!/usr/bin/env python3
                import json
                import os
                import signal
                import sys
                import time
                from pathlib import Path

                selected_root = sys.argv[3] if sys.argv[1] == "mcp" else sys.argv[2]
                actual_cwd = os.getcwd()
                modern = os.environ.get("FAKE_MODERN") == "1"
                lifecycle_log = os.environ.get("FAKE_LIFECYCLE_LOG")

                stderr_bytes = int(os.environ.get("FAKE_STDERR_BYTES", "0"))
                if stderr_bytes:
                    sys.stderr.write("stderr-head\\n" + ("x" * stderr_bytes) + "\\nstderr-tail\\n")
                    sys.stderr.flush()

                def log(event):
                    if lifecycle_log:
                        with open(lifecycle_log, "a", encoding="utf-8") as stream:
                            stream.write(f"{event} {selected_root} {os.getpid()}\\n")

                def stop(signum=None, frame=None):
                    del signum, frame
                    log("stop")
                    raise SystemExit(0)

                signal.signal(signal.SIGTERM, stop)
                signal.signal(signal.SIGINT, stop)
                log("start")
                tools = [
                    {
                        "name": "dediren_validate",
                        "description": "Validate a model.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "source": {
                                    "type": "string",
                                    "description": "Path relative to the workspace root.",
                                },
                                "profile": {"type": "string"},
                            },
                            "required": ["source"],
                        },
                    },
                    {
                        "name": "dediren_future_tool",
                        "description": "A tool added by a newer installed Dediren.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                    {
                        "name": "dediren_guide",
                        "description": "Read the installed Dediren guide.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                ]
                resources = [
                    {"uri": "dediren://schema/model.schema.json", "name": "model schema"},
                    {"uri": "dediren://fixture/render-policy/uml-svg.json", "name": "UML policy"},
                    {"uri": "dediren://guide/authoring", "name": "authoring guide"},
                    {"uri": "dediren://diagnostics/catalog", "name": "diagnostics"},
                    {"uri": "file:///etc/passwd", "name": "invalid upstream resource"},
                ]
                resource_capabilities = (
                    {} if os.environ.get("FAKE_NO_RESOURCES") == "1"
                    else {"resources": {"listChanged": False}}
                )
                try:
                    for line in sys.stdin:
                        request = json.loads(line)
                        method = request.get("method")
                        if method == os.environ.get("FAKE_HANG_METHOD"):
                            time.sleep(60)
                        if method == "server/discover":
                            if modern:
                                response = {
                                    "jsonrpc": "2.0",
                                    "id": request["id"],
                                    "result": {
                                        "resultType": "complete",
                                        "supportedVersions": ["2026-07-28"],
                                        "capabilities": {"tools": {}, **resource_capabilities},
                                    },
                                }
                            else:
                                response = {
                                    "jsonrpc": "2.0",
                                    "id": request["id"],
                                    "error": {"code": -32601, "message": "method not found"},
                                }
                        elif method == "initialize":
                            response = {
                                "jsonrpc": "2.0",
                                "id": request["id"],
                                "result": {
                                    "protocolVersion": "2024-11-05",
                                    "capabilities": {
                                        "tools": {"listChanged": False},
                                        **resource_capabilities,
                                    },
                                    "serverInfo": {"name": "fake", "version": "latest"},
                                },
                            }
                        elif method == "tools/list":
                            if modern:
                                assert request["params"]["_meta"][
                                    "io.modelcontextprotocol/protocolVersion"
                                ] == "2026-07-28"
                            cursor = request.get("params", {}).get("cursor")
                            page = tools
                            next_cursor = None
                            if modern:
                                page = tools[1:] if cursor == "next" else tools[:1]
                                next_cursor = None if cursor == "next" else "next"
                            response = {
                                "jsonrpc": "2.0",
                                "id": request["id"],
                                "result": {
                                    "resultType": "complete",
                                    "tools": page,
                                    **({"nextCursor": next_cursor} if next_cursor else {}),
                                },
                            }
                        elif method == "tools/call":
                            if os.environ.get("FAKE_EXIT_METHOD") == method:
                                sys.stderr.write(
                                    os.environ.get("FAKE_STDERR_MESSAGE", "backend failed") + "\\n"
                                )
                                sys.stderr.flush()
                                os._exit(int(os.environ.get("FAKE_EXIT_CODE", "23")))
                            crash_marker = os.environ.get("FAKE_CRASH_MARKER")
                            if crash_marker and not Path(crash_marker).exists():
                                Path(crash_marker).touch()
                                os._exit(17)
                            if modern:
                                assert request["params"]["_meta"][
                                    "io.modelcontextprotocol/protocolVersion"
                                ] == "2026-07-28"
                            response = {
                                "jsonrpc": "2.0",
                                "id": request["id"],
                                "result": {
                                    "content": [{
                                        "type": "text",
                                        "text": json.dumps({
                                            "root": selected_root,
                                            "cwd": actual_cwd,
                                            "argv": sys.argv[1:],
                                            "arguments": request["params"]["arguments"],
                                        }),
                                    }],
                                    "isError": False,
                                },
                            }
                        elif method == "resources/list":
                            if os.environ.get("FAKE_RESOURCE_ERROR_METHOD") == method:
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "error": {"code": -32001, "message": "x" * 10000}}
                            elif os.environ.get("FAKE_NO_RESOURCES") == "1":
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "error": {"code": -32601, "message": "method not found"}}
                            elif os.environ.get("FAKE_MALFORMED_RESOURCES") == "1":
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "result": {"resources": "wrong"}}
                            else:
                                cursor = request.get("params", {}).get("cursor")
                                page = resources[2:] if cursor == "next" else resources[:2]
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "result": {"resources": page,
                                                       **({"nextCursor": "next"} if cursor is None else {})}}
                        elif method == "resources/read":
                            uri = request["params"]["uri"]
                            if os.environ.get("FAKE_RESOURCE_ERROR_METHOD") == method:
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "error": {"code": -32001, "message": "x" * 10000}}
                            else:
                                response = {"jsonrpc": "2.0", "id": request["id"],
                                            "result": {
                                                "contents": "wrong" if os.environ.get("FAKE_MALFORMED_READ") == "1"
                                                else [{"uri": uri, "mimeType": "text/plain",
                                                       "text": f"bundle:{selected_root}:{uri}"}]
                                            }}
                        else:
                            continue
                        print(json.dumps(response), flush=True)
                finally:
                    log("stop")
                """
            ),
            encoding="utf-8",
        )
        fake_backend.chmod(0o755)
        return fake_backend

    def test_initialization_supports_legacy_and_stateless_clients_without_starting_dediren(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-11-25",
                            "capabilities": {},
                            "clientInfo": {"name": "legacy-test", "version": "1"},
                        },
                    },
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {
                        "jsonrpc": "2.0",
                        "id": "discover",
                        "method": "server/discover",
                        "params": {
                            "_meta": {
                                "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                                "io.modelcontextprotocol/clientInfo": {
                                    "name": "stateless-test",
                                    "version": "1",
                                },
                                "io.modelcontextprotocol/clientCapabilities": {},
                            }
                        },
                    },
                ],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(root / "must-not-start"),
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertEqual(responses[1]["result"]["protocolVersion"], "2025-11-25")
        discovery = responses["discover"]["result"]
        self.assertIn("2026-07-28", discovery["supportedVersions"])
        self.assertIn("tools", discovery["capabilities"])
        self.assertIn("resources", discovery["capabilities"])
        self.assertIn("resources", responses[1]["result"]["capabilities"])

    def test_resource_catalog_and_read_use_product_backend_across_workspaces(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first", root / "second"
            first.mkdir()
            second.mkdir()
            backend = self._write_fake_backend(root)
            log = root / "lifecycle.log"
            calls = [
                {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                 "params": {"name": "dediren_guide", "arguments": {"workspaceRoot": str(workspace)}}}
                for i, workspace in ((1, first), (2, second))
            ]
            calls.extend([
                {"jsonrpc": "2.0", "id": 3, "method": "resources/list",
                 "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "resources/read",
                 "params": {"uri": "dediren://diagnostics/catalog",
                            "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}},
            ])
            result = run_router(calls, env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                                            "FAKE_MODERN": "1", "FAKE_LIFECYCLE_LOG": str(log)})
            events = log.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertTrue(all("result" in responses[i] for i in (1, 2, 3, 4)), responses)
        uris = {item["uri"] for item in responses[3]["result"]["resources"]}
        self.assertEqual(uris, {"dediren://schema/model.schema.json",
                                "dediren://fixture/render-policy/uml-svg.json",
                                "dediren://guide/authoring", "dediren://diagnostics/catalog"})
        self.assertEqual(responses[4]["result"]["contents"][0]["text"],
                         f"bundle:{root.resolve()}:dediren://diagnostics/catalog")
        self.assertTrue(any(line.startswith(f"start {first.resolve()} ") for line in events))
        self.assertTrue(any(line.startswith(f"start {second.resolve()} ") for line in events))
        self.assertTrue(any(line.startswith(f"start {root.resolve()} ") for line in events))
        self.assertEqual(responses[3]["result"]["resultType"], "complete")
        self.assertEqual(responses[3]["result"]["cacheScope"], "public")
        self.assertEqual(responses[4]["result"]["resultType"], "complete")

    def test_legacy_resource_read_preserves_legacy_result_shape(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            backend = self._write_fake_backend(root)
            result = run_router([
                {"jsonrpc": "2.0", "id": 1, "method": "resources/list"},
                {"jsonrpc": "2.0", "id": 2, "method": "resources/read",
                 "params": {"uri": "dediren://fixture/render-policy/uml-svg.json"}},
            ], env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend)})

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertEqual(len(responses[1]["result"]["resources"]), 4)
        self.assertNotIn("resultType", responses[1]["result"])
        self.assertEqual(responses[2]["result"]["contents"][0]["mimeType"], "text/plain")
        self.assertNotIn("resultType", responses[2]["result"])

    def test_resource_errors_are_bounded_and_reject_unowned_uris(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            backend = self._write_fake_backend(root)
            requests = [
                {"jsonrpc": "2.0", "id": i, "method": "resources/read", "params": {"uri": uri}}
                for i, uri in enumerate(("file:///etc/passwd", "https://example.org/a",
                                          "dediren://fixture/../secret",
                                          "dediren://schema/unknown.json"), 1)
            ]
            result = run_router(requests, env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend)})
            absent = run_router([{"jsonrpc": "2.0", "id": 5, "method": "resources/list", "params": {}}],
                                env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                                     "FAKE_NO_RESOURCES": "1"})
            malformed = run_router([{"jsonrpc": "2.0", "id": 6, "method": "resources/list", "params": {}}],
                                   env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                                        "FAKE_MALFORMED_RESOURCES": "1"})
            timeout = run_router([{"jsonrpc": "2.0", "id": 7, "method": "resources/list", "params": {}}],
                                 env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                                      "FAKE_HANG_METHOD": "resources/list",
                                      # Must exceed the fake backend's startup: this timeout also bounds the
                                      # server/discover and initialize handshake, not only the hung request.
                                      "DEDIREN_MCP_STARTUP_TIMEOUT_SEC": "1.0",
                                      "FAKE_LIFECYCLE_LOG": str(root / "timeout.log")})
            timeout_events = (root / "timeout.log").read_text(encoding="utf-8")
            malformed_read = run_router(
                [{"jsonrpc": "2.0", "id": 8, "method": "resources/read",
                  "params": {"uri": "dediren://diagnostics/catalog"}}],
                env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                     "FAKE_MALFORMED_READ": "1"},
            )
            upstream_error = run_router(
                [{"jsonrpc": "2.0", "id": 9, "method": "resources/read",
                  "params": {"uri": "dediren://diagnostics/catalog"}}],
                env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(backend),
                     "FAKE_RESOURCE_ERROR_METHOD": "resources/read"},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(all(responses_by_id(result)[i]["error"]["code"] == -32602
                            for i in range(1, 5)))
        self.assertEqual(responses_by_id(absent)[5]["error"]["code"], -32601)
        self.assertEqual(responses_by_id(malformed)[6]["error"]["code"], -32000)
        self.assertIn("timed out", responses_by_id(timeout)[7]["error"]["message"])
        self.assertIn("stop ", timeout_events)
        self.assertEqual(responses_by_id(malformed_read)[8]["error"]["code"], -32000)
        self.assertEqual(responses_by_id(upstream_error)[9]["error"]["code"], -32001)
        self.assertLess(len(responses_by_id(upstream_error)[9]["error"]["message"]), 2500)

    def test_tool_catalog_is_live_from_installed_dediren_and_adds_workspace_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake_backend = self._write_fake_backend(root)
            result = run_router(
                [{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_MODERN": "1",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        tools = responses_by_id(result)[2]["result"]["tools"]
        self.assertEqual(
            {tool["name"] for tool in tools},
            {"dediren_validate", "dediren_future_tool", "dediren_guide"},
        )
        for tool in tools:
            self.assertIn("workspaceRoot", tool["inputSchema"]["properties"])
            self.assertIn("workspaceRoot", tool["inputSchema"]["required"])

    def test_cacheable_results_carry_caching_hints_and_others_stay_untouched(self) -> None:
        # MCP 2026-07-28 requires ttlMs + cacheScope on every resultType "complete"
        # result from a cacheable operation. server/discover and tools/list are
        # cacheable; tools/call is not, and a legacy client keeps the legacy shape.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            modern_meta = {
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                    "io.modelcontextprotocol/clientInfo": {
                        "name": "caching-test",
                        "version": "1",
                    },
                    "io.modelcontextprotocol/clientCapabilities": {},
                }
            }
            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": "discover",
                        "method": "server/discover",
                        "params": modern_meta,
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": "modern-list",
                        "method": "tools/list",
                        "params": modern_meta,
                    },
                    {"jsonrpc": "2.0", "id": "legacy-list", "method": "tools/list", "params": {}},
                    {
                        "jsonrpc": "2.0",
                        "id": "call",
                        "method": "tools/call",
                        "params": {
                            **modern_meta,
                            "name": "dediren_guide",
                            "arguments": {"workspaceRoot": str(workspace)},
                        },
                    },
                ],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_MODERN": "1",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)

        for request_id in ("discover", "modern-list"):
            cacheable = responses[request_id]["result"]
            self.assertEqual(cacheable["resultType"], "complete", request_id)
            ttl = cacheable.get("ttlMs")
            self.assertIsInstance(ttl, int, f"{request_id} ttlMs must be an integer")
            self.assertNotIsInstance(ttl, bool, f"{request_id} ttlMs must not be a bool")
            self.assertGreaterEqual(ttl, 0, f"{request_id} ttlMs must be >= 0")
            # The catalog is identical for every caller, so it is shareable.
            self.assertEqual(cacheable["cacheScope"], "public", request_id)

        # tools/call is not a cacheable operation, so it carries no hints.
        called = responses["call"]["result"]
        self.assertNotIn("ttlMs", called)
        self.assertNotIn("cacheScope", called)

        # A legacy client keeps the legacy shape: no modern-only fields at all.
        legacy = responses["legacy-list"]["result"]
        self.assertIn("tools", legacy)
        for modern_only in ("resultType", "ttlMs", "cacheScope"):
            self.assertNotIn(modern_only, legacy)

    def test_upstream_launcher_logs_only_resolved_command_and_arguments(self) -> None:
        secret_sentinel = "sk-test-0123456789abcdefSENTINEL"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace with spaces"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            result = subprocess.run(
                ["bash", str(LAUNCHER), "--upstream", str(workspace)],
                cwd=REPO_ROOT,
                check=False,
                text=True,
                input=json.dumps(
                    {"jsonrpc": "2.0", "id": 26, "method": "server/discover", "params": {}}
                )
                + "\n",
                capture_output=True,
                timeout=10,
                env={
                    **os.environ,
                    "DEDIREN_COMMAND": str(fake_backend),
                    "DEDIREN_TEST_API_TOKEN": secret_sentinel,
                    "JAVACMD": str(write_fake_java(root)),
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["id"], 26)
        self.assertIn("dediren-mcp: exec", result.stderr)
        self.assertIn(str(fake_backend.resolve()), result.stderr)
        self.assertIn("mcp --root", result.stderr)
        self.assertNotIn("DEDIREN_COMMAND=", result.stderr)
        self.assertNotIn(secret_sentinel, result.stderr)
        self.assertNotIn("DEDIREN_TEST_API_TOKEN", result.stderr)

    def test_tool_call_routes_to_backend_for_the_explicit_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)

            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {},
                            "clientInfo": {"name": "router-test", "version": "1"},
                        },
                    },
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {
                            "name": "dediren_validate",
                            "arguments": {
                                "workspaceRoot": str(workspace),
                                "source": "model.json",
                                "profile": "archimate",
                            },
                        },
                    },
                ],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_MODERN": "1",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(responses_by_id(result)[2]["result"]["content"][0]["text"])
        self.assertEqual(payload["root"], str(workspace.resolve()))
        self.assertEqual(
            payload["arguments"],
            {"source": "model.json", "profile": "archimate"},
        )
        self.assertEqual(payload["cwd"], str(workspace.resolve()))

    def test_absolute_adapter_routes_dediren_command_from_an_unrelated_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            unrelated_cwd = root / "unrelated-cwd"
            unrelated_cwd.mkdir()
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)

            result = subprocess.run(
                ["bash", str(LAUNCHER.resolve())],
                cwd=unrelated_cwd,
                check=False,
                text=True,
                input="".join(
                    json.dumps(message) + "\n"
                    for message in [
                        {
                            "jsonrpc": "2.0",
                            "id": 30,
                            "method": "initialize",
                            "params": {
                                "protocolVersion": "2024-11-05",
                                "capabilities": {},
                                "clientInfo": {"name": "adapter-test", "version": "1"},
                            },
                        },
                        {"jsonrpc": "2.0", "id": 31, "method": "tools/list", "params": {}},
                        {
                            "jsonrpc": "2.0",
                            "id": 32,
                            "method": "tools/call",
                            "params": {
                                "name": "dediren_guide",
                                "arguments": {"workspaceRoot": str(workspace.resolve())},
                            },
                        },
                    ]
                ),
                capture_output=True,
                timeout=30,
                env={
                    **os.environ,
                    "DEDIREN_COMMAND": str(fake_backend),
                    "JAVACMD": str(write_fake_java(root)),
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertEqual(responses[30]["result"]["protocolVersion"], "2024-11-05")
        self.assertIn(
            "dediren_guide",
            {tool["name"] for tool in responses[31]["result"]["tools"]},
        )
        payload = json.loads(responses[32]["result"]["content"][0]["text"])
        self.assertEqual(
            payload["argv"],
            ["mcp", "--root", str(workspace.resolve())],
        )
        self.assertEqual(payload["root"], str(workspace.resolve()))
        self.assertEqual(payload["cwd"], str(workspace.resolve()))
        self.assertEqual(payload["arguments"], {})

    def test_cached_discovery_survives_deleted_router_cwd_for_workspace_call(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            launch_cwd = root / "plugin-backup"
            launch_cwd.mkdir()
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            process = subprocess.Popen(
                ["bash", str(LAUNCHER)],
                cwd=launch_cwd,
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_MODERN": "1",
                },
            )
            assert process.stdin is not None
            assert process.stdout is not None
            try:
                process.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": 20, "method": "tools/list", "params": {}})
                    + "\n"
                )
                process.stdin.flush()
                self.assertIn("result", json.loads(process.stdout.readline()))
                launch_cwd.rmdir()
                process.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 21,
                            "method": "tools/call",
                            "params": {
                                "name": "dediren_guide",
                                "arguments": {"workspaceRoot": str(workspace)},
                            },
                        }
                    )
                    + "\n"
                )
                process.stdin.flush()
                response = json.loads(process.stdout.readline())
                payload = json.loads(response["result"]["content"][0]["text"])
            finally:
                close_process(process)

        self.assertEqual(payload["root"], str(workspace.resolve()))
        self.assertEqual(payload["cwd"], str(workspace.resolve()))

    def test_cold_discovery_survives_deleted_router_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            launch_cwd = root / "plugin-backup"
            launch_cwd.mkdir()
            fake_backend = self._write_fake_backend(root)
            process = subprocess.Popen(
                ["bash", str(LAUNCHER)],
                cwd=launch_cwd,
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(fake_backend)},
            )
            assert process.stdin is not None
            assert process.stdout is not None
            try:
                process.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": 22, "method": "ping", "params": {}})
                    + "\n"
                )
                process.stdin.flush()
                self.assertIn("result", json.loads(process.stdout.readline()))
                launch_cwd.rmdir()
                process.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": 23, "method": "tools/list", "params": {}})
                    + "\n"
                )
                process.stdin.flush()
                response = json.loads(process.stdout.readline())
            finally:
                close_process(process)

        self.assertEqual(
            {tool["name"] for tool in response["result"]["tools"]},
            {"dediren_validate", "dediren_future_tool", "dediren_guide"},
        )

    def test_backend_failure_exposes_command_cwd_exit_and_stderr_without_stdout_noise(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace with spaces"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 24,
                        "method": "tools/call",
                        "params": {
                            "name": "dediren_guide",
                            "arguments": {"workspaceRoot": str(workspace)},
                        },
                    }
                ],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_EXIT_METHOD": "tools/call",
                    "FAKE_EXIT_CODE": "23",
                    "FAKE_STDERR_MESSAGE": "backend diagnostic detail",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
        error = responses_by_id(result)[24]["error"]
        self.assertEqual(error["code"], -32000)
        self.assertIn("exit 23", error["message"])
        self.assertIn(str(fake_backend), error["message"])
        self.assertIn(f"cwd: {workspace.resolve()}", error["message"])
        self.assertIn("backend diagnostic detail", error["message"])
        self.assertIn("backend diagnostic detail", result.stderr)

    def test_oversized_backend_stderr_is_drained_and_bounded_in_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 25,
                        "method": "tools/call",
                        "params": {
                            "name": "dediren_guide",
                            "arguments": {"workspaceRoot": str(workspace)},
                        },
                    }
                ],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_STDERR_BYTES": str(256 * 1024),
                    "FAKE_EXIT_METHOD": "tools/call",
                    "FAKE_STDERR_MESSAGE": "final diagnostic tail",
                },
            )

        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        message = responses_by_id(result)[25]["error"]["message"]
        self.assertLess(len(message.encode("utf-8")), 18 * 1024)
        self.assertIn("stderr-head", message)
        self.assertIn("stderr truncated", message)
        self.assertIn("final diagnostic tail", message)

    def test_tool_call_rejects_a_path_that_escapes_workspace_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            result = run_router(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 7,
                        "method": "tools/call",
                        "params": {
                            "name": "dediren_validate",
                            "arguments": {
                                "workspaceRoot": str(workspace),
                                "source": "../outside.json",
                            },
                        },
                    }
                ],
                env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(fake_backend)},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        error = responses_by_id(result)[7]["error"]
        self.assertEqual(error["code"], -32602)
        self.assertIn("workspaceRoot", error["message"])

    def test_tool_call_refuses_an_unusable_workspace_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            regular_file = root / "not-a-directory.txt"
            regular_file.write_text("x", encoding="utf-8")
            fake_backend = self._write_fake_backend(root)
            absent = object()
            cases = [
                ("absent", absent, "must be an absolute directory"),
                ("non-string", 42, "must be an absolute directory"),
                ("empty", "", "must be an absolute directory"),
                ("relative", "relative/dir", "must be an absolute directory"),
                ("nonexistent", str(root / "missing"), "is not accessible"),
                ("regular file", str(regular_file), "must be an absolute directory"),
            ]
            requests = []
            for index, (_, value, _) in enumerate(cases, start=100):
                arguments = {"source": "model.json"}
                if value is not absent:
                    arguments["workspaceRoot"] = value
                requests.append(
                    {
                        "jsonrpc": "2.0",
                        "id": index,
                        "method": "tools/call",
                        "params": {"name": "dediren_validate", "arguments": arguments},
                    }
                )
            result = run_router(
                requests, env={**os.environ, "DEDIREN_MCP_LAUNCHER": str(fake_backend)}
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        for index, (label, _, fragment) in enumerate(cases, start=100):
            with self.subTest(label):
                error = responses[index]["error"]
                self.assertEqual(error["code"], -32602)
                self.assertIn("workspaceRoot", error["message"])
                self.assertIn(fragment, error["message"])

    def test_timed_out_backend_is_terminated_and_reported_without_hanging_router(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake_backend = self._write_fake_backend(root)
            lifecycle_log = root / "lifecycle.log"
            result = run_router(
                [{"jsonrpc": "2.0", "id": 8, "method": "tools/list", "params": {}}],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "DEDIREN_MCP_STARTUP_TIMEOUT_SEC": "1.0",
                    "FAKE_HANG_METHOD": "tools/list",
                    "FAKE_LIFECYCLE_LOG": str(lifecycle_log),
                },
            )
            events = [
                line.split()[0]
                for line in lifecycle_log.read_text(encoding="utf-8").splitlines()
            ]

        self.assertEqual(result.returncode, 0, result.stderr)
        # The fake backend sleeps 60s in the hung request and logs "stop" only from
        # its SIGTERM handler, so start then stop proves the router terminated the
        # backend (and did not leave it sleeping or SIGKILL it) before replying.
        # (The fake logs "stop" from both the handler and its finally block.)
        self.assertEqual(events[0], "start")
        self.assertGreaterEqual(events.count("stop"), 1)
        self.assertEqual(set(events[1:]), {"stop"})
        error = responses_by_id(result)[8]["error"]
        self.assertEqual(error["code"], -32000)
        self.assertIn("timed out", error["message"])
        self.assertIn(str(fake_backend), error["message"])
        self.assertIn(f"cwd: {root.resolve()}", error["message"])
        self.assertIn("exit ", error["message"])
        self.assertIn("stderr:", error["message"])

    def test_dead_workspace_backend_is_restarted_only_for_the_next_tool_call(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            crash_marker = root / "crashed-once"
            lifecycle_log = root / "lifecycle.log"
            call = {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {
                    "name": "dediren_validate",
                    "arguments": {"workspaceRoot": str(workspace), "source": "model.json"},
                },
            }
            result = run_router(
                [{**call, "id": 9}, {**call, "id": 10}],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_CRASH_MARKER": str(crash_marker),
                    "FAKE_LIFECYCLE_LOG": str(lifecycle_log),
                },
            )
            log_lines = lifecycle_log.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertIn("error", responses[9])
        self.assertIn("result", responses[10])
        workspace_starts = [
            line for line in log_lines if line.startswith(f"start {workspace.resolve()} ")
        ]
        self.assertEqual(len(workspace_starts), 2, log_lines)

    def test_healthy_workspace_backend_is_reused_across_tool_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            lifecycle_log = root / "lifecycle.log"
            call = {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {
                    "name": "dediren_validate",
                    "arguments": {"workspaceRoot": str(workspace), "source": "model.json"},
                },
            }
            result = run_router(
                [{**call, "id": 12}, {**call, "id": 13}],
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_LIFECYCLE_LOG": str(lifecycle_log),
                },
            )
            log_lines = lifecycle_log.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        responses = responses_by_id(result)
        self.assertIn("result", responses[12])
        self.assertIn("result", responses[13])
        workspace_starts = [
            line for line in log_lines if line.startswith(f"start {workspace.resolve()} ")
        ]
        self.assertEqual(len(workspace_starts), 1, log_lines)

    def test_catalog_only_backend_is_reaped_while_router_stays_available(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake_backend = self._write_fake_backend(root)
            lifecycle_log = root / "lifecycle.log"
            process = subprocess.Popen(
                ["bash", str(LAUNCHER)],
                cwd=REPO_ROOT,
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={
                    **os.environ,
                    "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                    "FAKE_LIFECYCLE_LOG": str(lifecycle_log),
                },
            )
            assert process.stdin is not None
            assert process.stdout is not None
            try:
                process.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": 14, "method": "tools/list", "params": {}})
                    + "\n"
                )
                process.stdin.flush()
                self.assertIn("result", json.loads(process.stdout.readline()))
                # The catalog backend is reaped before the catalog response is
                # returned, so its stop line is already written.
                log_lines = lifecycle_log.read_text(encoding="utf-8").splitlines()
                self.assertTrue(
                    any(line.startswith(f"stop {root.resolve()} ") for line in log_lines),
                    log_lines,
                )
                self.assertIsNone(process.poll(), "router exited with its catalog backend")
                process.stdin.write(
                    json.dumps({"jsonrpc": "2.0", "id": 15, "method": "ping", "params": {}}) + "\n"
                )
                process.stdin.flush()
                self.assertEqual(json.loads(process.stdout.readline())["id"], 15)
                process.stdin.close()
                process.wait(timeout=10)
            finally:
                close_process(process)

    @unittest.skipUnless(hasattr(signal, "SIGTERM"), "requires process signals")
    def test_router_termination_closes_the_live_workspace_backend(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            fake_backend = self._write_fake_backend(root)
            lifecycle_log = root / "lifecycle.log"
            env = {
                **os.environ,
                "DEDIREN_MCP_LAUNCHER": str(fake_backend),
                "FAKE_LIFECYCLE_LOG": str(lifecycle_log),
            }
            process = subprocess.Popen(
                ["bash", str(LAUNCHER)],
                cwd=REPO_ROOT,
                text=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            assert process.stdin is not None
            assert process.stdout is not None
            try:
                request = {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "dediren_validate",
                        "arguments": {
                            "workspaceRoot": str(workspace),
                            "source": "model.json",
                        },
                    },
                }
                process.stdin.write(json.dumps(request) + "\n")
                process.stdin.flush()
                response = json.loads(process.stdout.readline())
                self.assertIn("result", response)
                process.terminate()
                process.wait(timeout=10)
            finally:
                close_process(process)
            # The router exits only after Backend.close has waited for the backend to stop.
            log_lines = lifecycle_log.read_text(encoding="utf-8").splitlines()

        workspace_events = [line for line in log_lines if str(workspace.resolve()) in line]
        self.assertTrue(any(line.startswith("start ") for line in workspace_events), log_lines)
        self.assertTrue(any(line.startswith("stop ") for line in workspace_events), log_lines)


if __name__ == "__main__":
    unittest.main()
