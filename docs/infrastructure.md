# Infrastructure

SSOT for hosts, network, ports, and paths. Other docs reference this — do not duplicate.

## Hosts

| Host | Role | Spec |
|---|---|---|
| Mac (this machine) | LiteLLM gateway + CCGW Proxy + ds4-server / Laguna S 2.1 (backend, mutually exclusive) + llama-swap | MacBook Pro M5 Max, 128 GB unified memory |
| <windows-host> (Windows) | llama-swap (Haiku/Sonnet tiers) + Caddy TLS front | Windows 11, RTX 5070 Ti (16 GB VRAM), 128 GB system RAM |
| windows-client | Claude Code client | Windows (same machine as <windows-host>) |

## Engine & model (on the Mac)

| Item | Value |
|---|---|
| Engine source | `antirez/ds4` cloned at `~/git/ds4` (public upstream; not owned) |
| Server binary | `~/git/ds4/ds4-server` |
| Model | `~/git/ds4/gguf/DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf` → DeepSeek V4.1 Flash 1214, 2-bit imatrix quant, 365.7 GB on disk |
| ds4 memory plan (`--ssd-streaming`) | ~94 GiB at ctx 131072 |
| Laguna engine source | `mlx_lm.server` (Apple `mlx-lm`, must be installed from git `main` — Laguna architecture support is not yet in a PyPI release) |
| Laguna model | `~/.lmstudio/models/poolside/Laguna-S-2.1-NVFP4-mlx` → Laguna S 2.1, 4-bit NVFP4 MLX quant (poolside official export) |
| Laguna weights resident | ~72–90 GB RSS (depends on context length) |
| ds4 / Laguna exclusivity | Both together exceed 128 GB unified memory — Mac llama-swap keeps only one loaded at a time (default single-active-model behavior, no `groups:` block needed) |

## Network & ports

| Item | Value |
|---|---|
| Server listen (ds4-server) | dynamic port assigned by Mac llama-swap (`${PORT}` macro), loopback only |
| Laguna listen (mlx_lm.server) | dynamic port assigned by Mac llama-swap (`${PORT}` macro), loopback only |
| Mac llama-swap listen | `127.0.0.1:18080` (OpenAI+Anthropic-compatible, this Mac — model-process manager for ds4-server / Laguna) |
| Proxy listen | `0.0.0.0:8443` (HTTPS, TLS terminated, mkcert cert) |
| Proxy upstream | `http://127.0.0.1:18080` (Mac llama-swap directly) |
| Windows llama-swap listen | `127.0.0.1:18080` (OpenAI-compatible, <windows-host> — separate instance, Haiku/Sonnet tiers; loopback only, reached via the Caddy front below) |
| Windows Caddy TLS front | `<windows-lan-ip>:8443` (HTTPS, TLS terminated with the same mkcert root CA, reverse-proxies to `http://127.0.0.1:18080`) |
| LiteLLM listen | `0.0.0.0:8445` (HTTPS, TLS terminated, mkcert cert, native process on the Mac) |
| Client base URL | `https://<mac-lan-ip>:8445` (the gateway; the only endpoint clients talk to) |
| CCGW Proxy listen | `0.0.0.0:8443` (HTTPS, this Mac) |
| <mac-host> LAN IP | `<mac-lan-ip>` |
| Protocols served | `/v1/messages` (Anthropic), `/v1/chat/completions`, `/v1/completions`, `/v1/responses` (OpenAI), `/v1/models` |

## Paths (Mac)

| Item | Value |
|---|---|
| Unified control command | `~/git/cc-local-llm/scripts/serverctl.sh` (start/stop/restart/status/logs/install/uninstall) |
| Start script (manual debug only) | `~/git/cc-local-llm/scripts/ds4-server.sh` — not launchd-installed; llama-swap owns ds4-server's lifecycle |
| Proxy start script | `~/git/cc-local-llm/scripts/ccgw-proxy.sh` |
| llama-swap start script | `~/git/cc-local-llm/scripts/llama-swap.sh` |
| LiteLLM start script | `~/git/cc-local-llm/scripts/litellm.sh` |
| LiteLLM config | `~/git/cc-local-llm/litellm-server/config.yaml` |
| LiteLLM TLS cert/key | `~/.config/litellm/cert.pem` / `key.pem` (mkcert-generated) |
| LiteLLM CA cert (CCGW Proxy + Windows Caddy trust) | `<mkcert -CAROOT>/rootCA.pem` (`SSL_CERT_FILE`) |
| Mac llama-swap config | `~/git/cc-local-llm/llama-swap/m5-max-128gb/config.yaml` |
| Proxy TLS cert/key | `~/.config/ccgw-proxy/cert.pem` / `key.pem` (mkcert-generated) |
| Client launcher (POSIX) | `~/git/cc-local-llm/scripts/code-ccgw.sh` (macOS/Linux counterpart of `code-ccgw.ps1`) |
| Client VS Code profile | `~/Library/Application Support/vscode-ccgw` (macOS), `${XDG_DATA_HOME:-~/.local/share}/vscode-ccgw` (Linux) |
| KV disk cache | `~/Library/Caches/ds4-server/kv-v4.1-flash-1214` (persistent, Time Machine-excluded by macOS default) |
| Laguna model directory | `~/.lmstudio/models/poolside/Laguna-S-2.1-NVFP4-mlx` |

## Paths (Windows)

| Item | Value |
|---|---|
| Client launcher | `C:\LLM\cc-local-llm\scripts\code-ccgw.ps1` |
| Client root CA (gateway trust) | `<mkcert -CAROOT>\rootCA.pem` (the Mac's CA, imported here; `CCGW_CA_CERT`) |
| llama-swap config | `C:\LLM\cc-local-llm\llama-swap\rtx5070ti-128gb\config.yaml` — a checked-out file, read in place <!-- synced-from: install.ps1 --> |
| llama-swap runtime (exe + NSSM logs) | `C:\LLM\llama-swap\` — deliberately not under git: `llama-swap.exe` is an upstream-distributed binary, and a separate project from llama.cpp, so it is not in the llama.cpp directory below either <!-- synced-from: install.ps1 --> |
| llama.cpp | `C:\LLM\llama.cpp-<release>\bin\` — the official CUDA prebuilt, one directory per release; the llama-swap config names the release in use |
| MoE cache tuner | `C:\LLM\moe-cache-tune\moe-cache-tune.py` — a single file, `scripts/moe-cache-tune.py` from the llama.cpp tag in use |
| llama-swap TLS cert/key | `C:\LLM\certs\llama-swap\cert.pem` / `key.pem` — mkcert-issued; the SAN list must carry this host's LAN IPv4 <!-- synced-from: install.ps1 --> |
| Caddyfile (generated) | `C:\LLM\llama-swap\Caddyfile`, rendered by the installer from `install/win/Caddyfile.template` in this repo <!-- synced-from: install.ps1 --> |
| NSSM services | `llama-swap` / `llama-swap-caddy` |
| llama-swap-optimizer config pointer | the `CONFIG_YAML` variable in the optimizer's own `.env` (its install directory sits beside the runtime directory above) — point it at the llama-swap config row above |

`install.ps1` is where the marked values are defined (`$CertDir`, `$RuntimeDir`, `$ConfigPath`);
the rows carrying `<!-- synced-from: install.ps1 -->` only mirror them, and no other document
restates them. Change the installer first, then re-sync this table —
`tests/feature-86-win-llama-swap-server/test-infrastructure-paths-sync.sh` compares the two and
fails on drift.
