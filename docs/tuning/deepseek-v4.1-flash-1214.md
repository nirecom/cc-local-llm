# DeepSeek-V4.1-Flash-1214 on the M5 Max 128 GB — evaluation

Measured 2026-12-18 to 2026-12-19 with ds4 `f9d70f7`. **Status: adopted 2026-12-19** as the fable
tier, replacing `deepseek-v4-flash`. The comparisons below are the evidence for that switch.

## Result

Compared with `deepseek-v4-flash`, the fable tier at the time:

- **Coding quality: no difference found.** Both passed every hidden test in six Claude Code runs each.
  The tasks were too easy to separate the two models, so this does not show that they are equal.
- **Long cold prompts: 1214 is about 3x faster** to the first token (116 s vs 376 s at 78k tokens).
- **Generation: 1214 is slower**, by about 23% on short prompts and 10-23% on long ones.
- **Total time on the coding tasks: about the same** (4,878 s vs 4,748 s, including runs stopped at
  the time limit).
- **128K context fits**: 94 GiB planned, and swap stayed at 39 MB.
- **DSpark: leave it off.** It gave no clear gain and made a long prompt slower to start.

## Build choice

| Option | Outcome |
|---|---|
| ds4 (antirez), Q2 | Chosen. ds4 already served `deepseek-v4-flash` here. |
| MacSeek | Rejected: too few GitHub stars to rely on. |
| unsloth quantization | Not downloaded or tested. Its quantization varies by layer, while ds4's 1214 Q2 uses one recipe for all layers. No direct comparison of the two was found. |
| Mixed Q2/Q4, as used by `deepseek-v4-flash` | Not published for 1214. ds4 offers only Q2 and MXFP4. |

ds4's Q2 recipe: expert gate/up IQ2_XXS, expert down Q2_K, attention and shared experts Q8_0,
Engram FP8.

| File in `~/git/ds4/gguf/` | Bytes | SHA-256 (verified) |
|---|---|---|
| `DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf` | 365,713,686,528 | `72090daaef7e4337a7a2800cb9cc5a4293feadac97215a7bae8746ee4bc474c9` |
| `DeepSeek-V4.1-Flash-1214-DSpark.gguf` (third-party conversion, `kelsey1337` on Hugging Face) | 8,633,942,016 | `a9581cf8d70b8b5b9c009375a3f50e37400fb99a7378987a43ed7c1b0c750c61` |

The served entry pins `--model` to the Q2 file and does not use the `ds4flash.gguf` symlink.

## Server flags used

