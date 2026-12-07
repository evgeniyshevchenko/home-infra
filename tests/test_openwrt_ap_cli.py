"""Tests for the offline CLI (python3 -m scripts.openwrt_ap, I1).

All credential-like values in this file are synthetic test data. These tests start the CLI
as a child process only to observe it; the tool itself never starts processes.
"""

import contextlib
import io
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.openwrt_ap import __main__ as cli  # noqa: E402
from scripts.openwrt_ap import model as m  # noqa: E402
from scripts.openwrt_ap import render  # noqa: E402

SITE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "openwrt-ap.toml"
DEVICE_TOML = REPO_ROOT / "sites" / "wroclaw_01" / "network" / "xiaomi_01" / "desired" / "ap.toml"
PACKAGE_DIR = REPO_ROOT / "scripts" / "openwrt_ap"
FAKE_PSK = "Zz9SyntheticPskValue01"
BASE = ["--site", "wroclaw_01", "--device", "xiaomi_01"]
STAGES = ("S0", "S1", "S2", "S3", "S4", "S5")


def run(argv, repo_root=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, repo_root=repo_root)
    return code, out.getvalue(), err.getvalue()


def make_repo(tmp, site_text=None, device_text=None):
    root = Path(tmp)
    site = root / "sites" / "wroclaw_01" / "network"
    dev = site / "xiaomi_01" / "desired"
    dev.mkdir(parents=True)
    (site / "openwrt-ap.toml").write_text(site_text or SITE_TOML.read_text(encoding="utf-8"),
                                          encoding="utf-8")
    (dev / "ap.toml").write_text(device_text or DEVICE_TOML.read_text(encoding="utf-8"),
                                 encoding="utf-8")
    return root


class ExitCodeTest(unittest.TestCase):
    """I1-C2: every successful command exits 7 while O3 is unresolved."""

    def test_check(self):
        code, out, err = run(BASE + ["check"])
        self.assertEqual(code, cli.EXIT_OK)                 # O3 approved (2026-12-07)
        self.assertIn("no owner decision unresolved", out)
        self.assertNotIn("NOT DEPLOYABLE", out)
        self.assertEqual(err, "")

    def test_render_every_stage_and_view(self):
        for stage in STAGES:
            for extra in ([], ["--target"]):
                with self.subTest(stage=stage, extra=extra):
                    code, out, err = run(BASE + ["render", "--stage", stage] + extra)
                    self.assertEqual(code, cli.EXIT_OK)
                    self.assertNotIn("UNRESOLVED", out)
                    self.assertEqual(err, "")

    def test_toml_edit_alone_cannot_resolve_o3(self):
        """I1-R8: a TOML edit alone cannot change the O3 decision recorded in the approved
        architecture (here: a different server list)."""
        site = SITE_TOML.read_text(encoding="utf-8").replace(
            'servers = ["0.pl.pool.ntp.org", "1.pl.pool.ntp.org"]', 'servers = ["ntp1.example.org"]')
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(BASE + ["check"], make_repo(tmp, site_text=site))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("architecture.system.ntp.servers_decision", err)
        self.assertEqual(out, "")

    def test_exit_7_with_synthetic_unresolved_architecture(self):
        """The unresolved-decision path (exit 7) with a SYNTHETIC architecture in which O3 is
        still open; the real architecture records O3 as approved."""
        site = SITE_TOML.read_text(encoding="utf-8").replace(
            'servers_decision = "approved"\nservers = ["0.pl.pool.ntp.org", "1.pl.pool.ntp.org"]',
            'servers_decision = "unresolved"')
        raw = m.canonical(m.APPROVED_SITES)
        raw["wroclaw_01"]["system"]["ntp_servers_decision"] = "unresolved"
        raw["wroclaw_01"]["system"]["ntp_servers"] = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(m, "APPROVED_SITES", m.freeze(raw)):
            root = make_repo(tmp, site_text=site)
            code, out, _ = run(BASE + ["check"], root)
            self.assertEqual(code, cli.EXIT_UNRESOLVED)
            self.assertIn("NOT DEPLOYABLE", out)
            for stage in STAGES:
                for extra in ([], ["--target"]):
                    code, out, _ = run(BASE + ["render", "--stage", stage] + extra, root)
                    self.assertEqual(code, cli.EXIT_UNRESOLVED)
                    self.assertIn("UNRESOLVED                O3:", out)

    def test_help(self):
        code, out, err = run(["--help"])
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("usage:", out)
        self.assertIn("Exit codes", out)
        code, out, _ = run(BASE + ["render", "--help"])
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("--stage", out)


