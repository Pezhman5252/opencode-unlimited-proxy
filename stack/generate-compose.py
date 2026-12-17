#!/usr/bin/env python3
"""Generate stack/docker-compose.yml and the proxy pool in stack/config.json.

Usage:
    python3 stack/generate-compose.py            # keep the current mode and node count
    python3 stack/generate-compose.py --nodes 4  # resize the external pool
    python3 stack/generate-compose.py --nodes 6 --base-port 18090 --node-rotation 86400

Two modes, selected by `warp.enabled` in stack/config.json:

    engine-managed (warp.enabled: true)
        The engine runs its own userspace WARP pool. Free traffic leaves through
        one egress block per exit (/64 for IPv6, /32 for IPv4), and the engine
        handles registration, cooldowns, and Retry-After. Only config-init and
        opencode-engine are emitted; the external WARP nodes, tinyproxy, and
        ofu-dedupe are not needed.

    external pool (warp.enabled: false)
        Each node is:
            alztrk-warp-<id>  Cloudflare WARP tunnel in its own network namespace
            tinyproxy-<id>    CONNECT proxy sharing that namespace, published on the host
        Plus one ofu-dedupe service that keeps the egress addresses distinct; see
        stack/dedupe/dedupe.py for why that is not automatic.

After regenerating:  docker compose -f stack/docker-compose.yml up -d --build
"""

from __future__ import annotations

import argparse
import json
import pathlib
import string

STACK = pathlib.Path(__file__).resolve().parent

# The engine implements the four free-tier gates (see docs/free-tier-gates.md).
# Pinned on purpose: upstream broke compatibility twice in one week
# (v1.3.8 session layout, v1.4.0), and `latest` is a liability for a shared repo.
# To upgrade: check https://github.com/jasonxu114514/opencode2api/releases
# 2026-12-14 (this fork): v1.4.5 -> v1.5.2 (2026-11-30), for the 2026-12 free
# roster and the v1.5.x routing/alias/proxy work. If the engine rejects
# config.json keys on first start, check its releases for renames.
ENGINE_IMAGE = "ghcr.io/jasonxu114514/opencode2api:v1.5.2"


def engine_warp_enabled(cfg: dict) -> bool:
    """True when the engine owns the WARP pool instead of the external nodes."""
    return bool(cfg.get("warp", {}).get("enabled", False))


def _config_init_guards(w) -> None:
    """Reject env values that would corrupt JSON or inject sed syntax."""
    guards = r'''        set -eu
        fail() { echo "config-init: $*" >&2; exit 1; }
        check_controls() {
          case "$$2" in
            *[[:cntrl:]]*) fail "$$1 contains a control character" ;;
          esac
        }
        check_text() {
          check_controls "$$1" "$$2"
          if printf '%s' "$$2" | grep -qF -e '"' -e '\' -e '&' -e '|'; then
            fail "$$1 contains a character config-init cannot substitute safely"
          fi
        }
        check_port() {
          case "$$2" in
            ''|*[!0-9]*|??????*) fail "$$1 must be a port number (1-65535)" ;;
          esac
          if [ "$$2" -lt 1 ] || [ "$$2" -gt 65535 ]; then fail "$$1 must be between 1 and 65535"; fi
        }
        check_pool_size() {
          case "$$1" in
            ''|*[!0-9]*|???*) fail "WARP_POOL_SIZE must be an integer between 1 and 32" ;;
          esac
          if [ "$$1" -lt 1 ] || [ "$$1" -gt 32 ]; then fail "WARP_POOL_SIZE must be between 1 and 32"; fi
        }
        normalize_server_keys() {
          RAW_KEYS="$$OPENCODE2API_SERVER_KEYS" awk '
            function bad(msg) {
              print "config-init: OPENCODE2API_SERVER_KEYS " msg > "/dev/stderr"
              exit 1
            }
            function skip_spaces(s, i, n) {
              while (i <= n && (substr(s, i, 1) == " " || substr(s, i, 1) == "\t")) {
                i++
              }
              return i
            }
            BEGIN {
              s = ENVIRON["RAW_KEYS"]
              sub(/^[ \t]+/, "", s)
              sub(/[ \t]+$/, "", s)
              n = length(s)
              if (n == 0) bad("must not be empty")
              if (substr(s, 1, 1) != "[") {
                if (index(s, "\"") || index(s, "\\") || index(s, "&") || index(s, "|")) {
                  bad("contains a character config-init cannot substitute safely")
                }
                printf "[\"%s\"]\n", s
                exit 0
              }
              out = ""
              count = 0
              i = skip_spaces(s, 2, n)
              if (i > n) bad("JSON array syntax error: missing closing ]")
              if (substr(s, i, 1) == "]") bad("must contain at least one key")
              while (1) {
                if (i > n) bad("JSON array syntax error: missing closing ]")
                if (substr(s, i, 1) != "\"") bad("JSON array entries must be double-quoted strings")
                i++
                val = ""
                closed = 0
                while (i <= n) {
                  c = substr(s, i, 1)
                  if (c == "\"") {
                    closed = 1
                    i++
                    break
                  }
                  if (c == "\\") bad("backslash escapes are not supported")
                  if (c == "&" || c == "|") bad("contains a character config-init cannot substitute safely")
                  val = val c
                  i++
                }
                if (!closed) bad("JSON array string is not closed")
                if (length(val) == 0) bad("contains an empty key")
                count++
                if (count > 1) out = out ","
                out = out "\"" val "\""
                i = skip_spaces(s, i, n)
                if (i > n) bad("JSON array syntax error: missing closing ]")
                c = substr(s, i, 1)
                if (c == ",") {
                  i = skip_spaces(s, i + 1, n)
                  if (i > n || substr(s, i, 1) != "\"") bad("JSON array syntax error: expected a quoted key after comma")
                  continue
                }
                if (c == "]") {
                  i = skip_spaces(s, i + 1, n)
                  if (i <= n) bad("JSON array syntax error: trailing characters after ]")
                  break
                }
                bad("JSON array syntax error: expected comma or closing ]")
              }
              printf "[%s]\n", out
            }
          '
        }'''
    for line in guards.splitlines():
        w(line)


