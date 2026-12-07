"""Local fake child process for runner lifecycle tests. SYNTHETIC; contacts nothing.

Run as ``<python> fake_ssh.py MODE [ARG]``:
  exit N           exit with status N
  echo             copy stdin to stdout, then exit 0
  flood N          write N bytes to stdout (as fast as possible), then exit 0
  flood-err N      write N bytes to stderr, then exit 0
  sleep S          sleep S seconds, then exit 0
  ignore-term S    ignore SIGTERM and sleep S seconds
  grandchild S     start a grandchild (same process group) that holds stdout open for S
                   seconds; the child itself exits 0 at once
  pidfile PATH S   write own pid and process group to PATH, then sleep S seconds
"""

import os
import signal
import sys
import time


def main() -> int:
    mode = sys.argv[1]
    arg = sys.argv[2] if len(sys.argv) > 2 else "0"
    if mode == "exit":
        return int(arg)
    if mode == "echo":
        data = sys.stdin.buffer.read()
        sys.stdout.buffer.write(data)
        return 0
    if mode in ("flood", "flood-err"):
        stream = sys.stdout.buffer if mode == "flood" else sys.stderr.buffer
        n = int(arg)
        chunk = b"x" * 65536
        while n > 0:
            stream.write(chunk[:n])
            n -= len(chunk)
        stream.flush()
        return 0
    if mode == "sleep":
        time.sleep(float(arg))
        return 0
    if mode == "ignore-term":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(float(arg))
        return 0
    if mode == "grandchild":
        pid = os.fork()
        if pid == 0:
            time.sleep(float(arg))
            os._exit(0)
        return 0
    if mode == "pidfile":
        with open(arg, "w", encoding="ascii") as f:
            f.write(f"{os.getpid()} {os.getpgrp()}\n")
        time.sleep(float(sys.argv[3]))
        return 0
    return 99


if __name__ == "__main__":
    sys.exit(main())
