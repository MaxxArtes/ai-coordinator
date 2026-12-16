"""Minimal PreToolUse hook client: forward stdin to the hook service; fail closed.

Run with `python -I -S` so no site-packages are imported. Exit 2 blocks the tool in
Claude Code when the service is down, slow or answers an error.
"""
import json, socket, sys

def main():
    sock, mode = sys.argv[1], sys.argv[2]
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5.0)
    s.connect(sock)
    s.sendall((json.dumps({"mode": mode, "payload": payload}) + "\n").encode())
    buf = b""
    while not buf.endswith(b"\n"):
        chunk = s.recv(65536)
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    out = json.loads(buf)
    if "error" in out:
        raise RuntimeError(out["error"])
    if "hook" in out:
        print(json.dumps(out["hook"]))
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"hook_client: {type(e).__name__}", file=sys.stderr)
        sys.exit(2)
