#!/usr/bin/env bash
# Smoke test for the opencode-unlimited-proxy stack.
#
#   ./scripts/smoke.sh [base_url] [api_key] [model]
#
# Defaults come from stack/.env when present (OPENCODE2API_SERVER_KEYS,
# LISTEN_PORT, WEBUI_PORT), falling back to stack/config.json's local dev
# defaults. Positional arguments override the base URL, API key, and model.
# Exits non-zero on the first failure, so it can be used in CI or after an upgrade.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/../stack/.env"
CONFIG_FILE="$SCRIPT_DIR/../stack/config.json"

# Read a single KEY=VALUE from stack/.env without sourcing it: sourcing would
# execute arbitrary shell text and could print or export secrets. Only the
# keys this script needs are ever read, and the API key is never printed.
read_env_value() {
  local key="$1"
  [ -f "$ENV_FILE" ] || return 1
  awk -v key="$key" '
    { sub(/\r$/, "") }
    index($0, key "=") == 1 {
      val = substr($0, length(key) + 2)
      sub(/^[ \t]+/, "", val)
      sub(/[ \t]+$/, "", val)
      print val
      found = 1
      exit
    }
    END { if (!found) exit 1 }
  ' "$ENV_FILE"
}

strip_shell_quotes() {
  local value="$1"
  case "$value" in
    '"'*'"') value="${value:1:${#value}-2}" ;;
    "'"*"'") value="${value:1:${#value}-2}" ;;
  esac
  printf '%s' "$value"
}

