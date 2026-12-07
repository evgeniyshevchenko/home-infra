"""SSH argument construction and effective-configuration checks (I2). SYNTHETIC paths only.

The real ``/usr/bin/ssh -G`` is run only to print the effective configuration of the
generated argv; ``-G`` never connects. Skipped if the client is missing.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openwrt_ap_i2_support  # noqa: E402,F401

from scripts.openwrt_ap import remote_commands as rc  # noqa: E402
from scripts.openwrt_ap import sshargs as sa  # noqa: E402

TARGET = sa.Target("192.168.1.1", "xiaomi_01.wroclaw_01.home-infra", "ssh-ed25519",
                   "/nonexistent-home/.local/state/home-infra/wroclaw_01/xiaomi_01/known_hosts")
IDENT = "/nonexistent-home/.ssh/home_infra_wroclaw_01"


def opts(argv):
    out = {}
    for i, a in enumerate(argv):
        if a == "-o":
            k, v = argv[i + 1].split("=", 1)
            out[k] = v
    return out


class ArgvTest(unittest.TestCase):
    def test_common_policy(self):
        for prof in sa.Profile:
            argv = sa.build_argv(prof, TARGET, ":", IDENT if prof is sa.Profile.KEY_ONLY else None)
            o = opts(argv)
            with self.subTest(profile=prof):
                self.assertEqual(argv[:3], ("/usr/bin/ssh", "-F", "/dev/null"))
                self.assertEqual(argv[-3:], ("--", "192.168.1.1", ":"))
                for k, v in {"StrictHostKeyChecking": "yes", "GlobalKnownHostsFile": "/dev/null",
                             "HostKeyAlias": TARGET.alias, "HostKeyAlgorithms": "ssh-ed25519",
                             "CheckHostIP": "no", "UpdateHostKeys": "no",
                             "AddKeysToAgent": "no", "IdentitiesOnly": "yes",
                             "ControlMaster": "no", "ControlPath": "none", "ProxyCommand": "none",
                             "ProxyJump": "none", "ForwardAgent": "no",
                             "ClearAllForwardings": "yes", "PermitLocalCommand": "no",
                             "UserKnownHostsFile": TARGET.known_hosts}.items():
                    self.assertEqual(o[k], v, k)
                self.assertIn("-T", argv)
                self.assertEqual(argv[argv.index("-p") + 1], "22")
                self.assertEqual(argv[argv.index("-l") + 1], "root")

    def test_profiles(self):
        k = opts(sa.build_argv(sa.Profile.KEY_ONLY, TARGET, ":", IDENT))
        self.assertEqual((k["BatchMode"], k["PasswordAuthentication"], k["IdentityFile"],
                          k["PreferredAuthentications"]), ("yes", "no", IDENT, "publickey"))
        p = opts(sa.build_argv(sa.Profile.PASSWORD_ENROLL, TARGET, ":"))
        self.assertEqual((p["PreferredAuthentications"], p["KbdInteractiveAuthentication"],
                          p["NumberOfPasswordPrompts"], p["PubkeyAuthentication"]),
                         ("password", "no", "1", "no"))
        self.assertNotIn("IdentityFile", p)
        m = opts(sa.build_argv(sa.Profile.METHOD_PROBE, TARGET, ":"))
        self.assertEqual((m["PasswordAuthentication"], m["PubkeyAuthentication"],
                          m["KbdInteractiveAuthentication"]), ("no", "no", "no"))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            sa.Target("example.com", TARGET.alias, "ssh-ed25519", TARGET.known_hosts)
        with self.assertRaises(ValueError):
            sa.Target("192.168.1.1", "bad alias", "ssh-ed25519", TARGET.known_hosts)
        with self.assertRaises(ValueError):
            sa.Target("192.168.1.1", TARGET.alias, "ssh-rsa", TARGET.known_hosts)
        with self.assertRaises(ValueError):
            sa.build_argv(sa.Profile.KEY_ONLY, TARGET, ":", None)
        with self.assertRaises(ValueError):
            sa.build_argv(sa.Profile.PASSWORD_ENROLL, TARGET, ":", IDENT)

    def test_agent_only_for_key_only(self):
        """P2: the agent is reachable only from KEY_ONLY; forwarding is off everywhere."""
        expected = {sa.Profile.KEY_ONLY: "SSH_AUTH_SOCK", sa.Profile.PASSWORD_ENROLL: "none",
                    sa.Profile.METHOD_PROBE: "none"}
        for prof, agent in expected.items():
            argv = sa.build_argv(prof, TARGET, ":", IDENT if prof is sa.Profile.KEY_ONLY else None)
            o = opts(argv)
            with self.subTest(profile=prof):
                self.assertEqual(o["IdentityAgent"], agent)
                self.assertEqual([a for a in argv if a.startswith("IdentityAgent=")],
                                 [f"IdentityAgent={agent}"])          # exactly once
                self.assertEqual((o["ForwardAgent"], o["AddKeysToAgent"], o["IdentitiesOnly"]),
                                 ("no", "no", "yes"))
        k = opts(sa.build_argv(sa.Profile.KEY_ONLY, TARGET, ":", IDENT))
        self.assertEqual((k["IdentityFile"], k["BatchMode"], k["PubkeyAuthentication"],
                          k["PasswordAuthentication"], k["KbdInteractiveAuthentication"]),
                         (IDENT, "yes", "yes", "no", "no"))

    def test_effective_config_agent_rules(self):
        from openwrt_ap_i2_support import simulated_ssh_g
        for prof in sa.Profile:
            ident = IDENT if prof is sa.Profile.KEY_ONLY else None
            good = simulated_ssh_g(sa.effective_config_argv(prof, TARGET, ident)).decode()
            with self.subTest(profile=prof):
                self.assertEqual(sa.check_effective_config(good, prof, TARGET, ident), ())
                for line, bad in (("forwardagent no", "forwardagent yes"),
                                  ("addkeystoagent no", "addkeystoagent yes"),
                                  ("identitiesonly yes", "identitiesonly no")):
                    self.assertIn(line.split()[0], sa.check_effective_config(
                        good.replace(line, bad), prof, TARGET, ident))
                wrong = "none" if prof is sa.Profile.KEY_ONLY else "SSH_AUTH_SOCK"
                current = "SSH_AUTH_SOCK" if prof is sa.Profile.KEY_ONLY else "none"
                self.assertIn("identityagent", sa.check_effective_config(
                    good.replace(f"identityagent {current}", f"identityagent {wrong}"),
                    prof, TARGET, ident))
        good = simulated_ssh_g(sa.effective_config_argv(sa.Profile.KEY_ONLY, TARGET, IDENT)).decode()
        self.assertIn("identityagent", sa.check_effective_config(      # explicit path refused
            good.replace("identityagent SSH_AUTH_SOCK", "identityagent /tmp/other.sock"),
            sa.Profile.KEY_ONLY, TARGET, IDENT))

    def test_alias(self):
        self.assertEqual(sa.alias_for("wroclaw_01", "xiaomi_01"), "xiaomi_01.wroclaw_01.home-infra")

    def test_env_scrubbed(self):
        env = sa.ssh_env("/nonexistent-home")
        self.assertEqual(set(env), {"PATH", "HOME", "LC_ALL", "LANG"})
        self.assertEqual(env["PATH"], "/usr/bin:/bin")
        env = sa.ssh_env("/nonexistent-home", "/tmp/synthetic/agent.sock")
        self.assertEqual(set(env), {"PATH", "HOME", "LC_ALL", "LANG", "SSH_AUTH_SOCK"})
        for bad in ("relative.sock", "/tmp/a\nb"):
            with self.assertRaises(ValueError):
                sa.ssh_env("/nonexistent-home", bad)


class EffectiveConfigTest(unittest.TestCase):
    def test_violation_detected(self):
        from openwrt_ap_i2_support import simulated_ssh_g
        good = simulated_ssh_g(sa.effective_config_argv(sa.Profile.KEY_ONLY, TARGET, IDENT)).decode()
        self.assertEqual(sa.check_effective_config(good, sa.Profile.KEY_ONLY, TARGET, IDENT), ())
        bad = good.replace("stricthostkeychecking yes", "stricthostkeychecking accept-new")
        self.assertIn("stricthostkeychecking",
                      sa.check_effective_config(bad, sa.Profile.KEY_ONLY, TARGET, IDENT))
        self.assertIn("proxycommand", sa.check_effective_config(
            good + "proxycommand nc %h %p\n", sa.Profile.KEY_ONLY, TARGET, IDENT))

    @unittest.skipUnless(os.path.exists(sa.SSH_BINARY), "no system ssh client")
    def test_real_ssh_G_accepts_policy(self):
        for prof in sa.Profile:
            ident = IDENT if prof is sa.Profile.KEY_ONLY else None
            argv = sa.effective_config_argv(prof, TARGET, ident)
            res = subprocess.run(argv, env=sa.ssh_env("/nonexistent-home"), capture_output=True,
                                 text=True, timeout=10, cwd="/")
            with self.subTest(profile=prof):
                self.assertEqual(res.returncode, 0)
                self.assertEqual(sa.check_effective_config(res.stdout, prof, TARGET, ident), ())

    def test_remote_commands_are_used_verbatim(self):
        argv = sa.build_argv(sa.Profile.KEY_ONLY, TARGET, rc.REMOTE_COMMANDS["board"], IDENT)
        self.assertEqual(argv[-1], "ubus call system board")


if __name__ == "__main__":
    unittest.main()
