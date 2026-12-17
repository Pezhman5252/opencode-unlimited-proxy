#!/usr/bin/env python3
"""Unit tests for scripts/proxy-pool.py."""

import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
import urllib.error
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("proxy_pool", REPO / "scripts" / "proxy-pool.py")
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)


class FakeResponse:
    def __init__(self, status=200, body=b""):
        self.status = status
        self.body = body

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class ParseProxiesFromText(unittest.TestCase):
    def test_strips_comments_and_blank_lines(self):
        sample = """
        # Comment line
        http://1.1.1.1:8080
        
        # Another comment
        socks5://2.2.2.2:1080
        """
        parsed = pp.parse_proxies_from_text(sample)
        self.assertEqual(parsed, ["http://1.1.1.1:8080", "socks5://2.2.2.2:1080"])

    def test_deduplicates_while_preserving_order(self):
        sample = "http://1.1.1.1:8080\nhttp://2.2.2.2:8080\nhttp://1.1.1.1:8080\n"
        parsed = pp.parse_proxies_from_text(sample)
        self.assertEqual(parsed, ["http://1.1.1.1:8080", "http://2.2.2.2:8080"])


class CheckProxyLogic(unittest.TestCase):
    def test_ignores_empty_or_comment(self):
        ok, lat, note = pp.check_proxy("# comment")
        self.assertFalse(ok)
        self.assertEqual(note, "ignored")

    def test_detects_success_response(self):
        fake_resp = FakeResponse(200, b"OK")
        fake_opener = mock.MagicMock()
        fake_opener.open.return_value = fake_resp
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertTrue(ok)
            self.assertIn("HTTP 200", note)

    def test_detects_geoblock(self):
        fake_err = urllib.error.HTTPError(
            url="https://opencode.ai/inference",
            code=403,
            msg="Forbidden",
            hdrs={},
            fp=io.BytesIO(b'{"error":{"message":"not available in your country"}}'),
        )
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = fake_err
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertFalse(ok)
            self.assertEqual(note, "403 GeoBlocked")

    def test_detects_quota_exhaustion(self):
        fake_err = urllib.error.HTTPError(
            url="https://opencode.ai/inference",
            code=429,
            msg="Too Many Requests",
            hdrs={},
            fp=io.BytesIO(b'{"error":{"message":"free usage limit reached"}}'),
        )
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = fake_err
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertFalse(ok)
            self.assertEqual(note, "429 QuotaExhausted")

    def test_upstream_reachable_status_counts_as_reachable(self):
        fake_err = urllib.error.HTTPError(
            url="https://opencode.ai/inference",
            code=405,
            msg="Method Not Allowed",
            hdrs={},
            fp=io.BytesIO(b"Method Not Allowed"),
        )
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = fake_err
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertTrue(ok)
            self.assertIn("Reachable", note)

    def test_connection_error_is_reported(self):
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = urllib.error.URLError("Connection refused")
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertFalse(ok)
            self.assertIn("Connection refused", note)