valid_port() {
  local value="$1"
  case "$value" in
    ''|*[!0-9]*) return 1 ;;
  esac
  [ "${#value}" -le 5 ] || return 1
  (( 10#$value >= 1 && 10#$value <= 65535 ))
}

ENV_API_KEY="$(strip_shell_quotes "$(read_env_value OPENCODE2API_SERVER_KEYS || true)")"
case "$ENV_API_KEY" in
  \[*)
    # config-init accepts either one key or a JSON array in
    # OPENCODE2API_SERVER_KEYS; use the first entry for the smoke request.
    ENV_API_KEY="$(printf '%s' "$ENV_API_KEY" | grep -oE '"[^"]*"' | head -n 1 | tr -d '"')"
    ;;
esac
ENV_LISTEN_PORT="$(strip_shell_quotes "$(read_env_value LISTEN_PORT || true)")"
if ! valid_port "$ENV_LISTEN_PORT"; then ENV_LISTEN_PORT=8080; fi
ENV_WEBUI_PORT="$(strip_shell_quotes "$(read_env_value WEBUI_PORT || true)")"
if ! valid_port "$ENV_WEBUI_PORT"; then ENV_WEBUI_PORT=8081; fi

BASE_URL="${1:-http://127.0.0.1:$ENV_LISTEN_PORT}"
API_KEY="${2:-${ENV_API_KEY:-local-test-key}}"
MODEL="${3:-deepseek-v4.1-flash-free}"
WEBUI="${WEBUI:-http://127.0.0.1:$ENV_WEBUI_PORT}"

fail=0
step() { printf '\n\033[1m==> %s\033[0m\n' "$1"; }
check() { if [ "$1" -eq 0 ]; then echo "PASS: $2"; else echo "FAIL: $2"; fail=1; fi; }

# Windows Git Bash often only ships `python`, not `python3`. Probe both and
# remember which one answered; an empty PY means no Python at all, and the
# JSON-parsing steps below degrade to grep/sed fallbacks instead of grading
# every check as a failure.
PY="$(command -v python3 2>/dev/null || command -v python 2>/dev/null || true)"
py() {
  if [ -n "$PY" ]; then "$PY" "$@"; else return 127; fi
}
if [ -z "$PY" ]; then
  echo "  note: python3/python not found -- using shell fallbacks for JSON responses"
fi

# Record a test result in `rc` rather than relying on the status of the `[ ... ]`
# line that produced it. A bare `check $?` after a condition reads fine but is
# only correct while nothing sits between the two; one added line and the check
# silently grades the wrong thing.

step "1/6  engine reachable on $BASE_URL"
code=$(curl -s -o /dev/null -w '%{http_code}' -m 10 "$BASE_URL/health" 2>/dev/null)
rc=1
if [ "$code" = "200" ] || [ "$code" = "404" ]; then rc=0; fi
check $rc "engine answers on /health or / (got $code)"

step "2/6  model catalogue"
models=$(curl -s -m 15 "$BASE_URL/v1/models" -H "Authorization: Bearer $API_KEY")
count=$(printf '%s' "$models" | py -c 'import json,sys
try:
    print(len(json.load(sys.stdin).get("data", [])))
except Exception:
    print(0)' 2>/dev/null)
if [ -z "$PY" ] || [ -z "${count:-}" ]; then
  # No Python on the host: count the "id" keys instead, one per model object.
  count=$(printf '%s' "$models" | grep -o '"id"' | wc -l | tr -d ' ')
fi
rc=1
if [ "${count:-0}" -gt 0 ]; then rc=0; fi
check $rc "v1/models returned $count models"

step "3/6  egress pool"
QUOTA_EXHAUSTED=0

detect_mode() {
  local mode=""
  if [ -n "$PY" ]; then
    mode=$(py -c 'import json,sys
try:
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    print("warp" if cfg.get("warp", {}).get("enabled") else "external")
except Exception:
    pass' "$CONFIG_FILE" 2>/dev/null) || mode=""
  fi
  if [ -z "$mode" ]; then
    if [ -f "$CONFIG_FILE" ] && tr -d '\r\n' < "$CONFIG_FILE" \
        | grep -oE '"warp"[[:space:]]*:[[:space:]]*\{[^}]*\}' \
        | grep -qE '"enabled"[[:space:]]*:[[:space:]]*true'; then
      mode=warp
    else
      mode=external
    fi
  fi
  printf '%s' "$mode"
}

warp_field() {
  local health="$1" key="$2" value=""
  if [ -n "$PY" ]; then
    value=$(printf '%s' "$health" | py -c 'import json,sys
try:
    value = json.load(sys.stdin).get("warp", {}).get(sys.argv[1], "")
except Exception:
    value = ""
if isinstance(value, str):
    print(value)
elif isinstance(value, (int, float)) and not isinstance(value, bool):
    print(value)' "$key" 2>/dev/null) || value=""
  fi
  if [ -z "$value" ]; then
    value=$(printf '%s' "$health" | tr -d '\r\n' \
      | grep -oE '"warp"[[:space:]]*:[[:space:]]*\{[^}]*\}' \
      | grep -oE "\"$key\"[[:space:]]*:[[:space:]]*(\"[^\"]*\"|[0-9]+)" \
      | head -n 1 \
      | sed -E 's/^[^:]*:[[:space:]]*//; s/^"//; s/"$//' || true)
  fi
  printf '%s' "$value"
}

MODE="$(detect_mode)"

if [ "$MODE" = "warp" ]; then
  # The engine owns registration and rotation. Ready means at least one
  # active exit; cooling and standby are normal states, not faults.
  health=$(curl -s -m 10 "$BASE_URL/healthz")
  status="$(warp_field "$health" status)"
  active="$(warp_field "$health" active)"
  cooling="$(warp_field "$health" cooling)"
  echo "  warp.status=${status:-unknown} active=${active:-0}"
  if [ "$status" = "ready" ] && [ "${active:-0}" -ge 1 ]; then
    check 0 "engine-managed WARP pool has an active exit"
  elif [ "${active:-0}" -eq 0 ] && [ "${cooling:-0}" -gt 0 ]; then
    QUOTA_EXHAUSTED=1
    echo "SKIP: every WARP exit is cooling down (upstream daily quota). Retry after 00:00 UTC."
  elif [ -z "$status" ]; then
    # Bridge-mode stacks (Windows/macOS) seed config.json with warp.enabled:false,
    # so the running engine reports no WARP state at all. That is by design there,
    # not a fault -- grading it as a failure would make every bridge install red.
    echo "SKIP: engine reports no WARP state (bridge mode or WARP disabled) -- egress checks need a WARP-mode stack"
  else
    check 1 "engine-managed WARP pool has an active exit (status=${status:-unknown})"
  fi
else
# Proxy ports are read from the engine config so this stays correct after a
# resize, paired with their node id so a drained node can be told apart from a
# broken one. Only the generated local pool (http://127.0.0.1:<port>) is probed
# here: a remote or SOCKS proxy needs its own scheme/credentials and is not a
# node this script can judge. `while read` keeps this working on Bash 3.2 too.
cfg_rows=()
while IFS= read -r row; do
  [ -n "$row" ] && cfg_rows+=("$row")
done < <(
  if [ -n "$PY" ]; then
    py -c 'import json,sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
proxies = cfg.get("proxies", [])
for n, proxy in enumerate(proxies):
    proxy = str(proxy)
    if not proxy.startswith("http://127.0.0.1:"):
        continue  # direct, remote, and SOCKS entries are not local nodes
    port = proxy.rsplit(":", 1)[1].rstrip("/")
    if port.isdigit():
        print(chr(ord("a") + n), port)' "$CONFIG_FILE" 2>/dev/null
  elif [ -f "$CONFIG_FILE" ]; then
    ids=abcdefghijklmnopqrstuvwxyz
    idx=0
    while IFS= read -r proxy; do
      port="${proxy%\"}"
      port="${port##*:}"
      if valid_port "$port"; then
        id="${ids:$idx:1}"
        printf '%s %s\n' "$id" "$port"
        idx=$((idx + 1))
      fi
    done < <(grep -oE '"http://127\.0\.0\.1:[0-9]+"' "$CONFIG_FILE" 2>/dev/null || true)
  fi
)

# Every configured local proxy must show up. A short read used to grade a
# six-node pool as 1/1 and report success, which is worse than failing outright.
expected=$(grep -o '"http://127.0.0.1:[0-9]*"' "$CONFIG_FILE" 2>/dev/null | wc -l | tr -d ' ')
ports=""
if [ "${#cfg_rows[@]}" -eq 0 ] && [ "$expected" -eq 0 ]; then
  # proxies: ["direct"], a remote proxy, or a SOCKS proxy -- none of these is a
  # local pool to probe, so this is a SKIP rather than a misread config.
  echo "SKIP: no local loopback proxy pool configured -- per-node egress probes skipped"
elif [ "${#cfg_rows[@]}" -ne "$expected" ]; then
  echo "FAIL: read ${#cfg_rows[@]} of $expected proxy entries from stack/config.json"
  fail=1
else
  for row in "${cfg_rows[@]}"; do ports="$ports ${row#* }"; done
fi

# A drained node's proxy is *supposed* to stop listening: ofu-dedupe drains the
# surplus when this colo's address pool cannot give everyone a distinct one.
# Grading it as unreachable would turn a working self-healing pool into a red
# smoke test, so drained and broken are counted separately.
is_drained() {
  command -v docker >/dev/null 2>&1 || return 1
  docker exec ofu-dedupe test -f "/markers/$1" >/dev/null 2>&1
}

if [ -n "$ports" ]; then
  ok=0; total=0; drained=0
  for row in "${cfg_rows[@]}"; do
    id=${row%% *}; port=${row##* }
    total=$((total + 1))
    ip=$(curl -s -m 20 -x "http://127.0.0.1:$port" https://api.ipify.org 2>/dev/null)
    if grep -qE '^[0-9a-fA-F:.]+$' <<< "$ip"; then
      ok=$((ok + 1)); echo "  $id :$port -> $ip"
    elif is_drained "$id"; then
      drained=$((drained + 1)); echo "  $id :$port -> drained by ofu-dedupe (expected)"
    else
      echo "  $id :$port -> UNREACHABLE and not drained"
    fi
  done
  serving=$((total - drained))
  echo "  $ok/$serving serving ($drained drained, $total configured)"
  rc=1
  if [ "$ok" -eq "$serving" ]; then rc=0; fi
  check $rc "every serving node answers ($ok/$serving)"

  # Distinctness is the whole point of the pool: quota is metered per egress
  # block (`/64` IPv6, `/32` IPv4), so two nodes sharing an address are one
  # bucket, not two. This is the check that would have caught the "5 of 6 nodes
  # on one address" bug.
  distinct=$(for port in $ports; do
               curl -s -m 20 -x "http://127.0.0.1:$port" https://api.ipify.org 2>/dev/null
               echo
             done | grep -E '^[0-9a-fA-F:.]+$' | sort -u | wc -l | tr -d ' ')
  echo "  $distinct distinct egress addresses across $ok serving nodes"
  rc=1
  # Distinctness is a statement about the nodes that are actually serving, not
  # about how many were configured. A drained node holds no address by design:
  # ofu-dedupe drained it precisely because the colo's pool could not give it a
  # distinct one. Grading the pool against `total` therefore fails every install
  # where the arbiter did its job -- a correctly drained six-node pool with four
  # distinct addresses could never satisfy a threshold of `total - 1`.
  if [ "$ok" -gt 0 ] && [ "$distinct" -ge "$ok" ]; then rc=0; fi
  check $rc "pool is de-duplicated ($distinct/$ok serving distinct, $drained drained, $total configured)"
fi
fi

# A single free-tier completion. Retries once: when the engine is shared with
# other clients, a single request can lose the race and hit a 60s timeout.
# Two consecutive failures is the real signal.
ask_chat() { # $1 = extra json fragment (e.g. '"stream":false,')
  local extra="$1"
  for attempt in 1 2; do
    body=$(curl -s -m 150 -X POST "$BASE_URL/v1/chat/completions" \
      -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' \
      -d "{\"model\":\"$MODEL\",${extra}\"messages\":[{\"role\":\"user\",\"content\":\"Reply with exactly: OK\"}],\"max_tokens\":200}")
    # Herestring, not `printf | grep -q`: under pipefail, an early grep match
    # can SIGPIPE the writer and flip the pipeline's exit code, so a real
    # FreeUsageLimitError could be read as "no match".
    if grep -q 'FreeUsageLimitError\|Free usage limit reached' <<< "$body"; then
      return 2
    fi
    if [ -n "$PY" ] && printf '%s' "$body" | py -c 'import json,sys
d = json.load(sys.stdin)
if d.get("error"):
    sys.exit(1)
msg = d["choices"][0]["message"]
text = (msg.get("content") or "") + (msg.get("reasoning_content") or "")
sys.exit(0 if "OK" in text else 1)' 2>/dev/null; then
      return 0
    fi
    if ! grep -q '"error"' <<< "$body" \
        && grep -q '"choices"' <<< "$body" \
        && grep -q 'OK' <<< "$body"; then
      return 0
    fi
    echo "  (attempt $attempt failed, retrying)"
  done
  return 1
}

step "4/6  free-tier chat completion ($MODEL)"
if [ "$QUOTA_EXHAUSTED" = "1" ]; then
  echo "SKIP: no exit with headroom; the completion checks need a successful baseline."
else
  ask_chat ""
  rc=$?
  if [ "$rc" -eq 0 ]; then check 0 "chat completion returned content"
  elif [ "$rc" -eq 2 ]; then echo "SKIP: upstream daily quota exhausted (FreeUsageLimitError). Retry after 00:00 UTC."
  else check 1 "chat completion returned content"
  fi
fi

# Gates 3 and 4 of the free-tier fingerprint: no tools at all, and stream:false.
# A gateway that only mints valid session headers returns 403 for this exact
# shape. See docs/free-tier-gates.md -- this is the cheapest canary we have.
step "5/6  fingerprint gate: zero tools + stream:false"
if [ "$QUOTA_EXHAUSTED" = "1" ]; then
  echo "SKIP: no exit with headroom; the gate canary needs a successful baseline."
else
  ask_chat '"stream":false,'
  rc=$?
  if [ "$rc" -eq 0 ]; then check 0 "zero-tool non-stream request accepted (gates 3+4 intact)"
  elif [ "$rc" -eq 2 ]; then echo "SKIP: upstream daily quota exhausted (FreeUsageLimitError). Retry after 00:00 UTC."
  else check 1 "zero-tool non-stream request accepted (gates 3+4 intact)"
  fi
fi

step "6/6  webui reachable on $WEBUI"
code=$(curl -s -o /dev/null -w '%{http_code}' -m 10 "$WEBUI/" 2>/dev/null)
rc=1
if [ "$code" = "200" ]; then rc=0; fi
check $rc "webui answers 200 (got $code)"

printf '\n'
if [ "$fail" -eq 0 ]; then
  echo "ALL CHECKS PASSED"
else
  echo "SOME CHECKS FAILED (see troubleshooting in README.md)"
fi
exit "$fail"
