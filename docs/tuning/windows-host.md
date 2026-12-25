# Windows host (RTX 5070 Ti 16 GB / 128 GB RAM)

The Mac's problem is one huge model against 128 GB of unified memory. The Windows host's is the
opposite: six models against **16 GB of VRAM**, with 128 GB of ordinary system RAM behind it, on a
PC that is also somebody's desktop. Every decision in
[llama-swap/rtx5070ti-128gb/config.yaml](../../llama-swap/rtx5070ti-128gb/config.yaml) falls out of
that. Values live in that file; only the reasoning is here.

The model behind the haiku, sonnet and subagent tiers is Qwen4-35B-A3B. Why it was chosen, its flags
and its measurements are in [qwen4-windows.md](qwen4-windows.md).

**VRAM placement follows three patterns.** Classify by what the entry actually does, not by
parameter count:

- **Full GPU residency** — no offload, `-ngl` set past the layer count: `Qwen3.5-27B-IQ3_M`,
  `Qwen3.8-27B-UD-Q3_K_XL` and `Lumimaid-v0.2-12B.q4_k_m`. The two 27B models only fit because the
  quant is pushed down to about 3 bits; at Q4 they would not fit at all.
- **MoE expert layers pushed to host RAM** (`--n-cpu-moe`) — `gpt-oss-120b-MXFP4` and
  `Qwen4-35B-A3B-UD-Q4_K_M`. These are the reason 128 GB of system RAM matters, and the `128gb` in
  the host directory's name refers to this class, not to the GPU. Qwen4 also keeps a cache of the
  experts in use on the GPU (`--moe-cache-mib`).
- **Deliberately GPU-free** — `Qwen2.5-7B-Instruct-Q4_K_M` runs `-ngl 0 --device none`. It is the
  always-resident judge in the `forever` group, so occupying **zero** GPU bytes outranks its own
  throughput. The optimizer's 2026/04/05 run proposed a full-offload `-ngl` for it and measured a
  large speedup; that suggestion was rejected outright and never deployed (figures and date in
  [history.md](../history.md)).

`Lumimaid-v0.2-12B.q4_k_m` and `Qwen2.5-7B` carry an `--override-tensor` `ffn_*_exps` regex despite
being dense models with no `exps` tensors for it to match. This is **likely a no-op** left over from
the optimizer applying the flag uniformly — unconfirmed: verifying it means reading
`llama-server`'s startup tensor-allocation log and checking whether any tensor is redirected. Do not
remove it on the strength of this paragraph alone.

**KV quantization does not follow the group config.** The four `heavy` members alone use three
different policies:

- `-ctk q4_0 -ctv q4_0` — the two 27B models. With all their weights on the GPU it is the only lever
  left that makes their context fit, and `q4_0` is as far as llama.cpp goes.
- `--cache-type-k q8_0 --cache-type-v q8_0` — `gpt-oss-120b-MXFP4`. It can afford the larger KV type
  because its context is the smallest in the file.
- **No KV quantization** (f16 default) — `Qwen4-35B-A3B`, which has room because its experts are
  mostly in RAM, plus `Qwen2.5-7B` and `Lumimaid`.

## Why the context window is 102400, and why the floor is here

`CLAUDE_CODE_AUTO_COMPACT_WINDOW` is one global value, so it is the *smallest* routed tier that
sets it. That floor lives on this host, not the Mac: the opus tier reaches ~115k with APC on, and
the fable tier runs `--ctx 131072`. The number is measured on both ends — llama.cpp preallocates
the KV for `--ctx-size` at load, but on Windows the driver falls back to host RAM instead of
failing, so only a real prompt of the target length shows whether a context can be served.

- **100k works with room to spare** on the routed Qwen4 entry
  ([speed table](qwen4-windows.md#speed)).
- **128k is not known to work.** A Qwen4 setting with a fuller GPU (30 layers' experts on the CPU,
  2,880 MiB cache, `--ctx-size 131072`) dropped to about 600 tok/s on a 128k prompt. The adopted
  setting has not been tried at that size, so raising the window starts with that measurement.
- **The 27B fails at 128k.** Prefill starts at 435 tok/s and decays to 33 over the prompt with VRAM
  pinned at 15,946 MiB: the KV crosses the ceiling as it fills, and every further block pages over
  PCIe. A dense model at this VRAM has nowhere left to take the memory from.

One entry serves haiku, sonnet and the subagent route alike. The `heavy` group is `exclusive`, so
a second model there would be swapped in and out on every call that named it — with an exclusive
group, two backends are strictly worse than one, and that holds for the subagent route as much as
for haiku.

Claude Code compacts at up to 77,400 tokens of that window
([how it is computed](env-vars.md#where-auto-compact-starts)). Through the gateway, a cold
prompt of 84,000 tokens started answering after 23 s on Qwen4, and loading the model takes about 9 s
more. The LiteLLM `timeout` stays at 600 s because the entry has a single slot: a request from one
tier waits while another tier's is being generated.

**Concurrency.** `gpt-oss-120b`, `Qwen3.8-27B` and `Qwen4-35B-A3B` pin `--parallel` to a single slot;
`Qwen2.5-7B` raises it, which it can afford because it is CPU-resident and never contends for the
GPU. The other two leave the flag unset and take llama.cpp's default.

**Group roles** carry the exclusivity policy that the Mac side gets for free:

| Group | Policy | Purpose |
|---|---|---|
| `heavy` | `swap: true`, `exclusive: true` (4 models) | Large models, one loaded at a time |
| `light` | `swap: false`, `exclusive: true` (1 model) | Small models that need not evict each other on swap |
| `forever` | `persistent: true`, `exclusive: false` (1 model) | Keeps the judge model loaded permanently |

The Mac config has no `groups:` block at all and relies on llama-swap's default
single-active-model behavior — with mutually exclusive backends there is nothing to arbitrate.
Here the judge must stay loaded beside whichever large model is in use, which is what forces the
Windows side to state the policy.
