#!/usr/bin/env python3
"""Regression test for the bridge-mode config-init seeding.

docker-compose.bridge.yml rebinds both listeners to 0.0.0.0 and turns
engine-managed WARP off with a chain of sed edits. The disable used to be an
unscoped `s/"enabled": true/"enabled": false/`, and sed substitutes per line:
both the warp block and the webui block carry an `"enabled": true` line, so
the dashboard was switched off too -- while the compose file publishes port
8081, rebinds `webui.listen` two lines earlier, and the README promises the
dashboard in bridge mode.

This test extracts the unconditional `sed -i` expressions from the committed
compose file and runs them against a copy of stack/config.json, so the file
that ships is the thing under test, not a paraphrase of it.

Run: python3 -m unittest discover -s tests -v
"""

import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
BRIDGE = REPO / "stack" / "docker-compose.bridge.yml"
CONFIG = REPO / "stack" / "config.json"


def seeded_config() -> dict:
    """Run the compose file's unconditional sed chain on a copy of config.json.

    Only the single-quoted `sed -i '...'` lines are collected: those are the
    ones config-init runs on every start. The conditional credential edits sit
    behind env-var guards and are covered by the specific patterns they match.
    """
    text = BRIDGE.read_text(encoding="utf-8")
    expressions = re.findall(r"sed -i '([^']+)'", text)
    if not expressions:
        raise AssertionError("no sed -i commands found in docker-compose.bridge.yml")
    with tempfile.TemporaryDirectory() as tmp:
        cfg = pathlib.Path(tmp) / "config.json"
        shutil.copy(CONFIG, cfg)
        for expression in expressions:
            subprocess.run(["sed", "-i", expression, str(cfg)], check=True)
        return json.loads(cfg.read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("sed"), "sed is not available")
class BridgeModeSeeding(unittest.TestCase):
    """The dashboard must survive the warp disable."""

    def test_warp_is_disabled_and_the_dashboard_is_not(self):
        cfg = seeded_config()
        self.assertFalse(
            cfg["warp"]["enabled"],
            "bridge mode must disable engine-managed WARP",
        )
        self.assertTrue(
            cfg["webui"]["enabled"],
            'the warp disable also flipped webui.enabled: "enabled": true '
            "appears in both blocks and sed substitutes per line, so the "
            'expression must be scoped to the warp block',
        )

    def test_both_listeners_rebind_to_wildcard_for_port_mapping(self):
        # The engine listens inside the container on 0.0.0.0 so the published
        # host-loopback ports reach it.
        cfg = seeded_config()
        self.assertEqual(cfg["listen"], "0.0.0.0:8080")
        self.assertEqual(cfg["webui"]["listen"], "0.0.0.0:8081")

    def test_the_bridge_compose_publishes_both_host_ports(self):
        # A dashboard that is seeded on but not published is the other way this
        # can rot; pin both mappings so either half going missing fails here.
        text = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('"127.0.0.1:${LISTEN_PORT:-8080}:8080"', text)
        self.assertIn('"127.0.0.1:${WEBUI_PORT:-8081}:8081"', text)


if __name__ == "__main__":
    unittest.main()
