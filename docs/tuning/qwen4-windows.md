# Qwen4-35B-A3B on the Windows PC (RTX 5070 Ti 16 GB / 128 GB RAM)

Measured 2026-12-22 and 2026-12-23 against Qwen3.8-27B, which served the haiku, sonnet and subagent
tiers (#101). The summary is in [tuning.md](../tuning.md#qwen-generations-on-the-windows-pc). The Mac
measurements of the same model are in [qwen4.md](qwen4.md).

| | Qwen4-35B-A3B | Qwen3.8-27B |
|---|---|---|
| Entry | `Qwen4-35B-A3B-UD-Q4_K_M` | `Qwen3.8-27B-UD-Q3_K_XL` |
| Architecture | MoE, 3B active | dense |
| KV cache | f16 (llama.cpp default) | q4_0 |

Both ran on the official llama.cpp prebuilt b13572 at `--ctx-size 102400`.

## The limit: the PC must stay usable

The PC runs VS Code, the Claude app and several Claude Code sessions while the model serves.

- **VRAM: at least 2,000 MiB free at peak.** Of the card's memory, 15,996 MiB can be used. The
  desktop alone was seen using up to 1,466 MiB in the daytime and about 700 MiB at night, when the
  tests ran. So every "left in daytime use" figure below is calculated, not observed: 15,996 minus
  the server's own use minus 1,466. Opening more programs lowers it further.
- **CPU: the server runs at low priority** (`--prio -1`, 8 threads), so other programs go first.
- **RAM:** at least 61,780 MiB stayed free during the Qwen4 runs, with the usual sessions running.

Filling the VRAM is also slower, not only unpleasant. Before the limit was set, a Qwen4 setting that
peaked at about 15,735 MiB read a 100k prompt at 789 to 868 tok/s. Freeing about 1,000 MiB raised
that to over 3,500.

## Speed

Two runs each. Peak is the use of the whole GPU, desktop included, measured at night.

| Setting | Prefill 53k | Decode 53k | Prefill 100k | Decode 100k | Peak, MiB | Left in daytime use |
|---|---|---|---|---|---|---|
| **Qwen4, adopted**: 36 layers' experts on the CPU, 3,072 MiB cache | 3407, 3435 | 94.1, 99.7 | 3309, 3299 | 94.6, 95.5 | 12,948 | about 2,300 |
| Qwen4: 33 layers, 2,880 MiB cache, `-ub 2048` | 3042, 2494 | 98.4, 94.7 | 2360, 2332 | 96.3, 96.9 | 13,794 | about 1,400 |
| Qwen4: 36 layers, 3,840 MiB cache | 3697, 3168 | 94.8, 97.8 | 2957, 2925 | 85.6, 78.6 | 13,888 | about 1,300 |
| Qwen4: 33 layers, 2,400 MiB cache | 3757, 3354 | 90.5, 96.7 | 3269, 3329 | 84.8, 92.0 | 14,120 | about 1,100 |
| Qwen4: 30 layers, 1,440 MiB cache | 3813, 3478 | 81.4, 90.5 | 3523, 3540 | 83.4, 85.6 | 14,656 | about 600 |
| 27B, former production flags (MTP) | 1541, 1544 | 55.7, 57.0 | 1276, 1270 | 51.4, 53.1 | 15,776 to 15,877 | almost none |
| 27B, no MTP, 25 layers' FFN on the CPU | 1340, 1326 | 13.2, 13.1 | 1121, 1121 | 15.2, 15.2 | 13,424 | about 1,800 |

Speeds are tok/s. On a 13k prompt the adopted setting ran at 2917 and 3156 prefill, 104.0 and 107.4
decode; the 27B's former production flags ran at 1836 and 1857, 90.1 and 89.6.

Being a MoE model is what makes Qwen4 fit. Most of its expert weights stay in ordinary RAM and the
GPU holds a cache of the ones in use. The 27B needs all its weights for every token, so each layer
moved off the GPU costs decode speed directly.

### Flags

The values are in [config.yaml](../../llama-swap/rtx5070ti-128gb/config.yaml).

| Flag | Why |
|---|---|
| `--n-cpu-moe 36`, `--moe-cache-mib 3072` | The only setting tried that leaves 2,000 MiB, at no real cost in speed |
| `--moe-cache-cpu-share 0` | Part of the measured setting |
| `-b 4096 -ub 4096` | Reads long prompts faster than 2048 (see the `-ub 2048` row above) |
| `-ot per_layer_token_embd=CPU` | Keeps the large n-gram embedding table out of VRAM |
| `--load-mode none` | Loads the weights into RAM instead of mapping the file |
| `--prio -1`, `-t 8` | Leaves the CPU to the desktop |

## Coding tasks

The seven tasks of [benchmarks/](../../benchmarks/README.md), two runs each: 32,000 output tokens per
request, no new request after 20 minutes, model code executed in a container without network. Qwen4
ran the adopted setting at effort `high`; the 27B ran its former production flags at `xhigh`, plus
`--load-mode none --prio -1`.

Tests passed, both runs added together:

| Task | Qwen4 `high` | 27B `xhigh` |
|---|---|---|
| Bug repair: ledger (50) | 43 | **45** |
| Bug repair: confy (102) | **98** | 60 |
| Bug repair: kvlog (68) | 65 | **67** |
| Bug repair: taskq (78) | **76** | 14 |
| **Bug repair, total (298)** | **282** | 186 |
| Specification: sheet (66) | **64** | 33 |
| Specification: cron (60) | **57** | 30 |
| Specification: jsonpatch (74) | **74** | 0 |
| **Specification, total (200)** | **195** | 63 |
| **All tasks (498)** | **477** | 249 |
| Total time | 4,018 s | 9,691 s |

- **All 14 Qwen4 runs finished on their own.** Of the 27B's, 5 finished, 2 passed the 20 minutes
  (both with every test passing) and 7 were cut off at the 32,000-token limit.
- **The 27B writes good code when it finishes.** In the 7 runs that were not cut off it passed 223
  of 232 tests, against 217 for Qwen4 on the same runs, in 6,374 s against 1,491 s.
- **The 27B at `medium` was not measured.** It would probably be cut off less often. It would not
  change the choice, because even with less VRAM left free than Qwen4 it decodes at about 15 tok/s.
- **Two runs per task is a small sample.** Differences of a few tests mean nothing.

## Reasoning effort

Checked against llama.cpp directly:

| Model | Accepted `reasoning_effort` | Rejected |
|---|---|---|
| Qwen4-35B-A3B | `low`, `high`, `xhigh`, `off`, `none`, or not sent | `minimal`, `medium`, `max`: HTTP 400 |
| Qwen3.8-27B | every value | none |

`xhigh` is accepted but should not be used: on the Mac it ended most coding runs at the output limit
([qwen4.md](qwen4.md#reasoning-effort)).

So the entry loads its own copy of the chat template through `--chat-template-file`. It is the
GGUF's built-in template with this added right after the line that sets `reasoning_effort`:

```jinja
{%- if reasoning_effort in ('medium', 'max', 'xhigh') -%}
    {%- set reasoning_effort = 'high' -%}
{%- elif reasoning_effort == 'minimal' -%}
    {%- set reasoning_effort = 'low' -%}
{%- endif -%}
```

With it every value returns HTTP 200 on both `/v1/chat/completions` and `/v1/responses`, and `none`
still turns thinking off. The file sits next to the model, outside this repository. When the GGUF is
downloaded again, take the template from it and add the lines above.

The mapping is in the template because the gateway cannot do it. With LiteLLM 1.114.0 in front of a
stand-in backend:

- Claude Code's `medium` arrives as `medium`, even when the route sets its own `reasoning_effort`.
- `xhigh` and `max` arrive as `xhigh` when the route sets `supports_xhigh_reasoning_effort: true`,
  and as `high` when it does not.
- A request with a fixed thinking budget goes to `/v1/responses`, not `/v1/chat/completions`.
- The client's `max_tokens` is passed on unchanged. The route's `max_tokens: 8192` does not cap it.

## Decision

**The haiku, sonnet and subagent tiers run on Qwen4 (2026-12-23).** It is the only setting tried that
keeps the desktop usable, and it also won on speed and on finished coding work.

Checked before the switch, in daytime use, with LiteLLM 1.114.0 on this PC in front of llama-swap
and requests shaped like Claude Code's:

- Every effort value, disabled thinking, a fixed thinking budget and a tool call all worked.
- A cold 84,000-token prompt started answering after 23 s and gave the right answer.
- A 10,000-token output was not cut at the route's 8,192.
- VRAM peaked at 13,797 MiB with the desktop using about 1,560, which left **2,199 MiB**.
- On 2026-12-25 other programs were using 2,214 MiB before the model loaded. That left **1,735 MiB**,
  below the 2,000 MiB limit, with short prompts only. The model itself used no more than before.

To go back, point the route in `litellm-server/config.yaml` at `Qwen3.8-27B-UD-Q3_K_XL` again. Its
entry is unchanged.

Not checked: how the desktop feels while Qwen4 generates in daytime use, and prompts longer than
100k.
