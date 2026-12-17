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

import importlib.util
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

_gen_spec = importlib.util.spec_from_file_location(
    "generate_compose_for_bridge_test", REPO / "stack" / "generate-compose.py"
)
gc = importlib.util.module_from_spec(_gen_spec)
_gen_spec.loader.exec_module(gc)


def seeded_config() -> dict:
    """Run the compose file's unconditional sed chain on a copy of config.json.

    Only the single-quoted `sed -i '...'` lines are collected: those are the
    ones config-init runs on every start. The conditional credential edits sit
    behind env-var guards and are covered by the specific patterns they match.

    Each expression is fed through sed's stdin/stdout rather than `sed -i`:
    the in-place form renames a temp file beside the target, which fails with
    EXDEV ("Invalid cross-device link") on Windows when the temp directory and
    the working directory live on different drives.
    """
    text = BRIDGE.read_text(encoding="utf-8")
    expressions = re.findall(r"sed -i '([^']+)'", text)
    if not expressions:
        raise AssertionError("no sed -i commands found in docker-compose.bridge.yml")
    with tempfile.TemporaryDirectory() as tmp:
        cfg = pathlib.Path(tmp) / "config.json"
        shutil.copy(CONFIG, cfg)
        # Pass sed's program through a file: on Windows, embedded double
        # quotes in a command-line argument are mangled by the MSYS argv
        # conversion. A script file is equivalent and portable.
        script = pathlib.Path(tmp) / "edits.sed"
        script.write_text("\n".join(expressions) + "\n", encoding="utf-8")
        result = subprocess.run(
            ["sed", "-f", str(script)],
            input=cfg.read_bytes(),
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout.decode("utf-8"))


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

    def test_engine_image_is_pinned_to_the_generator_image(self):
        text = BRIDGE.read_text(encoding="utf-8")
        self.assertIn(f"image: {gc.ENGINE_IMAGE}", text)

    def test_bridge_config_init_validates_env_values_before_sed(self):
        text = BRIDGE.read_text(encoding="utf-8")
        for marker in (
            "check_controls OPENCODE2API_SERVER_KEYS",
            "normalize_server_keys",
            "check_text WEBUI_USERNAME",
            "check_text WEBUI_PASSWORD",
            "*[[:cntrl:]]*",
            "proxyfile=",
            "./:/host-stack:ro",
        ):
            self.assertIn(marker, text)

    def test_bridge_and_generator_share_config_init_helpers(self):
        text = BRIDGE.read_text(encoding="utf-8")
        generated = [
            ("default", gc.compose(3, 18090, 86400)),
            ("engine-warp", gc.compose_engine_warp()),
        ]
        for name, fn in (
            ("guards", gc._config_init_guards),
            ("server-keys", gc._config_init_server_keys),
            ("proxyfile", gc._config_init_proxyfile),
        ):
            lines: list[str] = []
            fn(lines.append)
            snippet = "\n".join(lines)
            self.assertIn(snippet, text, f"bridge compose drifted from generator {name}")
            for mode, compose in generated:
                self.assertIn(snippet, compose, f"{mode} compose missing generator {name}")


if __name__ == "__main__":
    unittest.main()
