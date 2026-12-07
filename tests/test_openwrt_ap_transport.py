"""Transport classification (I2-R4, I2-C1) and local network preconditions (I2-C5).
FakeRunner only: no process is started, nothing is contacted. All data SYNTHETIC."""

import ipaddress
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openwrt_ap_i2_support import (agent_environ, FAKE_SECRET, FakeRunner, IFCONFIG_ISOLATED, NETSTAT4_ISOLATED,  # noqa: E402
                                   NETSTAT6_ISOLATED, ROUTE_GET_RECOVERY, install_identity,
                                   IFCONFIG_P1, NETSTAT6_P1, ROUTE6_NOT_IN_TABLE, ROUTE6_PRESENT,
                                   ok,
                                   install_trust, ok, temp_home)

from scripts.openwrt_ap import localnet as ln  # noqa: E402
from scripts.openwrt_ap import sshargs as sa  # noqa: E402
from scripts.openwrt_ap import transport as tp  # noqa: E402
from scripts.openwrt_ap import trust  # noqa: E402
from scripts.openwrt_ap.runner import Outcome, Result  # noqa: E402

EP = tp.Endpoint("recovery", "192.168.1.1")


def session(home, runner):
    priv = install_identity(home)
    return tp.Session(site="wroclaw_01", device="xiaomi_01", endpoint=EP, runner=runner,
                      home=home, identity=str(priv), environ=agent_environ())


def res(outcome, code=None, out=b"", err=b""):
    return Result(outcome, code, out, err, started=True, reaped=True)


