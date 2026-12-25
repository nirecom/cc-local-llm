# Qwen3.8 on the M5 Max 128 GB

The MTP, memory and quantization measurements behind the Qwen3.8 entries. How the generations
compare: [tuning.md](../tuning.md).

## MTP speculative decoding (Qwen3.8-27B)

The whole Qwen3.8-27B family runs on **`mlx_vlm.server`**, not `mlx_lm.server`. mlx-lm ships
no `qwen3_5_mtp` module at all — pointing `--draft-model` at an MTP adapter there fails with
`Model type qwen3_5_mtp not supported` — and its native-MTP PR ([ml-explore/mlx-lm#990]
(https://github.com/ml-explore/mlx-lm/pull/990)) is still unmerged. mlx-vlm has the drafter
(`mlx_vlm/speculative/drafters/qwen3_5_mtp/`), and Qwen3.8-27B is itself multimodal
(`Qwen3_5ForConditionalGeneration`), so mlx-vlm is its proper home. Installed by
[install/mac/mlx-vlm.sh](../../install/mac/mlx-vlm.sh); the two packages coexist as separate
uv tools, so Laguna keeps using mlx-lm untouched.

The **non**-MTP entries stay on the same server on purpose: with only the drafter differing,
the A/B below is controlled rather than a comparison of two different runtimes.

Measured on this Mac, 8bit, 27-token prompt / 59-token completion, identical output text:

| Entry | decode | prefill | peak mem | drafter |
|---|---|---|---|---|
| `qwen3.8-27b-8bit` | 17.9 tok/s | 183 tok/s | 29.8 GB | — |
| `qwen3.8-27b-8bit-mtp` | **36.6 tok/s** | 211 tok/s | 30.8 GB | 36/44 accepted (82%) |

**2.0x on generation for ~1 GB.** MTP does not help prefill — the target still does one full
forward pass — so the prefill column differs only by run-to-run noise.

Two behavioural differences from `mlx_lm.server` shape the flags in
[llama-swap/m5-max-128gb/config.yaml](../../llama-swap/m5-max-128gb/config.yaml):

| Flag / key | Value | Why |
|---|---|---|
| `--draft-kind` | `mtp` | Auto-detection from the adapter's `model_type` exists, but `--help` documents `mtp` as the Gemma 4 family; pinning it explicitly keeps the pairing from silently falling back to `dflash`. |
| `useModelName` (llama-swap) | the `--model` path | The **opposite** of the `laguna-s-2.1` quirk. mlx_vlm.server registers the loaded model under its `--model` path and resolves any other body `model` as an HF repo id (401). `${env.HOME}` does expand here. |
| `--max-num-seqs` | `3` | Matches `concurrencyLimit`, bounding peak memory at the server as well as the swapper. |
| *(no `--prompt-cache-*`)* | — | mlx-vlm has no equivalent flags — its prefix cache is a different mechanism (APC), enabled per entry through `env:` rather than a flag. See "Prefix caching (APC)" below: it turns a continuation turn from minutes into ~1 s, and halves the reachable context. |

`jinja2` is a missing dependency in mlx-vlm's `requirements.txt`, so the installer adds it with
`--with jinja2`. Without it the server starts and passes `/health`, then fails **every**
completion with `apply_chat_template requires jinja2 to be installed`.

## Qwen3.8-Flash-Next (3bit)

All numbers below come from `mlx_vlm.server`'s llama.cpp-shaped `timings` block, which is
attached **only to non-streaming responses** — a streaming client sees none of it, so every
measurement here has to be taken with `stream: false`.

### Baseline, and where MTP stops paying

Same server, same 3bit checkpoint, identical output text; the only difference is the drafter:

| Entry | prompt | prefill | decode | peak mem | drafter |
|---|---|---|---|---|---|
| `qwen3.8-flash-next-3bit` | 27 tok | 298 tok/s | 36.6 tok/s | 89.7 GB | — |
| `qwen3.8-flash-next-3bit-mtp` | 27 tok | 299 tok/s | **52.9 tok/s** | 91.2 GB | 21/21 (100%) |
| `qwen3.8-flash-next-3bit` | 35,797 tok | 1098 tok/s | 30.2 tok/s | 96.5 GB | — |
| `qwen3.8-flash-next-3bit-mtp` | 35,797 tok | 1069 tok/s | **35.0 tok/s** | 98.1 GB | 186/214 (87%) |

**1.44x at a short prompt, 1.16x at 36k.** The variable is context length, and nobody sets it:
a Claude Code session accumulates history on its own, so it drifts from the first row to the
second without anyone touching a flag. What decays along the way is acceptance (100% → 87%) —
the drafter guesses less well the more history conditions it. The ~1.5 GB still pays at both
ends, but the number to size expectations from is the 36k row, since that is where a working
session spends its time.

### Peak memory vs context

`peak_memory` is a **process-lifetime high-water mark** — no `reset_peak_memory` call exists
anywhere in mlx-vlm — so a curve is only valid if the cases run in ascending context order on a
single model load. Measured that way, non-MTP entry:

| prompt_n | peak mem | prefill | decode |
|---|---|---|---|
| 10,434 | 93.3 GB | 1406 tok/s | 32.9 tok/s |
| 36,319 | 96.5 GB | 1083 tok/s | 29.7 tok/s |
| 72,434 | 101.5 GB | 788 tok/s | 25.7 tok/s |
| 103,434 | 105.7 GB | 605 tok/s | 23.0 tok/s |

The four points are a straight line, so the whole tier reduces to two numbers:
`peak = intercept + per-token cost × context`. Least squares gives **134 KB per token of
context, on an intercept of 91.8 GB** — the intercept being what is resident regardless of
context length (weights, mostly), the per-token cost being what each further token adds.

Those two numbers are the entire ceiling story, because the reachable context is
`(limit − intercept) ÷ per-token cost` and nothing else. Metal reports
`recommendedMaxWorkingSetSize` = 115.45 GB, so the hard ceiling is ~176k tokens and a practical
112 GB budget stops at ~151k — **well short of the checkpoint's native 262,144**. Raising it
means lowering one of the two, and only the per-token cost is movable by a flag.

Same actor, same non-action: a session on this tier arrives at ~151k by running long enough, and
nothing on the client side knows it should stop there. The checkpoint advertises 262,144, and
`CLAUDE_CODE_AUTO_COMPACT_WINDOW` ([env-vars.md](env-vars.md#client-env-vars-claude-code)) is a single global
value — so the ceiling that has to be honoured is the smallest one across the tiers actually in
use, not ds4's.

Only about a fifth of that per-token cost is cache. `config.json` gives `full_attention_interval: 4`
over `num_hidden_layers: 48` → 12 full-attention layers; at `num_key_value_heads: 2` ×
`head_dim: 256` × (K,V) × 2 bytes that is 24.6 KB/token, plus ~3.1 KB/token of QSA `index_keys`,
which `QSAKVCache` carries alongside K and V. The remaining ~106 KB/token is **prefill scratch**:
`QSAIndexer.from_projected` builds its block scores in float32 across the whole key length for
every chunk, so that term scales with `--prefill-step-size` (2048 by default, unset here) rather
than with the model.

That split is what decides which lever moves the ceiling. Halving the prefill step attacks the
dominant term; `--kv-bits 4` reaches only the 24.6 KB portion, because `QSAKVCache.to_quantized`
passes `index_keys` through unquantized. Same 4-point curve, same ascending order, one flag
changed:

| Setting | per token | intercept | hard ceiling | at 112 GB | peak at 103k |
|---|---|---|---|---|---|
| `--prefill-step-size 2048` *(mlx-vlm default)* | 134 KB/tok | 91.8 GB | ~176k | ~151k | 105.7 GB |
| `--prefill-step-size 1024` | **85.5 KB/tok** | 91.1 GB | **~298k** | ~256k | 99.6 GB |
| `--kv-bits 4` *(estimate, unmeasured)* | ~116 KB/tok | — | ~204k | ~174k | — |

The prediction from the code reading was ~85 KB/token and the measurement is 85.5, which is the
confirmation that the fp32 indexer scratch — not the cache — is what fills the machine. **The
native 262,144 clears outright at the hard ceiling**, and a 112 GB budget lands within ~6k of it.

What it costs is prefill throughput, and less than the halved step suggests:

| prompt_n | 2048 | 1024 | delta |
|---|---|---|---|
| 10,434 | 1406 tok/s | 1282 tok/s | −8.8% |
| 36,319 | 1083 tok/s | 1006 tok/s | −7.1% |
| 72,434 | 788 tok/s | 761 tok/s | −3.4% |
| 103,434 | 605 tok/s | 599 tok/s | −1.1% |

The penalty **shrinks as the context grows** — it is largest where memory was never the problem
and nearly free at the lengths that motivated the change. Decode is unchanged within run-to-run
noise at all four points. `--kv-bits` stays unmeasured and unattractive by comparison: it buys
less ceiling, and it would stack quantization error on already-3bit weights.

The remaining question was whether the drafter gives that headroom back. Three conditions at the
same 103,434-token prompt — byte-identical, so the only variables are the two flags:

| Condition | peak | prefill | decode | drafter |
|---|---|---|---|---|
| step 2048, no drafter | 105.7 GB | 605 tok/s | 23.0 tok/s | — |
| step 1024, no drafter | 99.6 GB | 599 tok/s | 23.6 tok/s | — |
| step 1024, MTP | 101.2 GB | 653 tok/s | **28.2 tok/s** | 31/32 |

**The drafter costs 1.6 GB against the 6.1 GB the flag freed**, so the two compose. A fifth
point closes the extrapolation instead of leaving it as one:

| prompt_n | peak mem | prefill | decode | drafter |
|---|---|---|---|---|
| 103,434 | 101.2 GB | 627 tok/s | 27.8 tok/s | 31/32 |
| 155,049 | 105.6 GB | 489 tok/s | 22.6 tok/s | 31/32 |

85.3 KB per token between those two against the 85.5 fitted below 103k — the line does not bend.
Intercept 92.4 GB, so the ceilings are measured rather than guessed: **~270k hard, ~230k on a
112 GB budget**. Native 262,144 clears the hard ceiling by about 0.8 GB, which is not margin
worth relying on; plan against ~230k, and halving the step again is the obvious next candidate.

That fifth point had to be measured twice. The first attempt read 109.6 GB and made the line look
like it bent upward — but it ran on the process that had just timed out on a 200k prompt, and
`peak_memory` is a **process-lifetime** high-water mark, so it had inherited that partial
prefill's peak. This is the ascending-order rule above, restated: any earlier allocation in the
process contaminates the reading, and whether the request that caused it succeeded makes no
difference. Evicting the model first — any request to another llama-swap entry does it — and
re-measuring gave 105.6 GB.

The ceiling that binds first is no longer memory, though. A 200,000-token prompt came back with
`Timed out waiting for 600s for the next generated token` — `MLX_VLM_TOKEN_QUEUE_TIMEOUT`, not an
allocation failure. Prefill falls from 1,406 tok/s at 10k to 489 at 155k, where a single turn
already costs 317 s. So the clock stops somewhere between 155k and 200k while memory still has
room to ~230k, and no flag in this file moves that — only not re-prefilling the prefix does,
which is the next section.

That 600s is a fixed default rather than a real limit, so the entry now sets
`MLX_VLM_TOKEN_QUEUE_TIMEOUT=3600` and the prompt completes: 206,819 tokens at 288.6 tok/s of
prefill, 717 s, peak 109.7 GB against the 115.45 GB ceiling — 0.3 GB off the 109.4 the memory
line predicts. Native 262,144 would take past 1,100 s at that rate. Note this measurement needs
APC off, since its second copy of the KV puts 200k at 126.5 GB. The two are mutually exclusive:
~230k at roughly twelve minutes a turn, or ~115k at 1.3 s. Only the latter is a usable tier, and
auto-compact keeps prompts to about 77,400 in either case
([how it is computed](env-vars.md#where-auto-compact-starts)).

Two cautions on that last row. The prefill figure is *higher* than the no-drafter run, which MTP
cannot cause — the target still does one full forward pass — so read it as run-to-run noise, not
an effect. And 31/32 acceptance does not generalise: the task was listing consecutive shard
names, which is about the friendliest thing a drafter can be asked to predict, over only 32 draft
tokens. The 87% at 36k is the more honest number to plan against.

### Prefix caching (APC)

Off by default and not reachable by flag: `RuntimeConfig.apc_enabled` defaults to `False`, its env
override `APC_ENABLED` defaults to `"0"`, and `mlx_vlm/server/cli.py` exposes nothing. `PATCH
/v1/settings` looks like a way in and is not — it answers `applied: {apc_enabled: true}`,
`rejected: []`, `reload_kinds: ["text_generation"]`, and `/health` still reports
`apc_enabled=false` once the reload finishes. `apc.from_env` does honour `overrides["enabled"]`,
so the model-load path simply never re-runs. Treat it as **startup-only** and set it through the
entry's `env:` block in [llama-swap/m5-max-128gb/config.yaml](../../llama-swap/m5-max-128gb/config.yaml),
which llama-swap does pass to the model process.

Turned on, against a 96,140-token corpus on `qwen3.8-flash-next-3bit-mtp`:

| Case | cache_n / uncached | peak | wall |
|---|---|---|---|
| cold | 0 / 96,140 | 102.6 GB | 145.1 s |
| continuation (prior turn + new question) | 96,140 / 39 | 110.7 GB | **1.3 s** |
| cold, 134,425 tokens | 0 / 134,425 | 115.2 GB | 338.9 s |
| continuation of that | — | — | **Metal OOM, HTTP 500** |

Three things decide whether this helps or hurts.

**The mode is `exact`, not `block` — on both mlx-vlm tiers.** `apc_adapters.apc_block_eligible`
matches on exact type (`type(cache) in {KVCache}`), so Flash-Next's `QSAKVCache` fails it by being
a *subclass*, and the 27B fails it too because its `make_cache` mixes `ArraysCache` into the
linear layers. `PrefixCachePlan.strategy` returns `"block"` only when **every** layer is
block-eligible, so both models fall to `"checkpoint"`, which `legacy_mode` maps to `"exact"`: a
whole-prefix snapshot, restored only on a full prefix match. That makes `APC_NUM_BLOCKS` the wrong
knob; the ones that apply are `APC_EXACT_CACHE_ENTRIES` and `APC_EXACT_MIN_TOKENS` (default 16).
`--kv-bits` does not open the block path either — `generate/common.py` skips any cache setting
`preserve_auxiliary_kv_state`, which `QSAKVCache` sets precisely so the quantizers cannot drop its
`index_keys`.

**One entry is enough, and it is not the obvious one.** Each request stores *two* snapshots: a
checkpoint at `n-1` tokens during prefill, then the full `n` at the end. Lookup caps candidates at
`len(prompt) - 1`, so the two are not interchangeable — the `n-1` entry can only ever serve a
byte-identical resend, and the full-length one can only ever serve a *longer* prompt, i.e. a
continuation. The full-length store lands last, so at `APC_EXACT_CACHE_ENTRIES=1` it is the one
that survives eviction, which is exactly the entry an append-only conversation needs. A second
entry buys only the identical-resend case and tolerance for one interleaved unrelated request
(a parallel session or a subagent) — at the price below, per entry.

**The price is a second copy of the KV cache.** An exact snapshot is a clone of the live cache, so
it costs what the cache costs: 8.1 GB measured over 96,140 tokens, 84 KB/token against the KV's
own 85.3. That doubles the slope of the memory line — `peak ≈ 92.4 GB + 170.6 KB/token` instead of
85.3 — and so **halves the reachable context: ~135k hard, ~115k on a 112 GB budget**, against the
~270k/~230k of the same entry with APC off. The 134,425-token continuation above is that ceiling
being hit: `kIOGPUCommandBufferCallbackErrorOutOfMemory`, mid-request, after the prompt was
accepted. `APC_DISK_PATH` adds an SSD tier holding exact snapshots too
(`_DiskExactCacheSnapshot`), but it is a second tier rather than a replacement, so it does not by
itself lower the resident cost.

The trade is worth taking on this model — the context it gives up costs twelve minutes a turn to
use, which no interactive tier can spend — but it
changes the failure mode, which is why it is on the `used_by: []` candidate entry and not yet on a
routed tier. Without APC an over-long prompt is slow; with it, a prompt past ~115k returns HTTP
500 with no tokens at all. A routed tier needs that bound enforced upstream first.

APC is also what makes the proxy's prompt normalization
([architecture.md](../architecture.md#why-prompt-normalization)) pay off here: an exact-mode hit needs
the prefix to match token-for-token, so a timestamp or a git line that moves between turns costs
the whole 145 s. Before APC there was no prefix cache for a stable prefix to hit, and the
normalization only earned its keep on the ds4 tier, which keeps its own KV cache via
`--kv-disk-dir`.

### What the memory line costs a re-quantization

The measured line above is not just an operating limit; it is the constraint that picks the
quantization recipe. With APC on, `peak ≈ weights + 3.1 GB + 170.6 KB/token`, and a routed opus
tier has to hold `CLAUDE_CODE_AUTO_COMPACT_WINDOW` — 102400, of which about 77,400 tokens
actually reach the backend — inside the 112 GB practical budget. Every gigabyte spent on weights is
therefore about 6k tokens of reachable context.

| build | weights | reachable, APC off | reachable, APC on |
|---|---|---|---|
| uniform 3bit/g32 (the build that repeats) | 83.2 GiB | ~229k | ~115k |
| mixed, routed experts 3bit/g64 | 84.8 GiB | ~209k | ~105k |
| mixed, experts up/gate 3bit + down 4bit | 89.5 GiB | ~150k | ~75k |
| `pipenetwork/…-MLX-mixed-4_8bit` verbatim | 98.9 GiB | ~32k | ~16k |

Only the first two clear 77,400 tokens with margin. The 89.5 GiB variant falls just short, and the upstream 4/8-bit build cannot serve the tier at all. That is why the adopted
recipe drops **only** the routed experts to 3 bits and keeps everything else at the published
mixed-precision allocation, rather than taking a publisher's build as-is or spending bits on the
expert `down` projections.

The bit budget is not what was wrong with the uniform build. At `bits + 32/group_size`, uniform
3bit/g32 is 4.03 effective bits per weight — *more* than the 3.705 of unsloth's UD-IQ3_XXS GGUF,
which does not repeat. The failure is where the bits sit: a uniform pass spends the same 3 bits on
the routers, the QSA indexer and the PLE n-gram table as on the routed experts, and those three
make discrete decisions that a 3-bit grid inverts. The adopted recipe leaves routers and indexer
in bf16, puts the PLE table at 4bit/g32, and buys that back from the experts, landing at 4.094
bpw / 85 GB — within 1.8 GB of the build it replaces.

Two mechanical notes for anyone re-running the conversion. `mlx_vlm`'s
`quant_utils.wrapped_predicate` silently skips any module whose input dim the default
`group_size` does not divide, unless the predicate's return dict carries `fallback_group_size` —
an explicit `group_size` alone is not enough. PLE shard rows are 160 wide, so omitting that key
leaves 51.2B parameters in bf16 and the build comes out at 7.269 bpw / 150 GB with no error
raised. And `conv1d` / patch-embed weights have no `to_quantized` at all; ~0.3 GiB staying bf16
there is expected, not a miss.