def _config_init_server_keys(w) -> None:
    """Apply OPENCODE2API_SERVER_KEYS as a scalar key or a JSON array."""
    lines = r'''        if [ -n "$$OPENCODE2API_SERVER_KEYS" ]; then
          check_controls OPENCODE2API_SERVER_KEYS "$$OPENCODE2API_SERVER_KEYS"
          normalized_keys="$$(normalize_server_keys)" || exit 1
          NORMALIZED_KEYS="$$normalized_keys" awk '
            BEGIN { keys = ENVIRON["NORMALIZED_KEYS"]; text = "" }
            { text = text $$0 "\n" }
            END {
              if (!match(text, /"server_keys"[[:space:]]*:/)) exit 2
              pos = RSTART + RLENGTH
              n = length(text)
              while (pos <= n && substr(text, pos, 1) ~ /[[:space:]]/) pos++
              if (substr(text, pos, 1) != "[") {
                print "config-init: server_keys in config.json must be an array" > "/dev/stderr"
                exit 1
              }
              depth = 0
              in_string = 0
              escaped = 0
              end = pos
              while (end <= n) {
                c = substr(text, end, 1)
                if (in_string) {
                  if (escaped) {
                    escaped = 0
                  } else if (c == "\\") {
                    escaped = 1
                  } else if (c == "\"") {
                    in_string = 0
                  }
                } else if (c == "\"") {
                  in_string = 1
                } else if (c == "[") {
                  depth++
                } else if (c == "]") {
                  depth--
                  if (depth == 0) break
                }
                end++
              }
              if (end > n || depth != 0) {
                print "config-init: could not parse server_keys array in config.json" > "/dev/stderr"
                exit 1
              }
              printf "%s", substr(text, 1, pos - 1) keys substr(text, end + 1)
            }
          ' /tmp/config.json > /tmp/config.json.tmp || fail "could not locate server_keys in config.json"
          mv /tmp/config.json.tmp /tmp/config.json
        fi'''
    for line in lines.splitlines():
        w(line)


def _config_init_proxyfile(w) -> None:
    """Copy the optional stack/proxies.txt (or configured relative path) into the volume."""
    lines = r'''        proxyfile="$$(sed -n 's/.*"proxyfile"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' /seed.json | head -n 1)"
        if [ -n "$$proxyfile" ]; then
          case "$$proxyfile" in
            /*|*..*|config.json|*/config.json|.env*|*/.env*)
              fail "proxyfile must be a relative path under stack/ other than config.json or .env files" ;;
            *[!A-Za-z0-9._/-]*)
              fail "proxyfile may contain only letters, digits, '.', '_', '-', and '/'" ;;
          esac
          if [ -L "/host-stack/$$proxyfile" ] || [ ! -f "/host-stack/$$proxyfile" ]; then
            fail "proxyfile stack/$$proxyfile was not found or is not a regular file; create it before starting config-init"
          fi
          mkdir -p "$$(dirname "/vol/$$proxyfile")"
          install -o 1000 -g 1000 -m 0644 "/host-stack/$$proxyfile" "/vol/$$proxyfile"
        fi'''
    for line in lines.splitlines():
        w(line)


