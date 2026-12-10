"""Coverage for the Dediren runtime resolver and provisioner.

These are pure unit tests over `dediren_runtime.py` against a fabricated
release, so they run everywhere without network access. The live-network smoke
lane stays in `architecture_dediren_release_test.py` behind
`DEDIREN_RUNTIME_SMOKE=1`.
"""

import email.message
import errno
import hashlib
import importlib.util
import io
import os
import ssl
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import types
import unittest
from unittest import mock
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = (
    REPO_ROOT
    / "souroldgeezer-architecture"
    / "skills"
    / "architecture-design"
    / "references"
    / "scripts"
)
RUNTIME_MODULE_PATH = SCRIPT_DIR / "dediren_runtime.py"
MCP_LAUNCHER = SCRIPT_DIR / "dediren-mcp.sh"


def load_runtime() -> Any:
    """Import the shipped module by path; it is a bundled resource, not a package."""
    spec = importlib.util.spec_from_file_location("dediren_runtime", RUNTIME_MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runtime = load_runtime()


def fake_release(
    version: str,
    *,
    members: Callable[[tarfile.TarFile], None] | None = None,
) -> tuple[bytes, str]:
    """Build a release archive and its SHA256SUMS body."""
    archive_name = f"dediren-agent-bundle-{version}.tar.xz"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
        if members is not None:
            members(archive)
        else:
            root = f"dediren-agent-bundle-{version}"
            launcher = b"#!/usr/bin/env bash\nprintf 'FAKE %s\\n' \"$*\"\n"
            info = tarfile.TarInfo(f"{root}/bin/dediren")
            info.size = len(launcher)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(launcher))
            manifest = b'{"version": "%s"}' % version.encode()
            info = tarfile.TarInfo(f"{root}/bundle.json")
            info.size = len(manifest)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(manifest))
    payload = buffer.getvalue()
    checksums = (
        f"{hashlib.sha256(payload).hexdigest()}  {archive_name}\n"
        f"{'0' * 64}  dediren-{version}.cdx.json\n"
    )
    return payload, checksums


def stub_fetch(payload: bytes, checksums: str) -> Callable[[str, float], bytes]:
    def fetch(url: str, _total_timeout: float) -> bytes:
        if url.endswith("/SHA256SUMS"):
            return checksums.encode()
        return payload

    return fetch


def add_archive_file(
    archive: tarfile.TarFile, name: str, body: bytes, *, mode: int | None = None
) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(body)
    if mode is not None:
        info.mode = mode
    archive.addfile(info, io.BytesIO(body))


def add_archive_link(
    archive: tarfile.TarFile, name: str, target: str, *, hard: bool = False
) -> None:
    info = tarfile.TarInfo(name)
    info.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
    info.linkname = target
    archive.addfile(info)


def write_fake_java(directory: Path, version_line: str) -> Path:
    """A stand-in `java` whose version probe prints `version_line`, independent of the host."""
    java = directory / "java"
    java.write_text(
        "#!/usr/bin/env bash\n" f"printf '{version_line}\\n' >&2\n", encoding="utf-8"
    )
    java.chmod(0o755)
    return java


class DataHomeResolutionTest(unittest.TestCase):
    def test_explicit_home_wins_over_every_host_variable(self) -> None:
        env = {
            "DEDIREN_HOME": "/opt/dediren",
            "CLAUDE_PLUGIN_DATA": "/claude",
            "COPILOT_PLUGIN_DATA": "/copilot",
            "PLUGIN_DATA": "/codex",
        }
        self.assertEqual(runtime.data_home(env), Path("/opt/dediren"))

    def test_each_host_variable_resolves_to_its_own_plugin_data_directory(self) -> None:
        for variable, root in (
            ("CLAUDE_PLUGIN_DATA", "/claude/data"),
            ("COPILOT_PLUGIN_DATA", "/copilot/data"),
            ("PLUGIN_DATA", "/codex/data"),
        ):
            with self.subTest(variable=variable):
                self.assertEqual(
                    runtime.data_home({variable: root}), Path(root) / "dediren"
                )

    def test_relative_home_is_refused_rather_than_silently_resolved(self) -> None:
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.data_home({"DEDIREN_HOME": "relative/path"})
        self.assertEqual(caught.exception.code, runtime.EXIT_CONFIG)

    def test_no_host_directory_yields_none_rather_than_a_guessed_location(self) -> None:
        # A guessed fallback is worse than none: the launcher runs as a host
        # process while the same scripts under an agent's shell tool may be
        # sandboxed, so a fallback can strand the bundle where the host never
        # looks.
        self.assertIsNone(runtime.data_home({}))

    def test_relative_host_variable_is_ignored_rather_than_used(self) -> None:
        self.assertIsNone(runtime.data_home({"CLAUDE_PLUGIN_DATA": "not/absolute"}))

    def test_unexpanded_token_falls_through_instead_of_failing_the_resolve(self) -> None:
        # Hosts differ in which config fields interpolate ${...}; Copilot, for
        # one, documents env substitution for LSP servers only. A manifest value
        # the host passed through verbatim must not poison resolution — the
        # host's own exported variable still gets its turn.
        env = {
            "DEDIREN_HOME": "${COPILOT_PLUGIN_DATA}/dediren",
            "COPILOT_PLUGIN_DATA": "/copilot/data",
        }
        self.assertEqual(runtime.data_home(env), Path("/copilot/data/dediren"))

    def test_every_lane_unexpanded_yields_none_not_a_literal_path(self) -> None:
        env = {
            "DEDIREN_HOME": "${COPILOT_PLUGIN_DATA}/dediren",
            "COPILOT_PLUGIN_DATA": "${SOMETHING_ELSE}",
        }
        self.assertIsNone(runtime.data_home(env))


