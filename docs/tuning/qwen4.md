# Qwen4-35B-A3B on the M5 Max 128 GB

Measured 2026-12-19 against the opus tier's Qwen3.8-Flash-Next (#100), with three more bug-repair
tasks on 2026-12-21. The summary across generations is in
[tuning.md](../tuning.md#qwen-generations-on-this-mac). The probes and coding tasks behind every
number here are in [benchmarks/](../../benchmarks/README.md), which says how to run them again.

| | Qwen4-35B-A3B | Qwen3.8-Flash-Next |
|---|---|---|
| Entry | `qwen4-35b-a3b-8bit` | `qwen3.8-flash-next-mixed-3_8bit` |
| Parameters, total / active | 35B / 3B, plus 20B n-gram embedding | 125B / 6B, plus 51B n-gram embedding |
| Build | uniform 8bit, ~60 GB | mixed 3/8-bit, 85 GB |
| Native context | 1,048,576 | 262,144 |

Both run on `mlx_vlm.server` 0.8.5 with `--prefill-step-size 1024 --max-num-seqs 1`, no APC and no
MTP. Qwen4 carries those flags over because mlx-vlm's `qwen4_moe` reuses the `qwen4_exp` language
model; whether it can batch was not tested.

## Speed and memory

Temperature 0, thinking off, 256 output tokens, two runs each. The two tokenizers differ by 11
tokens on the same text.

| prompt tokens | Qwen4 prefill | Flash-Next prefill | Qwen4 decode | Flash-Next decode | Qwen4 peak | Flash-Next peak |
|---|---|---|---|---|---|---|
| ~12.4k | 2187, 2265 | 784, 802 | 60.7, 60.6 | 36.7, 37.0 | 62.6 GB | 94.7 GB |
| ~45.5k | 1881, 1832 | 789, 778 | 48.1, 48.9 | 31.5, 31.0 | 63.7 GB | 96.0 GB |
| ~87.0k | 1629, 1602 | 721, 724 | 39.7, 39.3 | 25.5, 25.9 | 65.2 GB | 97.7 GB |

Speeds are tok/s. At 87k, Qwen4 is 2.2x faster on prefill, 1.5x on decode, and 32.5 GB smaller.
Claude Code compacts at up to 77,400 tokens, so the table covers what the tier receives. Nothing longer
was measured.

Both passed all 18 instruction-following probes (9 kinds, thinking off and `low`), and neither
fell into token repetition.

## Coding tasks

Seven Python tasks in a small tool loop (list, read, write, edit, run), scored by 249 hidden tests.
Four repair bugs in an existing package, given only the symptoms users report; three write a module
from a specification. Two runs per setting, each model's own sampling defaults, 32,000 output tokens
per request, and no new request after 20 minutes.

Tests passed, both runs added together. The last three bug-repair tasks ran only at the effort with
the higher total on the first four tasks:

| Task | Flash-Next `xhigh` | Flash-Next `medium` | Qwen4 `xhigh` | Qwen4 `high` |
|---|---|---|---|---|
| Bug repair: ledger (50) | **49** | 46 | 4 | 40 |
| Bug repair: confy, layered configuration (102) | **100** | — | — | 97 |
| Bug repair: kvlog, log-file store (68) | **67** | — | — | 66 |
| Bug repair: taskq, job queue (78) | **75** | — | — | 46 |
| **Bug repair, total (298)** | **291** | — | — | 249 |
| Specification: sheet (66) | 47 | 48 | 0 | **65** |
| Specification: cron (60) | 37 | 52 | 30 | **60** |
| Specification: jsonpatch (74) | 34 | 0 | 0 | **74** |
| **Specification, total (200)** | 118 | 100 | 30 | **199** |

- **Qwen4 at `high` wins all three specification tasks.** Most Flash-Next runs were cut off by the
  clock, so its scores there mean "within 20 minutes", not the best it can do.
- **Flash-Next wins all four bug-repair tasks**, but on confy and kvlog only by 3 tests and 1.
- **Qwen4 lost one taskq run completely (7 of 39, the score of the untouched code).** After reading
  the files it stopped in the middle of its reasoning, with no answer and no tool call. Repeating
  that request gave the same result with the same seed and a normal tool call with two other seeds.
  In Claude Code this would look like a turn that ends with nothing done. The other taskq run passed
  all 39.
- **Leaving out the first taskq run of both models, bug repair is 255 of 259 for Flash-Next and 242
  of 259 for Qwen4.** Both Qwen4 ledger runs missed the same five tests (three on transaction rollback, one on
  pagination, one on a cache shared between stores), and both kvlog runs the same one (deleting an
  expired key).
- **Qwen4 is faster.** Its four confy and kvlog runs finished in 355 to 846 s. All six Flash-Next
  runs on the three added tasks used up the 20 minutes, although their code was nearly complete.
- **Two runs per task is a small sample**: one failed run decides most of the bug-repair gap.

Two scores were corrected after the runs. One Qwen4 `high` sheet run contains a formula that never
finishes evaluating; it counted as 0 of 33 when scored in one process, and the table uses the
per-test score, 32 of 33. One confy test demanded something the docstrings do not promise; it was
fixed and every run scored again, which added one test to Flash-Next and two to Qwen4.

## Reasoning effort

**Qwen4 must not run at `xhigh`, which is what Claude Code sends by default.** Seven of its eight
`xhigh` coding runs ended at the 32,000-token output limit. Repeating the first request of two tasks
showed long reasoning, not repeated text:

| effort | sheet, first request | cron, first request |
|---|---|---|
| `xhigh` | 32,000 tokens, cut off | 32,000 tokens, cut off |
| `high` | 10,286 tokens, then a tool call | 15 tokens, then a tool call |
| `low` | 19,983 tokens, then a tool call | 15 tokens, then a tool call |

These runs called llama-swap directly. The opus route sets `max_tokens: 8192`, less than the 10,286
above, but that does not cap the output: the gateway passes on the limit the client sends
([checked on the Windows route](qwen4-windows.md#reasoning-effort)).

The chat templates accept different values, and anything else returns HTTP 500:

| Model | Accepted `reasoning_effort` |
|---|---|
| Qwen4-35B-A3B | `xhigh`, `high`, `low`, `off` |
| Qwen3.8-Flash-Next | `xhigh`, `medium`, `low`, `none`, `off` |

The mapping in `proxy/normalize.py` covers only `qwen3.8`. Routing a tier to Qwen4 needs its own
entry that sends `xhigh`, `max` and `medium` to `high`.

## Decision

**The opus tier stays on Qwen3.8-Flash-Next (2026-12-21).** The tier mostly repairs and extends
existing code, and Flash-Next passed more tests on all four bug-repair tasks. Qwen4 also once
stopped without doing anything. Qwen4 is faster, smaller and better at writing new modules, so its
entry stays in the config as an unrouted candidate.

Flash-Next has no `high` effort: the proxy sends Claude Code's `high` as `xhigh`, which is the
column measured above. Its `medium` was measured only on the first four tasks, where it did not
close the gap on the specification tasks either (100 of 200): most runs still hit the 20-minute
limit, so the gap there comes from decode speed more than from reasoning length.

Not done: a Qwen4 entry in `proxy/normalize.py`. It is needed before a tier is routed to Qwen4 on the
Mac. The Windows tiers do not pass through that proxy and map the effort in the chat template instead
([qwen4-windows.md](qwen4-windows.md#reasoning-effort)).
