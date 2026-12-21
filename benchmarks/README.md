# benchmarks

Measurement harness for comparing two models served by llama-swap. It was used to evaluate Qwen4-35B-A3B
against Qwen3.8-Flash-Next; the results and how to read them are in
[docs/tuning/qwen4.md](../docs/tuning/qwen4.md).

Requests go straight to llama-swap (`http://127.0.0.1:18080`, override with `BENCH_URL`), not through the
gateway, so these numbers describe the model server alone. Every script uses only the standard library.

## Short probes

```sh
uv run benchmarks/probe.py <model-key> <out.json> [speed,effort,repeat,adherence,tools]
```

| Stage | What it measures |
|---|---|
| `speed` | Prefill and decode speed at about 13k, 53k and 100k prompt tokens, two runs each |
| `effort` | Which `reasoning_effort` values the server accepts, and how much each one reasons |
| `repeat` | Token repetition in four long answers |
| `adherence` | Nine instruction-following probes, with thinking off and at `low` |
| `tools` | A small fix-and-test loop through tool calls |

`speed` pads its prompts with Python source; set `BENCH_CORPUS` if the default mlx-vlm install is not there.

## Coding tasks

```sh
uv run benchmarks/agent.py <out.json> <runs> <effort> <model-key>... [--tasks ledger,confy]
uv run benchmarks/score.py show <out.json>...
```

The model works in `benchmarks/work/<model>@<effort>/<task>-<seed>/` with five tools (list, read, write, edit, run
Python) for up to 20 minutes, then the hidden tests score it one test at a time. Each run also keeps its
`transcript.json`. `benchmarks/work/` is not tracked.

Each directory under `tasks/` is one task:

| File | Role |
|---|---|
| `prompt.txt` | What the model is told |
| `start/` | The files the work directory starts with (bug-repair tasks only) |
| `hidden.py` | `test_*` functions the model never sees |
| `fixed/` | A reference fix, overlaid on `start/`, used only by `score.py check` |

`ledger`, `confy`, `kvlog` and `taskq` are bug-repair tasks; `sheet`, `cron` and `jsonpatch` ask for a new
module from a specification.

Model-written code runs under `sandbox-exec`: no network, writes only inside its own work directory, and no
reads of `benchmarks/` or the repository's `.git`, so the hidden tests, the reference fixes and other runs stay out
of reach. After adding or editing a task, run:

```sh
uv run benchmarks/score.py check
```

It expects the starting code to fail some hidden tests, the reference fix to pass them all, and every attempt to
read `hidden.py` from inside the sandbox to fail with `PermissionError`.

`uv run benchmarks/score.py rescore <work-dir>...` scores finished runs again, for example after fixing a test.
