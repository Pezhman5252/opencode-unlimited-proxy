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
