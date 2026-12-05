"""Unit tests for scripts/sanitize_rsc.py.

Run from the repository root:

    python3 -m unittest discover -s tests -v

All sample values below are synthetic.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("sanitize_rsc", REPO_ROOT / "scripts" / "sanitize_rsc.py")
sanitize_rsc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = sanitize_rsc
_SPEC.loader.exec_module(sanitize_rsc)

FAKE_SERIAL = "ZZ00TESTSERIAL"
FAKE_SOFTWARE_ID = "ABCD-1234"
FAKE_MAC = "02:00:5E:10:20:30"
FAKE_SSID = "MikroTik-A1B2C3"
FAKE_PSK = "Sup3rSecretPsk"

SAMPLE_LINES = [
    "# 2026-01-01 00:00:00 by RouterOS 7.24.7",
    f"# software id = {FAKE_SOFTWARE_ID}",
    "#",
    "# model = TEST",
    f"# serial number = {FAKE_SERIAL}",
    "/interface bridge",
    f"add admin-mac={FAKE_MAC} auto-mac=no comment=defconf name=bridge",
    "/interface wireless",
    "set [ find default-name=wlan1 ] band=2ghz-b/g/n disabled=no ssid=\\",
    f"    {FAKE_SSID} wireless-protocol=802.11",
    "/ipv6 address",
    "add address=fe80::12:34:56:78:9a:bc/64 interface=bridge",
    "/ip address",
    "add address=192.168.88.1/24 interface=bridge network=192.168.88.0",
]
SAMPLE = "\r\n".join(SAMPLE_LINES) + "\r\n"


def _sanitize(text: str) -> str:
    return sanitize_rsc.sanitize_text(text)[0]


def _kinds(text: str) -> list[str]:
    return [f.kind for f in sanitize_rsc.find_sensitive(text)]


class RedactionTests(unittest.TestCase):
    def test_serial_number_redacted(self):
        out = _sanitize(SAMPLE)
        self.assertNotIn(FAKE_SERIAL, out)
        self.assertIn("# serial number = <REDACTED>\r\n", out)

    def test_software_id_redacted(self):
        out = _sanitize(SAMPLE)
        self.assertNotIn(FAKE_SOFTWARE_ID, out)
        self.assertIn("# software id = <REDACTED>\r\n", out)

    def test_headers_redacted_with_lf_line_endings(self):
        text = f"# software id = {FAKE_SOFTWARE_ID}\n# serial number = {FAKE_SERIAL}\n"
        self.assertEqual(_sanitize(text), "# software id = <REDACTED>\n# serial number = <REDACTED>\n")

    def test_mac_address_redacted(self):
        out = _sanitize(SAMPLE)
        self.assertNotIn(FAKE_MAC, out)
        self.assertIn("admin-mac=<REDACTED-MAC> ", out)

    def test_lowercase_mac_redacted(self):
        out = _sanitize("set mac-address=0a:1b:2c:3d:4e:5f\n")
        self.assertEqual(out, "set mac-address=<REDACTED-MAC>\n")

    def test_ipv6_fragment_not_treated_as_mac(self):
        out = _sanitize(SAMPLE)
        self.assertIn("fe80::12:34:56:78:9a:bc/64", out)

    def test_factory_ssid_redacted(self):
        out = _sanitize(SAMPLE)
        self.assertNotIn(FAKE_SSID, out)
        self.assertIn("    MikroTik-<REDACTED> wireless-protocol", out)

    def test_custom_ssid_and_other_content_preserved(self):
        text = "set ssid=Homelab security-profile=homelab-security\r\n"
        self.assertEqual(_sanitize(text), text)

    def test_only_expected_lines_change(self):
        out = _sanitize(SAMPLE).split("\r\n")
        changed = [i for i, (a, b) in enumerate(zip(SAMPLE_LINES, out)) if a != b]
        self.assertEqual(changed, [1, 4, 6, 9])


class CredentialTests(unittest.TestCase):
    def test_bare_assignment_detected_and_redacted(self):
        text = f"add authentication-types=wpa2-psk wpa2-pre-shared-key={FAKE_PSK} name=x\r\n"
        self.assertEqual(_kinds(text), ["credential assignment (wpa2-pre-shared-key)"])
        out, findings = sanitize_rsc.sanitize_text(text)
        self.assertNotIn(FAKE_PSK, out)
        self.assertIn("wpa2-pre-shared-key=<REDACTED-SECRET> name=x", out)
        self.assertEqual(len(findings), 1)

    def test_quoted_assignment_detected_and_redacted(self):
        text = f'add name=admin password="{FAKE_PSK} with space" group=full\n'
        self.assertEqual(_kinds(text), ["credential assignment (password)"])
        out = _sanitize(text)
        self.assertEqual(out, "add name=admin password=<REDACTED-SECRET> group=full\n")

    def test_assignment_after_line_continuation(self):
        text = f"add private-key=\\\r\n    {FAKE_PSK}= listen-port=13231\r\n"
        self.assertEqual(_kinds(text), ["credential assignment (private-key)"])
        out = _sanitize(text)
        self.assertNotIn(FAKE_PSK, out)
        self.assertTrue(out.endswith("<REDACTED-SECRET> listen-port=13231\r\n"))

    def test_placeholder_and_empty_values_not_reported(self):
        text = (
            "add secret=<REDACTED-SECRET> name=a\n"
            'add password="<REDACTED-SECRET>" name=b\n'
            'add password="" name=c\n'
        )
        self.assertEqual(_kinds(text), [])
        self.assertEqual(_sanitize(text), text)

    def test_harmless_descriptive_comments_pass(self):
        text = (
            "# rotate the password monthly, see the password manager\n"
            'add comment="defconf: accept ICMP" chain=input action=accept\n'
            'add comment="Bootstrap: isolate Homelab from Home" chain=forward\n'
            "add comment=defconf name=password-policy\n"
        )
        self.assertEqual(_kinds(text), [])
        self.assertEqual(_sanitize(text), text)

    def test_plain_words_and_similar_properties_ignored(self):
        text = (
            "set supplicant-identity=MikroTik\nadd name=secret-vault\n"
            "set authentication-types=wpa2-psk\nset public-key=SyntheticPublicKey=\n"
        )
        self.assertEqual(_kinds(text), [])
        self.assertEqual(_sanitize(text), text)

    def test_reports_never_contain_values(self):
        text = f"# serial number = {FAKE_SERIAL}\nadd password={FAKE_PSK} admin-mac={FAKE_MAC}\n"
        for finding in sanitize_rsc.find_sensitive(text):
            for value in (FAKE_SERIAL, FAKE_PSK, FAKE_MAC):
                self.assertNotIn(value, finding.kind)


class IdempotenceTests(unittest.TestCase):
    def test_deterministic_output(self):
        self.assertEqual(_sanitize(SAMPLE), _sanitize(SAMPLE))

    def test_repeated_execution_is_stable(self):
        once = _sanitize(SAMPLE)
        self.assertEqual(_sanitize(once), once)

    def test_sanitized_export_passes_check(self):
        self.assertEqual(sanitize_rsc.find_sensitive(_sanitize(SAMPLE)), [])

    def test_raw_export_fails_check(self):
        kinds = _kinds(SAMPLE)
        self.assertIn("serial number", kinds)
        self.assertIn("software id", kinds)
        self.assertIn("mac address", kinds)
        self.assertIn("factory ssid", kinds)


class FileHandlingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.device = self.root / "hex"
        self.device.mkdir()
        self.raw = self.device / "hex-test.rsc"
        self.raw.write_bytes(SAMPLE.encode())

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sanitize_rsc.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_crlf_preserved(self):
        code, _, _ = self._run(str(self.raw))
        self.assertEqual(code, 0)
        data = (self.device / "observed" / "hex-test.rsc").read_bytes()
        self.assertEqual(data.count(b"\r\n"), SAMPLE.count("\r\n"))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_original_file_unchanged(self):
        before = self.raw.read_bytes()
        before_mtime = self.raw.stat().st_mtime_ns
        self._run(str(self.raw))
        self.assertEqual(self.raw.read_bytes(), before)
        self.assertEqual(self.raw.stat().st_mtime_ns, before_mtime)

    def test_repeated_cli_runs_produce_identical_file(self):
        self._run(str(self.raw))
        first = (self.device / "observed" / "hex-test.rsc").read_bytes()
        self._run(str(self.raw))
        self.assertEqual((self.device / "observed" / "hex-test.rsc").read_bytes(), first)

    def test_check_mode_exit_codes_and_no_values_printed(self):
        code, out, err = self._run("--check", str(self.raw))
        self.assertEqual(code, 1)
        for value in (FAKE_SERIAL, FAKE_SOFTWARE_ID, FAKE_MAC, FAKE_SSID):
            self.assertNotIn(value, out + err)
        self._run(str(self.raw))
        code, _, _ = self._run("--check", str(self.device / "observed" / "hex-test.rsc"))
        self.assertEqual(code, 0)

    def test_sanitize_warning_does_not_print_secret(self):
        self.raw.write_text(f"add password={FAKE_PSK}\n")
        code, out, err = self._run(str(self.raw))
        self.assertEqual(code, 0)
        self.assertIn("credential assignment (password)", err)
        self.assertNotIn(FAKE_PSK, out + err)

    def test_rejects_output_equal_to_input(self):
        code, _, err = self._run("--output-dir", str(self.device), str(self.raw))
        self.assertEqual(code, 2)
        self.assertIn("ERROR", err)
        self.assertEqual(self.raw.read_bytes(), SAMPLE.encode())

    def test_rejects_output_outside_observed_dir(self):
        code, _, _ = self._run("--output-dir", str(self.root / "elsewhere"), str(self.raw))
        self.assertEqual(code, 2)
        self.assertFalse((self.root / "elsewhere").exists())

    def test_rejects_already_sanitized_input(self):
        self._run(str(self.raw))
        code, _, _ = self._run(str(self.device / "observed" / "hex-test.rsc"))
        self.assertEqual(code, 2)
        self.assertFalse((self.device / "observed" / "observed").exists())

    def test_rejects_input_from_observed_dir_in_batch(self):
        observed = self.device / "observed"
        observed.mkdir()
        decoy = observed / "hex-test.rsc"
        decoy.write_text("x\n")
        # The whole batch is rejected because one input is already sanitized.
        code, _, _ = self._run("--output-dir", str(observed), str(self.raw), str(decoy))
        self.assertEqual(code, 2)
        self.assertEqual(decoy.read_text(), "x\n")

    def test_rejects_symlink_output(self):
        observed = self.device / "observed"
        observed.mkdir()
        (observed / "hex-test.rsc").symlink_to(self.raw)
        code, _, _ = self._run(str(self.raw))
        self.assertEqual(code, 2)
        self.assertEqual(self.raw.read_bytes(), SAMPLE.encode())

    def test_rejects_duplicate_output_targets(self):
        other_dir = self.root / "hap"
        other_dir.mkdir()
        other = other_dir / "hex-test.rsc"
        other.write_bytes(SAMPLE.encode())
        observed = self.root / "observed"
        code, _, _ = self._run("--output-dir", str(observed), str(self.raw), str(other))
        self.assertEqual(code, 2)
        self.assertFalse(observed.exists())

    def test_rejects_non_rsc_input(self):
        backup = self.device / "hex-test.backup"
        backup.write_bytes(b"\x00binary")
        code, _, _ = self._run(str(backup))
        self.assertEqual(code, 2)
        self.assertEqual(backup.read_bytes(), b"\x00binary")


# Synthetic secret fragments. A test fails if any of them survives redaction or
# appears in a report.
SECRET_A = "SynthSecretAlpha"
SECRET_B = "SynthSecretBravo"
FRAGMENTS = (SECRET_A, SECRET_B)

# Credential values that must be redacted completely: (input, expected output).
FULLY_REDACTED = {
    "bare value with escape": (
        f"add password={SECRET_A}\\${SECRET_B} name=x\n",
        "add password=<REDACTED-SECRET> name=x\n",
    ),
    "bare value with hex escape": (
        f"add password={SECRET_A}\\3F{SECRET_B} name=x\n",
        "add password=<REDACTED-SECRET> name=x\n",
    ),
    "bare value starting with escape": (
        f"add password=\\3F{SECRET_A} name=x\n",
        "add password=<REDACTED-SECRET> name=x\n",
    ),
    "continuation inside bare value (LF)": (
        f"add private-key={SECRET_A}\\\n    {SECRET_B} listen-port=1\n",
        "add private-key=<REDACTED-SECRET> listen-port=1\n",
    ),
    "continuation inside bare value (CRLF)": (
        f"add private-key={SECRET_A}\\\r\n    {SECRET_B} listen-port=1\r\n",
        "add private-key=<REDACTED-SECRET> listen-port=1\r\n",
    ),
    "continuation after '=' and inside value": (
        f"add private-key=\\\r\n    {SECRET_A}\\\r\n    {SECRET_B} name=x\r\n",
        "add private-key=\\\r\n    <REDACTED-SECRET> name=x\r\n",
    ),
    "quoted value with escaped quote and continuation": (
        f'add password="{SECRET_A}\\"q\\\n    {SECRET_B}" name=x\n',
        "add password=<REDACTED-SECRET> name=x\n",
    ),
    "value at end of file": (
        f"add password={SECRET_A}",
        "add password=<REDACTED-SECRET>",
    ),
}

# Credential assignments that cannot be parsed safely: (input, property name).
AMBIGUOUS = {
    "unterminated quote": (f'add password="{SECRET_A} name=x\n', "password"),
    "quote inside bare value": (f'add password={SECRET_A}"{SECRET_B}" name=x\n', "password"),
    "escaped whitespace": (f"add password={SECRET_A}\\ {SECRET_B} name=x\n", "password"),
    "trailing backslash at end of file": (f"add password={SECRET_A}\\", "password"),
    "continuation followed by end of file": (f"add secret={SECRET_A}\\\n", "secret"),
    "continuation without value": ("add private-key=\\\n\n", "private-key"),
    "value glued to next token": (f'add password="{SECRET_A}"name=x\n', "password"),
}

# Credential-like content in free text: must be reported, never pass silently.
SUSPICIOUS = {
    "comment line": f"# password: {SECRET_A}\n",
    "quoted comment value": f'add comment="wifi password={SECRET_A}" chain=input\n',
    "bare comment value": f"add comment=secret:{SECRET_A} chain=input\n",
    "comment value after continuation": f'add comment=\\\n    "token: {SECRET_A}" chain=x\n',
    "script source": (
        f'add name=s source="/tool fetch user=u password=\\"{SECRET_A}\\" url=x"\n'
    ),
    "scheduler bearer token": (
        f'add name=t on-event="/tool fetch http-header-field=\\"Authorization: '
        f'Bearer {SECRET_A}\\""\n'
    ),
}

URL_CREDENTIALS = {
    "quoted url": f'add url="https://user:{SECRET_A}@example.invalid/x"\n',
    "bare url": f"/tool fetch url=ftp://user:{SECRET_A}@example.invalid/f\n",
}


class CredentialParsingTests(unittest.TestCase):
    def test_full_redaction_without_fragments(self):
        for label, (text, expected) in FULLY_REDACTED.items():
            with self.subTest(label):
                out, findings = sanitize_rsc.sanitize_text(text)
                self.assertEqual(out, expected)
                self.assertEqual(len(findings), 1)
                for fragment in FRAGMENTS:
                    self.assertNotIn(fragment, out)

    def test_redacted_output_passes_check(self):
        for label, (text, _) in FULLY_REDACTED.items():
            with self.subTest(label):
                self.assertEqual(sanitize_rsc.find_sensitive(_sanitize(text)), [])

    def test_redaction_is_idempotent(self):
        for label, (text, _) in FULLY_REDACTED.items():
            with self.subTest(label):
                once = _sanitize(text)
                self.assertEqual(_sanitize(once), once)

    def test_ambiguous_values_fail_closed(self):
        for label, (text, name) in AMBIGUOUS.items():
            with self.subTest(label):
                self.assertIn(f"ambiguous credential value ({name})", _kinds(text))
                # Nothing is partially redacted: the text is left for the
                # caller to reject, and the check still fails on it.
                out = _sanitize(text)
                self.assertNotIn(sanitize_rsc.REDACTED_SECRET, out)
                self.assertTrue(sanitize_rsc.find_sensitive(out))

    def test_additional_credential_properties(self):
        names = [
            "ipsec-secret", "tcp-md5-key", "registry-password", "static-key-0",
            "static-sta-private-key", "preshared-key", "token", "api-key", "psk",
            "sae-password", "use-password",
        ]
        for name in names:
            with self.subTest(name):
                text = f"set {name}={SECRET_A} disabled=no\n"
                self.assertEqual(_kinds(text), [f"credential assignment ({name})"])
                self.assertEqual(
                    _sanitize(text), f"set {name}=<REDACTED-SECRET> disabled=no\n"
                )


# Synthetic RFC 4361 style client identifier (IAID + DUID): variable-length,
# not zero-padded, so MAC_RE does not match it.
FAKE_CLIENT_ID = "ff:12:34:56:78:0:2:0:0:1:23:9a:bc:de:f0:12:34:56:78"
FAKE_CLIENT_ID_PARTS = ("12:34:56:78:0:2", "9a:bc:de:f0")
WRAPPED_LEASE = (
    "/ip dhcp-server lease\n"
    "add address=192.0.2.254 client-id=\\\n"
    f"    {FAKE_CLIENT_ID} mac-address=\\\n"
    f"    {FAKE_MAC} server=defconf\n"
)


class IdentifierTests(unittest.TestCase):
    def assertNoClientId(self, text: str) -> None:
        self.assertNotIn(FAKE_CLIENT_ID, text)
        for part in FAKE_CLIENT_ID_PARTS:
            self.assertNotIn(part, text)

    def test_client_id_not_matched_as_mac(self):
        self.assertIsNone(sanitize_rsc.MAC_RE.search(FAKE_CLIENT_ID))

    def test_wrapped_lease_client_id_redacted(self):
        out, findings = sanitize_rsc.sanitize_text(WRAPPED_LEASE)
        self.assertEqual(
            out,
            "/ip dhcp-server lease\n"
            "add address=192.0.2.254 client-id=\\\n"
            "    <REDACTED> mac-address=\\\n"
            "    <REDACTED-MAC> server=defconf\n",
        )
        self.assertNoClientId(out)
        # Identifier redaction is routine and not reported as a credential.
        self.assertEqual(findings, [])
        self.assertEqual(sanitize_rsc.find_sensitive(out), [])
        self.assertEqual(_sanitize(out), out)

    def test_quoted_and_dhcp_client_values_redacted(self):
        cases = {
            "quoted": f'add address=192.0.2.10 client-id="{FAKE_CLIENT_ID}" server=x\n',
            "dhcp client": f"/ip dhcp-client\nadd client-id={FAKE_CLIENT_ID} interface=ether1\n",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.assertIn("identifier assignment (client-id)", _kinds(text))
                out = _sanitize(text)
                self.assertNoClientId(out)
                self.assertIn("<REDACTED>", out)
                self.assertEqual(sanitize_rsc.find_sensitive(out), [])

    def test_unredacted_client_id_fails_check(self):
        self.assertEqual(
            _kinds(WRAPPED_LEASE), ["identifier assignment (client-id)", "mac address"]
        )

    def test_empty_and_placeholder_values_not_reported(self):
        for value in ('""', "<REDACTED>"):
            with self.subTest(value):
                self.assertEqual(_kinds(f"add client-id={value} server=x\n"), [])

    def test_ambiguous_client_id_fails_closed(self):
        text = f'add client-id={FAKE_CLIENT_ID}"x server=x\n'
        self.assertIn("ambiguous identifier value (client-id)", _kinds(text))
        out = _sanitize(text)
        self.assertNotIn("<REDACTED>", out)
        self.assertTrue(sanitize_rsc.find_sensitive(out))

    def test_cli_never_prints_client_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "hex" / "hex-lease.rsc"
            raw.parent.mkdir()
            # Both raw inputs must fail --check; sanitization succeeds for the
            # well-formed lease and fails closed for the ambiguous value.
            for label, text, sanitize_code in (
                ("wrapped lease", WRAPPED_LEASE, 0),
                ("ambiguous value", f'add client-id={FAKE_CLIENT_ID}"x server=x\n', 1),
            ):
                raw.write_text(text)
                for mode, args, expected in (
                    ("check", ["--check", str(raw)], 1),
                    ("sanitize", [str(raw)], sanitize_code),
                ):
                    with self.subTest(case=label, mode=mode):
                        out, err = io.StringIO(), io.StringIO()
                        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                            code = sanitize_rsc.main(args)
                        self.assertEqual(code, expected)
                        self.assertNoClientId(out.getvalue() + err.getvalue())
            written = (raw.parent / "observed" / "hex-lease.rsc").read_text()
            self.assertNoClientId(written)


class FreeTextTests(unittest.TestCase):
    def test_suspicious_content_reported(self):
        for label, text in SUSPICIOUS.items():
            with self.subTest(label):
                self.assertIn(sanitize_rsc.SUSPICIOUS_KIND, _kinds(text))

    def test_suspicious_content_is_not_partially_redacted(self):
        for label, text in SUSPICIOUS.items():
            with self.subTest(label):
                self.assertEqual(_sanitize(text), text)

    def test_url_credentials_reported(self):
        for label, text in URL_CREDENTIALS.items():
            with self.subTest(label):
                self.assertIn(sanitize_rsc.URL_KIND, _kinds(text))

    def test_harmless_free_text_not_reported(self):
        text = (
            "# 2026-01-01 00:00:00 by RouterOS 7.24.7\n"
            "# software id = <REDACTED>\n"
            "# model = TEST\n"
            "# password: <REDACTED-SECRET>\n"
            'add comment="key rotation reminder" chain=input\n'
            'add comment="see password manager" url="https://example.invalid/a:b"\n'
            'add name=s source=":log info \\"token refresh done\\""\n'
        )
        self.assertEqual(_kinds(text), [])

    def test_reported_kinds_never_contain_values(self):
        samples = list(SUSPICIOUS.values()) + list(URL_CREDENTIALS.values())
        samples += [t for t, _ in AMBIGUOUS.values()] + [t for t, _ in FULLY_REDACTED.values()]
        for text in samples:
            for finding in sanitize_rsc.find_sensitive(text):
                for fragment in FRAGMENTS:
                    self.assertNotIn(fragment, finding.kind)


class PathValidationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.device = self.root / "hex"
        self.device.mkdir()
        self.raw = self.device / "hex-test.rsc"
        self.raw.write_bytes(SAMPLE.encode())
        self.backup = self.device / "hex-test.backup"
        self.backup.write_bytes(b"\x00synthetic-binary")

    def tearDown(self):
        self._tmp.cleanup()

    _run = FileHandlingTests._run

    def _run_without_reading(self, *args: str) -> int:
        with mock.patch.object(sanitize_rsc, "read_text") as read_text:
            code, _, _ = self._run(*args)
        read_text.assert_not_called()
        return code

    def test_check_rejects_unsupported_inputs(self):
        other = self.device / "notes.txt"
        other.write_text("x\n")
        directory = self.device / "dir.rsc"
        directory.mkdir()
        upper = self.device / "hex-test.BACKUP"
        upper.write_bytes(b"\x00")
        for path in (self.backup, upper, other, directory, self.device / "missing.rsc"):
            with self.subTest(path.name):
                self.assertEqual(self._run_without_reading("--check", str(path)), 2)

    def test_whole_batch_validated_before_reading(self):
        for mode in (["--check"], []):
            with self.subTest(mode=mode):
                code = self._run_without_reading(*mode, str(self.raw), str(self.backup))
                self.assertEqual(code, 2)
        self.assertFalse((self.device / "observed").exists())

    def test_symlink_input_rejected(self):
        link = self.device / "link.rsc"
        link.symlink_to(self.raw)
        for mode in (["--check"], []):
            with self.subTest(mode=mode):
                self.assertEqual(self._run_without_reading(*mode, str(link)), 2)
        self.assertFalse((self.device / "observed").exists())

    def test_symlinked_observed_directory_rejected(self):
        target = self.root / "elsewhere" / "observed"
        target.mkdir(parents=True)
        (self.device / "observed").symlink_to(target, target_is_directory=True)
        self.assertEqual(self._run_without_reading(str(self.raw)), 2)
        self.assertEqual(list(target.iterdir()), [])

    def test_symlinked_output_dir_rejected(self):
        target = self.root / "real" / "observed"
        target.mkdir(parents=True)
        link = self.root / "observed"
        link.symlink_to(target, target_is_directory=True)
        code = self._run_without_reading("--output-dir", str(link), str(self.raw))
        self.assertEqual(code, 2)
        self.assertEqual(list(target.iterdir()), [])

    def test_output_path_that_is_a_directory_rejected(self):
        (self.device / "observed" / "hex-test.rsc").mkdir(parents=True)
        self.assertEqual(self._run_without_reading(str(self.raw)), 2)

    def test_exit_codes(self):
        self.assertEqual(self._run("--check", str(self.raw))[0], 1)
        self.assertEqual(self._run(str(self.raw))[0], 0)
        self.assertEqual(self._run("--check", str(self.device / "observed" / "hex-test.rsc"))[0], 0)
        self.assertEqual(self._run("--check", str(self.backup))[0], 2)


class FailClosedFileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.device = self.root / "hex"
        self.device.mkdir()
        self.raw = self.device / "hex-test.rsc"
        self.observed = self.device / "observed"
        self.out = self.observed / "hex-test.rsc"

    def tearDown(self):
        self._tmp.cleanup()

    _run = FileHandlingTests._run

    def _unsafe_samples(self):
        yield from ((k, t) for k, (t, _) in AMBIGUOUS.items())
        yield from SUSPICIOUS.items()
        yield from URL_CREDENTIALS.items()

    def test_unsafe_input_is_rejected_without_output_or_leaks(self):
        for label, text in self._unsafe_samples():
            with self.subTest(label):
                self.raw.write_text(SAMPLE + text, newline="")
                code, out, err = self._run(str(self.raw))
                self.assertEqual(code, 1)
                self.assertFalse(self.out.exists())
                code, out2, err2 = self._run("--check", str(self.raw))
                self.assertEqual(code, 1)
                for fragment in FRAGMENTS + (FAKE_SERIAL, FAKE_MAC):
                    self.assertNotIn(fragment, out + err + out2 + err2)

    def test_existing_snapshot_preserved_when_sanitization_fails(self):
        self.raw.write_bytes(SAMPLE.encode())
        self.assertEqual(self._run(str(self.raw))[0], 0)
        before = self.out.read_bytes()
        self.raw.write_text(SAMPLE + AMBIGUOUS["escaped whitespace"][0], newline="")
        code, _, _ = self._run(str(self.raw))
        self.assertEqual(code, 1)
        self.assertEqual(self.out.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.observed.iterdir()), ["hex-test.rsc"])

    def test_batch_with_one_unsafe_file_writes_nothing(self):
        self.raw.write_bytes(SAMPLE.encode())
        other_dir = self.root / "hap"
        other_dir.mkdir()
        other = other_dir / "hap-test.rsc"
        other.write_text(SUSPICIOUS["comment line"])
        code, _, _ = self._run(str(self.raw), str(other))
        self.assertEqual(code, 1)
        self.assertFalse(self.observed.exists())
        self.assertFalse((other_dir / "observed").exists())

    def test_redacted_credentials_written_and_pass_check(self):
        text = "".join(t for t, _ in FULLY_REDACTED.values() if t.endswith("\n"))
        self.raw.write_text(SAMPLE + text, newline="")
        code, out, err = self._run(str(self.raw))
        self.assertEqual(code, 0)
        self.assertIn("credential assignment", err)
        data = sanitize_rsc.read_text(self.out)
        for fragment in FRAGMENTS:
            self.assertNotIn(fragment, data + out + err)
        self.assertEqual(self._run("--check", str(self.out))[0], 0)
        self.assertEqual(sanitize_rsc.read_text(self.raw), SAMPLE + text)


if __name__ == "__main__":
    unittest.main()
