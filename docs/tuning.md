# Tuning — parameters and their rationale

Every server flag and env var, here or on a page linked below, with the value and **why**. Design context is
in [architecture.md](architecture.md); procedures in [ops.md](ops.md); the chronological
incidents that produced these values in [history.md](history.md).

This page holds the server-wide values. Everything measured for one model generation, one host or
one layer has its own page, and a new generation gets a new page:

| Page | Covers |
|---|---|
| [tuning/qwen4.md](tuning/qwen4.md) | Qwen4-35B-A3B against Flash-Next on the Mac: speed, coding tasks, reasoning effort |
| [tuning/qwen4-windows.md](tuning/qwen4-windows.md) | Qwen4-35B-A3B against Qwen3.8-27B on the Windows PC: VRAM left for the desktop, speed, coding tasks |
| [tuning/qwen3.8.md](tuning/qwen3.8.md) | Qwen3.8-27B and Flash-Next on the Mac: MTP, memory vs context, prefix caching, quantization recipe |
| [tuning/qwen3.8-llama-cpp.md](tuning/qwen3.8-llama-cpp.md) | Flash-Next under llama.cpp against MLX, with IFEval |
| [tuning/deepseek-v4.1-flash-1214.md](tuning/deepseek-v4.1-flash-1214.md) | The fable tier's evaluation |
| [tuning/deepseek-v4.1-flash.md](tuning/deepseek-v4.1-flash.md) | Its retired predecessor: the measured cost of SSD streaming |
| [tuning/windows-host.md](tuning/windows-host.md) | Windows host placement, and why the context window is 102400 |
| [tuning/env-vars.md](tuning/env-vars.md) | Client, proxy and LiteLLM environment variables |

## Qwen generations on this Mac

| | Qwen3.8-27B 8bit | Qwen3.8-Flash-Next 3/8-bit | Qwen4-35B-A3B 8bit |
|---|---|---|---|
| Released | — | 2026-08-24 | 2026-12-03 |
| Prefill, tok/s | 183 * | 722 | **1615** |
| Decode, tok/s | 17.9 * | 25.7 | **39.5** |
| Peak memory | 29.8 GB * | 97.7 GB | 65.2 GB |
| Coding: bug repair, 4 tasks | not run | **291 of 298** | 249 of 298 |
| Coding: new module from a specification, 3 tasks | not run | 118 of 200 | **199 of 200** |

Flash-Next and Qwen4 were measured side by side on an 87k-token prompt. The figures marked * come
from an older run with a 27-token prompt, so they are for reference only. With its MTP drafter the
27B decodes at 36.6 tok/s.

The coding rows count hidden tests passed over two runs, Flash-Next at effort `xhigh` and Qwen4 at
`high`. Every Flash-Next run used up the 20-minute limit; most Qwen4 runs finished earlier. 32 of
the 49 bug-repair tests Qwen4 missed come from one run that stopped without changing anything.
Method and caveats: [tuning/qwen4.md](tuning/qwen4.md).

**The opus tier stays on Flash-Next** (2026-12-21), because the tier mostly repairs existing code.
Qwen4 stays configured but unrouted.

## Qwen generations on the Windows PC

This PC (RTX 5070 Ti 16 GB, 128 GB RAM) is also a desktop in daily use. A setting that fills the
VRAM scores well and is still useless here: during one such measurement the screen became too slow
to click. So the first requirement is **2,000 MiB of VRAM left free at peak**, on top of what the
desktop already uses, and speed comes second.

| At ctx 102400 | Qwen3.8-27B, former production flags | Qwen3.8-27B, trimmed to leave room | Qwen4-35B-A3B |
|---|---|---|---|
| VRAM left at peak in daytime use | almost none | about 1,800 MiB | **about 2,300 MiB** |
| Prefill at 100k, tok/s | 1,273 | 1,121 | **3,304** |
| Decode at 100k, tok/s | 52 | 15 | **95** |
| Coding: bug repair, 4 tasks | 186 of 298 | not run | **282 of 298** |
| Coding: new module from a specification, 3 tasks | 63 of 200 | not run | **195 of 200** |
| Average time per coding run | 11.5 min | not run | **4.8 min** |

Qwen4 is the only one of the three that meets the requirement, and it is also the fastest. The 27B
gives up most of its decode speed and still falls short of the 2,000 MiB.

**The haiku, sonnet and subagent tiers moved to Qwen4** (2026-12-23). The 27B stays configured but
unrouted, so going back is a change to the route only.

The coding rows count hidden tests passed over two runs, the 27B at effort `xhigh` and Qwen4 at
`high`. The gap is mostly about finishing, not about code quality: 7 of the 14 27B runs hit the
32,000-token output limit while reasoning. In the 7 that did not, the 27B passed 223 of 232 against
217 for Qwen4, but took 4.3 times as long.

How the desktop feels while Qwen4 is generating has not been checked in daytime use. Method, every
setting tried and the caveats: [tuning/qwen4-windows.md](tuning/qwen4-windows.md).

## Server flags (ds4-server)

