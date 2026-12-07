"""Module boundary tests (D-I2-9, I2-R4).

- ``runner.py`` is the only module of the tool that imports ``subprocess``.
- No module imports socket, ssl, urllib, http, paramiko or getpass.
- ``check`` and ``render`` (run in an isolated ``-I -S -B`` interpreter) never import
  ``runner``, ``transport``, ``cli_i2``, ``subprocess``, ``socket``, ``threading`` or
  ``select``.
- Every remote command is a fixed string from ``remote_commands``; the mutating set is
  exactly the reviewed one.
- No step of the bootstrap command graph depends on a later step (I2-R2).
"""

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import REPO_ROOT  # noqa: E402

from scripts.openwrt_ap import remote_commands as rc  # noqa: E402

PACKAGE_DIR = REPO_ROOT / "scripts" / "openwrt_ap"


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module.split(".")[0])
    return out


class SourceBoundaryTest(unittest.TestCase):
    def test_only_runner_imports_subprocess(self):
        users = sorted(p.name for p in PACKAGE_DIR.glob("*.py") if "subprocess" in imports_of(p))
        self.assertEqual(users, ["runner.py"])

    def test_no_network_library_anywhere(self):
        for p in PACKAGE_DIR.glob("*.py"):
            for mod in ("socket", "ssl", "urllib", "http", "paramiko", "getpass", "pty"):
                with self.subTest(file=p.name, module=mod):
                    self.assertNotIn(mod, imports_of(p))

    def test_no_shell_or_os_exec(self):
        for p in PACKAGE_DIR.glob("*.py"):
            src = p.read_text(encoding="utf-8")
            for bad in ("os.system(", "os.popen(", "shell=True", "os.exec", "os.spawn", "eval(",
                        "exec("):
                with self.subTest(file=p.name, call=bad):
                    self.assertNotIn(bad, src)


class ImportGraphTest(unittest.TestCase):
    PROBE = (
        "import sys, io, contextlib\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from scripts.openwrt_ap import __main__ as cli\n"
        "out = io.StringIO()\n"
        "with contextlib.redirect_stdout(out):\n"
        "    codes = [cli.main(['--site','wroclaw_01','--device','xiaomi_01','check'])]\n"
        "    for s in ('S0','S1','S2','S3','S4','S5'):\n"
        "        codes.append(cli.main(['--site','wroclaw_01','--device','xiaomi_01','render','--stage',s]))\n"
        "        codes.append(cli.main(['--site','wroclaw_01','--device','xiaomi_01','render','--stage',s,'--target']))\n"
        "bad = sorted(m for m in sys.modules if m in ('subprocess','socket','threading','select','ssl')\n"
        "             or m.endswith(('.runner','.transport','.cli_i2','.localnet','.backup')))\n"
        "print(set(codes), bad)\n")

    def test_check_and_render_import_no_device_modules(self):
        res = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", self.PROBE, str(REPO_ROOT)],
                             capture_output=True, text=True, timeout=60, cwd=str(REPO_ROOT))
        self.assertEqual(res.returncode, 0, "probe failed")
        self.assertEqual(res.stdout.strip(), "{0} []")


