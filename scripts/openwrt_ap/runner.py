"""Bounded, timed execution of one child process (I2, I2-R4).

This is the only module of the tool that imports ``subprocess``. ``check`` and ``render``
never import it (tested).

Guarantees:
- **Bounded output:** stdout and stderr are collected concurrently by two reader threads,
  each with a byte cap. On reaching the cap the run is cancelled, and the reader keeps
  draining and discarding until EOF, so the child cannot block on a full pipe and memory
  stays bounded.
- **Bounded input:** stdin is written by a writer thread with a byte cap. A broken pipe
  ends the write.
- **Monotonic deadline:** one overall deadline for the whole run.
- **Serialized cancellation:** timeout, overflow, thread failure and KeyboardInterrupt all
  go through ``_Run.cancel`` (under one lock). The first reason wins, except that an
  interruption is always reported as INTERRUPTED.
- **Termination:**
  - batch children run in their own session and are terminated as a process group with
    SIGTERM, then SIGKILL after a grace period;
  - interactive children (password prompt on the controlling terminal) stay in the
    terminal's process group, and only the child PID is signalled, never the owner's
    terminal process group.
- **Reaping:** the child is always reaped, or a bounded wait is reported.
- **Descriptors:** each reader and writer thread owns a duplicated descriptor and closes it
  itself. The main thread never closes a descriptor another thread may be blocked on, so a
  reader join timeout (a descendant that left the process group still holds the pipe) is
  never followed by a blocking close. The outcome is then PIPE_HELD, and the daemon reader
  closes its descriptor at EOF.
- **Local outcome vs. remote status:** ``exit_code`` is the local child's return code. It
  may be meaningful only when ``outcome`` is OK; callers must use ``remote_status()``, which
  returns None for every other outcome. For ssh, 255 is a transport-level status, not a
  remote one; ``transport`` classifies it.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from enum import Enum

GRACE_S = 2.0
JOIN_S = 2.0
STDIN_CAP = 64 * 1024


class Outcome(Enum):
    OK = "ok"
    SPAWN_FAILED = "spawn-failed"
    TIMEOUT = "timeout"
    OVERFLOW = "output-limit"
    THREAD_FAILED = "thread-failed"
    INTERRUPTED = "interrupted"
    PIPE_HELD = "pipe-held"


@dataclass(frozen=True)
class Result:
    outcome: Outcome
    exit_code: int | None
    stdout: bytes
    stderr: bytes
    started: bool          # the child process was spawned
    reaped: bool

    def remote_status(self) -> int | None:
        """The child's exit status, only if the local execution completed normally."""
        if self.outcome is Outcome.OK and self.reaped and self.exit_code is not None:
            return self.exit_code
        return None

    def __repr__(self) -> str:  # never show output bytes
        return (f"Result(outcome={self.outcome.value}, exit_code={self.exit_code}, "
                f"stdout_len={len(self.stdout)}, stderr_len={len(self.stderr)}, "
                f"started={self.started}, reaped={self.reaped})")