def compose(n_nodes: int, base_port: int, node_rotation: int, engine_warp: bool = False) -> str:
    if engine_warp:
        return compose_engine_warp()
    ids = list(string.ascii_lowercase)[:n_nodes]
    ports = {i: base_port + n for n, i in enumerate(ids)}

    out: list[str] = []
    w = out.append

    w("# GENERATED BY stack/generate-compose.py - do not edit by hand.")
    w("# Each node = one WARP network namespace + one CONNECT proxy on its own port.")
    w("")
    w("x-warp: &warp")
    w("  build:")
    w("    context: ./warp")
    w("    dockerfile: Dockerfile")
    w("  image: ofu-warp-rotator:local")
    w("  pull_policy: never")
    w("  privileged: true")
    w("  cap_add:")
    w("    - NET_ADMIN")
    w("  devices:")
    w("    - /dev/net/tun:/dev/net/tun")
    w("  restart: unless-stopped")
    w("  healthcheck:")
    w('    test: ["CMD", "curl", "-sf", "http://localhost:8001/health"]')
    w("    interval: 30s")
    w("    timeout: 5s")
    w("    retries: 3")
    w("    start_period: 90s")
    w("")
    w("x-tinyproxy: &tinyproxy")
    w("  build:")
    w("    context: ./tinyproxy")
    w("  image: ofu-tinyproxy:local")
    w("  pull_policy: never")
    w("  restart: unless-stopped")
    w("  healthcheck:")
    w('    test: ["CMD-SHELL", "http_proxy=http://127.0.0.1:8888 wget -q -O /dev/null -T 3 http://cp.cloudflare.com/generate_204 || exit 1"]')
    w("    interval: 15s")
    w("    timeout: 5s")
    w("    retries: 3")
    w("    start_period: 15s")
    w("")
    w("services:")
    w("  # Seeds the engine's config into its named volume (bind-mounting that")
    w("  # path breaks startup, so it is copied instead).")
    w("  config-init:")
    w("    image: docker.io/library/busybox:1.36")
    w("    security_opt:")
    w("      - label:disable")
    w("    environment:")
    w("      - OPENCODE2API_SERVER_KEYS=${OPENCODE2API_SERVER_KEYS:-}")
    w("      - WEBUI_USERNAME=${WEBUI_USERNAME:-}")
    w("      - WEBUI_PASSWORD=${WEBUI_PASSWORD:-}")
    w("      - LISTEN_PORT=${LISTEN_PORT:-}")
    w("      - WEBUI_PORT=${WEBUI_PORT:-}")
    w("    command:")
    w("      - sh")
    w("      - -c")
    w("      - |")
    _config_init_guards(w)
    w("        cp /seed.json /tmp/config.json")
    _config_init_server_keys(w)
    w('        if [ -n "$$WEBUI_USERNAME" ]; then')
    w('          check_text WEBUI_USERNAME "$$WEBUI_USERNAME"')
    w('          sed -i "s|\\"username\\": \\"admin\\"|\\"username\\": \\"$$WEBUI_USERNAME\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$WEBUI_PASSWORD" ]; then')
    w('          check_text WEBUI_PASSWORD "$$WEBUI_PASSWORD"')
    w('          sed -i "s|\\"password\\": \\"changeme-changeme\\"|\\"password\\": \\"$$WEBUI_PASSWORD\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$LISTEN_PORT" ]; then')
    w('          check_port LISTEN_PORT "$$LISTEN_PORT"')
    w('          sed -i "s|\\"127.0.0.1:8080\\"|\\"127.0.0.1:$$LISTEN_PORT\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$WEBUI_PORT" ]; then')
    w('          check_port WEBUI_PORT "$$WEBUI_PORT"')
    w('          sed -i "s|\\"127.0.0.1:8081\\"|\\"127.0.0.1:$$WEBUI_PORT\\"|" /tmp/config.json')
    w("        fi")
    _config_init_proxyfile(w)
    w("        install -o 1000 -g 1000 -m 0644 /tmp/config.json /vol/config.json")
    w("    volumes:")
    w("      - ./config.json:/seed.json:ro")
    w("      - ./:/host-stack:ro   # optional stack/proxies.txt for proxyfile")
    w("      - ofu-engine:/vol")
    w('    restart: "no"')
    w("")

    for n, node in enumerate(ids):
        # Stagger the nodes' own rotation so the pool never rotates in lockstep.
        # The interval is deliberately long: the dedupe service owns rotation in
        # a de-duplicated pool. Leaving it short makes the nodes undo the
        # arbiter's work every couple of minutes, and churn buys nothing when
        # WARP only offers a handful of addresses per region anyway.
        rot = node_rotation + n * 25
        w(f"  alztrk-warp-{node}:")
        w("    <<: *warp")
        w(f"    container_name: ofu-warp-{node}")
        w("    environment:")
        w("      - CORS_ALLOW_ORIGINS=*")
        w(f"      - WARP_ROTATION_INTERVAL={rot}")
        # Cloudflare's terms must be accepted explicitly, never silently.
        w("      - WARP_ACCEPT_TOS=${WARP_ACCEPT_TOS:-0}")
        w("    ports:")
        w(f'      - "{ports[node]}:8888"')
        w("    volumes:")
        w(f"      - ofu-warp-{node}:/app/data")
        w("")
        w(f"  tinyproxy-{node}:")
        w("    <<: *tinyproxy")
        w(f"    container_name: ofu-proxy-{node}")
        w(f"    network_mode: service:alztrk-warp-{node}")
        w("    depends_on:")
        w(f"      alztrk-warp-{node}:")
        w("        condition: service_healthy")
        w("    environment:")
        w("      # Names this node's drain marker, /markers/<NODE_ID>.")
        w(f"      - NODE_ID={node}")
        w("    volumes:")
        w("      - ofu-dedupe:/markers")
        w("")

    w("  # Keeps egress addresses distinct across the pool. WARP draws from a")
    w("  # small per-region pool, so nodes collide by default; this one polls")
    w("  # every node, re-rolls the collisions, and drains nodes that cannot be")
    w("  # given their own address. Best effort: if it dies, the pool still runs.")
    w("  ofu-dedupe:")
    w("    build:")
    w("      context: ./dedupe")
    w("    image: ofu-dedupe:local")
    w("    pull_policy: never")
    w("    container_name: ofu-dedupe")
    w("    command:")
    w('      - "--interval=${DEDUPE_INTERVAL:-30}"')
    w("    environment:")
    w(f"      - POOL_NODES={','.join(f'alztrk-warp-{n}' for n in ids)}")
    w("    volumes:")
    w("      - ofu-dedupe:/markers")
    w("    restart: unless-stopped")
    w("    depends_on:")
    w("      alztrk-warp-a:")
    w("        condition: service_healthy")
    w("    healthcheck:")
    w('      test: ["CMD", "python3", "-c", "import sys; sys.exit(0 if \'dedupe\' in open(\'/proc/1/cmdline\').read() else 1)"]')
    w("      interval: 30s")
    w("      timeout: 5s")
    w("      retries: 3")
    w("      start_period: 30s")
    w("")

    w("  opencode-engine:")
    w(f"    image: {ENGINE_IMAGE}")
    w("    container_name: ofu-engine")
    w("    network_mode: host   # so 127.0.0.1:<proxy port> resolves the pool")
    w("    volumes:")
    w("      - ofu-engine:/var/lib/opencode2api")
    w("    restart: unless-stopped")
    w("    depends_on:")
    w("      config-init:")
    w("        condition: service_completed_successfully")
    if ids:
        w(f"      tinyproxy-{ids[0]}:")
        w("        condition: service_healthy")
    w("")
    w("volumes:")
    w("  ofu-engine:")
    w("  ofu-dedupe:      # per-node drain markers, shared with the proxies")
    for node in ids:
        w(f"  ofu-warp-{node}:")
    return "\n".join(out) + "\n"


