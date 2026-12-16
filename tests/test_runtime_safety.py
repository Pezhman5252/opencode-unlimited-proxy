#!/usr/bin/env python3
"""Offline regression checks for runtime/shutdown safety and doc accuracy.

These pin the fixes that need a live stack or Docker to exercise directly:
the WARP rotator's honest failure path and current client fingerprint, the
non-destructive manager/entrypoint guidance, the supervisor's liveness check,
and the attribution/quota wording that has to stay consistent with measurements.
"""

import pathlib
import re
import subprocess
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
ROTATOR = REPO / "stack" / "warp" / "rotator.py"
MANAGER = REPO / "stack" / "warp" / "manager.py"
ENTRYPOINT = REPO / "stack" / "warp" / "entrypoint.sh"
WARP_DOCKERFILE = REPO / "stack" / "warp" / "Dockerfile"
NOTICE = REPO / "NOTICE"
GATE = REPO / "stack" / "tinyproxy" / "gate.sh"


def between(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


class RotatorSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = ROTATOR.read_text(encoding="utf-8")

    def test_health_check_uses_the_measured_client_fingerprint(self):
        self.assertIn(
            "opencode/2.5.1 ai-sdk/provider-utils/4.0.23 runtime/bun/1.3.14",
            self.text,
        )
        self.assertNotIn("opencode/1.19.0", self.text)

    def test_rotation_has_no_self_deadlock_or_fake_proxy_fallback(self):
        rotate = between(self.text, "def rotate_warp(", "def trigger_container_recycle(")
        self.assertNotIn("warp-rotator:8001", rotate)
        self.assertNotIn("127.0.0.1:8001/rotate", rotate)
        self.assertNotIn("urlopen", rotate)
        self.assertNotIn("get_next_proxy", rotate)
        self.assertNotIn("get_public_ip_via_proxy", rotate)
        self.assertIn("return False", rotate)

    def test_cleanup_keeps_registration_and_recycle_is_disabled(self):
        cleanup = between(self.text, "def _cleanup_warp(", "def main(")
        self.assertIn('"disconnect"', cleanup)
        self.assertNotIn('"delete"', cleanup)
        trigger = between(self.text, "def trigger_container_recycle(", "def handle_rate_limit(")
        self.assertNotIn("subprocess", trigger)
        self.assertNotIn("Popen", trigger)
        self.assertIn("disabled", trigger)


class ManagerRefusal(unittest.TestCase):
    def test_manager_refuses_destructive_compose_and_exits_nonzero(self):
        text = MANAGER.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?m)^\s*(?:import|from)\s+subprocess\b")
        result = subprocess.run(
            [sys.executable, str(MANAGER)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("disabled", result.stderr)
        self.assertIn("docker compose -f stack/docker-compose.yml up -d --build", result.stderr)


class EntrypointGuidance(unittest.TestCase):
    def test_refusal_points_at_generated_setup_path(self):
        text = ENTRYPOINT.read_text(encoding="utf-8")
        self.assertIn("WARP_ACCEPT_TOS=1 in stack/.env", text)
        self.assertIn("./scripts/setup.sh --accept-tos", text)
        self.assertIn('"warp": {"enabled": false}', text)
        self.assertIn("python3 stack/generate-compose.py", text)
        self.assertIn("config-init and opencode-engine services", text)
        self.assertNotIn("echo 'WARP_ACCEPT_TOS=1' > .env", text)
        self.assertNotIn("docker compose up -d", text)


class AttributionAndSupervisor(unittest.TestCase):
    def test_modified_warp_files_are_not_claimed_verbatim(self):
        notice = NOTICE.read_text(encoding="utf-8")
        self.assertIn("derived from and\nmodified for this repository", notice)
        self.assertIn("MIT License", notice)
        dockerfile = WARP_DOCKERFILE.read_text(encoding="utf-8")
        self.assertNotIn("verbatim", dockerfile)
        self.assertIn("derived from and modified versions", dockerfile)

    def test_tinyproxy_supervisor_checks_child_liveness(self):
        text = GATE.read_text(encoding="utf-8")
        self.assertIn('kill -0 "$child"', text)
        self.assertIn("CONNECT proxy exited unexpectedly -- restarting", text)
        self.assertIn("stack/dedupe/dedupe.py", text)


class QuotaDocumentation(unittest.TestCase):
    def test_docs_state_the_measured_per_egress_block_quota(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertIn("metered per egress block", " ".join(readme.split()))
        self.assertNotIn("bucketed per source address", readme)
        gates = (REPO / "docs" / "free-tier-gates.md").read_text(encoding="utf-8")
        self.assertIn("per egress block (`/64` IPv6, `/32` IPv4)", gates)
        self.assertNotIn("no — it is per source address", gates)
        contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        self.assertNotIn("quota appears to be bucketed per source address", contributing)


if __name__ == "__main__":
    unittest.main()