class VersionFloorTest(unittest.TestCase):
    def test_shipped_pin_satisfies_the_shipped_floor(self) -> None:
        self.assertTrue(runtime.meets_floor(runtime.DEDIREN_VERSION_DEFAULT))

    def test_below_floor_override_is_refused_with_the_reason(self) -> None:
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.pinned_version({"DEDIREN_VERSION": "2026.07.01"})
        self.assertEqual(caught.exception.code, runtime.EXIT_CONFIG)
        self.assertIn(runtime.DEDIREN_VERSION_FLOOR, str(caught.exception))

    def test_non_calver_override_is_refused(self) -> None:
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.pinned_version({"DEDIREN_VERSION": "1.2.3"})

        self.assertEqual(caught.exception.code, runtime.EXIT_CONFIG)
        self.assertIn("must be CalVer", str(caught.exception))


class VersionProbeTest(unittest.TestCase):
    def completed(self, output: bytes, returncode: int = 0) -> mock.Mock:
        result = mock.Mock(returncode=returncode)
        result.stdout = output
        return result

    def test_public_probes_preserve_process_options_and_parse_versions(self) -> None:
        for probe, command, option, output, expected in (
            (runtime.reported_version, "dediren", "--version", b"dediren 2026.08.9\n", "2026.08.9"),
            (runtime.java_major_version, "java", "-version", b'openjdk version "21.0.2"\n', 21),
            (runtime.java_major_version, "java", "-version", b'java version "1.8.0_402"\n', 8),
        ):
            with self.subTest(output=output), mock.patch.object(
                runtime.subprocess, "run", return_value=self.completed(output)
            ) as run:
                self.assertEqual(probe(command), expected)
                run.assert_called_once()
                args, kwargs = run.call_args
                self.assertEqual(args, ([command, option],))
                self.assertEqual(kwargs["stdout"], runtime.subprocess.PIPE)
                self.assertEqual(kwargs["stderr"], runtime.subprocess.STDOUT)
                self.assertGreater(kwargs["timeout"], 0)
                self.assertEqual(set(kwargs), {"stdout", "stderr", "timeout"})

    def test_nonzero_exit_is_none_for_both_public_callers(self) -> None:
        with mock.patch.object(
            runtime.subprocess, "run", return_value=self.completed(b"2026.08.9", 1)
        ):
            self.assertIsNone(runtime.reported_version("dediren"))
            self.assertIsNone(runtime.java_major_version("java"))

    def test_oserror_and_timeout_are_none(self) -> None:
        for failure in (OSError("missing"), subprocess.TimeoutExpired("java", 120)):
            with self.subTest(failure=type(failure).__name__), mock.patch.object(
                runtime.subprocess, "run", side_effect=failure
            ):
                self.assertIsNone(runtime.reported_version("dediren"))
                self.assertIsNone(runtime.java_major_version("java"))

    def test_invalid_utf8_is_replaced_and_malformed_output_stays_none(self) -> None:
        with mock.patch.object(
            runtime.subprocess,
            "run",
            return_value=self.completed(b"dediren 2026.08.9 \xff"),
        ):
            self.assertEqual(runtime.reported_version("dediren"), "2026.08.9")
        with mock.patch.object(
            runtime.subprocess,
            "run",
            return_value=self.completed(b'openjdk version "21.0.2" \xff'),
        ):
            self.assertEqual(runtime.java_major_version("java"), 21)
        # Replacement must not join digits across an invalid byte. These cases
        # distinguish the existing replacement contract from errors="ignore".
        for probe, output, expected in (
            (runtime.reported_version, b"dediren 2026.08.\xff9", None),
            (runtime.java_major_version, b'openjdk version "2\xff1.0.2"', 2),
        ):
            with self.subTest(output=output), mock.patch.object(
                runtime.subprocess, "run", return_value=self.completed(output)
            ):
                self.assertEqual(probe("version-probe"), expected)
        with mock.patch.object(
            runtime.subprocess,
            "run",
            return_value=self.completed(b"not a version"),
        ):
            self.assertIsNone(runtime.reported_version("dediren"))
            self.assertIsNone(runtime.java_major_version("java"))