def compose_engine_warp() -> str:
    """The engine-managed WARP pool: no external namespaces, proxies, or dedupe.

    The engine (v1.4.4+) registers its own WARP exits and keys them by egress
    block. With `warp.stack: ipv6` and a routed `warp.source_ipv6` prefix, each
    exit binds its own outer source address and gets a distinct /64, which is
    the unit the free-tier quota is counted in. That makes the external pool
    redundant, and removes the privileged containers and TUN devices it needed.
    """
    out: list[str] = []
    w = out.append

    w("# GENERATED BY stack/generate-compose.py - do not edit by hand.")
    w("# Free-model traffic leaves through the engine's built-in WARP pool.")
    w("# No external WARP namespaces, tinyproxy nodes, or dedupe service.")
    w("")
    w("services:")
    w("  # Seeds the engine's config into its named volume (bind-mounting that")
    w("  # path breaks startup, so it is copied instead).")
    w("  config-init:")
    w("    image: docker.io/library/busybox:1.36")
    w("    security_opt:")
    w("      - label:disable")
    w("    environment:")
    w("      - WARP_ACCEPT_TOS=${WARP_ACCEPT_TOS:-0}")
    w("      - WARP_SOURCE_IPV6=${WARP_SOURCE_IPV6:-}")
    w("      - OPENCODE2API_SERVER_KEYS=${OPENCODE2API_SERVER_KEYS:-}")
    w("      - WEBUI_USERNAME=${WEBUI_USERNAME:-}")
    w("      - WEBUI_PASSWORD=${WEBUI_PASSWORD:-}")
    w("      - LISTEN_PORT=${LISTEN_PORT:-}")
    w("      - WEBUI_PORT=${WEBUI_PORT:-}")
    w("      - WARP_POOL_SIZE=${WARP_POOL_SIZE:-}")
    w("    command:")
    w("      - sh")
    w("      - -c")
    w("      - |")
    _config_init_guards(w)
    w('        if [ "$$WARP_ACCEPT_TOS" != "1" ]; then')
    w("          echo 'Cloudflare WARP terms were not accepted.' >&2")
    w("          echo 'Read https://www.cloudflare.com/application/terms/ and set WARP_ACCEPT_TOS=1 in stack/.env.' >&2")
    w("          exit 1")
    w("        fi")
    w('        if [ -n "$$WARP_SOURCE_IPV6" ]; then')
    w("          case \"$$WARP_SOURCE_IPV6\" in")
    w("            *[!0-9A-Fa-f:/]*) fail \"WARP_SOURCE_IPV6 must be an IPv6 prefix such as 2001:db8::/64\" ;;")
    w("          esac")
    w('          sed "s|\\"source_ipv6\\": \\"\\"|\\"source_ipv6\\": \\"$$WARP_SOURCE_IPV6\\"|" /seed.json > /tmp/config.json')
    w("        else")
    w("          cp /seed.json /tmp/config.json")
    w("        fi")
    _config_init_server_keys(w)
    w('        if [ -n "$$WEBUI_USERNAME" ]; then')
    w('          check_text WEBUI_USERNAME "$$WEBUI_USERNAME"')
    w('          sed -i "s|\\"username\\": \\"admin\\"|\\"username\\": \\"$$WEBUI_USERNAME\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$WEBUI_PASSWORD" ]; then')
    w('          check_text WEBUI_PASSWORD "$$WEBUI_PASSWORD"')
    w('          sed -i "s|\\"password\\": \\"changeme-changeme\\"|\\"password\\": \\"$$WEBUI_PASSWORD\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$LISTEN_PORT" ]; then')
    w('          check_port LISTEN_PORT "$$LISTEN_PORT"')
    w('          sed -i "s|\\"127.0.0.1:8080\\"|\\"127.0.0.1:$$LISTEN_PORT\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$WEBUI_PORT" ]; then')
    w('          check_port WEBUI_PORT "$$WEBUI_PORT"')
    w('          sed -i "s|\\"127.0.0.1:8081\\"|\\"127.0.0.1:$$WEBUI_PORT\\"|" /tmp/config.json')
    w("        fi")
    w('        if [ -n "$$WARP_POOL_SIZE" ]; then')
    w('          check_pool_size "$$WARP_POOL_SIZE"')
    w('          sed -i "s|\\"pool_size\\": 4|\\"pool_size\\": $$WARP_POOL_SIZE|" /tmp/config.json')
    w("        fi")
    _config_init_proxyfile(w)
    w("        install -o 1000 -g 1000 -m 0644 /tmp/config.json /vol/config.json")
    w("    volumes:")
    w("      - ./config.json:/seed.json:ro")
    w("      - ./:/host-stack:ro   # optional stack/proxies.txt for proxyfile")
    w("      - ofu-engine:/vol")
    w('    restart: "no"')
    w("")
    w("  opencode-engine:")
    w(f"    image: {ENGINE_IMAGE}")
    w("    container_name: ofu-engine")
    w("    network_mode: host   # built-in WARP needs outbound UDP and source-address binding")
    w("    volumes:")
    w("      - ofu-engine:/var/lib/opencode2api")
    w("    restart: unless-stopped")
    w("    depends_on:")
    w("      config-init:")
    w("        condition: service_completed_successfully")
    w("")
    w("volumes:")
    w("  ofu-engine:")
    return "\n".join(out) + "\n"