class SanitizedArgumentErrorTest(unittest.TestCase):
    """I1-C3: malformed arguments never echo the supplied values."""

    CASES = [
        ["--site", FAKE_PSK, "--device", "xiaomi_01", "check"],
        ["--site", "wroclaw_01", "--device", FAKE_PSK, "check"],
        BASE + ["render", "--stage", FAKE_PSK],
        BASE + ["render", "--stage", "S1", FAKE_PSK],
        BASE + [FAKE_PSK],
        BASE + ["check", f"--psk={FAKE_PSK}"],
        [f"--{FAKE_PSK}"] + BASE + ["check"],
        BASE + ["render", f"--stage={FAKE_PSK}"],
        BASE + ["render", "--stage", "S6"],
        BASE + ["render"],
        BASE,
        ["check"],
        [],
        BASE + ["render", "--sta", "S1"],  # abbreviations are disabled
    ]

    def test_errors_do_not_echo_input(self):
        for argv in self.CASES:
            with self.subTest(argv=argv):
                code, out, err = run(argv)
                self.assertEqual(code, cli.EXIT_USAGE)
                self.assertNotIn(FAKE_PSK, out + err)
                self.assertNotIn("Traceback", out + err)

    def test_error_message_is_fixed(self):
        _, _, err = run(BASE + ["render", "--stage", "S9"])
        self.assertIn("invalid or missing arguments", err)
        self.assertNotIn("S9", err)
        self.assertNotIn("invalid choice", err)


class ConfigurationErrorTest(unittest.TestCase):
    def test_invalid_identifiers(self):
        for argv in (["--site", "../etc", "--device", "xiaomi_01", "check"],
                     ["--site", "wroclaw_01", "--device", "../../x", "check"],
                     ["--site", "/etc", "--device", "xiaomi_01", "check"]):
            code, out, err = run(argv)
            self.assertEqual(code, cli.EXIT_USAGE)
            self.assertNotIn("..", err.replace("...", ""))
            self.assertEqual(out, "")

    def test_missing_site_or_device(self):
        self.assertEqual(run(["--site", "krakow_01", "--device", "xiaomi_01", "check"])[0],
                         cli.EXIT_USAGE)
        self.assertEqual(run(["--site", "wroclaw_01", "--device", "xiaomi_09", "check"])[0],
                         cli.EXIT_USAGE)

    def test_symlinked_configuration_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_repo(tmp)
            target = root / "sites" / "wroclaw_01" / "network" / "xiaomi_01" / "desired" / "ap.toml"
            real = Path(tmp) / "elsewhere.toml"
            shutil.move(target, real)
            target.symlink_to(real)
            code, _, err = run(BASE + ["check"], root)
            self.assertEqual(code, cli.EXIT_USAGE)
            self.assertIn("symbolic links are not allowed", err)

    def test_unknown_toml_key_named_like_a_secret(self):
        device = DEVICE_TOML.read_text(encoding="utf-8").replace(
            "[provisioning]", f"[provisioning]\n{FAKE_PSK} = 1")
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(BASE + ["check"], make_repo(tmp, device_text=device))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("device.provisioning.<key>: unknown key", err)
        self.assertNotIn(FAKE_PSK, out + err)

    def test_secret_value_in_toml(self):
        device = DEVICE_TOML.read_text(encoding="utf-8").replace(
            'hostname = "xiaomi01"', f'hostname = "{FAKE_PSK}"')
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(BASE + ["check"], make_repo(tmp, device_text=device))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertNotIn(FAKE_PSK, out + err)

    def test_toml_syntax_error(self):
        device = DEVICE_TOML.read_text(encoding="utf-8") + f'\nbroken = "{FAKE_PSK}\n'
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(BASE + ["check"], make_repo(tmp, device_text=device))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("TOML syntax error", err)
        self.assertNotIn(FAKE_PSK, out + err)

    def test_architecture_violation(self):
        device = DEVICE_TOML.read_text(encoding="utf-8").replace('lan3 = "disabled"', 'lan3 = "trunk"')
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(BASE + ["check"], make_repo(tmp, device_text=device))
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("architecture.ports", err)
        self.assertEqual(out, "")


class InternalErrorTest(unittest.TestCase):
    def test_internal_error_without_traceback_or_message(self):
        with mock.patch.object(render, "render_phase", side_effect=RuntimeError(FAKE_PSK)):
            code, out, err = run(BASE + ["render", "--stage", "S1"])
        self.assertEqual(code, cli.EXIT_INTERNAL)
        self.assertIn("internal error (RuntimeError)", err)
        self.assertNotIn(FAKE_PSK, out + err)
        self.assertNotIn("Traceback", err)