class SessionTest(unittest.TestCase):
    def setUp(self):
        # the mutation guard is process-global; isolate each test (main() resets it per run)
        tp.GUARD.reset()
        self.addCleanup(tp.GUARD.reset)

    def setUp(self):
        tp.GUARD.reset()

    def test_requires_consistent_trust(self):
        with temp_home() as home, self.assertRaises(trust.TrustError):
            session(home, FakeRunner())

    def test_read_only_ok_and_config_checked_once(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner()
            s = session(home, r)
            self.assertEqual(s.run("noop").status, 0)
            s.run("board")
            self.assertEqual(r.keys().count("ssh-G"), 1)
            self.assertFalse(tp.GUARD.started)
            argv = r.calls[-1][1]
            self.assertIn(f"UserKnownHostsFile={home}/.local/state/home-infra/wroclaw_01/"
                          "xiaomi_01/known_hosts", argv)

    def test_noncompliant_effective_config_refused(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(ssh_g=lambda argv: b"stricthostkeychecking no\n")
            with self.assertRaises(tp.TransportError) as cm:
                session(home, r).run("noop")
            self.assertIs(cm.exception.kind, tp.Kind.UNSAFE)
            self.assertNotIn("noop", r.keys())

    def test_ssh_255_classification(self):
        cases = [(b"Host key verification failed.\r\n", tp.Kind.IDENTITY),
                 (b"root@192.168.1.1: Permission denied (publickey).\r\n", tp.Kind.AUTH),
                 (b"ssh: connect to host 192.168.1.1 port 22: Connection refused\r\n", tp.Kind.TRANSPORT),
                 (b"something else\n", tp.Kind.TRANSPORT)]
        for err, kind in cases:
            with self.subTest(kind=kind), temp_home() as home:
                install_trust(home)
                r = FakeRunner(responses={"board": ok(b"", 255, err)})
                with self.assertRaises(tp.TransportError) as cm:
                    session(home, r).run("board")
                self.assertIs(cm.exception.kind, kind)

    def test_non_ok_outcome_never_reads_exit_code(self):
        for outcome, kind in ((Outcome.TIMEOUT, tp.Kind.TRANSPORT), (Outcome.OVERFLOW, tp.Kind.REMOTE),
                              (Outcome.PIPE_HELD, tp.Kind.TRANSPORT)):
            with self.subTest(outcome=outcome), temp_home() as home:
                install_trust(home)
                r = FakeRunner(responses={"board": res(outcome, 0, b"{}")})
                with self.assertRaises(tp.TransportError) as cm:
                    session(home, r).run("board")
                self.assertIs(cm.exception.kind, kind)

    def test_interrupt_read_only_raises_keyboard_interrupt(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(responses={"board": res(Outcome.INTERRUPTED, -15)})
            with self.assertRaises(KeyboardInterrupt):
                session(home, r).run("board")

    def test_mutating_failures_are_indeterminate(self):
        for result in (res(Outcome.TIMEOUT, -9), res(Outcome.INTERRUPTED, -15),
                       res(Outcome.OVERFLOW, 0), ok(b"", 255, b"Connection reset by peer\r\n")):
            with self.subTest(result=result.outcome), temp_home() as home:
                install_trust(home)
                tp.GUARD.reset()
                r = FakeRunner(responses={"backup_create": result})
                with self.assertRaises(tp.TransportError) as cm:
                    session(home, r).run("backup_create")
                self.assertIs(cm.exception.kind, tp.Kind.INDETERMINATE)
                self.assertTrue(tp.GUARD.started)

    def test_mutating_auth_rejection_is_not_indeterminate(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(responses={"backup_create": ok(b"", 255, b"Permission denied (publickey).")})
            with self.assertRaises(tp.TransportError) as cm:
                session(home, r).run("backup_create")
            self.assertIs(cm.exception.kind, tp.Kind.AUTH)

    def test_trust_change_during_session_detected(self):
        with temp_home() as home:
            install_trust(home)
            kh = home / ".local/state/home-infra/wroclaw_01/xiaomi_01/known_hosts"

            def swap(n, stdin):
                kh.write_text("tampered\n")
                return b""
            r = FakeRunner(responses={"noop": swap})
            with self.assertRaises(tp.TransportError) as cm:
                session(home, r).run("noop")
            self.assertIs(cm.exception.kind, tp.Kind.IDENTITY)

    def test_trust_change_after_mutation_is_indeterminate(self):
        """F3: revalidation after a mutating command may have run -> INDETERMINATE (11),
        never an ordinary identity failure; read-only commands keep IDENTITY (6)."""
        with temp_home() as home:
            install_trust(home)
            kh = home / ".local/state/home-infra/wroclaw_01/xiaomi_01/known_hosts"

            def swap(n, stdin):
                kh.write_text("tampered\n")
                return b"BACKUP_CREATED\n"
            tp.GUARD.reset()
            self.addCleanup(tp.GUARD.reset)
            r = FakeRunner(responses={"backup_create": swap})
            with self.assertRaises(tp.TransportError) as cm:
                session(home, r).run("backup_create")
            self.assertIs(cm.exception.kind, tp.Kind.INDETERMINATE)
            self.assertIn("identity and mutation outcome are both uncertain", cm.exception.category)
            self.assertTrue(tp.GUARD.started)
            # a new session afterwards refuses before any connection (store inconsistent)
            from scripts.openwrt_ap import trust as tr
            with self.assertRaises(tr.TrustError):
                tp.Session(site="wroclaw_01", device="xiaomi_01", endpoint=EP,
                           runner=FakeRunner(), home=home)

    def test_unknown_auth_method_refused_and_withheld(self):
        """F2: only approved method identifiers are returned; unknown ones are refused."""
        bad = FAKE_SECRET.lower().encode()
        self.assertEqual(tp.offered_methods(b"root@x: Permission denied (publickey,password)."),
                         ("publickey", "password"))
        with self.assertRaises(tp.TransportError) as cm:
            tp.offered_methods(b"root@x: Permission denied (publickey," + bad + b").")
        self.assertIs(cm.exception.kind, tp.Kind.UNSAFE)
        self.assertNotIn(bad.decode(), cm.exception.category)
        self.assertIsNone(tp.offered_methods(b"Permission denied (publickey,publickey)."))

    def test_trust_change_read_only_is_identity(self):
        with temp_home() as home:
            install_trust(home)
            tp.GUARD.reset()
            kh = home / ".local/state/home-infra/wroclaw_01/xiaomi_01/known_hosts"

            def swap(n, stdin):
                kh.write_text("tampered\n")
                return b""
            with self.assertRaises(tp.TransportError) as cm:
                session(home, FakeRunner(responses={"noop": swap})).run("noop")
            self.assertIs(cm.exception.kind, tp.Kind.IDENTITY)
            self.assertFalse(tp.GUARD.started)

    def test_method_probe(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(responses={"probe": ok(b"", 255, b"root@192.168.1.1: Permission denied "
                                                         b"(publickey,password).\r\n")})
            s = tp.Session(site="wroclaw_01", device="xiaomi_01", endpoint=EP, runner=r, home=home)
            self.assertEqual(s.probe_methods(), ("publickey", "password"))
            argv = r.calls[-1][1]
            self.assertIn("PasswordAuthentication=no", argv)
            self.assertNotIn("IdentityFile", " ".join(argv))
            r2 = FakeRunner(responses={"probe": ok(b"", 0)})
            s2 = tp.Session(site="wroclaw_01", device="xiaomi_01", endpoint=EP, runner=r2, home=home)
            with self.assertRaises(tp.TransportError) as cm:
                s2.probe_methods()
            self.assertIs(cm.exception.kind, tp.Kind.UNSAFE)

    def test_password_profile_is_interactive(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(responses={"enroll": b"ENROLL_PRESENT\n"})
            session(home, r).run("enroll", profile=sa.Profile.PASSWORD_ENROLL, stdin=b"x\n")
            self.assertTrue(r.calls[-1][3])

    def test_unknown_command_refused(self):
        with temp_home() as home:
            install_trust(home)
            with self.assertRaises(ValueError):
                session(home, FakeRunner()).run("rm -rf /")


class AgentPolicyTest(unittest.TestCase):
    """I2.8 finding P2: agent access for KEY_ONLY only, validated, never leaked."""

    def setUp(self):
        tp.GUARD.reset()
        self.addCleanup(tp.GUARD.reset)

    def make(self, home, runner, environ):
        priv = install_identity(home)
        return tp.Session(site="wroclaw_01", device="xiaomi_01", endpoint=EP, runner=runner,
                          home=home, identity=str(priv), environ=environ)

    def test_key_only_env_has_only_the_validated_socket(self):
        with temp_home() as home:
            install_trust(home)
            noisy = {**agent_environ(), "SSH_ASKPASS": "/x/askpass", "DISPLAY": ":0",
                     "SSH_ASKPASS_REQUIRE": "force", "LD_PRELOAD": "/x.so", "SSH_AGENT_PID": "1"}
            r = FakeRunner()
            self.assertEqual(self.make(home, r, noisy).run("noop").status, 0)
            env = [c for c in r.calls if c[0] == "noop"][0][4]
            self.assertEqual(env, {"PATH": "/usr/bin:/bin", "HOME": str(home), "LC_ALL": "C",
                                   "LANG": "C", "SSH_AUTH_SOCK": agent_environ()["SSH_AUTH_SOCK"]})
            ssh_g = [c for c in r.calls if c[0] == "ssh-G"][0]
            self.assertEqual(ssh_g[2].get("SSH_AUTH_SOCK"), agent_environ()["SSH_AUTH_SOCK"])

    def test_probe_and_password_profiles_are_agent_free(self):
        with temp_home() as home:
            install_trust(home)
            r = FakeRunner(responses={"enroll": b"ENROLL_PRESENT\n"})
            s = self.make(home, r, agent_environ())
            s.probe_methods()
            s.run("enroll", profile=sa.Profile.PASSWORD_ENROLL, stdin=b"x\n")
            for c in r.calls:
                env = c[2] if c[0] == "ssh-G" else c[4]
                with self.subTest(call=c[0]):
                    self.assertNotIn("SSH_AUTH_SOCK", env)
                    self.assertIn("IdentityAgent=none", c[1])
                    self.assertIn("ForwardAgent=no", c[1])
                    self.assertNotIn("IdentityFile", " ".join(c[1]))
            # METHOD_PROBE also works with no agent at all (before enrollment)
            self.assertEqual(self.make(home, FakeRunner(), {}).probe_methods(),
                             ("publickey", "password"))

    def test_missing_or_invalid_agent_refused_before_any_process(self):
        with temp_home() as home:
            install_trust(home)
            sock = agent_environ()["SSH_AUTH_SOCK"]
            regular = home / "not-a-socket"
            regular.write_text("x")
            link = home / "link.sock"
            link.symlink_to(sock)
            cases = {"missing": {}, "empty": {"SSH_AUTH_SOCK": ""},
                     "relative": {"SSH_AUTH_SOCK": "agent.sock"},
                     "absent": {"SSH_AUTH_SOCK": str(home / "nope.sock")},
                     "regular file": {"SSH_AUTH_SOCK": str(regular)},
                     "symlink": {"SSH_AUTH_SOCK": str(link)},
                     "too long": {"SSH_AUTH_SOCK": "/" + "a" * 200},
                     "newline": {"SSH_AUTH_SOCK": sock + "\nx"}}
            for name, environ in cases.items():
                with self.subTest(case=name):
                    r = FakeRunner()
                    with self.assertRaises(tp.TransportError) as cm:
                        self.make(home, r, environ).run("noop")
                    self.assertIs(cm.exception.kind, tp.Kind.REFUSED)
                    self.assertEqual(cm.exception.category, tp.AGENT_REFUSED)
                    self.assertNotIn(str(home), cm.exception.category)
                    self.assertEqual(r.calls, [])          # no ssh -G, no connection

    def test_socket_in_group_writable_directory_refused(self):
        sock = agent_environ()["SSH_AUTH_SOCK"]
        d = os.path.dirname(sock)
        os.chmod(d, 0o770)
        try:
            with self.assertRaises(tp.TransportError):
                tp.agent_socket(agent_environ())
        finally:
            os.chmod(d, 0o700)
        self.assertEqual(tp.agent_socket(agent_environ()), sock)

    def test_key_only_auth_failure_hint_without_stderr(self):
        with temp_home() as home:
            install_trust(home)
            denied = ok(b"", 255, b"root@192.168.1.1: Permission denied (publickey,password).\r\n"
                                  b"sign_and_send_pubkey: signing failed: agent refused operation\r\n")
            with self.assertRaises(tp.TransportError) as cm:
                self.make(home, FakeRunner(responses={"noop": denied}), agent_environ()).run("noop")
            self.assertIs(cm.exception.kind, tp.Kind.AUTH)
            self.assertEqual(cm.exception.category, tp.AUTH_HINT_KEY_ONLY)
            self.assertNotIn("sign_and_send", cm.exception.category)
            self.assertNotIn(agent_environ()["SSH_AUTH_SOCK"], cm.exception.category)


class LocalnetTest(unittest.TestCase):
    def facts(self, **kw):
        local = {"/sbin/route": kw.get("route", ROUTE_GET_RECOVERY),
                 "/usr/sbin/netstat inet": kw.get("net4", NETSTAT4_ISOLATED),
                 "/usr/sbin/netstat inet6": kw.get("net6", NETSTAT6_ISOLATED),
                 "/sbin/ifconfig": kw.get("ifc", IFCONFIG_ISOLATED),
                 "/sbin/route inet6": kw.get("route6", ROUTE6_NOT_IN_TABLE)}
        return ln.collect(FakeRunner(local=local), "192.168.1.1")

    # ---------------------------------------------------- I2.8 practical finding P1
    def p1(self, **kw):
        kw.setdefault("net6", NETSTAT6_P1)
        kw.setdefault("ifc", IFCONFIG_P1)
        return ln.evaluate_recovery(self.facts(**kw), True)

    def test_p1_scoped_tunnel_defaults_accepted_and_reported(self):
        v = self.p1()
        self.assertTrue(v.passed, self.failed(v))
        text = "\n".join(v.lines())
        self.assertIn("NOTE L-NO-DEFAULT6 exception", text)
        self.assertIn("utun0, utun1, utun2, utun3, utun4, utun5, utun6, utun7", text)
        self.assertNotIn("fe80", text)                      # no addresses printed

    def test_p1_effective_unscoped_default_fails(self):
        v = self.p1(route6=ok(ROUTE6_PRESENT))
        self.assertEqual(self.failed(v), {"L-NO-DEFAULT6"})
        self.assertEqual(v.notes, ())
        v = self.p1(net6=NETSTAT6_ISOLATED, route6=ok(ROUTE6_PRESENT))
        self.assertEqual(self.failed(v), {"L-NO-DEFAULT6"})

    def test_p1_unscoped_tunnel_default_fails(self):
        net6 = NETSTAT6_P1.replace(b"UGcIg               utun3", b"UGcg                utun3")
        self.assertEqual(self.failed(self.p1(net6=net6)), {"L-NO-DEFAULT6"})

    def test_p1_scoped_default_on_physical_interface_fails(self):
        net6 = NETSTAT6_P1 + b"default    fe80::1%en0    UGcIg    en0\n"
        self.assertEqual(self.failed(self.p1(net6=net6)), {"L-NO-DEFAULT6"})
        ifc = IFCONFIG_P1 + (b"bridge100: flags=8863<UP> mtu 1500\n"
                             b"\tinet6 fe80::9%bridge100 prefixlen 64 scopeid 0x20\n")
        net6b = NETSTAT6_ISOLATED + b"default fe80::%bridge100 UGcIg bridge100\n"
        self.assertEqual(self.failed(self.p1(net6=net6b, ifc=ifc)), {"L-NO-DEFAULT6"})

    def test_p1_tunnel_with_non_link_local_address_fails(self):
        ifc = IFCONFIG_P1.replace(b"\tnd6 options=201<PERFORMNUD,DAD>\n",
                                  b"\tinet6 2001:db8::5 prefixlen 64\n\tnd6 options=201<PERFORMNUD,DAD>\n", 1)
        self.assertEqual(self.failed(self.p1(ifc=ifc)), {"L-NO-DEFAULT6"})
        ifc4 = IFCONFIG_P1.replace(b"\tnd6 options=201<PERFORMNUD,DAD>\n",
                                   b"\tinet 169.254.7.7 netmask 0xffff0000\n\tnd6 options=201<PERFORMNUD,DAD>\n", 1)
        self.assertIn("L-NO-DEFAULT6", self.failed(self.p1(ifc=ifc4)))

    def test_p1_unknown_interface_or_scope_mismatch_fails(self):
        missing = IFCONFIG_P1.split(b"utun7:")[0]
        self.assertEqual(self.failed(self.p1(ifc=missing)), {"L-NO-DEFAULT6"})
        net6 = NETSTAT6_P1.replace(b"fe80::%utun0 ", b"fe80::%utun1 ")
        self.assertEqual(self.failed(self.p1(net6=net6)), {"L-NO-DEFAULT6"})
        no_v6 = IFCONFIG_ISOLATED + b"utun0: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1380\n"
        net6c = NETSTAT6_ISOLATED + b"default fe80::%utun0 UGcIg utun0\n"
        self.assertEqual(self.failed(self.p1(net6=net6c, ifc=no_v6)), {"L-NO-DEFAULT6"})

    def test_p1_non_link_local_gateway_fails(self):
        net6 = NETSTAT6_P1.replace(b"fe80::%utun0 ", b"2001:db8::1%utun0 ")
        self.assertEqual(self.failed(self.p1(net6=net6)), {"L-NO-DEFAULT6"})

    def test_p1_ambiguous_or_unparseable_facts_refused(self):
        bad_route6 = (ok(b"", 2, b"route: usage\n"), ok(b"garbage\n", 0),
                      ok(ROUTE6_PRESENT, 1, b"route: writing to routing socket: not in table\n"),
                      Result(Outcome.TIMEOUT, None, b"", b"", True, True))
        for r6 in bad_route6:
            with self.subTest(route6=r6.outcome.value):
                with self.assertRaises(ln.LocalnetError):
                    self.facts(net6=NETSTAT6_P1, ifc=IFCONFIG_P1, route6=r6)
        with self.assertRaises(ln.LocalnetError):
            self.facts(net6=NETSTAT6_ISOLATED + b"default not-an-address UGcIg utun0\n")
        with self.assertRaises(ln.LocalnetError):
            self.facts(ifc=IFCONFIG_P1 + b"utun9: flags=8051<UP> mtu 1380\n\tinet6 zz::1 prefixlen 64\n")

    def test_p1_other_isolation_checks_unchanged(self):
        net4 = NETSTAT4_ISOLATED + b"default            192.168.0.1        UGScg                 en0\n"
        self.assertEqual(self.failed(self.p1(net4=net4)), {"L-NO-DEFAULT4"})
        self.assertEqual(self.failed(ln.evaluate_recovery(
            self.facts(net6=NETSTAT6_P1, ifc=IFCONFIG_P1), False)), {"L-CABLING"})

    def failed(self, verdict):
        return {cid for cid, okv, _ in verdict.checks if not okv}

    def test_isolated_recovery_passes_only_with_cabling_confirmation(self):
        f = self.facts()
        self.assertTrue(ln.evaluate_recovery(f, True).passed)
        v = ln.evaluate_recovery(f, False)
        self.assertEqual(self.failed(v), {"L-CABLING"})
        self.assertIn("NOT CONFIRMED", "\n".join(v.lines()))

    def test_wifi_recovery_path_selected(self):
        """F1: the recovery address lives on the controller's Wi-Fi interface (no Ethernet);
        the Wi-Fi interface is required, unrelated interfaces must carry no address."""
        f = self.facts()
        self.assertEqual(f.route_interface, "en0")
        v = ln.evaluate_recovery(f, True)
        self.assertTrue(v.passed)
        self.assertEqual(v.controller_address, "192.168.1.10/24")
        tether = IFCONFIG_ISOLATED + (b"bridge100: flags=8863<UP> mtu 1500\n\tinet 172.20.10.2 "
                                      b"netmask 0xfffffff0 broadcast 172.20.10.15\n\tstatus: active\n")
        self.assertIn("L-ISOLATED", self.failed(ln.evaluate_recovery(self.facts(ifc=tether), True)))

    def test_default_routes_refused(self):
        net4 = NETSTAT4_ISOLATED + b"default            192.168.0.1        UGScg                 en0\n"
        self.assertIn("L-NO-DEFAULT4", self.failed(ln.evaluate_recovery(self.facts(net4=net4), True)))
        net6 = NETSTAT6_ISOLATED + b"default    fe80::1%en0    UGcg    en0\n"
        self.assertIn("L-NO-DEFAULT6", self.failed(ln.evaluate_recovery(self.facts(net6=net6), True)))

    def test_address_rules(self):
        for addr, bad in ((b"192.168.1.1", True), (b"192.168.1.150", True),
                          (b"192.168.1.250", False), (b"192.168.1.10", False)):
            ifc = IFCONFIG_ISOLATED.replace(b"192.168.1.10 ", addr + b" ")
            with self.subTest(addr=addr):
                failed = self.failed(ln.evaluate_recovery(self.facts(ifc=ifc), True))
                self.assertEqual("L-ADDRESS-RANGE" in failed, bad)

    def test_second_interface_and_home_routes_refused(self):
        ifc = IFCONFIG_ISOLATED + (b"en8: flags=8863<UP> mtu 1500\n\tinet 10.69.20.5 netmask "
                                   b"0xffffff00 broadcast 10.69.20.255\n\tstatus: active\n")
        failed = self.failed(ln.evaluate_recovery(self.facts(ifc=ifc), True))
        self.assertIn("L-ISOLATED", failed)
        net4 = NETSTAT4_ISOLATED + b"10.69/16           link#4             UCS                   en8      !\n"
        self.assertIn("L-NO-HOME-ROUTES", self.failed(ln.evaluate_recovery(self.facts(net4=net4), True)))
        ifc2 = IFCONFIG_ISOLATED + (b"en9: flags=8863<UP> mtu 1500\n\tinet 192.168.1.20 netmask "
                                    b"0xffffff00 broadcast 192.168.1.255\n")
        self.assertIn("L-NO-SECOND-LINK", self.failed(ln.evaluate_recovery(self.facts(ifc=ifc2), True)))

    def test_gateway_route_refused(self):
        route = ROUTE_GET_RECOVERY.replace(b"<UP,DONE,CLONING>", b"<UP,GATEWAY,DONE,STATIC>")
        self.assertIn("L-ROUTE-ONLINK", self.failed(ln.evaluate_recovery(self.facts(route=route), True)))

    def test_unparsable_facts_refused(self):
        with self.assertRaises(ln.LocalnetError):
            self.facts(route=b"garbage\n")
        with self.assertRaises(ln.LocalnetError):
            self.facts(net4=b"\xff\xfe")

    def test_management_preconditions_are_separate(self):
        route = ROUTE_GET_RECOVERY.replace(b"192.168.1.1", b"10.69.99.3").replace(b"192.168.1.0", b"10.69.99.0")
        ifc = (b"lo0: flags=8049<UP,LOOPBACK> mtu 16384\n\tinet 127.0.0.1 netmask 0xff000000\n"
               b"en0: flags=8863<UP> mtu 1500\n\tinet 10.69.99.50 netmask 0xffffff00 broadcast "
               b"10.69.99.255\n\tstatus: active\n")
        net4 = (b"Routing tables\n\nInternet:\nDestination Gateway Flags Netif Expire\n"
                b"default 10.69.99.1 UGScg en0\n10.69.99 link#9 UCS en0 !\n")
        local = {"/sbin/route": route, "/usr/sbin/netstat inet": net4,
                 "/usr/sbin/netstat inet6": NETSTAT6_ISOLATED, "/sbin/ifconfig": ifc,
                 "/sbin/route inet6": ROUTE6_NOT_IN_TABLE}
        f = ln.collect(FakeRunner(local=local), "10.69.99.3")
        mgmt_net = ipaddress.IPv4Network("10.69.99.0/24")
        devices = tuple(ipaddress.IPv4Address(f"10.69.99.{i}") for i in (1, 2, 3, 4))
        v = ln.evaluate_management(f, mgmt_net, devices)
        self.assertTrue(v.passed)            # a default route is allowed for management
        self.assertFalse(ln.evaluate_recovery(f, True).passed)
        ifc_dev = ifc.replace(b"10.69.99.50", b"10.69.99.3")
        local["/sbin/ifconfig"] = ifc_dev
        f2 = ln.collect(FakeRunner(local=local), "10.69.99.3")
        self.assertFalse(ln.evaluate_management(f2, mgmt_net, devices).passed)


if __name__ == "__main__":
    unittest.main()