def proxies(base_port: int, n_nodes: int) -> list[str]:
    return [f"http://127.0.0.1:{base_port + n}" for n in range(n_nodes)]


def resolve_base_port(explicit: int | None, current: list[str], n_nodes: int | None = None) -> int:
    """The port the first proxy node listens on.

    An explicit --base-port always wins, including when config.json has no
    proxies yet. (The previous single-expression version read as
    `explicit or parsed if current else 18090`, because the conditional binds
    looser than `or` -- which silently dropped --base-port on a pool-less
    config instead of honouring it.) Overflow uses the node count being
    generated (``--nodes``), not the old pool size. Non-loopback entries such
    as ``direct`` are ignored when inferring the previous base port.
    """
    node_count = n_nodes if n_nodes is not None else resolve_node_count(None, current)
    if explicit is not None:
        if explicit < 1 or explicit > 65535:
            raise ValueError(f"--base-port must be between 1 and 65535, got {explicit}")
        if explicit + node_count - 1 > 65535:
            raise ValueError(f"--base-port {explicit} overflows the port range for this pool size")
        return explicit
    for entry in current:
        if not isinstance(entry, str) or "://" not in entry:
            continue
        hostport = entry.split("://", 1)[1].split("/", 1)[0]
        if ":" not in hostport:
            continue
        host, port = hostport.rsplit(":", 1)
        if host in ("127.0.0.1", "localhost", "[::1]") and port.isdigit():
            return int(port)
    return 18090


