"""Lossless audit wrapper for small, operator-supplied fixture commands."""
from dataclasses import dataclass
from hashlib import sha256
import re
import subprocess
import tempfile
import time


@dataclass(frozen=True)
class Capture:
    exit_code: int
    stdout: bytes
    stderr: bytes
    elapsed_ns: int


class CaptureError(RuntimeError):
    pass


def capture(argv, cwd, *, timeout=15, max_bytes=131072):
    """Use only fixed fixture commands. Limit readback; disk is not OS-quota bound."""
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        start = time.perf_counter_ns()
        process = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stdout,
                                 stderr=stderr, timeout=timeout, check=False, shell=False)
        elapsed = time.perf_counter_ns() - start
        stdout.seek(0)
        stderr.seek(0)
        out, err = stdout.read(max_bytes + 1), stderr.read(max_bytes + 1)
    if len(out) + len(err) > max_bytes:
        raise CaptureError("raw_output_exceeds_fixture_budget")
    return Capture(process.returncode, out, err, elapsed)


def compact(result, retain):
    """Retain each stream verbatim; previews never determine process success."""
    streams = {}
    for name in ("stdout", "stderr"):
        raw = getattr(result, name)
        lines = raw.decode("utf-8", errors="replace").splitlines()
        visible = lines
        if name == "stdout" and not result.exit_code:
            visible = [line for line in lines if not re.fullmatch(r"progress(?: [0-9]+/[0-9]+)?", line)]
            hidden = len(lines) - len(visible)
            if hidden:
                visible.append(f"[{hidden} progress lines in original log]")
        streams[name] = {"raw_bytes": len(raw), "raw_lines": len(lines),
                         "preview": "\n".join(visible),
                         "sha256": sha256(raw).hexdigest(), "log_id": retain(raw)}
    return {"exit_code": result.exit_code, "streams": streams}


def cancel_fixture_child():
    """Cancel a single known fixture process and confirm it was reaped."""
    import sys

    with subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(30)"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, shell=False) as child:
        child.terminate()
        try:
            return child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            return child.wait(timeout=3)
