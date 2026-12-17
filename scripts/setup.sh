#!/usr/bin/env bash
# setup.sh - Zero-friction environment setup and hosting helper for opencode-unlimited-proxy.
#
# Usage:
#   ./scripts/setup.sh                         # Interactive setup wizard
#   ./scripts/setup.sh --accept-tos --ipv6 auto --generate-keys
#   ./scripts/setup.sh --help

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
STACK_DIR="$ROOT_DIR/stack"
ENV_FILE="$STACK_DIR/.env"
ENV_EXAMPLE="$STACK_DIR/.env.example"

# Display helpers
info()  { printf '\033[34mℹ\033[0m %s\n' "$1"; }
ok()    { printf '\033[32m✔\033[0m %s\n' "$1"; }
warn()  { printf '\033[33m⚠\033[0m %s\n' "$1"; }
err()   { printf '\033[31m✖\033[0m %s\n' "$1" >&2; }

show_help() {
    cat <<EOF
Usage: ./scripts/setup.sh [OPTIONS]

Zero-friction setup helper for opencode-unlimited-proxy.
Inspects the host, configures stack/.env, tests connectivity, and generates credentials.

Options:
  --accept-tos             Acknowledge & accept Cloudflare WARP Terms of Service
  --ipv6 <prefix|auto>     Set or auto-detect host global routed IPv6 prefix (/64 or shorter)
  --generate-keys          Generate random secure server API key and WebUI password
  --key <apikey>           Set explicit server API key
  --port <port>            Set custom API listen port (default: 8080)
  --webui-port <port>      Set custom WebUI listen port (default: 8081)
  --pool-size <n>          Set engine WARP pool size (1-32, default: 4)
  --force                  Overwrite existing stack/.env file
  -h, --help               Show this help message

Examples:
  ./scripts/setup.sh
  ./scripts/setup.sh --accept-tos --ipv6 auto --generate-keys
EOF
}

die() {
    err "$1"
    exit 1
}

require_value() {
    if [ "$#" -lt 2 ]; then
        die "Option $1 requires a value"
    fi
}