class ProvisioningTest(unittest.TestCase):
    def setUp(self) -> None:
        self.original_fetch = runtime.fetch
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "plugin-data" / "dediren"
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(lambda: setattr(runtime, "fetch", self.original_fetch))

    def incomplete_target(self) -> tuple[str, Path]:
        version = runtime.DEDIREN_VERSION_DEFAULT
        target = runtime.bundle_dir(self.home, version)
        target.mkdir(parents=True)
        marker = target / "keep-me"
        marker.write_text("incomplete", encoding="utf-8")
        return version, marker

    def test_verified_release_installs_into_the_plugin_data_directory(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        runtime.fetch = stub_fetch(payload, checksums)

        launcher = runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(launcher, runtime.bundle_launcher(runtime.bundle_dir(self.home, version)))
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertTrue((runtime.bundle_dir(self.home, version) / "bundle.json").is_file())

    def test_second_call_is_a_no_op_that_never_touches_the_network(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        runtime.fetch = stub_fetch(payload, checksums)
        runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        def refuse(url: str, _total_timeout: float) -> bytes:
            raise AssertionError(f"warm resolve must not fetch {url}")

        runtime.fetch = refuse
        self.assertIsNotNone(runtime.installed_launcher(self.home, version))
        runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

    def test_checksum_mismatch_refuses_the_archive_and_installs_nothing(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        tampered = payload + b"tampered"
        runtime.fetch = stub_fetch(tampered, checksums)

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertIn("checksum mismatch", str(caught.exception))
        self.assertIsNone(runtime.installed_launcher(self.home, version))

    def test_checksums_naming_no_bundle_is_refused(self) -> None:
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.archive_name_from_checksums(f"{'0' * 64}  README.md\n", "2026.08.2")

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("found 0", str(caught.exception))

    def test_checksums_naming_two_bundles_is_refused(self) -> None:
        body = (
            f"{'0' * 64}  dediren-agent-bundle-2026.08.2.tar.xz\n"
            f"{'1' * 64}  dediren-agent-bundle-2026.08.2.tar.gz\n"
        )
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.archive_name_from_checksums(body, "2026.08.2")

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("found 2", str(caught.exception))

    def test_concurrent_provisioning_installs_exactly_one_bundle(self) -> None:
        # Several sessions can start against one plugin data directory at once,
        # so the install must be serialised: a lost race would otherwise let one
        # resolver observe another's half-extracted bundle.
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        downloads = []
        underlying = stub_fetch(payload, checksums)
        workers = 4
        arrived = threading.Condition()
        arrivals = 0
        real_locked = runtime._locked

        def counting_locked(lock_path: Path, wait_seconds: float) -> Any:
            nonlocal arrivals
            with arrived:
                arrivals += 1
                arrived.notify_all()
            return real_locked(lock_path, wait_seconds)

        def counting_fetch(url: str, total_timeout: float) -> bytes:
            if not url.endswith("/SHA256SUMS"):
                downloads.append(url)
                # Forced interleaving: the lock holder does not publish until every
                # worker has passed the unlocked fast-path check and reached the
                # install lock, so a missing lock or a missing post-lock re-check
                # downloads more than once.
                with arrived:
                    if not arrived.wait_for(lambda: arrivals == workers, timeout=10):
                        raise AssertionError(
                            f"only {arrivals} of {workers} workers reached the install lock"
                        )
            return underlying(url, total_timeout)

        runtime.fetch = counting_fetch
        locked_patch = mock.patch.object(runtime, "_locked", counting_locked)
        locked_patch.start()
        self.addCleanup(locked_patch.stop)
        results: list[Path] = []
        errors: list[BaseException] = []

        def worker() -> None:
            try:
                results.append(
                    runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)
                )
            except BaseException as exc:  # noqa: BLE001 - surfaced by the assertion below
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
            self.assertFalse(thread.is_alive(), "a provisioning worker did not finish")

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 4)
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(len(downloads), 1, "the install ran more than once")
        self.assertTrue(os.access(results[0], os.X_OK))

    def test_archive_without_a_single_top_level_directory_is_refused(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT

        def flat(archive: tarfile.TarFile) -> None:
            body = b"loose"
            info = tarfile.TarInfo("dediren")
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))

        payload, checksums = fake_release(version, members=flat)
        runtime.fetch = stub_fetch(payload, checksums)

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("single top-level bundle directory", str(caught.exception))

    def test_invalid_staged_bundle_does_not_replace_an_incomplete_existing_target(self) -> None:
        """A broken download must not destroy a recoverable incomplete bundle."""
        version, marker = self.incomplete_target()

        def missing_manifest(archive: tarfile.TarFile) -> None:
            launcher = b"#!/usr/bin/env bash\nexit 0\n"
            info = tarfile.TarInfo(f"dediren-agent-bundle-{version}/bin/dediren")
            info.size = len(launcher)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(launcher))

        payload, checksums = fake_release(version, members=missing_manifest)
        runtime.fetch = stub_fetch(payload, checksums)

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("has no manifest", str(caught.exception))

        self.assertEqual(marker.read_text(encoding="utf-8"), "incomplete")

    def test_unsafe_archive_topology_does_not_mutate_an_incomplete_target(self) -> None:
        version, marker = self.incomplete_target()

        def composed_links(archive: tarfile.TarFile) -> None:
            root = f"dediren-agent-bundle-{version}"
            for name, linkname in ((f"{root}/alias", "."), (f"{root}/alias/escape", "..")):
                add_archive_link(archive, name, linkname)
            add_archive_file(archive, f"{root}/escape/marker", b"outside")

        payload, checksums = fake_release(version, members=composed_links)
        runtime.fetch = stub_fetch(payload, checksums)

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("beneath a link ancestor", str(caught.exception))

        self.assertEqual(marker.read_text(encoding="utf-8"), "incomplete")

    def test_launcher_is_made_executable_before_atomic_publication(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT

        def non_executable_launcher(archive: tarfile.TarFile) -> None:
            root = f"dediren-agent-bundle-{version}"
            launcher = b"#!/usr/bin/env bash\nexit 0\n"
            info = tarfile.TarInfo(f"{root}/bin/dediren")
            info.size = len(launcher)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(launcher))
            manifest = b'{}'
            info = tarfile.TarInfo(f"{root}/bundle.json")
            info.size = len(manifest)
            archive.addfile(info, io.BytesIO(manifest))

        payload, checksums = fake_release(version, members=non_executable_launcher)
        runtime.fetch = stub_fetch(payload, checksums)
        target = runtime.bundle_dir(self.home, version)
        replace = runtime.os.replace
        published_targets: list[object] = []

        def assert_staged_launcher_is_executable(source: object, destination: object) -> None:
            if Path(destination) == target:
                published_targets.append(destination)
                self.assertTrue(os.access(Path(source) / "bin" / "dediren", os.X_OK))
            replace(source, destination)

        with mock.patch.object(runtime.os, "replace", side_effect=assert_staged_launcher_is_executable):
            runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(
            len(published_targets), 1, "the staged tree must be published to the target"
        )

    def test_publish_failure_restores_quarantined_incomplete_target(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        target = runtime.bundle_dir(self.home, version)
        target.mkdir(parents=True)
        marker = target / "incomplete-before-publish"
        marker.write_text("recover me", encoding="utf-8")
        payload, checksums = fake_release(version)
        runtime.fetch = stub_fetch(payload, checksums)
        replace = runtime.os.replace
        publication_attempted = False

        def fail_only_the_staged_publication(source: object, destination: object) -> None:
            nonlocal publication_attempted
            if Path(destination) == target and not publication_attempted:
                publication_attempted = True
                raise OSError("simulated publication failure")
            replace(source, destination)

        with mock.patch.object(runtime.os, "replace", side_effect=fail_only_the_staged_publication):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("could not publish bundle", str(caught.exception))
        self.assertEqual(marker.read_text(encoding="utf-8"), "recover me")

    def test_lock_timeout_is_fatal_and_never_provisions_unlocked(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        runtime.fetch = stub_fetch(payload, checksums)
        original_wait = runtime.LOCK_WAIT_SECONDS
        runtime.LOCK_WAIT_SECONDS = 0
        self.addCleanup(lambda: setattr(runtime, "LOCK_WAIT_SECONDS", original_wait))

        with mock.patch.object(runtime.fcntl, "flock", side_effect=OSError(errno.EAGAIN, "busy")):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

            self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
            self.assertIn("timed out waiting for the install lock", str(caught.exception))

        self.assertFalse(runtime.bundle_dir(self.home, version).exists())

    def test_unexpected_lock_error_is_fatal_and_never_provisions_unlocked(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        runtime.fetch = stub_fetch(payload, checksums)

        with mock.patch.object(runtime.fcntl, "flock", side_effect=OSError(errno.EPERM, "not permitted")):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)

            self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
            self.assertIn("could not acquire the install lock", str(caught.exception))

        self.assertFalse(runtime.bundle_dir(self.home, version).exists())

    def test_archive_http_error_installs_nothing_and_releases_the_lock(self) -> None:
        version = runtime.DEDIREN_VERSION_DEFAULT
        payload, checksums = fake_release(version)
        sums_url = f"{runtime.release_base_url(runtime.DEDIREN_REPO_DEFAULT, version)}/SHA256SUMS"

        def urlopen(request: Any, **_kwargs: Any) -> FakeResponse:
            url = request.full_url
            if url == sums_url:
                return FakeResponse([checksums.encode()])
            error = runtime.urllib.error.HTTPError(
                url, 404, "gone", email.message.Message(), io.BytesIO(b"")
            )
            self.addCleanup(error.close)
            raise error

        with mock.patch.object(runtime.urllib.request, "urlopen", side_effect=urlopen):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("HTTP 404", str(caught.exception))
        self.assertFalse(runtime.bundle_dir(self.home, version).exists())
        self.assertEqual(
            [p.name for p in runtime.releases_dir(self.home).iterdir() if p.name.startswith(".extract-")],
            [],
        )

        # The lock was released: a zero-wait retry acquires it and installs.
        runtime.fetch = stub_fetch(payload, checksums)
        with mock.patch.object(runtime, "LOCK_WAIT_SECONDS", 0):
            launcher = runtime.provision(self.home, version, runtime.DEDIREN_REPO_DEFAULT)
        self.assertTrue(launcher.is_file())


class ExtractionSafetyTest(unittest.TestCase):
    """A checksum proves the archive is the published one, not that it is safe.

    `tarfile`'s own extraction filters are not available across the range of
    host interpreters this runs under, so the guard is hand-written and has to
    be tested directly.
    """

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.destination = Path(self.temp.name) / "unpacked"
        self.destination.mkdir()
        self.addCleanup(self.temp.cleanup)

    def extract_archive(self, build: Callable[[tarfile.TarFile], None]) -> None:
        archive_path = Path(self.temp.name) / "payload.tar"
        with tarfile.open(archive_path, "w") as archive:
            build(archive)
        runtime.extract(archive_path, self.destination)

    def test_absolute_member_path_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("/etc/passwd")
            info.size = 0
            archive.addfile(info, io.BytesIO(b""))

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)
        self.assertIn("absolute path", str(caught.exception))

    def test_parent_traversal_member_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/../../escape")
            info.size = 0
            archive.addfile(info, io.BytesIO(b""))

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)
        self.assertIn("parent traversal", str(caught.exception))

    def test_symlink_escaping_the_destination_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/evil")
            info.type = tarfile.SYMTYPE
            info.linkname = "../../../../etc/passwd"
            archive.addfile(info)

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)
        self.assertIn("escapes the destination", str(caught.exception))

    def test_absolute_symlink_target_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/evil")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            archive.addfile(info)

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("absolute path", str(caught.exception))

    def test_device_member_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/null")
            info.type = tarfile.CHRTYPE
            info.devmajor = 1
            info.devminor = 3
            archive.addfile(info)

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)
        self.assertIn("non-file", str(caught.exception))

    def assert_refused_and_nothing_extracted(
        self, build: Callable[[tarfile.TarFile], None], phrase: str
    ) -> None:
        def build_with_benign_first(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/ok.txt")
            info.size = 2
            archive.addfile(info, io.BytesIO(b"ok"))
            build(archive)

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build_with_benign_first)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn(phrase, str(caught.exception))
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_fifo_member_is_refused_and_nothing_is_extracted(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/pipe")
            info.type = tarfile.FIFOTYPE
            archive.addfile(info)

        self.assert_refused_and_nothing_extracted(build, "non-file")

    def test_hardlink_escaping_the_destination_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/evil")
            info.type = tarfile.LNKTYPE
            info.linkname = "../../../../etc/passwd"
            archive.addfile(info)

        self.assert_refused_and_nothing_extracted(build, "escapes the destination")

    def test_absolute_hardlink_target_is_refused(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            info = tarfile.TarInfo("bundle/evil")
            info.type = tarfile.LNKTYPE
            info.linkname = "/etc/passwd"
            archive.addfile(info)

        self.assert_refused_and_nothing_extracted(build, "absolute path")

    def test_contained_symlink_is_allowed(self) -> None:
        # The guard must refuse escapes without breaking a legitimate bundle
        # that ships an internal relative symlink.
        def build(archive: tarfile.TarFile) -> None:
            body = b"real"
            info = tarfile.TarInfo("bundle/lib/real.jar")
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
            link = tarfile.TarInfo("bundle/lib/alias.jar")
            link.type = tarfile.SYMTYPE
            link.linkname = "real.jar"
            archive.addfile(link)

        self.extract_archive(build)
        self.assertTrue((self.destination / "bundle" / "lib" / "alias.jar").is_symlink())

    def test_composed_symlink_ancestor_is_refused_before_any_member_is_written(self) -> None:
        outside_marker = Path(self.temp.name) / "marker.txt"

        def build(archive: tarfile.TarFile) -> None:
            for name, linkname in (("alias", "."), ("alias/escape", "..")):
                add_archive_link(archive, name, linkname)
            add_archive_file(archive, "escape/marker.txt", b"outside")

        with self.assertRaises(runtime.DedirenError) as caught:
            self.extract_archive(build)

        self.assertIn("link ancestor", str(caught.exception))
        self.assertFalse(outside_marker.exists())
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_duplicate_member_is_refused_before_any_member_is_written(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            for body in (b"first", b"second"):
                add_archive_file(archive, "bundle/file.txt", body)

        self.assert_refused_and_nothing_extracted(build, "duplicate path")

    def test_cyclic_links_are_refused_before_any_member_is_written(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            for name, linkname in (("bundle/a", "b"), ("bundle/b", "a")):
                add_archive_link(archive, name, linkname)

        self.assert_refused_and_nothing_extracted(build, "link cycle")

    def test_safe_forward_symlink_and_hardlink_are_preserved(self) -> None:
        def build(archive: tarfile.TarFile) -> None:
            add_archive_link(archive, "bundle/lib/alias.jar", "real.jar")
            add_archive_link(archive, "bundle/lib/copy.jar", "bundle/lib/real.jar", hard=True)
            add_archive_file(archive, "bundle/lib/real.jar", b"real")

        self.extract_archive(build)

        real = self.destination / "bundle" / "lib" / "real.jar"
        alias = self.destination / "bundle" / "lib" / "alias.jar"
        copy = self.destination / "bundle" / "lib" / "copy.jar"
        self.assertEqual(alias.read_bytes(), b"real")
        self.assertTrue(alias.is_symlink())
        self.assertEqual(copy.stat().st_ino, real.stat().st_ino)

    def test_member_count_limit_is_checked_before_extraction(self) -> None:
        archive = mock.MagicMock()
        archive.getmembers.side_effect = AssertionError("bulk enumeration is unsafe")

        def guarded_members():
            for index in range(3):
                yield tarfile.TarInfo(f"bundle/{index}.txt")
            raise AssertionError("enumerated beyond the first over-limit member")

        archive.__iter__.side_effect = guarded_members
        with mock.patch.object(runtime, "MAX_ARCHIVE_MEMBERS", 2):
            with self.assertRaises(runtime.DedirenError) as caught:
                list(runtime.safe_members(archive, self.destination))

        self.assertIn("member count", str(caught.exception))
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_expanded_size_limits_accept_the_boundary_and_refuse_one_byte_over(self) -> None:
        body = b"1234"

        def build(archive: tarfile.TarFile) -> None:
            add_archive_file(archive, "bundle/file.txt", body)

        with mock.patch.multiple(
            runtime, MAX_ARCHIVE_FILE_BYTES=4, MAX_ARCHIVE_TOTAL_BYTES=4
        ):
            self.extract_archive(build)
            self.assertEqual((self.destination / "bundle" / "file.txt").read_bytes(), body)
            self.destination = Path(self.temp.name) / "overflow"
            self.destination.mkdir()
            body = b"12345"
            with self.assertRaises(runtime.DedirenError) as caught:
                self.extract_archive(build)

        self.assertIn("per-file limit", str(caught.exception))
        self.assertEqual(list(self.destination.iterdir()), [])

        archive = mock.MagicMock()
        oversized = tarfile.TarInfo("bundle/oversized")
        oversized.size = 5

        def one_member_only():
            yield oversized
            raise AssertionError("enumerated beyond the over-limit member")

        archive.__iter__.side_effect = one_member_only
        with mock.patch.multiple(runtime, MAX_ARCHIVE_FILE_BYTES=5, MAX_ARCHIVE_TOTAL_BYTES=4):
            with self.assertRaises(runtime.DedirenError) as caught:
                list(runtime.safe_members(archive, self.destination))

        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("expanded size exceeds limit", str(caught.exception))


class FakeResponse:
    """Chunked urlopen response served from a fixed list of byte chunks."""

    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = list(chunks)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def read(self, _size: int = -1) -> bytes:
        return self.chunks.pop(0) if self.chunks else b""


class FetchTest(unittest.TestCase):
    """The urllib lane, driven at the process boundary with no network or sleeps."""

    URL = "https://example.invalid/SHA256SUMS"

    def http_error(self, code: int, reason: str) -> Exception:
        error = runtime.urllib.error.HTTPError(
            self.URL, code, reason, email.message.Message(), io.BytesIO(b"")
        )
        self.addCleanup(error.close)
        return error

    def patch_urlopen(self, behaviour: Any) -> mock.MagicMock:
        urlopen = mock.MagicMock(side_effect=behaviour)
        patcher = mock.patch.object(runtime.urllib.request, "urlopen", urlopen)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Replace only the runtime's clock: patching the shared time module would
        # also capture subprocess's own poll sleeps and blur the retry back-off.
        self.sleep = mock.Mock()
        clock = mock.patch.object(
            runtime,
            "time",
            types.SimpleNamespace(monotonic=time.monotonic, sleep=self.sleep),
        )
        clock.start()
        self.addCleanup(clock.stop)
        return urlopen

    def test_chunks_are_joined_into_the_payload(self) -> None:
        self.patch_urlopen(lambda *_a, **_k: FakeResponse([b"ab", b"cd"]))
        self.assertEqual(runtime.fetch(self.URL, 60.0), b"abcd")

    def test_deadline_exceeded_mid_download_is_unavailable(self) -> None:
        self.patch_urlopen(lambda *_a, **_k: FakeResponse([b"ab", b"cd"]))
        # Deadline is start + 10; the first loop check is already past it.
        with mock.patch.object(runtime.time, "monotonic", side_effect=[0.0, 11.0]):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.fetch(self.URL, 10.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("download exceeded 10s", str(caught.exception))

    def test_download_over_the_byte_ceiling_is_unavailable(self) -> None:
        self.patch_urlopen(lambda *_a, **_k: FakeResponse([b"abcd", b"efgh"]))
        with mock.patch.object(runtime, "MAX_DOWNLOAD_BYTES", 6):
            with self.assertRaises(runtime.DedirenError) as caught:
                runtime.fetch(self.URL, 60.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("6 byte ceiling", str(caught.exception))

    def test_download_exactly_at_the_ceiling_is_accepted(self) -> None:
        self.patch_urlopen(lambda *_a, **_k: FakeResponse([b"abcd", b"ef"]))
        with mock.patch.object(runtime, "MAX_DOWNLOAD_BYTES", 6):
            self.assertEqual(runtime.fetch(self.URL, 60.0), b"abcdef")

    def test_server_errors_retry_then_fail_after_every_attempt(self) -> None:
        error = self.http_error(503, "busy")
        urlopen = self.patch_urlopen(error)
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.fetch(self.URL, 60.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("download failed", str(caught.exception))
        self.assertIn("503", str(caught.exception))
        self.assertEqual(urlopen.call_count, runtime.DOWNLOAD_ATTEMPTS)
        self.assertEqual(self.sleep.call_count, runtime.DOWNLOAD_ATTEMPTS - 1)

    def test_client_error_fails_at_once_without_retry(self) -> None:
        error = self.http_error(404, "gone")
        urlopen = self.patch_urlopen(error)
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.fetch(self.URL, 60.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("HTTP 404", str(caught.exception))
        self.assertEqual(urlopen.call_count, 1)
        self.sleep.assert_not_called()

    def test_url_errors_retry_then_fail_after_every_attempt(self) -> None:
        urlopen = self.patch_urlopen(runtime.urllib.error.URLError("unreachable"))
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.fetch(self.URL, 60.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("unreachable", str(caught.exception))
        self.assertEqual(urlopen.call_count, runtime.DOWNLOAD_ATTEMPTS)

    def test_connection_errors_retry_then_succeed(self) -> None:
        urlopen = self.patch_urlopen(
            [ConnectionResetError("reset"), FakeResponse([b"ok"])]
        )
        self.assertEqual(runtime.fetch(self.URL, 60.0), b"ok")
        self.assertEqual(urlopen.call_count, 2)
        self.sleep.assert_called_once()

    def test_persistent_connection_errors_fail_after_every_attempt(self) -> None:
        urlopen = self.patch_urlopen(ConnectionResetError("reset"))
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.fetch(self.URL, 60.0)
        self.assertIn("reset", str(caught.exception))
        self.assertEqual(urlopen.call_count, runtime.DOWNLOAD_ATTEMPTS)

    # TLS-trust fallback: urllib fails certificate verification, so fetch hands
    # the URL to the platform's own curl / wget, found only on the patched PATH.

    def tls_failure(self) -> Exception:
        return runtime.urllib.error.URLError(ssl.SSLCertVerificationError("no roots"))

    def fake_clients(self, **scripts: str) -> None:
        """Install `#!/bin/sh` clients as the only executables on PATH.

        Each body runs after the script has parsed its own argv for the output
        path (the argument after `-o` for curl, `-O` for wget) into `$out`.
        """
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        for name, body in scripts.items():
            path = Path(scratch.name) / name
            path.write_text(
                "#!/bin/sh\nwhile [ $# -gt 0 ]; do\n"
                '  case "$1" in -o|-O) out="$2"; shift;; esac\n  shift\ndone\n'
                + body + "\n",
                encoding="utf-8",
            )
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        patcher = mock.patch.dict(os.environ, {"PATH": scratch.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_no_retry_sleep(self) -> None:
        # Nothing on the TLS-failure path may sleep: fetch's retry back-off is
        # the only runtime sleeper here (the install-lock poll is not reached).
        self.sleep.assert_not_called()

    def assert_tls_failure(self, urlopen: mock.MagicMock) -> None:
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.fetch(self.URL, 60.0)
        self.assertEqual(caught.exception.code, runtime.EXIT_UNAVAILABLE)
        self.assertIn("TLS certificate verification failed", str(caught.exception))
        self.assertIn("no working curl or wget", str(caught.exception))
        self.assertEqual(urlopen.call_count, 1)
        self.assert_no_retry_sleep()

    def test_tls_failure_uses_curl_without_retry_or_sleep(self) -> None:
        urlopen = self.patch_urlopen(self.tls_failure())
        self.fake_clients(curl='printf "%s" from-curl > "$out"')
        self.assertEqual(runtime.fetch(self.URL, 60.0), b"from-curl")
        self.assertEqual(urlopen.call_count, 1)
        self.assert_no_retry_sleep()

    def test_tls_failure_uses_wget_when_curl_is_absent(self) -> None:
        urlopen = self.patch_urlopen(self.tls_failure())
        self.fake_clients(wget='printf "%s" from-wget > "$out"')
        self.assertEqual(runtime.fetch(self.URL, 60.0), b"from-wget")
        self.assertEqual(urlopen.call_count, 1)
        self.assert_no_retry_sleep()

    def test_tls_failure_falls_back_to_wget_when_curl_exits_nonzero(self) -> None:
        urlopen = self.patch_urlopen(self.tls_failure())
        self.fake_clients(
            curl='printf "%s" partial > "$out"; exit 22',
            wget='printf "%s" from-wget > "$out"',
        )
        self.assertEqual(runtime.fetch(self.URL, 60.0), b"from-wget")
        self.assertEqual(urlopen.call_count, 1)
        self.assert_no_retry_sleep()

    def test_tls_failure_without_any_client_is_unavailable(self) -> None:
        urlopen = self.patch_urlopen(self.tls_failure())
        self.fake_clients()
        self.assert_tls_failure(urlopen)

    def test_tls_failure_with_every_client_failing_is_unavailable(self) -> None:
        urlopen = self.patch_urlopen(self.tls_failure())
        self.fake_clients(curl="exit 60", wget="exit 5")
        self.assert_tls_failure(urlopen)


class JavaDiagnosticTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        runtime._java_verified = False
        self.addCleanup(lambda: setattr(runtime, "_java_verified", False))

    def fake_java(self, version_line: str) -> str:
        return str(write_fake_java(Path(self.temp.name), version_line))

    def test_too_old_runtime_names_the_detected_major_version(self) -> None:
        java = self.fake_java('openjdk version "17.0.9" 2023-10-17')
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.require_java_21({"JAVACMD": java})
        message = str(caught.exception)
        self.assertIn("Java 17", message)
        self.assertIn("21", message)

    def test_absent_runtime_says_so_precisely(self) -> None:
        env = {
            "JAVACMD": "",
            "PATH": self.temp.name,
            "SDKMAN_DIR": str(Path(self.temp.name) / "absent-sdkman"),
        }
        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.require_java_21(env)
        self.assertIn("no Java runtime found", str(caught.exception))

    def test_supported_runtime_passes(self) -> None:
        java = self.fake_java('openjdk version "21.0.2" 2024-01-16')
        runtime.require_java_21({"JAVACMD": java})

    def test_legacy_dotted_version_string_reads_the_second_field(self) -> None:
        java = self.fake_java('java version "1.8.0_392"')
        self.assertEqual(runtime.java_major_version(java), 8)


class ResolutionOrderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.empty_path = str(self.root / "empty-bin")
        (self.root / "empty-bin").mkdir()

    def executable(self, path: Path, version: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "#!/usr/bin/env bash\n"
            f"printf 'dediren {version}\\n'\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    def managed_install(self, home: Path, version: str) -> Path:
        bundle = runtime.bundle_dir(home, version)
        (bundle / "bundle.json").parent.mkdir(parents=True, exist_ok=True)
        (bundle / "bundle.json").write_text("{}", encoding="utf-8")
        return self.executable(runtime.bundle_launcher(bundle), version)

    def test_explicit_command_outranks_a_managed_install(self) -> None:
        home = self.root / "data"
        self.managed_install(home, runtime.DEDIREN_VERSION_DEFAULT)
        explicit = self.executable(self.root / "explicit" / "dediren", "2026.08.2")

        resolved = runtime.resolve(
            {"DEDIREN_COMMAND": str(explicit), "DEDIREN_HOME": str(home), "PATH": self.empty_path}
        )

        self.assertEqual(resolved, explicit.resolve())

    def test_managed_install_outranks_a_path_install(self) -> None:
        home = self.root / "data"
        managed = self.managed_install(home, runtime.DEDIREN_VERSION_DEFAULT)
        path_dir = self.root / "path-bin"
        self.executable(path_dir / "dediren", "2026.08.2")

        resolved = runtime.resolve({"DEDIREN_HOME": str(home), "PATH": str(path_dir)})

        self.assertEqual(resolved, managed)

    def test_path_install_below_the_floor_is_skipped(self) -> None:
        path_dir = self.root / "path-bin"
        self.executable(path_dir / "dediren", "2026.07.01")
        env = {
            "DEDIREN_HOME": str(self.root / "data"),
            "PATH": str(path_dir),
            "XDG_CACHE_HOME": str(self.root / "no-cache"),
            "DEDIREN_AUTO_INSTALL": "0",
        }

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.resolve(env)

        # Reaching the auto-install refusal proves the stale PATH copy did not
        # shadow the pin: a below-floor render fails the skill's post-render step
        # rather than failing here, so it must never win.
        self.assertEqual(caught.exception.code, runtime.EXIT_NOT_FOUND)
        self.assertIn("DEDIREN_AUTO_INSTALL", str(caught.exception))

    def test_path_install_at_or_above_the_floor_is_used(self) -> None:
        path_dir = self.root / "path-bin"
        expected = self.executable(path_dir / "dediren", "2026.08.2")

        resolved = runtime.resolve(
            {"DEDIREN_HOME": str(self.root / "data"), "PATH": str(path_dir)}
        )

        self.assertEqual(resolved, expected)

    def test_legacy_cache_is_still_honoured_for_migrating_hosts(self) -> None:
        cache = self.root / "cache"
        self.executable(
            cache / "dediren" / "releases" / "dediren-agent-bundle-2026.08.1" / "bin" / "dediren",
            "2026.08.1",
        )

        resolved = runtime.resolve(
            {
                "DEDIREN_HOME": str(self.root / "data"),
                "PATH": self.empty_path,
                "XDG_CACHE_HOME": str(cache),
                "HOME": str(self.root),
            }
        )

        self.assertEqual(resolved.name, "dediren")
        self.assertIn("2026.08.1", str(resolved))

    def test_missing_data_directory_and_no_runtime_exits_config(self) -> None:
        env = {
            "PATH": self.empty_path,
            "XDG_CACHE_HOME": str(self.root / "no-cache"),
            "HOME": str(self.root / "no-home"),
        }

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.resolve(env)

        self.assertEqual(caught.exception.code, runtime.EXIT_CONFIG)
        self.assertIn("DEDIREN_HOME", str(caught.exception))

    def test_resolve_only_mode_never_provisions(self) -> None:
        env = {
            "DEDIREN_HOME": str(self.root / "data"),
            "PATH": self.empty_path,
            "XDG_CACHE_HOME": str(self.root / "no-cache"),
            "HOME": str(self.root / "no-home"),
        }

        with self.assertRaises(runtime.DedirenError) as caught:
            runtime.resolve(env, allow_install=False)

        self.assertEqual(caught.exception.code, runtime.EXIT_NOT_FOUND)
        self.assertFalse((self.root / "data").exists())


class LauncherContractTest(unittest.TestCase):
    def test_launcher_delegates_resolution_to_the_runtime_module(self) -> None:
        # Resolution and provisioning live in dediren_runtime.py, so the launcher
        # must hand --upstream to it. Observable through the executed lane: an
        # explicit DEDIREN_COMMAND is resolved by the runtime module and exec'd
        # with the workspace, which the shell launcher could not do itself.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            probe = root / "probe-dediren"
            probe.write_text('#!/bin/sh\nprintf "probe-args:%s\\n" "$*"\n', encoding="utf-8")
            probe.chmod(0o755)
            # The runtime's Java 21 probe must not depend on the host's Java.
            java = write_fake_java(root, 'openjdk version "21.0.2" 2024-01-16')
            env = {
                **os.environ,
                "DEDIREN_COMMAND": str(probe),
                "DEDIREN_HOME": str(root / "home"),
                "DEDIREN_AUTO_INSTALL": "0",
                "JAVACMD": str(java),
            }

            result = subprocess.run(
                ["bash", str(MCP_LAUNCHER), "--upstream", str(workspace)],
                text=True,
                capture_output=True,
                timeout=60,
                env=env,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("probe-args:mcp --root", result.stdout)
        self.assertIn(str(workspace.resolve()), result.stdout)


if __name__ == "__main__":
    unittest.main()
