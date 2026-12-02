from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "fingerprint_sample.py"
FORBIDDEN_MODULES = ("ai_coordinator.governor", "ai_coordinator.storage", "ai_coordinator.cli")
DB_SUFFIXES = (".sqlite", ".sqlite3", ".db", "-wal", "-shm", "-journal")
PRIVATE_MODULE = "_fingerprint_sample_process"


def load_script_module():
    spec = importlib.util.spec_from_file_location("fingerprint_sample_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def recorder_argv(out: Path, command: list[str], *options: str) -> list[str]:
    return [
        sys.executable, "-I", str(SCRIPT),
        "--out", str(out),
        "--activity-class", "python_startup",
        "--tool", "python",
        "--child-output", "devnull",
        *options,
        "--", *command,
    ]


def read_records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def all_strings(value) -> list[str]:
    """Every string key and value inside a decoded JSON document."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in all_strings(k) + all_strings(v)]
    if isinstance(value, list):
        return [s for item in value for s in all_strings(item)]
    return []


class RecorderCliTests(unittest.TestCase):
    """Platform-independent checks of the command line."""

    def test_non_windows_exits_with_a_clear_message_and_records_nothing(self):
        module = load_script_module()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            stderr = io.StringIO()
            with mock.patch.object(module, "_is_windows", return_value=False), contextlib.redirect_stderr(stderr):
                code = module.main(["--out", str(out), "--activity-class", "a", "--tool", "t", "--", "x"])
            self.assertEqual(code, module.EXIT_UNSUPPORTED_OS)
            self.assertIn("Windows only", stderr.getvalue())
            self.assertFalse(out.exists())
        self.assertNotIn(PRIVATE_MODULE, sys.modules)

    def test_command_must_follow_double_dash(self):
        module = load_script_module()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(module.main(["--out", "x.jsonl", "--activity-class", "a", "--tool", "t"]), 2)
            self.assertEqual(module.main(["--out", "x.jsonl", "--activity-class", "a", "--tool", "t", "--"]), 2)
            self.assertEqual(module.main(["--activity-class", "a", "--", "x"]), 2)

    def test_large_windows_exit_codes_pass_on_as_signed_32_bit(self):
        module = load_script_module()
        self.assertEqual(module._exit_status(7), 7)
        self.assertEqual(module._exit_status(0xC000013A), 0xC000013A - 2**32)

    def test_non_finite_or_out_of_range_timeout_is_a_usage_error_before_anything_starts(self):
        module = load_script_module()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            base = ["--out", str(out), "--activity-class", "a", "--tool", "t"]
            for value in ("inf", "-inf", "nan", "1e400", "0", "-1", "4294967.5", "5000000"):
                with self.subTest(value=value):
                    stderr = io.StringIO()
                    with mock.patch.object(module, "load_process_module") as loader, contextlib.redirect_stderr(stderr):
                        code = module.main([*base, "--timeout-s", value, "--", "x"])
                    self.assertEqual(code, module.EXIT_USAGE)
                    self.assertIn("--timeout-s", stderr.getvalue())
                    loader.assert_not_called()
            self.assertFalse(out.exists())
            # The largest accepted value passes validation (the non-Windows exit comes next).
            with mock.patch.object(module, "_is_windows", return_value=False), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(module.main([*base, "--timeout-s", "4294967", "--", "x"]), module.EXIT_UNSUPPORTED_OS)

    def test_process_py_load_failure_is_a_setup_failure_not_a_traceback(self):
        module = load_script_module()
        original_loader = module.load_process_module
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules):
            sys.modules.pop(PRIVATE_MODULE, None)
            root = Path(tmp)
            sources = {
                "missing": root / "missing.py",
                "syntax": root / "syntax.py",
                "package_import": root / "package_import.py",
            }
            sources["syntax"].write_text("def broken(:\n", encoding="utf-8")
            sources["package_import"].write_text("from . import storage\n", encoding="utf-8")
            for name, path in sources.items():
                with self.subTest(source=name):
                    with self.assertRaises(module.RecorderError) as caught:
                        original_loader(path)
                    self.assertIn(path.name, str(caught.exception))
                    self.assertIsNone(caught.exception.__cause__)
                    self.assertNotIn(PRIVATE_MODULE, sys.modules)
            out = root / "samples.jsonl"
            stderr = io.StringIO()
            with mock.patch.object(module, "load_process_module", lambda: original_loader(sources["package_import"])), \
                    mock.patch.object(module, "_is_windows", return_value=True), contextlib.redirect_stderr(stderr):
                code = module.main(["--out", str(out), "--activity-class", "a", "--tool", "t", "--", "x", "arg-marker-3e1f"])
            self.assertEqual(code, module.EXIT_SETUP_FAILED)
            self.assertIn("cannot load package_import.py (ImportError)", stderr.getvalue())
            self.assertNotIn("arg-marker-3e1f", stderr.getvalue())
            self.assertFalse(out.exists())


@unittest.skipUnless(os.name == "nt", "the recorder measures through Windows Job Objects")
class RecorderRunTests(unittest.TestCase):
    def test_tiny_python_child_produces_a_measured_record(self):
        busy = "import time\nt = time.perf_counter()\nwhile time.perf_counter() - t < 0.3:\n    pass\n"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            done = subprocess.run(
                recorder_argv(out, [sys.executable, "-I", "-c", busy], "--stage", "unit"),
                capture_output=True, text=True, cwd=REPO_ROOT, timeout=120,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            (record,) = read_records(out)
        self.assertEqual(record["schema_version"], "fingerprint_sample/1")
        self.assertEqual((record["activity_class"], record["tool"], record["stage"]), ("python_startup", "python", "unit"))
        self.assertEqual(record["exit_code"], 0)
        self.assertIs(record["timed_out"], False)
        for field in ("cpu_user_s", "cpu_kernel_s", "duration_s", "child_lifetime_s"):
            self.assertIsInstance(record[field], float, field)
            self.assertEqual(record["provenance"][field], "measured", field)
        self.assertGreater(record["cpu_user_s"] + record["cpu_kernel_s"], 0)
        self.assertGreater(record["child_lifetime_s"], 0)
        self.assertGreater(record["duration_s"], 0)
        self.assertGreaterEqual(record["total_processes"], 1)
        self.assertGreater(record["peak_job_memory_bytes"], 0)
        for field in ("read_bytes", "write_bytes"):
            self.assertIsInstance(record[field], int, field)
        self.assertEqual(record["units"]["duration_s"], "s")
        self.assertEqual(record["units"]["peak_job_memory_bytes"], "bytes")
        self.assertIn("GetProcessTimes", record["sources"]["child_lifetime_s"])
        observed = dt.datetime.fromisoformat(record["observed_at"])
        self.assertIsNotNone(observed.utcoffset())
        self.assertIsNotNone(dt.datetime.fromisoformat(record["started_at"]).utcoffset())
        self.assertEqual(record["host"]["logical_cores"], os.cpu_count())
        if record["host_key"] is not None:
            self.assertIn(f"|{os.cpu_count()}c|", record["host_key"])
        if record["git_sha"] is not None:
            self.assertRegex(record["git_sha"], r"^[0-9a-f]{40}([0-9a-f]{24})?$")
            self.assertEqual((record["version"], record["version_source"]), (record["git_sha"], "git_sha_of_cwd"))

    def test_exit_code_is_propagated(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            done = subprocess.run(
                recorder_argv(out, [sys.executable, "-I", "-c", "import sys; sys.exit(7)"]),
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(done.returncode, 7, done.stderr)
            self.assertEqual(read_records(out)[0]["exit_code"], 7)

    def test_command_arguments_and_environment_are_not_recorded(self):
        env = dict(os.environ)
        env["FP_SAMPLE_ENV_MARKER"] = "env-marker-5b0e"
        command = [sys.executable, "-I", "-c", "import sys; sys.exit(0)", "arg-marker-91d2"]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            done = subprocess.run(recorder_argv(out, command), capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            raw = out.read_text(encoding="utf-8")
        (record,) = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(record["command"], {"argv0": os.path.basename(sys.executable), "arg_count": 4})
        for marker in ("arg-marker-91d2", "sys.exit(0)", "env-marker-5b0e", "FP_SAMPLE_ENV_MARKER"):
            self.assertNotIn(marker, raw)
            self.assertNotIn(marker, done.stdout + done.stderr)
        interpreter_dir = str(Path(sys.executable).parent).lower()
        self.assertFalse([text for text in all_strings(record) if interpreter_dir in text.lower()])
        for key in ("env", "environment", "cwd", "argv", "args"):
            self.assertNotIn(key, record)

    def test_no_database_file_is_created_under_redirected_home_and_programdata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            redirected = {
                "HOME": root / "home",
                "USERPROFILE": root / "home",
                "PROGRAMDATA": root / "programdata",
                "ALLUSERSPROFILE": root / "programdata",
                "APPDATA": root / "appdata",
                "LOCALAPPDATA": root / "localappdata",
                "TEMP": root / "temp",
                "TMP": root / "temp",
                "AI_COORDINATOR_HOME": root / "coordinator-home",
                "AI_COORDINATOR_GLOBAL_GOVERNOR_DIR": root / "governor",
            }
            for path in redirected.values():
                path.mkdir(parents=True, exist_ok=True)
            env = {k: v for k, v in os.environ.items() if k.upper() not in redirected}
            env.update({k: str(v) for k, v in redirected.items()})
            out = root / "out" / "samples.jsonl"
            done = subprocess.run(
                recorder_argv(out, [sys.executable, "-I", "-c", "pass"]),
                capture_output=True, text=True, env=env, cwd=root, timeout=120,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
            self.assertEqual(files, ["out/samples.jsonl"])
            for name in files:
                self.assertFalse(name.lower().endswith(DB_SUFFIXES), name)

    def test_timeout_terminates_the_job_and_is_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            started = time.monotonic()
            done = subprocess.run(
                recorder_argv(out, [sys.executable, "-I", "-c", "import time; time.sleep(30)"], "--timeout-s", "1"),
                capture_output=True, text=True, timeout=120,
            )
            elapsed = time.monotonic() - started
            self.assertEqual(done.returncode, 124, done.stderr)
            self.assertLess(elapsed, 25)
            (record,) = read_records(out)
        self.assertIs(record["timed_out"], True)
        self.assertGreaterEqual(record["duration_s"], 1.0)
        self.assertLess(record["duration_s"], 25)

    def test_unstartable_command_records_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            missing = str(Path(tmp) / "secret-token-path" / "nope.exe")
            done = subprocess.run(recorder_argv(out, [missing, "--token", "s3cr3t"]), capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 70, done.stderr)
            self.assertFalse(out.exists())
            self.assertNotIn("secret-token-path", done.stderr)
            self.assertNotIn("s3cr3t", done.stderr)

    def test_descendant_left_running_is_killed_when_the_job_closes(self):
        from ai_coordinator.process import WindowsProcessController, safe_process_alive, safe_terminate_tree

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pid_file = root / "grandchild.pid"
            release = root / "release"
            out = root / "samples.jsonl"
            parent_code = textwrap.dedent(
                f"""
                import os, pathlib, subprocess, sys, time
                child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"])
                target = pathlib.Path({str(pid_file)!r})
                staging = target.with_name(target.name + ".tmp")
                staging.write_text(str(child.pid), encoding="ascii")
                os.replace(staging, target)
                release = pathlib.Path({str(release)!r})
                deadline = time.monotonic() + 60
                while not release.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                """
            )
            recorder = subprocess.Popen(
                recorder_argv(out, [sys.executable, "-I", "-c", parent_code]),
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
            )
            try:
                deadline = time.monotonic() + 60
                while not pid_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(pid_file.exists(), "the measured command did not start its child")
                pid = int(pid_file.read_text(encoding="ascii"))
                create_ns = WindowsProcessController.get_creation_time(pid)
                self.assertIsNotNone(create_ns)
                self.addCleanup(
                    lambda: safe_process_alive(pid, expected_create_time_ns=create_ns)
                    and safe_terminate_tree(pid, expected_create_time_ns=create_ns)
                )
                self.assertTrue(safe_process_alive(pid, expected_create_time_ns=create_ns))
                release.write_text("go", encoding="ascii")
                _, stderr = recorder.communicate(timeout=120)
            finally:
                if recorder.poll() is None:
                    recorder.kill()
                    recorder.wait(timeout=30)
            self.assertEqual(recorder.returncode, 0, stderr)
            started = time.monotonic()
            alive = safe_process_alive(pid, expected_create_time_ns=create_ns)
            while alive and time.monotonic() - started < 10:
                time.sleep(0.05)
                alive = safe_process_alive(pid, expected_create_time_ns=create_ns)
            self.assertFalse(alive, "a descendant outlived the private Job")
            (record,) = read_records(out)
        self.assertGreaterEqual(record["total_processes"], 2)
        self.assertGreaterEqual(record["active_processes_at_read"], 1)


@unittest.skipUnless(os.name == "nt", "the recorder measures through Windows Job Objects")
class RecorderFallbackWaitTests(unittest.TestCase):
    """A root that does not exit after termination never leaks the command into a traceback.

    Each case runs in its own interpreter: loading process.py a second time
    inside the pytest process would re-set argtypes on the shared
    ctypes.windll.kernel32 functions and break ai_coordinator.process for the
    other tests. The driver patches the termination call to a no-op and
    shortens the fallback wait; the child is always inside the private Job,
    so closing the Job (KILL_ON_JOB_CLOSE) still kills it when main() returns.
    """

    MARKER = "arg-marker-7c41"
    DRIVER = textwrap.dedent(
        """
        import importlib.util, json, sys
        from unittest import mock
        script, mode, out, *command = sys.argv[1:]
        spec = importlib.util.spec_from_file_location("fingerprint_sample_driver", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        proc_mod = module.load_process_module()
        controller = proc_mod.WindowsProcessController
        real_assign = controller.assign_to_job

        def assign_but_report_failure(job, pid, proc_handle=None):
            real_assign(job, pid, proc_handle=proc_handle)  # in the Job: closing it still kills the child
            return False

        patches = {
            "timeout": [mock.patch.object(controller, "terminate_job", return_value=True)],
            "resume": [mock.patch.object(controller, "resume_process", return_value=False),
                       mock.patch.object(controller, "terminate_job", return_value=True)],
            "assign": [mock.patch.object(controller, "assign_to_job", side_effect=assign_but_report_failure),
                       mock.patch.object(proc_mod.kernel32, "TerminateProcess", return_value=1)],
        }[mode]
        options = ["--timeout-s", "0.5"] if mode == "timeout" else []
        mocks = [p.start() for p in patches]
        with mock.patch.object(module, "FALLBACK_WAIT_S", 0.3):
            code = module.main(["--out", out, "--activity-class", "a", "--tool", "t",
                                "--child-output", "devnull", *options, "--", *command])
        calls = [m.call_count for m in mocks]
        for p in patches:
            p.stop()
        print(json.dumps({"code": code, "calls": calls}))
        """
    )

    def _drive(self, mode: str) -> tuple[dict, str, Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "samples.jsonl"
        sleeper = [sys.executable, "-I", "-c", "import time; time.sleep(30)", "--token", self.MARKER]
        started = time.monotonic()
        # -B: -I ignores PYTHONDONTWRITEBYTECODE, and exec_module would leave scripts/__pycache__.
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", self.DRIVER, str(SCRIPT), mode, str(out), *sleeper],
            capture_output=True, text=True, timeout=120,
        )
        self.assertLess(time.monotonic() - started, 60)
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertNotIn(self.MARKER, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return report, done.stderr, out

    def test_timeout_with_unseen_exit_records_unknowns_and_returns_124(self):
        report, stderr, out = self._drive("timeout")
        self.assertEqual(report["code"], 124, stderr)
        self.assertEqual(report["calls"], [1])  # terminate_job was called once, and did nothing
        raw = out.read_text(encoding="utf-8")
        (record,) = [json.loads(line) for line in raw.splitlines()]
        self.assertIs(record["timed_out"], True)
        self.assertIsNone(record["exit_code"])
        self.assertEqual(record["provenance"]["exit_code"], "unknown")
        self.assertIsNone(record["duration_s"])
        self.assertEqual(record["provenance"]["duration_s"], "unknown")
        self.assertIsNone(record["child_lifetime_s"])  # the root was still running when read
        self.assertGreaterEqual(record["active_processes_at_read"], 1)
        self.assertNotIn(self.MARKER, raw)

    def test_resume_failure_with_unseen_exit_is_a_setup_failure(self):
        report, stderr, out = self._drive("resume")
        self.assertEqual(report["code"], 70, stderr)
        self.assertEqual(report["calls"], [1, 1])
        self.assertIn("could not resume", stderr)
        self.assertIn("had not exited", stderr)
        self.assertFalse(out.exists())

    def test_assign_failure_with_unseen_exit_is_a_setup_failure(self):
        report, stderr, out = self._drive("assign")
        self.assertEqual(report["code"], 70, stderr)
        self.assertEqual(report["calls"], [1, 1])
        self.assertIn("could not assign", stderr)
        self.assertIn("had not exited", stderr)
        self.assertFalse(out.exists())


@unittest.skipUnless(os.name == "nt", "the recorder measures through Windows Job Objects")
class RecorderImportIsolationTests(unittest.TestCase):
    """The recorder never loads the governor, the storage or the CLI."""

    PROBE = textwrap.dedent(
        """
        import json, runpy, sys
        script, out, run_name = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.argv = [script, "--out", out, "--activity-class", "python_startup", "--tool", "python",
                    "--child-output", "devnull", "--", sys.executable, "-I", "-c", "pass"]
        code = None
        try:
            runpy.run_path(script, run_name=run_name)
        except SystemExit as exc:
            code = exc.code
        print(json.dumps({"exit": code, "modules": sorted(sys.modules)}))
        """
    )

    def _probe(self, run_name: str, *python_flags: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "samples.jsonl"
            env = dict(os.environ)
            env["PYTHONPATH"] = str(REPO_ROOT / "src")  # importable on purpose; -I would hide it
            done = subprocess.run(
                [sys.executable, *python_flags, "-c", self.PROBE, str(SCRIPT), str(out), run_name],
                capture_output=True, text=True, env=env, timeout=120,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            report = json.loads(done.stdout.strip().splitlines()[-1])
            report["recorded"] = out.exists() and bool(read_records(out))
            return report

    def assert_no_package_modules(self, modules: list[str]) -> None:
        for name in FORBIDDEN_MODULES:
            self.assertNotIn(name, modules)
        package = [m for m in modules if m == "ai_coordinator" or m.startswith("ai_coordinator.")]
        self.assertEqual(package, [])

    def test_running_the_script_loads_only_process_py(self):
        for flags in (("-I",), ()):
            with self.subTest(flags=flags):
                report = self._probe("__main__", *flags)
                self.assertEqual(report["exit"], 0)
                self.assertTrue(report["recorded"])
                self.assertIn(PRIVATE_MODULE, report["modules"])
                self.assert_no_package_modules(report["modules"])

    def test_importing_the_script_loads_nothing_from_the_package(self):
        report = self._probe("fingerprint_sample_import_only", "-I")
        self.assertIsNone(report["exit"])
        self.assertFalse(report["recorded"])
        self.assertNotIn(PRIVATE_MODULE, report["modules"])
        self.assert_no_package_modules(report["modules"])

    def test_script_source_imports_only_the_standard_library(self):
        source = SCRIPT.read_text(encoding="utf-8")
        imports = re.findall(r"^\s*(?:from\s+(\S+)\s+import|import\s+(\S+))", source, flags=re.MULTILINE)
        top_level = {(a or b).split(".")[0].rstrip(",") for a, b in imports}
        self.assertNotIn("ai_coordinator", top_level)
        stdlib = set(sys.stdlib_module_names) | {"__future__"}
        self.assertEqual(top_level - stdlib, set())


if __name__ == "__main__":
    unittest.main()