validate_port() {
    local name="$1" value="$2"
    if ! [[ "$value" =~ ^[0-9]{1,5}$ ]]; then
        die "$name must be an integer between 1 and 65535 (got '$value')"
    fi
    if (( 10#$value < 1 || 10#$value > 65535 )); then
        die "$name must be between 1 and 65535 (got '$value')"
    fi
}

validate_pool_size() {
    local value="$1"
    if ! [[ "$value" =~ ^[0-9]{1,2}$ ]]; then
        die "--pool-size must be an integer between 1 and 32 (got '$value')"
    fi
    if (( 10#$value < 1 || 10#$value > 32 )); then
        die "--pool-size must be between 1 and 32 (got '$value')"
    fi
}

validate_ipv6_address() {
    local addr="$1"
    [[ "$addr" =~ ^[0-9A-Fa-f:]+$ ]] || return 1
    [[ "$addr" == *:* ]] || return 1
    [[ "$addr" == *:::* ]] && return 1
    local -a left_groups=() right_groups=()
    local IFS=':'
    if [[ "$addr" == *::* ]]; then
        local left="${addr%%::*}" right="${addr#*::}"
        [[ "$right" == *::* ]] && return 1
        [[ "$left" == :* || "$left" == *: ]] && return 1
        [[ "$right" == :* || "$right" == *: ]] && return 1
        if [ -n "$left" ]; then
            read -r -a left_groups <<< "$left"
        fi
        if [ -n "$right" ]; then
            read -r -a right_groups <<< "$right"
        fi
        # "::" must compress at least one omitted 16-bit group.
        (( ${#left_groups[@]} + ${#right_groups[@]} <= 7 )) || return 1
    else
        [[ "$addr" == :* || "$addr" == *: ]] && return 1
        read -r -a left_groups <<< "$addr"
        (( ${#left_groups[@]} == 8 )) || return 1
    fi
    local part
    for part in "${left_groups[@]}" "${right_groups[@]}"; do
        [[ "$part" =~ ^[0-9A-Fa-f]{1,4}$ ]] || return 1
    done
    return 0
}

validate_ipv6_prefix() {
    local value="$1" addr plen
    [[ "$value" =~ ^[0-9A-Fa-f:]+/[0-9]{1,3}$ ]] || return 1
    addr="${value%/*}"
    plen="${value##*/}"
    (( 10#$plen >= 1 && 10#$plen <= 64 )) || return 1
    validate_ipv6_address "$addr"
}

normalize_ipv6_prefix() {
    # Expand an IPv6 address, mask it to its own prefix length (up to /64) and
    # return the canonical network prefix. With "narrow" as the second argument,
    # an auto-detected host address whose own prefix is longer than /64 is
    # narrowed to its /64 network (the caller warns before asking for this).
    local value="$1" narrow="${2:-0}" addr plen
    [[ "$value" =~ ^[0-9A-Fa-f:]+/[0-9]{1,3}$ ]] || return 1
    addr="${value%/*}"
    plen=$(( 10#${value##*/} ))
    validate_ipv6_address "$addr" || return 1
    if (( plen > 64 )); then
        [ "$narrow" = "1" ] || return 1
        plen=64
    fi
    (( plen >= 1 )) || return 1
    local -a groups=() right_groups=()
    local IFS=':'
    if [[ "$addr" == *::* ]]; then
        local left="${addr%%::*}" right="${addr#*::}"
        if [ -n "$left" ]; then
            read -r -a groups <<< "$left"
        fi
        if [ -n "$right" ]; then
            read -r -a right_groups <<< "$right"
        fi
        local missing
        missing=$(( 8 - ${#groups[@]} - ${#right_groups[@]} ))
        if (( missing < 1 )); then
            return 1
        fi
        local i
        for ((i = 0; i < missing; i++)); do
            groups+=("0")
        done
        groups+=("${right_groups[@]}")
    else
        read -r -a groups <<< "$addr"
    fi
    (( ${#groups[@]} == 8 )) || return 1
    local part
    for part in "${groups[@]}"; do
        [[ "$part" =~ ^[0-9A-Fa-f]{1,4}$ ]] || return 1
    done
    local full=$(( plen / 16 )) rem=$(( plen % 16 )) out="" i num
    for ((i = 0; i < full; i++)); do
        num=$(( 16#${groups[$i]} ))
        out+="$(printf '%x' "$num"):"
    done
    if (( rem > 0 )); then
        num=$(( 16#${groups[$full]} ))
        num=$(( num & ((0xffff << (16 - rem)) & 0xffff) ))
        out+="$(printf '%x' "$num"):"
    fi
    out="${out%:}"
    printf '%s::/%d' "$out" "$plen"
}

validate_key() {
    local value="$1"
    [ -n "$value" ] || die "--key must not be empty"
    case "$value" in
        *[[:cntrl:]]*)
            die "--key must be a single line without control characters"
            ;;
        *'"'*|*'\'*|*'&'*|*'|'*)
            die "--key contains a character config-init cannot substitute safely (one of \" \\ & |)"
            ;;
    esac
}

set_env_value() {
    # Rewrite KEY=... (active or commented template line) without `sed -i`,
    # which is neither required nor portable on Windows/MSYS temp files.
    local key="$1" value="$2" file="$3" tmp
    tmp="${file}.tmp.$$"
    KEY="$key" VALUE="$value" awk '
        BEGIN { key = ENVIRON["KEY"]; val = ENVIRON["VALUE"]; done = 0 }
        !done && (index($0, key "=") == 1 || index($0, "# " key "=") == 1) {
            print key "=" val
            done = 1
            next
        }
        { print }
        END { if (!done) print key "=" val }
    ' "$file" > "$tmp"
    mv "$tmp" "$file"
}

generate_secret_hex() {
    local bytes="$1" out="" pybin=""
    if command -v openssl >/dev/null 2>&1; then
        out="$(openssl rand -hex "$bytes" 2>/dev/null || true)"
    fi
    if [ -z "$out" ]; then
        if command -v python3 >/dev/null 2>&1; then
            pybin="python3"
        elif command -v python >/dev/null 2>&1; then
            pybin="python"
        fi
        if [ -n "$pybin" ]; then
            out="$("$pybin" -c "import secrets; print(secrets.token_hex($bytes))" 2>/dev/null || true)"
        fi
    fi
    if ! [[ "$out" =~ ^[0-9a-f]+$ ]]; then
        return 1
    fi
    printf '%s' "$out"
}

OPT_ACCEPT_TOS=0
OPT_IPV6=""
OPT_GEN_KEYS=0
OPT_KEY=""
OPT_KEY_SET=0
OPT_PORT=""
OPT_WEBUI_PORT=""
OPT_POOL_SIZE=""
OPT_FORCE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --accept-tos)
            OPT_ACCEPT_TOS=1
            shift
            ;;
        --ipv6)
            require_value "$@"
            OPT_IPV6="$2"
            shift 2
            ;;
        --generate-keys)
            OPT_GEN_KEYS=1
            shift
            ;;
        --key)
            require_value "$@"
            OPT_KEY="$2"
            OPT_KEY_SET=1
            shift 2
            ;;
        --port)
            require_value "$@"
            OPT_PORT="$2"
            shift 2
            ;;
        --webui-port)
            require_value "$@"
            OPT_WEBUI_PORT="$2"
            shift 2
            ;;
        --pool-size)
            require_value "$@"
            OPT_POOL_SIZE="$2"
            shift 2
            ;;
        --force)
            OPT_FORCE=1
            shift
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            err "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

if [ "$OPT_GEN_KEYS" = "1" ] && [ "$OPT_KEY_SET" = "1" ]; then
    die "--key and --generate-keys cannot be used together"
fi
if [ -n "$OPT_PORT" ]; then validate_port "--port" "$OPT_PORT"; fi
if [ -n "$OPT_WEBUI_PORT" ]; then validate_port "--webui-port" "$OPT_WEBUI_PORT"; fi
if [ -n "$OPT_POOL_SIZE" ]; then validate_pool_size "$OPT_POOL_SIZE"; fi
if [ "$OPT_KEY_SET" = "1" ]; then validate_key "$OPT_KEY"; fi
if [ -n "$OPT_IPV6" ] && [ "$OPT_IPV6" != "auto" ]; then
    validate_ipv6_prefix "$OPT_IPV6" || die "--ipv6 must be 'auto' or an IPv6 prefix of /64 or shorter such as 2001:db8:1234:5678::/64 (got '$OPT_IPV6')"
fi

printf "\033[1m=== opencode-unlimited-proxy setup wizard ===\033[0m\n\n"

# 1. Platform & Environment Check
OS="$(uname -s)"
info "Operating System: $OS ($(uname -m))"

if [ "$OS" != "Linux" ]; then
    warn "Non-Linux OS detected ($OS). Docker Desktop on macOS/Windows lacks host-networking source binding."
    warn "If you run into networking issues, see stack/docker-compose.bridge.yml for bridge mode."
fi

# 2. Docker & Compose Check
if command -v docker >/dev/null 2>&1; then
    if docker compose version >/dev/null 2>&1; then
        ok "Docker and Docker Compose v2 available: $(docker compose version --short 2>/dev/null || echo 'installed')"
    else
        warn "Docker is installed, but 'docker compose' (v2 plugin) was not found."
    fi
else
    warn "Docker is not detected in PATH. You can still prepare .env for deployment."
fi

WRITE_ENV=1
if [ -f "$ENV_FILE" ] && [ "$OPT_FORCE" != "1" ]; then
    warn "$ENV_FILE already exists. Keeping existing file (use --force to overwrite)."
    WRITE_ENV=0
fi

FINAL_ACCEPT_TOS="$OPT_ACCEPT_TOS"
FINAL_IPV6=""
FINAL_KEY=""
FINAL_WEBUI_PASS=""

if [ "$WRITE_ENV" = "1" ]; then
    # 3. Detect Global IPv6 Prefix
    DETECTED_IPV6=""
    if [ "$OS" = "Linux" ] && command -v ip >/dev/null 2>&1; then
        RAW_IPV6="$(ip -6 addr show scope global 2>/dev/null | grep -oE '[0-9a-fA-F:]+/[0-9]+' | head -n 1 || true)"
        if [ -n "$RAW_IPV6" ]; then
            RAW_PLEN="${RAW_IPV6##*/}"
            if [[ "$RAW_PLEN" =~ ^[0-9]+$ ]] && (( 10#$RAW_PLEN > 64 )); then
                warn "Detected IPv6 address '$RAW_IPV6' has a prefix longer than /64; using its /64 network prefix for WARP."
            fi
            DETECTED_IPV6="$(normalize_ipv6_prefix "$RAW_IPV6" 1 || true)"
            if [ -n "$DETECTED_IPV6" ]; then
                info "Detected global routed IPv6 prefix: $DETECTED_IPV6"
            else
                warn "Could not normalize detected IPv6 address '$RAW_IPV6'; set --ipv6 explicitly if needed."
            fi
        fi
    fi

    # Resolve IPv6 setting
    if [ "$OPT_IPV6" = "auto" ]; then
        if [ -n "$DETECTED_IPV6" ]; then
            FINAL_IPV6="$DETECTED_IPV6"
        elif [ "$OS" != "Linux" ]; then
            info "Bridge mode on $OS does not use WARP source-address binding; leaving WARP_SOURCE_IPV6 empty."
        else
            warn "No global routed IPv6 prefix detected; leaving WARP_SOURCE_IPV6 empty."
        fi
    elif [ -n "$OPT_IPV6" ]; then
        # Preserve the prefix length (up to /64) instead of silently narrowing
        # a shorter routed prefix to its first /64.
        FINAL_IPV6="$(normalize_ipv6_prefix "$OPT_IPV6" || true)"
        [ -n "$FINAL_IPV6" ] || die "--ipv6 is not a valid IPv6 prefix: '$OPT_IPV6'"
    elif [ -t 0 ] && [ -n "$DETECTED_IPV6" ]; then
        printf "Use detected IPv6 prefix (%s) for distinct WARP egress blocks? [Y/n] " "$DETECTED_IPV6"
        read -r ans || ans=""
        if [ "${ans:-}" != "n" ] && [ "${ans:-}" != "N" ]; then
            FINAL_IPV6="$DETECTED_IPV6"
        fi
    fi

    # 4. Terms of Service Acceptance (WARP only runs in the Linux host-network path)
    if [ "$OS" = "Linux" ]; then
        if [ "$FINAL_ACCEPT_TOS" != "1" ]; then
            if [ -t 0 ]; then
                printf "\nCloudflare WARP Terms: https://www.cloudflare.com/application/terms/\n"
                printf "Do you accept Cloudflare's Terms of Service for the WARP tunnel? [y/N] "
                read -r ans || ans=""
                if [ "${ans:-}" = "y" ] || [ "${ans:-}" = "Y" ]; then
                    FINAL_ACCEPT_TOS=1
                fi
            fi
        fi
        if [ "$FINAL_ACCEPT_TOS" != "1" ]; then
            warn "WARP_ACCEPT_TOS is set to 0. The engine will require WARP_ACCEPT_TOS=1 in .env before starting."
        fi
    else
        info "Bridge mode disables WARP on $OS; no Cloudflare WARP terms prompt is needed."
    fi

    # 5. Credentials Generation
    FINAL_KEY="$OPT_KEY"
    if [ "$OPT_GEN_KEYS" = "1" ]; then
        GEN_WANTED="y"
    elif [ -z "$FINAL_KEY" ] && [ -t 0 ]; then
        printf "Generate random secure API key and WebUI password? [Y/n] "
        read -r ans || ans=""
        GEN_WANTED="${ans:-y}"
    else
        GEN_WANTED="n"
    fi

    if [ "$GEN_WANTED" != "n" ] && [ "$GEN_WANTED" != "N" ] && [ -z "$FINAL_KEY" ]; then
        if ! KEY_HEX="$(generate_secret_hex 16)"; then
            die "Cannot generate a secure API key: install openssl or python3/python"
        fi
        if ! PASS_HEX="$(generate_secret_hex 12)"; then
            die "Cannot generate a secure WebUI password: install openssl or python3/python"
        fi
        FINAL_KEY="sk-$KEY_HEX"
        FINAL_WEBUI_PASS="$PASS_HEX"
        info "Generated API Key: $FINAL_KEY"
        info "Generated WebUI Password: $FINAL_WEBUI_PASS"
    fi
fi

# 6. Write stack/.env
if [ "$WRITE_ENV" = "1" ]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
    if [ "$FINAL_ACCEPT_TOS" = "1" ]; then
        set_env_value WARP_ACCEPT_TOS 1 "$ENV_FILE"
    fi
    if [ -n "$FINAL_IPV6" ]; then
        set_env_value WARP_SOURCE_IPV6 "$FINAL_IPV6" "$ENV_FILE"
    fi
    if [ -n "$FINAL_KEY" ]; then
        set_env_value OPENCODE2API_SERVER_KEYS "$FINAL_KEY" "$ENV_FILE"
    fi
    if [ -n "$FINAL_WEBUI_PASS" ]; then
        set_env_value WEBUI_PASSWORD "$FINAL_WEBUI_PASS" "$ENV_FILE"
    fi
    if [ -n "$OPT_PORT" ]; then
        set_env_value LISTEN_PORT "$OPT_PORT" "$ENV_FILE"
    fi
    if [ -n "$OPT_WEBUI_PORT" ]; then
        set_env_value WEBUI_PORT "$OPT_WEBUI_PORT" "$ENV_FILE"
    fi
    if [ -n "$OPT_POOL_SIZE" ]; then
        set_env_value WARP_POOL_SIZE "$OPT_POOL_SIZE" "$ENV_FILE"
    fi
    ok "Created and configured $ENV_FILE"
fi

printf "\n\033[1m=== Setup Complete ===\033[0m\n"
printf "Next steps:\n"
printf "  1. Start the gateway:\n"
if [ "$OS" = "Linux" ]; then
    printf "     \033[36m(cd stack && docker compose up -d)\033[0m\n"
else
    # Docker Desktop cannot serve the host-network stack, so the printed
    # "Next steps" must point macOS/Windows users at docker-compose.bridge.yml
    # instead of a plain `docker compose up -d` that starts the wrong services.
    printf "     \033[36m(cd stack && docker compose -f docker-compose.bridge.yml up -d)\033[0m\n"
    printf "     (bridge mode: required on macOS/Windows -- plain 'docker compose up'\n"
    printf "      starts the host-network stack, which Docker Desktop cannot serve)\n"
fi
printf "  2. Verify health (from the repository root):\n"
printf "     \033[36m./scripts/smoke.sh\033[0m\n"
printf "  3. Test upstream gates directly:\n"
printf "     \033[36m./scripts/gate-probe.py\033[0m\n"
if [ "$WRITE_ENV" = "1" ] && [ -n "$FINAL_KEY" ]; then
    printf "\nConfigured API Key: %s\n" "$FINAL_KEY"
fi