| Flag | Value | Why |
|---|---|---|
| `--metal`, `--ssd-streaming` | on | Apple GPU backend. The weights are 365.7 GB, so most routed experts are read from SSD; without streaming ds4 tries to load them all. |
| `--ctx` | `131072` | Leaves room above the 77,400 tokens at which Claude Code compacts at the latest, because ds4 counts the same text as more tokens. Below the Think Max gate; see "Think Max" below. |
| `--kv-disk-dir` | `~/Library/Caches/ds4-server/kv-v4.1-flash-1214` | One directory per model, so no other model's prefix is reused. Persistent + Time Machine-excluded by macOS default. `/tmp` was rejected (non-persistent, and TM-*included* → would back up 100s of GB). Same SSD volume, so no speed loss. |
| `--kv-disk-space-mb` | `8192` | 8 GB cap, the value measured with this model. Skips pathologically large single checkpoints and bounds eviction. Not a total-write cap (eviction deletes, so churn can still exceed it). `deepseek-v4-flash` ran at 32 GB, lowered back from 64 GB (2026-07-13) — header analysis of the live cache showed only 34 total hits across 52 files, 68% of bytes never reused; the 2026-07-11 raise to 64 GB likely masked a gap in the eviction score (`(effective_hits+1) × tokens/file_size`, half-life-decayed) rather than fixing a real capacity shortfall — a brand-new unhit checkpoint scores identically to an ancient unhit one, so the larger budget mainly let dead sessions linger. Rolled back pending real `kv cache evicted`/`kv cache hit` log evidence (now persisted to `~/Library/Logs/ds4-server/kvcache.log`, see `scripts/ds4-server.sh`) on whether a live session's checkpoint is ever evicted prematurely at this budget. |
| `--kv-cache-cold-max-tokens` | `90000` | Largest single cold-save snapshot; big enough to cache a typical CC initial context in one write, below `--ctx`. |
| `--kv-cache-continued-interval-tokens` | `50000` | **The write-amplification lever.** Each continued checkpoint rewrites the whole live prefix (not a delta), doubled f16→f32. The default 10000 caused a 137 GB write storm; 25000 more than halved the churn. Doubled again to 50000 on 2026-08-10 (#34): over the 0713–0811 window `reason=continued` was still 317 writes / 325.94 GiB, 37% of all KV disk writes. Note the reduction is **not** linear — a longer interval means each individual checkpoint is larger, so halving the checkpoint count does not halve the bytes. |
| `--host 127.0.0.1` | — | Loopback only; the proxy (scripts/ccgw-proxy.sh) is the LAN endpoint. |
| `--model` | `gguf/DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf` | Always set explicitly. The default `ds4flash.gguf` is a symlink that `download_model.sh` repoints to whatever it last downloaded, so an unrelated download would change the served weights. That happened on 2026-09-13. |

These flags serve **DeepSeek-V4.1-Flash-1214**, which replaced `deepseek-v4-flash` on the fable tier
on 2026-12-19 ([measurements and caveats](tuning/deepseek-v4.1-flash-1214.md)).

Left out because they were never measured together with `--ssd-streaming`: `--quality`,
`--warm-weights` and `--batched-session 2`. With one KV session, the main conversation and
sub-agents evict each other's prefix when they interleave: under `deepseek-v4-flash` that caused
54% of KV disk writes (#34). Measure `--batched-session` first if long prompts are often re-read.

The older `deepseek-v4.1-flash` entry was retired on 2026-12-06. Its streaming benchmark is in
[tuning/deepseek-v4.1-flash.md](tuning/deepseek-v4.1-flash.md).

## Memory budget (128 GB)

ds4-server plans 94.02 GiB at ctx 131072, of which 68.50 GiB is the expert cache; swap stayed at
39 MB during the measurements. A larger `--ctx` has not been measured with streaming.

## Server flags (Laguna S 2.1 / mlx_lm.server)

| Flag / key | Value | Why |
|---|---|---|
| `--prompt-cache-bytes` | `40GB` | Caps the *idle* LRU prompt cache only — `mlx_lm/server.py`'s trim only shrinks idle entries toward 0 to make room for active generation, never blocks active memory. Raising it can't worsen the worst case. weights(~67GB)+40GB ≈ 107GB, ~9GB under the ~116GB Metal wired ceiling. |
| `--prompt-cache-size` | `10` | mlx-lm's own default entry-count cap, so shorter conversations aren't evicted by count before the byte cap binds. |
| `concurrencyLimit` (llama-swap) | `5` | The only real cap on *active* generation memory (not covered by the flag above). Raised from the emergency value of 4 — full KV-cost derivation and accepted worst-case risk in [history.md](history.md) (CONFIG, 2026-08-16). |

## Memory budget (Laguna S 2.1)

Weights ~67 GB resident. `sliding_window: 512` on 36/48 layers + `num_key_value_heads: 8` (GQA)
keeps a single request's KV cost to ~48 KB/token — even a maxed-out 262144-token request costs
only ~12.9 GB of active KV memory. Full derivation and incident history: [history.md](history.md).

## Thinking control

- ds4 defaults **every** chat request to HIGH thinking.
- `effort` is nearly inert: `low`/`medium`/`high`/`xhigh` all collapse to HIGH; only `max`
  maps to Think Max. Claude Code's default `xhigh` therefore yields HIGH, unchanged from the
  server default.
- The **model name** is the real switch: `deepseek-chat` = no thinking, `deepseek-reasoner`
  = thinking on, anything else = default HIGH. In thinking mode, client sampling knobs
  (temperature/top_p/top_k) are ignored, like the official API — so accuracy cannot be tuned
  via sampling.

### Think Max (3 conditions, all required)

1. Client sends `reasoning_effort=max` or `output_config.effort=max`
2. Server `--ctx >= 393216` — **not met**: this config runs 131072, so ds4 serves `max` as HIGH
3. Thinking mode on (not `deepseek-chat` / `think:false`)

Claude Code defaults to `xhigh` → HIGH, so normal use is unaffected. Think Max = more reasoning
= slower; a modest accuracy lever for hard planning only.