class _Run:
    def __init__(self, proc: subprocess.Popen, interactive: bool) -> None:
        self.proc = proc
        self.interactive = interactive
        self.lock = threading.Lock()
        self.reason: Outcome | None = None
        self.cancelled = threading.Event()
        self.term_at: float | None = None
        self.killed = False

    def _signal(self, sig: int) -> None:
        # Only while the child has not been reaped: its PID (= process group id of a batch
        # child) cannot be reused before that. Popen.send_signal performs the same check.
        if self.proc.returncode is not None:
            return
        try:
            if self.interactive:
                self.proc.send_signal(sig)
            else:
                os.killpg(self.proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass

    def cancel(self, reason: Outcome) -> None:
        with self.lock:
            if self.reason is None:
                self.reason = reason
            if self.term_at is None:
                self.term_at = time.monotonic()
                self._signal(signal.SIGTERM)
        self.cancelled.set()

    def kill(self) -> None:
        with self.lock:
            if not self.killed:
                self.killed = True
                self._signal(signal.SIGKILL)

    def kill_group(self) -> None:
        """SIGKILL remaining members of a batch child's process group (not interactive)."""
        if self.interactive:
            return
        with self.lock:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def _reader(run: _Run, fd: int, buf: bytearray, cap: int) -> None:
    try:
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                return
            room = cap - len(buf)
            if room > 0:
                buf += chunk[:room]
            if len(chunk) > room:
                run.cancel(Outcome.OVERFLOW)  # keep draining (discard) until EOF
    except Exception:  # noqa: BLE001
        run.cancel(Outcome.THREAD_FAILED)
    finally:
        os.close(fd)


def _writer(run: _Run, fd: int, data: bytes) -> None:
    try:
        view = memoryview(data)
        while view:
            n = os.write(fd, view)
            view = view[n:]
    except BrokenPipeError:
        pass
    except Exception:  # noqa: BLE001
        run.cancel(Outcome.THREAD_FAILED)
    finally:
        os.close(fd)


def _take_fd(stream) -> int:
    fd = os.dup(stream.fileno())
    stream.close()
    return fd


class PosixRunner:
    """Real process execution. Tests substitute a fake runner with the same ``run`` API."""

    def run(self, argv: tuple[str, ...], *, env: dict[str, str], timeout_s: float,
            stdout_cap: int, stderr_cap: int, stdin: bytes | None = None,
            interactive: bool = False, grace_s: float = GRACE_S,
            join_s: float = JOIN_S) -> Result:
        if not argv or not all(isinstance(a, str) for a in argv) or not argv[0].startswith("/"):
            raise ValueError("argv must start with an absolute executable path")
        if stdin is not None and len(stdin) > STDIN_CAP:
            raise ValueError("stdin payload too large")
        deadline = time.monotonic() + timeout_s
        try:
            proc = subprocess.Popen(
                list(argv), stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd="/",
                close_fds=True, start_new_session=not interactive)
        except (OSError, ValueError):
            return Result(Outcome.SPAWN_FAILED, None, b"", b"", started=False, reaped=True)
        run = _Run(proc, interactive)
        out, err = bytearray(), bytearray()
        threads = [threading.Thread(target=_reader, args=(run, _take_fd(proc.stdout), out, stdout_cap),
                                    daemon=True),
                   threading.Thread(target=_reader, args=(run, _take_fd(proc.stderr), err, stderr_cap),
                                    daemon=True)]
        proc.stdout = proc.stderr = None
        if stdin is not None:
            threads.append(threading.Thread(target=_writer, args=(run, _take_fd(proc.stdin), stdin),
                                            daemon=True))
            proc.stdin = None
        for t in threads:
            t.start()
        interrupted = False
        try:
            self._wait(run, deadline, grace_s)
        except KeyboardInterrupt:
            interrupted = True
            run.cancel(Outcome.INTERRUPTED)
        # Cleanup is bounded; a further Ctrl-C during cleanup is recorded and cleanup resumes.
        held = False
        while True:
            try:
                reaped = self._reap(run, grace_s)
                join_deadline = time.monotonic() + join_s
                for t in threads:
                    t.join(max(0.0, join_deadline - time.monotonic()))
                if any(t.is_alive() for t in threads) and not interactive:
                    # A descendant in the child's process group still holds a pipe. The group
                    # id cannot be reused while a member exists, so signalling it is safe.
                    # It is only signalled in this case, never after the group has emptied.
                    run.kill_group()
                    join_deadline = time.monotonic() + join_s
                    for t in threads:
                        t.join(max(0.0, join_deadline - time.monotonic()))
                held = any(t.is_alive() for t in threads)
                break
            except KeyboardInterrupt:
                interrupted = True
                run.cancel(Outcome.INTERRUPTED)
        if interrupted:
            outcome = Outcome.INTERRUPTED
        else:
            outcome = run.reason or (Outcome.PIPE_HELD if held else Outcome.OK)
        return Result(outcome, proc.returncode, bytes(out), bytes(err), started=True,
                      reaped=reaped)

    @staticmethod
    def _wait(run: _Run, deadline: float, grace_s: float) -> None:
        while True:
            if run.cancelled.is_set():
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                run.cancel(Outcome.TIMEOUT)
                break
            try:
                run.proc.wait(timeout=min(remaining, 0.05))
                return
            except subprocess.TimeoutExpired:
                continue
        PosixRunner._wait_after_cancel(run, grace_s)

    @staticmethod
    def _wait_after_cancel(run: _Run, grace_s: float) -> None:
        try:
            run.proc.wait(timeout=grace_s)
        except subprocess.TimeoutExpired:
            run.kill()

    @staticmethod
    def _reap(run: _Run, grace_s: float) -> bool:
        if run.proc.poll() is not None:
            return True
        run.cancel(run.reason or Outcome.INTERRUPTED)
        try:
            run.proc.wait(timeout=grace_s)
            return True
        except subprocess.TimeoutExpired:
            run.kill()
        try:
            run.proc.wait(timeout=grace_s)
            return True
        except subprocess.TimeoutExpired:
            return False