class NoSideEffectsTest(unittest.TestCase):
    # D-I2-9: the scan covers the offline (I1 and pure I2) modules. Device-facing I2 modules
    # are covered by tests/test_openwrt_ap_boundary.py (only runner.py imports subprocess;
    # check/render never import runner, transport, subprocess, socket, threading or select).
    OFFLINE_MODULES = ("__init__.py", "__main__.py", "model.py", "stages.py", "uci.py",
                       "render.py", "output.py", "cli_args.py", "sshargs.py", "paths.py",
                       "controller.py", "remote_commands.py", "probes.py", "observed.py",
                       "observe.py", "compare.py", "binding.py", "trust.py", "enroll.py",
                       "packages.py")

    def test_no_network_or_process_modules_in_source(self):
        for path in (PACKAGE_DIR / n for n in self.OFFLINE_MODULES):
            source = path.read_text(encoding="utf-8")
            for module in ("socket", "subprocess", "ssl", "urllib", "http", "paramiko", "getpass"):
                with self.subTest(file=path.name, module=module):
                    self.assertNotRegex(source, rf"(?m)^\s*(import|from)\s+{module}\b")

    def test_no_network_or_process_use_at_runtime(self):
        boom = mock.Mock(side_effect=AssertionError("network or process use"))
        with mock.patch.object(socket, "socket", boom), \
                mock.patch.object(socket, "create_connection", boom), \
                mock.patch.object(subprocess, "Popen", boom), \
                mock.patch.object(os, "system", boom):
            self.assertEqual(run(BASE + ["check"])[0], cli.EXIT_OK)
            for stage in STAGES:
                self.assertEqual(run(BASE + ["render", "--stage", stage, "--target"])[0],
                                 cli.EXIT_OK)
        boom.assert_not_called()

    @staticmethod
    def snapshot(include_pycache):
        state = {}
        for top in ("sites", "scripts", "tests", "docs"):
            for path in (REPO_ROOT / top).rglob("*"):
                if not include_pycache and "__pycache__" in path.parts:
                    continue
                if not path.is_file():
                    continue
                st = path.stat()
                state[str(path.relative_to(REPO_ROOT))] = (st.st_size, st.st_mtime_ns)
        return state

    def test_repository_unchanged_in_process(self):
        """In-process runs (modules already imported): no repository file other than
        Python bytecode caches can change; caches are covered by the -B test below."""
        before = self.snapshot(include_pycache=False)
        run(BASE + ["check"])
        for stage in STAGES:
            run(BASE + ["render", "--stage", stage])
            run(BASE + ["render", "--stage", stage, "--target"])
        self.assertEqual(self.snapshot(include_pycache=False), before)

    # Modules able to open network connections, spawn processes or prompt for secrets.
    # (urllib.parse is pure string handling and is imported by pathlib; it is not listed.)
    NETWORK_MODULES = ("socket", "_socket", "ssl", "_ssl", "subprocess", "_posixsubprocess",
                       "http.client", "urllib.request", "ftplib", "smtplib", "selectors",
                       "select", "getpass", "asyncio", "multiprocessing")

    def test_controlled_interpreter_writes_nothing_and_imports_no_network_modules(self):
        """I1-R11: -I (isolated: no environment, user site or cwd), -S (no site import) and
        -B (no bytecode). The module state is compared before and after the tool runs, so
        modules a particular Python build preloads at startup are not attributed to the
        tool. Strict zero-write execution requires -B or PYTHONDONTWRITEBYTECODE=1."""
        probe = ("import sys\n"
                 "repo, argv = sys.argv[1], sys.argv[2:]\n"
                 "sys.path.insert(0, repo)\n"
                 "before = set(sys.modules)\n"
                 "from scripts.openwrt_ap import __main__ as cli\n"
                 "code = cli.main(argv)\n"
                 f"watched = {self.NETWORK_MODULES!r}\n"
                 "new = sorted(n for n in set(sys.modules) - before\n"
                 "             if n in watched or n.split('.')[0] in ('asyncio', 'multiprocessing'))\n"
                 "sys.stderr.write('NEW_MODULES=' + ','.join(new) + '\\n')\n"
                 "sys.exit(code)\n")
        before = self.snapshot(include_pycache=True)
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "PATH": os.environ.get("PATH", "")}
            for argv in (BASE + ["check"], BASE + ["render", "--stage", "S2", "--target"]):
                proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", probe,
                                       str(REPO_ROOT)] + argv,
                                      cwd=home, env=env, capture_output=True, text=True,
                                      timeout=60)
                self.assertEqual(proc.returncode, cli.EXIT_OK, proc.stderr)
                self.assertIn("NEW_MODULES=\n", proc.stderr)
            self.assertEqual(os.listdir(home), [])
        self.assertEqual(self.snapshot(include_pycache=True), before)

    def test_module_invocation(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-m", "scripts.openwrt_ap"] + BASE
                              + ["render", "--stage", "S5"], cwd=REPO_ROOT, env=env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, cli.EXIT_OK)
        self.assertEqual(proc.stdout, (REPO_ROOT / "tests" / "fixtures" / "openwrt_ap" / "golden"
                                       / "render_S5.txt").read_text(encoding="ascii"))
        self.assertEqual(proc.stderr, "")


if __name__ == "__main__":
    unittest.main()
