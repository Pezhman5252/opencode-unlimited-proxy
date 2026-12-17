#!/usr/bin/env python3
"""Offline regression checks for setup.sh option validation and script safety."""

import os
import pathlib
import shlex
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SETUP = REPO / "scripts" / "setup.sh"
SMOKE = REPO / "scripts" / "smoke.sh"


@unittest.skipUnless(shutil.which("bash"), "bash is not available")
class SetupArgumentValidation(unittest.TestCase):
    def run_setup(self, *args):
        return subprocess.run(
            ["bash", "scripts/setup.sh", *args],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_value_options_require_a_value(self):
        for option in ("--port", "--webui-port", "--pool-size", "--ipv6", "--key"):
            with self.subTest(option=option):
                result = self.run_setup(option)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("requires a value", result.stderr)

    def test_rejects_invalid_port_pool_size_and_key(self):
        cases = [
            (("--port", "70000"), "between 1 and 65535"),
            (("--webui-port", "0"), "between 1 and 65535"),
            (("--pool-size", "33"), "between 1 and 32"),
            (("--key", ""), "must not be empty"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                result = self.run_setup(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)

    def test_key_and_generate_keys_conflict(self):
        result = self.run_setup("--key", "abc", "--generate-keys")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot be used together", result.stderr)

    def test_rejects_a_malformed_ipv6_prefix(self):
        for bad in (
            "not-an-ipv6",
            "2001:db8::/129",
            "2001:db8::/0",
            "2001:db8::/65",
            "2001:db8:1::2::3/64",
            "2001:db8:1:2:3:4:5:6::/64",
            "::1:2:3:4:5:6:7:8/64",
            ":1:2:3:4:5:6:7/64",
            "2001:db8::1:/64",
            "2001:db8:::1/64",
        ):
            with self.subTest(bad=bad):
                result = self.run_setup("--ipv6", bad)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("must be 'auto' or an IPv6 prefix", result.stderr)

    def test_rejects_a_prefix_longer_than_64_explicitly(self):
        result = self.run_setup("--ipv6", "2001:db8:1234:5678::/65")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/64 or shorter", result.stderr)


@unittest.skipUnless(shutil.which("bash"), "bash is not available")
class SetupBehaviour(unittest.TestCase):
    def make_sandbox(self, tmp):
        root = pathlib.Path(tmp)
        (root / "scripts").mkdir()
        (root / "stack").mkdir()
        shutil.copy2(SETUP, root / "scripts" / "setup.sh")
        shutil.copy2(REPO / "stack" / ".env.example", root / "stack" / ".env.example")
        return root

    def run_setup_in(self, root, *args):
        return subprocess.run(
            ["bash", "scripts/setup.sh", *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_writes_env_values_portably_and_normalizes_ipv6(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = self.make_sandbox(tmp)
            result = self.run_setup_in(
                root,
                "--accept-tos",
                "--ipv6", "2001:0DB8::1/64",
                "--key", "sk-test-key",
                "--port", "18080",
                "--webui-port", "18081",
                "--pool-size", "6",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            env = (root / "stack" / ".env").read_text(encoding="utf-8")
            for expected in (
                "WARP_ACCEPT_TOS=1",
                "WARP_SOURCE_IPV6=2001:db8:0:0::/64",
                "OPENCODE2API_SERVER_KEYS=sk-test-key",
                "LISTEN_PORT=18080",
                "WEBUI_PORT=18081",
                "WARP_POOL_SIZE=6",
            ):
                self.assertIn(expected, env)

    def test_rejects_keys_config_init_cannot_substitute_safely(self):
        # Passing these through a runner script keeps shell metacharacters out
        # of the test harness's own argv on Windows/WSL bash as well.
        unsafe = ['sk-a"b', "sk-a\\b", "sk-a&b", "sk-a|b", "sk-a\tb", "sk-a\nb"]
        for value in unsafe:
            with self.subTest(value=value):
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                    root = self.make_sandbox(tmp)
                    runner = root / "runner.sh"
                    runner.write_bytes((
                        "#!/usr/bin/env bash\n"
                        f"exec bash scripts/setup.sh --accept-tos --key {shlex.quote(value)}\n"
                    ).encode("utf-8"))
                    result = subprocess.run(
                        ["bash", "runner.sh"],
                        cwd=root,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse((root / "stack" / ".env").exists())
                    if value in ('sk-a"b', "sk-a\\b", "sk-a&b", "sk-a|b"):
                        self.assertIn("cannot substitute safely", result.stderr)
                    else:
                        self.assertIn("control characters", result.stderr)

    def test_normalizes_ipv6_prefixes_shorter_than_64_and_masks_bits(self):
        cases = {
            "2001:0DB8:ABCD:12FF::/56": "2001:db8:abcd:1200::/56",
            "2001:0DB8:ABCD:FFFF::/48": "2001:db8:abcd::/48",
            "2001:0DB8:FFFF:FFFF:FFFF::/32": "2001:db8::/32",
            "2001:db8:1234:5678:9abc:def0:1234:5678/64": "2001:db8:1234:5678::/64",
        }
        for given, expected in cases.items():
            with self.subTest(prefix=given):
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                    root = self.make_sandbox(tmp)
                    result = self.run_setup_in(
                        root,
                        "--accept-tos",
                        "--ipv6", given,
                        "--key", "sk-test-key",
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    env = (root / "stack" / ".env").read_text(encoding="utf-8")
                    self.assertIn(f"WARP_SOURCE_IPV6={expected}\n", env)

    def run_auto_detect_for(self, root, ip_line):
        # Shell functions avoid PATH stubs: on Windows, `bash` may resolve to
        # WSL's bash while PATH carries Windows directories it cannot search.
        runner = root / "runner.sh"
        runner.write_bytes((
            "uname() { if [ \"$1\" = \"-s\" ]; then echo Linux; else echo x86_64; fi; }\n"
            "docker() { return 1; }\n"
            f"ip() {{ printf '%s\\n' {shlex.quote(ip_line)}; }}\n"
            ". scripts/setup.sh --accept-tos --ipv6 auto --key sk-test-key\n"
        ).encode("utf-8"))
        return subprocess.run(
            ["bash", "runner.sh"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_auto_detection_narrows_longer_host_prefix_and_warns(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = self.make_sandbox(tmp)
            result = self.run_auto_detect_for(
                root,
                "2: eth0    inet6 2001:db8:1234:56ff:aaaa:bbbb:cccc:dddd/128 scope global dynamic",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            env_text = (root / "stack" / ".env").read_text(encoding="utf-8")
            self.assertIn("WARP_SOURCE_IPV6=2001:db8:1234:56ff::/64\n", env_text)
            self.assertIn("longer than /64", result.stdout + result.stderr)
            self.assertIn("using its /64 network prefix", result.stdout + result.stderr)

    def test_auto_detection_preserves_a_shorter_detected_prefix(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = self.make_sandbox(tmp)
            result = self.run_auto_detect_for(
                root,
                "2: eth0    inet6 2001:db8:abcd:1200::1/56 scope global dynamic",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            env_text = (root / "stack" / ".env").read_text(encoding="utf-8")
            self.assertIn("WARP_SOURCE_IPV6=2001:db8:abcd:1200::/56\n", env_text)
            self.assertNotIn("longer than /64", result.stdout + result.stderr)

    def test_existing_env_is_not_overwritten_or_used_for_key_generation(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = self.make_sandbox(tmp)
            env_path = root / "stack" / ".env"
            original = "OPENCODE2API_SERVER_KEYS=keep-this-key\n"
            env_path.write_text(original, encoding="utf-8")
            result = self.run_setup_in(root, "--accept-tos", "--generate-keys")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(env_path.read_text(encoding="utf-8"), original)
            self.assertNotIn("Generated API Key", result.stdout)
            self.assertIn("Keeping existing file", result.stdout + result.stderr)


@unittest.skipUnless(shutil.which("bash"), "bash is not available")
class SmokeEnvParsing(unittest.TestCase):
    def parse(self, env_text: str) -> list[str]:
        text = SMOKE.read_text(encoding="utf-8")
        start = text.index("read_env_value() {")
        end = text.index("\nBASE_URL=")
        snippet = text[start:end]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            (root / ".env").write_bytes(env_text.encode("utf-8"))
            runner = root / "runner.sh"
            runner.write_bytes((
                "ENV_FILE=.env\n"
                + snippet
                + "\nprintf '%s|%s|%s' \"$ENV_API_KEY\" \"$ENV_LISTEN_PORT\" \"$ENV_WEBUI_PORT\"\n"
            ).encode("utf-8"))
            result = subprocess.run(
                ["bash", "runner.sh"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout.split("|")

    def test_reads_scalar_quoted_and_array_keys_and_ports(self):
        cases = [
            ("OPENCODE2API_SERVER_KEYS=sk-scalar\nLISTEN_PORT=18080\nWEBUI_PORT=18081\n",
             ["sk-scalar", "18080", "18081"]),
            ("OPENCODE2API_SERVER_KEYS=\"sk-quoted\"\nLISTEN_PORT=notaport\n",
             ["sk-quoted", "8080", "8081"]),
            ("OPENCODE2API_SERVER_KEYS='[\"sk-one\",\"sk-two\"]'\n",
             ["sk-one", "8080", "8081"]),
            ("OPENCODE2API_SERVER_KEYS=[ \"sk-one\" , \"sk-two\" ]\n",
             ["sk-one", "8080", "8081"]),
            ("OPENCODE2API_SERVER_KEYS=[\"sk-one\",\"sk-two\"]\r\nLISTEN_PORT=18090\r\n",
             ["sk-one", "18090", "8081"]),
        ]
        for env_text, expected in cases:
            with self.subTest(env=env_text):
                self.assertEqual(self.parse(env_text), expected)


class ScriptSafety(unittest.TestCase):
    def test_setup_has_no_predictable_credential_fallback(self):
        text = SETUP.read_text(encoding="utf-8")
        self.assertNotIn("sk-change-me-random-key", text)
        self.assertNotIn("change-me-random-pass", text)
        self.assertNotRegex(text, r"(?m)^\s*sed\s+-i\b")

    def test_smoke_reads_env_values_and_has_shell_fallbacks(self):
        text = SMOKE.read_text(encoding="utf-8")
        self.assertIn("read_env_value OPENCODE2API_SERVER_KEYS", text)
        self.assertIn("read_env_value LISTEN_PORT", text)
        self.assertIn("read_env_value WEBUI_PORT", text)
        self.assertNotIn("API_KEY=\"${2:-local-test-key}\"", text)
        self.assertIn("warp_field", text)
        self.assertIn("tr -d '\\r\\n' < \"$CONFIG_FILE\"", text)
        # A present-but-broken Python must not suppress the grep fallback.
        self.assertIn("if [ -n \"$PY\" ] && printf '%s' \"$body\" | py -c", text)


if __name__ == "__main__":
    unittest.main()