def resolve_node_count(explicit: int | None, current: list[str]) -> int:
    """Keep the existing pool size unless told otherwise."""
    if explicit is not None:
        if explicit < 1:
            raise ValueError(f"--nodes must be at least 1, got {explicit}")
        if explicit > len(string.ascii_lowercase):
            raise ValueError(
                f"--nodes {explicit} exceeds the {len(string.ascii_lowercase)} ids this "
                f"generator can name (a-z); a larger pool needs the id scheme extended"
            )
        return explicit
    return len(current) or 3


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes", type=int, default=None)
    ap.add_argument("--base-port", type=int, default=None)
    ap.add_argument(
        "--node-rotation",
        type=int,
        default=86400,
        help=(
            "seconds between a node's own rotations (default: 86400). The dedupe "
            "service rotates on collision, so this only needs to be short enough "
            "to escape an address that stops working on its own."
        ),
    )
    args = ap.parse_args()

    cfg_path = STACK / "config.json"
    cfg = json.loads(cfg_path.read_text())
    current = cfg.get("proxies", [])

    if engine_warp_enabled(cfg):
        if args.nodes is not None or args.base_port is not None:
            raise SystemExit(
                "--nodes and --base-port only apply to the external WARP pool; "
                "set warp.enabled to false in stack/config.json to use it"
            )
        compose_path = STACK / "docker-compose.yml"
        compose_path.write_text(compose_engine_warp(), encoding="utf-8", newline="\n")
        # Engine-managed WARP routes free-model traffic itself; proxies and
        # proxyfile may still be configured for metadata or opt-in fallback,
        # so this mode must not silently discard them.
        print("docker-compose.yml: engine-managed WARP pool, no external nodes")
        if cfg.get("proxies") or cfg.get("proxyfile"):
            print("config.json: existing proxies/proxyfile preserved")
        return

    n_nodes = resolve_node_count(args.nodes, current)
    base_port = resolve_base_port(args.base_port, current, n_nodes=n_nodes)

    compose_path = STACK / "docker-compose.yml"
    compose_path.write_text(compose(n_nodes, base_port, args.node_rotation), encoding="utf-8", newline="\n")

    cfg["proxies"] = proxies(base_port, n_nodes)
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(f"docker-compose.yml: {n_nodes} nodes on ports {base_port}-{base_port + n_nodes - 1}")
    print(f"config.json proxies: {cfg['proxies']}")


if __name__ == "__main__":
    main()
