# Environment variables — values and their rationale

## Client env vars (Claude Code)

| Var | Value | Why |
|---|---|---|
| `ANTHROPIC_BASE_URL` | `https://<mac-ip>:8443` | Route CC to the ccgw proxy (TLS). |
| `ANTHROPIC_AUTH_TOKEN` | must match `CCGW_PROXY_AUTH_TOKEN` | The proxy now enforces auth; the token must match the proxy's secret. |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | `102400`, `75` | One window for every tier ([why 102400](windows-host.md#why-the-context-window-is-102400-and-why-the-floor-is-here)). CC otherwise assumes the model's nominal window and never compacts in time. Where compaction actually starts: [below](#where-auto-compact-starts). |
| `CLAUDE_CODE_MAX_OUTPUT_TOKENS` | `12000` | The most one reply may use, thinking included. CC reserves this much of the window (up to 20,000) for the reply, so a lower cap starts compaction later. It does not set how hard the model thinks; effort does. |

### Where auto-compact starts

Read from Claude Code 2.1.358, and the first row matches a measured session:

- usable window = `CLAUDE_CODE_AUTO_COMPACT_WINDOW` − min(max output, 20,000)
- compaction starts at the smaller of usable window × `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` and
  usable window − 13,000

| max output | PCT in effect | starts at |
|---|---|---|
| unset (32,000) | 95 | 69,400 |
| `12000` | 95 | 77,400 |
| `12000` | 75 | 67,800 |

The launcher sets PCT to 75, but an `env` block in the user's `~/.claude/settings.json` overrides
it. With 95 there, the 13,000 margin decides instead of the percentage. The other docs use 77,400,
the higher of the two, because a backend has to hold it. ds4 counts more tokens than CC for the
same text, so its `--ctx` needs room above that number.

**Why 12,000.** A long workflow on `qwen4-35b-a3b` stopped with "Autocompact is thrashing": about
57k–65k tokens were left after each compaction, so the 69,400 start came back within a few turns.
The largest reply in that session was 7,381 tokens, but a coding task at effort `high` needed 10,286
for its first reply ([qwen4.md](qwen4.md#reasoning-effort)), which rules out 8,192. The same task used
19,983 at `low` and all 32,000 at `xhigh`; replies that long are cut off at this cap. Whether the workflow now runs to
the end has not been tested.

### Per-tier thinking split without a router (optional)

To give heavy-reasoning agents thinking and mechanical workers non-thinking on ds4, use
Claude Code's alias-resolution vars (they also propagate to sub-agent `model:` frontmatter):

| Var | Value |
|---|---|
| `ANTHROPIC_DEFAULT_OPUS_MODEL` | `deepseek-reasoner` |
| `ANTHROPIC_DEFAULT_SONNET_MODEL` | `deepseek-chat` |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL` | `deepseek-chat` |

Caveat: whether CC accepts a non-Anthropic alias target on a custom endpoint is the one thing
to verify empirically (grep the ds4 log for `THINKING` per request). If CC rejects it, fall
back to a router.

## Proxy env vars (Mac)

Read by `scripts/ccgw-proxy.sh` (from the repo-root `.env`). Design: [architecture.md](../architecture.md#reverse-proxy-layer).

| Var | Value | Why |
|---|---|---|
| `CCGW_PROXY_PORT` | `8443` (default) | HTTPS listen port. Must match the port in the client's `ANTHROPIC_BASE_URL`. |
| `CCGW_PROXY_UPSTREAM` | `http://127.0.0.1:18080` (default) | Mac llama-swap, which routes by model name to ds4-server or Laguna. An origin with no path — the incoming path is appended verbatim. |
| `CCGW_PROXY_AUTH_TOKEN` | required | Token every request reaching the proxy must present; must match the gateway's `LITELLM_CCGW_PROXY_API_KEY`. The proxy refuses to start if unset. |
| `CCGW_PROXY_TLS` | `on` (default) / `off` | Whether the proxy terminates TLS. Only the literal `off` disables it, so a typo fails towards an encrypted listener. Must be switched together with `CCGW_PROXY_HOST`, `LITELLM_CCGW_PROXY_URL`, `LITELLM_CCGW_PROXY_OPENAI_URL` and `SSL_CERT_FILE`. |
| `CCGW_PROXY_HOST` | `0.0.0.0` (default) | Bind address. `127.0.0.1` restricts the proxy to gateways on this Mac. Authentication is required either way. |
| `CCGW_PROXY_CERT` / `CCGW_PROXY_KEY` | `~/.config/ccgw-proxy/cert.pem` / `key.pem` (defaults) | mkcert-generated TLS cert/key for the HTTPS listener. Unused while `CCGW_PROXY_TLS=off`. |
| `CCGW_PROXY_TEE` | `off` (default) / `on` | When `on`, logs pre- and post-normalization request bodies for debugging. The filename carries the body shape (`anthropic` / `openai`). |
| `CCGW_PROXY_LOG_DIR` | `~/Library/Caches/ccgw-proxy/log` (default) | Where tee logs are written when `CCGW_PROXY_TEE=on`. |

### LiteLLM env vars

Read by the native LiteLLM process on the Mac, started by `serverctl.sh start litellm`.
Designed in `litellm-server/config.yaml`. Each route's `model_name` is written literally and
carries a `ccgw_tiers:` annotation naming the Claude Code tiers it serves, so that one git-tracked
file is the whole tier map and every host reads the same one. Endpoints and credentials still
arrive through `os.environ/`; their defaults are documented here rather than embedded in the
config, and are resolved at process startup.

| Var | Default | Why |
|-----|---------|-----|
| `LITELLM_MASTER_KEY` | (required) | The gateway's credential. With no database there are no virtual keys, so clients present this same value as `LITELLM_CLIENT_KEY`. Generate with `/create-key`. |
| `LITELLM_HOST` | `0.0.0.0` | Bind address. `127.0.0.1` restricts the gateway to this Mac. |
| `LITELLM_PORT` | `8445` | HTTPS listen port. Must match the port in `LITELLM_ANTHROPIC_BASE_URL`. |
| `LITELLM_TLS` | `on` | Whether the gateway terminates TLS. Clients verify against `CCGW_CA_CERT`, so `off` is only usable from this Mac. |
| `LITELLM_TLS_CERT` / `LITELLM_TLS_KEY` | (required while `LITELLM_TLS=on`) | mkcert-issued leaf cert/key the gateway serves. The start guard refuses to launch when either is missing. |
| `SSL_CERT_FILE` | (required while the proxy or llama-swap hop is HTTPS) | Root CA the gateway trusts when connecting to the CCGW Proxy and to the Windows PC's Caddy TLS front — both are signed by the same mkcert root CA. Absolute path — tilde is not expanded. |
| `LITELLM_CCGW_PROXY_URL` | `https://<mac-lan-ip>:8443` | CCGW Proxy origin for the Fable tier. No path component: the proxy appends the incoming path verbatim, and the `anthropic/` provider appends `/v1/messages` itself. |
| `LITELLM_CCGW_PROXY_OPENAI_URL` | `https://<mac-lan-ip>:8443/v1` | The same proxy endpoint with a `/v1` suffix, for the Opus tier. The `openai/` provider appends only `/chat/completions`, so without the suffix the request lands on llama-swap's unrouted `/chat/completions` and comes back as a bare `404 page not found`. Same host and port as `LITELLM_CCGW_PROXY_URL` — only the suffix differs. |
| `LITELLM_CCGW_PROXY_API_KEY` | (required) | Credential the gateway presents to the CCGW Proxy. Must match `CCGW_PROXY_AUTH_TOKEN`. |
| `LITELLM_LLAMASWAP_URL` | `https://<windows-lan-ip>:8443/v1` | Windows PC endpoint shared by the Haiku and Sonnet tiers: the host's Caddy TLS front, which reverse-proxies to llama-swap's loopback-only `:18080`. Sole backend for these tiers — no fallback. Its certificate is verified against `SSL_CERT_FILE`; the hop carries no auth key. Carries a `/v1` suffix for the same reason `LITELLM_CCGW_PROXY_OPENAI_URL` does — an `openai/`-provider route — and is the only endpoint here addressing a host directly rather than through the CCGW Proxy. |
| `LITELLM_ANTHROPIC_BASE_URL` | (required for client) | The gateway endpoint the launcher points `ANTHROPIC_BASE_URL` at. The direct CCGW Proxy route is retired, so the launcher exits when this is unset. |
| `LITELLM_CLIENT_KEY` | (required for client) | Credential the launcher presents to the gateway. Same value as `LITELLM_MASTER_KEY`. `LITELLM_VIRTUAL_KEY` is accepted for one release as a deprecated alias, with a warning. |
| `CCGW_AUTO_PULL` | `on` | Whether the launcher refreshes this checkout from its upstream before starting the editor. On by default including when set nowhere at all: a host that never opts in is the stale host the switch exists to prevent. An uncommitted or diverged checkout is reported and left alone, never fast-forwarded over. |

`LITELLM_HAIKU_MODEL`, `LITELLM_SONNET_MODEL`, `LITELLM_FABLE_MODEL`, `LITELLM_OPUS_MODEL` and
`CCGW_SUBAGENT_MODEL` are retired. Each named a routing key per machine, which is how the hosts
came to address different backends from the same repo; the tier map now lives in the
`ccgw_tiers:` annotations of `litellm-server/config.yaml`. A launcher that still finds one of
them set says so and ignores it.

### Client env vars

`ANTHROPIC_BASE_URL` points at the gateway (`https://<mac-lan-ip>:8445`); there is no second
path. The per-tier alias vars take each route's `model_name` from `litellm-server/config.yaml`
verbatim — the launchers own no backend names, so an unknown key surfaces as a 400 from the
gateway rather than as a guess made client-side. A tier no route claims leaves its alias var out
of the child's environment entirely, rather than set to something that resolves nowhere.

| Tier | Route | Backend |
|---|---|---|
| Fable | `deepseek-v4.1-flash-1214` | ds4, Mac |
| Opus | `qwen3.8-flash-next-mixed-3_8bit` | `mlx_vlm.server`, Mac |
| Sonnet | `qwen4-35b-a3b` | Qwen4-35B-A3B, Windows llama-swap |
| Haiku, Subagent | `qwen4-35b-a3b` | the same route as Sonnet |

Haiku, Sonnet and the subagent route share one entry because the Windows `heavy` group is
exclusive: a second Windows route would be swapped in and out against the tier running beside it.
`CLAUDE_CODE_SUBAGENT_MODEL` is therefore set from that route rather than left unset — the
annotation is what decides, so opting subagents back out is a config.yaml edit, not a per-host one.