| Flag | Value | Why |
|---|---|---|
| `--ssd-streaming` | on | The weights are 365.7 GB, so most routed experts have to be read from SSD. Engram is always read from disk. |
| `--ssd-streaming-cache-experts` | unset | The automatic budget worked without swapping. |
| `--ctx` | `131072` | Claude Code compacts at up to 77,400 tokens by its own count ([how it is computed](env-vars.md#where-auto-compact-starts)). ds4 counts the same text as more tokens, so the server needs room above that. The first runs used 32768. |
| `--kv-disk-dir` | `~/Library/Caches/ds4-server/kv-v4.1-flash-1214` | Separate directory, so that no other model's prefix can be reused. |
| `--kv-disk-space-mb` | `8192` | Limits the space used by the KV cache on disk. |
| `--kv-cache-cold-max-tokens`, `--kv-cache-continued-interval-tokens` | `90000`, `50000` | Same values as `deepseek-v4-flash`. Set for the 128K run only. |

The client window stays at 102400 for every tier; see
[windows-host.md](windows-host.md#why-the-context-window-is-102400-and-why-the-floor-is-here).

### Memory plan (from the server log)

| Part | 128K, DSpark off | 32K, DSpark on |
|---|---|---|
| Resident (non-expert) weights | 9.37 GiB | 9.37 GiB |
| KV | 0.79 GiB | 0.21 GiB |
| Buffers | 8.24 GiB | 7.70 GiB |
| Expert cache | 68.50 GiB | 69.50 GiB |
| Prefill reserve | 7.12 GiB | 7.12 GiB |
| DSpark drafter | — | 8.10 GiB |
| **Total** | **94.02 GiB** | **102.00 GiB** |

## Speed against deepseek-v4-flash

Same prompts through `/v1/chat/completions` with streaming, one run each. The long prompts were
cold, meaning nothing could be reused from the KV cache.

| Prompt | 1214: first token | flash: first token | 1214: generation | flash: generation |
|---|---|---|---|---|
| Code A, 512 tokens out | 3.1 s | 1.3 s | 22.78 tok/s | 29.10 tok/s |
| Code B, 512 tokens out | 3.7 s | 0.9 s | 22.38 tok/s | 29.78 tok/s |
| about 78,300 tokens in, 300 out | 116.1 s (674 tok/s) | 375.8 s (208 tok/s) | 20.35 tok/s | 22.71 tok/s |
| about 101,800 tokens in, 300 out | 189.3 s (538 tok/s) | 528.1 s (193 tok/s) | 17.55 tok/s | 22.88 tok/s |

Input speeds in parentheses are prompt tokens divided by time to first token. Both models are in
line with the ds4-bench 100k results in [deepseek-v4.1-flash.md](deepseek-v4.1-flash.md)
(205 tok/s for flash, 549 tok/s for the older V4.1 build).

The servers were not configured identically. Flash ran as its llama-swap entry, with `--quality`,
`--ctx 393216` and two batched sessions; 1214 ran without `--quality` and with one session. The
comparison is therefore between the two setups, not the models alone. How much each flag
contributes to the prefill gap was not measured.

## Coding tasks

Claude Code ran each task in an isolated directory, and tests the model never saw then graded the
result. Each task ran twice, with a 20-minute limit.

| Task | Hidden tests | 1214: time | flash: time |
|---|---|---|---|
| Fix bugs across a small package | 16 | 311 s, 318 s | 679 s, 445 s |
| Write a cron parser from a spec | 17 | 1,200 s*, 1,200 s* | 1,040 s, 1,200 s* |
| Add a feature across several files | 16 | 978 s, 870 s | 711 s, 672 s |

Every run passed all of its tests. `*` marks a run stopped at the limit: the code on disk was
already correct, but Claude Code had not finished.

- 1214 was faster on the bug fixes and slower on the other two tasks.
- These tasks use short contexts, so they do not show 1214's long-prompt advantage.
- Telling the models apart on quality needs harder tasks, ideally real work from this machine.

## DSpark (speculative decoding)

Measured at 32K context and temperature 0 unless noted. Generation speed in tok/s.

| Test | Off | On | Off, repeated |
|---|---|---|---|
| Warm-up, 128 tokens | 15.55 | 14.37 | 16.08 |
| Code A | 23.02 | 19.13 | 18.89 |
| Code B | 23.02 | 20.45 | 18.81 |
| Code A, default temperature | 21.07 | 20.51 | — |
| After a 14,290-token prompt | 20.85 | 17.29 | — |
| Time to first token for that prompt | 34.3 s | 50.6 s | — |
| 6,000-token generation | 20.80 | 20.97 | — |

- The same test with DSpark off varied by about 18% between runs. The cause is unknown; heat and run
  order are both possible. Short-test differences of that size mean little.
- The 6,000-token run, the longest test, showed no difference.
- ds4 does not log the draft acceptance rate, so it is unknown why there was no gain.
- [antirez/ds4#1425](https://github.com/antirez/ds4/pull/1425) reports about 32 tok/s with DSpark on a
  similar Mac, against about 24 on main. It was open when checked and has not been tried here.
  Retest DSpark if it merges.

## SSD wear

Streaming reads a great deal but writes little, and writes are the main cause of SSD wear.

| Workload | Read | Written |
|---|---|---|
| 1214, six coding tasks (4,878 s) | 6,693 GB | 5.48 GB |
| 1214, whole 128K run | — | 8.07 GB |
| flash, six coding tasks (4,748 s) | — | 11.55 GB |
| flash, whole run | — | 17.06 GB |

These are totals for the whole machine, including macOS. At the coding-task rate, eight hours of
continuous use would write about 32 GB with 1214 and 70 GB with flash. The machine was already
writing about 84 GB a day before this test. Two long cold prompts alone added 2.2 GB with 1214,
so a day with many of them would write more.

## In service

- The llama-swap entry was checked with its real flags on 2026-12-19: 8.2 s from an unloaded server
  to a complete first reply, and two short requests sent together both answered correctly.
- **`effort=max` now runs as HIGH**, because ds4 needs `--ctx` 393216 for Think Max. Claude Code's
  default `xhigh` was already HIGH, so normal use is unaffected.
- Not yet tested: long prompts sent at the same time, and a full day of real work.
