# Security policy

## What this project is, and what that means for its security

This is a **local, single-user gateway**. It runs on your machine, serves your
tools, and spends nobody's money but your own. It is not built to be exposed to
the internet, and the defaults reflect that: both listeners bind `127.0.0.1`.

Read this section before exposing it anywhere. It is short because the honest
answer is short.

## Defaults as shipped

| Surface | Default | Reachable from |
|---|---|---|
| API `:8080` | `listen: 127.0.0.1:8080`, `anonymous: true`, `server_keys: ["local-test-key"]` | this machine only; `/v1/*` requires the Bearer key |
| Dashboard `:8081` | `listen: 127.0.0.1:8081` | this machine only |
| API key | `server_keys: ["local-test-key"]` | — |
| Dashboard login | `admin` / `changeme-changeme` | — |

`anonymous: true` is about the **upstream** free tier: it lets the engine call
OpenCode without a Zen/Go account key. It does **not** disable local API
authentication. With the shipped non-empty `server_keys`, `/v1/*` requires
`Authorization: Bearer <key>`; `/healthz` is intentionally unauthenticated so a
local health check does not need a credential. The shipped key is a public
placeholder, so the loopback bind still matters: set a real key before widening
it. If you clear `server_keys`, the bind address becomes the only access control
on the API.

The API key is a local shared secret, not a user account system. Do not rely on
it alone to make an internet-facing service safe; put a TLS terminator and real
authentication in front of it.

## Before exposing this to another machine

1. Set a real `server_keys` value and a real dashboard password. Prefer
   `OPENCODE2API_SERVER_KEYS` and `WEBUI_PASSWORD` in `stack/.env`, because
   `config-init` re-seeds the volume from the seed config and `.env` on every
   `up`; a credential entered only in the dashboard is lost there.
2. Restart the engine, not just the stack. `config-init` re-seeds the config
   volume on every `up`, but the engine only reads it at startup:
   ```bash
   docker compose -f stack/docker-compose.yml up -d
   docker compose -f stack/docker-compose.yml restart opencode-engine
   ```
   An edit with no restart is silently discarded.
3. Put it behind a TLS terminator or a VPN. Do not expose a plaintext HTTP
   listener holding an admin surface.
4. Confirm what is actually listening — `network_mode: host` means the engine
   binds the host directly, and the compose file's `ports:` will not tell you:
   ```bash
   ss -ltnp | grep -E '8080|8081'
   ```

## The legacy external WARP nodes are privileged by necessity

The default engine-managed WARP mode (`warp.enabled: true`) runs only the engine
and the one-shot `config-init` container; it needs no privileged container,
`NET_ADMIN`, or TUN device. The privileged containers below exist only in the
legacy external pool (`warp.enabled: false`).

Each `alztrk-warp-*` container runs with `privileged: true`, `cap_add: NET_ADMIN`
and `/dev/net/tun`, because a WARP tunnel is a network-namespace construct and
this is how it is built. That is inherent to that legacy approach, not an
oversight.

The practical consequences:

- **Do not run untrusted code inside these containers.** There is none by
  design, but a `docker exec` into one is root on your host.
- **The WARP containers run WARP's own client**, which is a third-party binary
  from a project this repository does not control. See `NOTICE`.
- **Each node is a distinct egress.** That is the whole point, and it is also
  what makes the pool attractive to abuse. Six nodes means six source
  addresses, which is more capacity than one person needs. See the terms note
  in the README before scaling it up.

## Out of scope

- **Traffic isolation between tenants.** There is one pool and one quota. Not
  multi-tenant.
- **Rate limiting or abuse control.** The engine retries, it does not police.
- **Auditing.** There is a request ring buffer in the engine, not an audit log.
- **Protection against a malicious upstream.** The gateway's four request-shape
  gates are reverse-engineered behaviour, documented in
  [`docs/free-tier-gates.md`](docs/free-tier-gates.md). They are implemented by
  the pinned upstream engine, not by this repository. If the upstream changes,
  those gates change with it — see the known limitations in the README.

## Reporting a vulnerability

Open a GitHub issue, or a private advisory if the details would help an
attacker first. Please include what you observed, the steps, and the version or
commit.

Two things that are **not** vulnerabilities here, so you do not have to report
them:

- WARP nodes sharing an egress address. That is expected: the address pool per
  region is small, and `ofu-dedupe` drains the surplus. It is documented.
- The four request-shape gates failing on a correctly-shaped client request.
  The gate probes in `scripts/gate-probe.py` reproduce the current behaviour;
  if it has changed, that is genuinely interesting and worth reporting as an
  upstream-behaviour change.