class Redaction(unittest.TestCase):
    def test_redact_proxy_url_hides_userinfo_query_and_keeps_shape(self):
        cases = {
            "http://user:pass@proxy.example:8080/path?token=abc#frag":
                "http://***@proxy.example:8080/path?***#frag",
            "socks5h://user@host:1080":
                "socks5h://***@host:1080",
            "http://host:8080/path":
                "http://host:8080/path",
            "http://host:8080/path?token=secret#frag":
                "http://host:8080/path?***#frag",
            "http://host:8080?token=abc":
                "http://host:8080?***",
            "http://user:p@ss@host:8080":
                "http://***@host:8080",
            "  http://user:pass@host:8080  ":
                "http://***@host:8080",
            "user:pass@host:8080":
                "***@host:8080",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(pp.redact_proxy_url(raw), expected)

    def test_redact_note_masks_raw_and_secondary_urls(self):
        proxy = "http://alice:hunter2@proxy.example:8080/?token=topsecret"
        note = (
            f"failed via {proxy}; retry http://bob:swordfish@other.example:3128/"
            "?api=alsosecret and userinfo alice:hunter2"
        )
        redacted = pp._redact_note(note, proxy)
        for secret in ("alice", "hunter2", "topsecret", "bob", "swordfish", "alsosecret"):
            self.assertNotIn(secret, redacted)
        self.assertIn("http://***@proxy.example:8080/?***", redacted)
        self.assertIn("http://***@other.example:3128/?***", redacted)


class MainRedactsOutput(unittest.TestCase):
    def test_single_test_output_hides_credentials(self):
        proxy = "http://alice:hunter2@proxy.example:8080/path?token=topsecret"
        out = io.StringIO()
        with mock.patch.object(pp, "check_proxy", return_value=(False, 0.1, f"boom {proxy}")), \
             mock.patch.object(pp.sys, "argv", ["proxy-pool.py", "--test", proxy]), \
             redirect_stdout(out):
            rc = pp.main()
        self.assertEqual(rc, 1)
        output = out.getvalue()
        for secret in ("alice", "hunter2", "topsecret"):
            self.assertNotIn(secret, output)
        self.assertIn("http://***@proxy.example:8080/path?***", output)

    def test_pool_results_hide_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            proxy_file = pathlib.Path(tmp) / "proxies.txt"
            proxy = "http://alice:hunter2@proxy.example:8080/path?token=topsecret"
            proxy_file.write_text(proxy + "\n", encoding="utf-8")
            tested = [(proxy, False, 0.1, f"dial failed for {proxy}")]
            out = io.StringIO()
            with mock.patch.object(pp, "test_proxies_concurrently", return_value=tested), \
                 mock.patch.object(pp.sys, "argv", ["proxy-pool.py", "--file", str(proxy_file)]), \
                 redirect_stdout(out):
                rc = pp.main()
            self.assertEqual(rc, 1)
            output = out.getvalue()
            for secret in ("alice", "hunter2", "topsecret"):
                self.assertNotIn(secret, output)
            self.assertIn("http://***@proxy.example:8080/path?***", output)

    def test_update_config_summary_hides_proxy_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            scripts = root / "scripts"
            stack = root / "stack"
            scripts.mkdir()
            stack.mkdir()
            cfg = stack / "config.json"
            cfg.write_text(json.dumps({"warp": {"enabled": True}, "proxies": ["direct"]}),
                           encoding="utf-8")
            proxy_file = root / "proxies.txt"
            proxy = "http://alice:hunter2@proxy.example:8080/path?token=topsecret"
            proxy_file.write_text(proxy + "\n", encoding="utf-8")
            tested = [(proxy, True, 0.1, "HTTP 200")]
            out = io.StringIO()
            fake_module = scripts / "proxy-pool.py"
            with mock.patch.object(pp, "__file__", str(fake_module)), \
                 mock.patch.object(pp, "test_proxies_concurrently", return_value=tested), \
                 mock.patch.object(pp.sys, "argv", [
                     "proxy-pool.py", "--file", str(proxy_file), "--update-config",
                 ]), redirect_stdout(out):
                rc = pp.main()
            self.assertEqual(rc, 0)
            output = out.getvalue()
            for secret in ("alice", "hunter2", "topsecret"):
                self.assertNotIn(secret, output)
            self.assertIn("proxies=1 entries", output)
            written = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertFalse(written["warp"]["enabled"])
            self.assertEqual(written["proxies"], [proxy])


class MainValidationAndConfigWrites(unittest.TestCase):
    def test_type_only_free_usage_limit_error_is_quota(self):
        fake_err = urllib.error.HTTPError(
            url="https://opencode.ai/inference",
            code=429,
            msg="Too Many Requests",
            hdrs={},
            fp=io.BytesIO(b'{"error":{"type":"FreeUsageLimitError"}}'),
        )
        fake_opener = mock.MagicMock()
        fake_opener.open.side_effect = fake_err
        with mock.patch("urllib.request.build_opener", return_value=fake_opener):
            ok, lat, note = pp.check_proxy("http://10.0.0.1:8080", timeout=1.0)
            self.assertFalse(ok)
            self.assertEqual(note, "429 QuotaExhausted")

    def test_rejects_non_positive_concurrency_and_timeout(self):
        for argv in (["proxy-pool.py", "--test", "http://10.0.0.1:8080", "--concurrency", "0"],
                     ["proxy-pool.py", "--test", "http://10.0.0.1:8080", "--timeout", "0"]):
            with self.subTest(argv=argv), \
                 mock.patch.object(pp.sys, "argv", argv), \
                 mock.patch.object(pp, "check_proxy", side_effect=AssertionError("ran check")):
                self.assertEqual(pp.main(), 2)

    def test_no_working_proxies_leaves_config_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            scripts = root / "scripts"
            stack = root / "stack"
            scripts.mkdir()
            stack.mkdir()
            cfg = stack / "config.json"
            original = json.dumps({"warp": {"enabled": True}, "proxies": ["direct"]}, indent=2)
            cfg.write_text(original, encoding="utf-8")
            proxy_file = root / "proxies.txt"
            proxy_file.write_text("http://10.0.0.1:8080\n", encoding="utf-8")
            out_file = root / "working.txt"
            fake_module = scripts / "proxy-pool.py"
            with mock.patch.object(pp, "__file__", str(fake_module)), \
                 mock.patch.object(pp, "check_proxy", return_value=(False, 0.1, "boom")), \
                 mock.patch.object(pp.sys, "argv", [
                     "proxy-pool.py", "--file", str(proxy_file),
                     "--update-config", "--output", str(out_file),
                 ]), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = pp.main()
            self.assertEqual(rc, 1)
            self.assertEqual(cfg.read_text(encoding="utf-8"), original)
            self.assertEqual(out_file.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