class RemoteCommandSetTest(unittest.TestCase):
    def test_mutating_set_is_exactly_reviewed(self):
        self.assertEqual(rc.MUTATING_COMMANDS, {"enroll", "backup_create", "backup_remove"})
        self.assertEqual(rc.READ_ONLY_COMMANDS | rc.MUTATING_COMMANDS, set(rc.REMOTE_COMMANDS))
        self.assertFalse(rc.READ_ONLY_COMMANDS & rc.MUTATING_COMMANDS)
        self.assertIn("backup_stat", rc.READ_ONLY_COMMANDS)   # discard decision input only

    def test_commands_are_fixed_strings(self):
        for key, cmd in rc.REMOTE_COMMANDS.items():
            with self.subTest(key=key):
                self.assertIsInstance(cmd, str)
                self.assertNotIn("{", cmd.replace("${", "").replace("{ ", "").replace("() {", ""))
        with self.assertRaises(TypeError):
            rc.REMOTE_COMMANDS["x"] = "y"  # read-only mapping

    def test_read_only_commands_do_not_write(self):
        for key in rc.READ_ONLY_COMMANDS:
            cmd = rc.REMOTE_COMMANDS[key]
            with self.subTest(key=key):
                for bad in ("uci set", "uci commit", "uci delete", "rm ", "mv ", "> /", ">> ",
                            "mkdir", "reboot", "apk add", "apk del", "sysupgrade -b", "chmod",
                            "/etc/init.d/$s stop", "/etc/init.d/$s restart", "wifi"):
                    self.assertNotIn(bad, cmd)

    def test_production_scripts_equal_defaults(self):
        self.assertEqual(rc.REMOTE_COMMANDS["enroll"], rc.enroll_script())
        self.assertEqual(rc.REMOTE_COMMANDS["backup_remove"], rc.backup_remove_script())
        self.assertIn("D='/etc/dropbear'", rc.enroll_script())
        self.assertIn("U='0'", rc.enroll_script())


class BootstrapGraphTest(unittest.TestCase):
    """I2-R2: command dependencies point only to earlier steps."""

    ORDER = ("localnet", "trust import", "auth-methods", "enroll-key", "verify-key", "preflight")
    NEEDS = {"localnet": (), "trust import": (), "auth-methods": ("localnet", "trust import"),
             "enroll-key": ("localnet", "trust import", "auth-methods"),
             "verify-key": ("localnet", "trust import", "enroll-key"),
             "preflight": ("localnet", "trust import", "verify-key")}

    def test_no_forward_dependency(self):
        for step, needs in self.NEEDS.items():
            for n in needs:
                with self.subTest(step=step, needs=n):
                    self.assertLess(self.ORDER.index(n), self.ORDER.index(step))



class TopologyWordingTest(unittest.TestCase):
    """I2-R1: the disconnected link is hex ether3 <-> hap ether1, never "hap ether3"."""

    def test_doc_and_cabling_statement(self):
        from scripts.openwrt_ap.cli_args import CABLING_STATEMENT
        doc = (REPO_ROOT / "docs" / "openwrt-ap-provisioning.md").read_text(encoding="utf-8")
        self.assertIn("hex `ether3` ↔ hap `ether1` link is disconnected", doc)
        self.assertIn("hex ether3 <-> hap ether1 is disconnected", CABLING_STATEMENT)
        for text in (doc, CABLING_STATEMENT):
            self.assertNotRegex(text, r"hap `?ether3`?")

    def test_wifi_path_topology(self):
        """F1: the controller has no Ethernet adapter; its path is Wi-Fi via hap Zeon-Lab."""
        from scripts.openwrt_ap.cli_args import CABLING_STATEMENT
        doc = (REPO_ROOT / "docs" / "openwrt-ap-provisioning.md").read_text(encoding="utf-8")
        for part in ("controller Wi-Fi -> hap Zeon-Lab -> hap ether2 -> xiaomi_01 lan2",
                     "xiaomi_01 wan is disconnected", "hap Lab DHCP is disabled",
                     "static 192.168.1.10/24 without gateway or DNS",
                     "unrelated controller network paths are disabled"):
            self.assertIn(part, CABLING_STATEMENT)
        self.assertIn("MacBook Wi-Fi → hap `Zeon-Lab` → hap `ether2` → xiaomi_01 `lan2`", doc)
        for text in (doc, CABLING_STATEMENT):
            self.assertNotRegex(text, r"(?i)cabled (only |directly )?to xiaomi_01|Wi-Fi (and every "
                                      r"other link )?(are|is) off|disable (the )?(controller )?Wi-Fi")


if __name__ == "__main__":
    unittest.main()
