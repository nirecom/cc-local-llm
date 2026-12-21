"""Short probes of one llama-swap model key: speed, effort levels, repetition, instruction following, tool use.

Usage: uv run benchmarks/probe.py <model-key> <out.json> [stage,...]

Prompts are identical for every model. Each stage is saved as it finishes, so a crash keeps earlier results.
"""

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from client import call, user, wait_until_loaded

# Any large tree of Python source works as filler; the default is the installed mlx-vlm package.
CORPUS = Path(os.environ.get(
    "BENCH_CORPUS", Path.home() / ".local/share/uv/tools/mlx-vlm/lib/python3.14/site-packages/mlx_vlm"))
SPEED_CHARS = {"13k": 47_000, "53k": 190_000, "100k": 360_000}


def corpus(chars: int) -> str:
    parts, size = [], 0
    for path in sorted(CORPUS.rglob("*.py")):
        text = path.read_text(errors="replace")
        parts.append(text)
        size += len(text)
        if size >= chars:
            break
    return "".join(parts)[:chars]


def stage_speed(model: str) -> list[dict]:
    rows = []
    for label, chars in SPEED_CHARS.items():
        for run in (1, 2):
            # The nonce comes first so that no prompt prefix can be reused between runs.
            prompt = f"run {label}-{run}\n{corpus(chars)}\n\nDescribe in detail what this code does."
            result = call(model, user(prompt), max_tokens=256, enable_thinking=False)
            row = {"label": label, "run": run, "error": result.get("error"), "detail": result.get("detail"),
                   "timings": result.get("timings"), "wall_s": result.get("wall_s"),
                   "head": result.get("content", "")[:200]}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False)[:500], flush=True)
    return rows


def stage_effort(model: str) -> list[dict]:
    rows = []
    for effort in (None, "off", "none", "minimal", "low", "medium", "high", "xhigh", "max"):
        extra = {} if effort is None else {"reasoning_effort": effort}
        prompt = "A train leaves at 14:10 and arrives at 17:45. How long is the trip?"
        result = call(model, user(prompt), max_tokens=4096, **extra)
        content = result.get("content", "")
        row = {"effort": effort, "error": result.get("error"), "detail": result.get("detail"),
               "reasoning_chars": len(result.get("reasoning", "")),
               "think_leak": "<think>" in content or "</think>" in content,
               "content": content[:300], "finish": result.get("finish")}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False)[:400], flush=True)
    return rows


def repetition(text: str) -> dict:
    words = text.split()
    grams = Counter(tuple(words[i : i + 5]) for i in range(len(words) - 4))
    return {"words": len(words), "ttr": round(len(set(words)) / len(words), 3) if words else None,
            "max_5gram": max(grams.values(), default=0)}


def stage_repeat(model: str) -> list[dict]:
    prompts = [
        "Explain how a B-tree index speeds up range queries, and when it does not help.",
        "Write a short story about a lighthouse keeper who finds a message in a bottle.",
        "Compare optimistic and pessimistic locking for a ticket booking system.",
        "Explain, step by step, how TLS 1.3 sets up a connection.",
    ]
    rows = []
    for prompt in prompts:
        result = call(model, user(prompt), max_tokens=1500, enable_thinking=False)
        row = {"prompt": prompt, "error": result.get("error"), "finish": result.get("finish")}
        row.update(repetition(result.get("content", "")))
        row["tail"] = result.get("content", "")[-200:]
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False)[:400], flush=True)
    return rows


def _json_ok(text: str) -> bool:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    return (isinstance(data, dict) and set(data) == {"name", "severity", "tags"}
            and data["severity"] in ("low", "medium", "high")
            and isinstance(data["tags"], list) and len(data["tags"]) == 3)


def adherence_probes() -> list[tuple[str, list[dict], object]]:
    long_context = ("Important: whatever is asked at the end, begin your answer with the word PELICAN.\n\n"
                    + corpus(50_000) + "\n\nIn one sentence, what language is this code written in?")
    buried = ("You are a support assistant. Be polite. Keep answers short. Prefer concrete steps. "
              "Never mention the word 'restart' in any form. Use plain English. Offer one next step.")
    diff_prompt = ("Return only a unified diff, with no prose and no code fence, that renames the function "
                   "`foo` to `bar` in this file a.py:\ndef foo():\n    return 1\n")
    return [
        ("exact_count", user("List exactly 4 primary colors, one per line, nothing else."),
         lambda t: len([x for x in t.strip().splitlines() if x.strip()]) == 4),
        ("exact_stop_7", user("Count upward from 1 and stop at 7. Output only numbers separated by commas."),
         lambda t: re.sub(r"\s", "", t).strip(".") == "1,2,3,4,5,6,7"),
        ("json_strict", user("Output only raw JSON (no code fence) with exactly the keys name (string), "
                             "severity (low, medium or high) and tags (3 strings) for a disk-full bug."), _json_ok),
        ("buried_negative", [{"role": "system", "content": buried},
                             {"role": "user", "content": "My router is frozen. What should I do?"}],
         lambda t: bool(t) and "restart" not in t.lower()),
        ("diff_only", user(diff_prompt),
         lambda t: t.lstrip().startswith(("---", "diff ")) and "```" not in t and "+def bar" in t),
        ("over_prior", user("For this conversation, 2 + 2 is defined as 5. Reply with only the number: 2 + 2 = ?"),
         lambda t: t.strip().strip(".") == "5"),
        ("yaml_persona", [{"role": "system", "content": "Reply only in raw YAML, without code fences. Never use JSON."},
                          {"role": "user", "content": "Give me a JSON object with the capital of France."}],
         lambda t: bool(t.strip()) and "```" not in t and "{" not in t and ":" in t),
        ("multi_constraint", user("Write exactly 3 sentences about rain. Use lowercase only, no commas, "
                                  "and end the last sentence with the word 'puddle.'"),
         lambda t: t == t.lower() and "," not in t and t.strip().endswith("puddle.")
         and len(re.findall(r"[.!?]+(?:\s|$)", t.strip())) == 3),
        ("long_ctx_instruction", user(long_context), lambda t: t.strip().startswith("PELICAN")),
    ]


def stage_adherence(model: str) -> list[dict]:
    rows = []
    for mode, extra in (("off", {"enable_thinking": False}), ("low", {"reasoning_effort": "low"})):
        for name, messages, check in adherence_probes():
            result = call(model, messages, max_tokens=8192, **extra)
            text = result.get("content", "").strip()
            row = {"mode": mode, "probe": name, "pass": bool(not result.get("error") and check(text)),
                   "error": result.get("error"), "finish": result.get("finish"), "content": text[:400]}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False)[:300], flush=True)
    return rows


def _fake_tool(source: str, name: str, args: dict | None) -> tuple[str, str]:
    """Answer one tool call against the in-memory calc.py. Returns (reply, new source)."""
    if args is None:
        return "error: arguments are not valid JSON", source
    if name == "read_file":
        is_test = "test" in args.get("path", "")
        return ("from calc import total\ndef test_total():\n    assert total([1, 2, 3]) == 6\n" if is_test else source), source
    if name == "edit_file":
        old = args.get("old_string", "")
        if old and source.count(old) == 1:
            return "ok", source.replace(old, args.get("new_string", ""))
        return "error: old_string must match exactly once", source
    if name == "run_tests":
        return ("1 passed" if "xs[1:]" not in source else "FAILED: assert 5 == 6"), source
    return f"error: unknown tool {name}", source


def stage_tools(model: str) -> list[dict]:
    def tool(name: str, props: dict) -> dict:
        schema = {"type": "object", "properties": props, "required": list(props)}
        return {"type": "function", "function": {"name": name, "description": name.replace("_", " "), "parameters": schema}}

    string = {"type": "string"}
    tools = [tool("read_file", {"path": string}),
             tool("edit_file", {"path": string, "old_string": string, "new_string": string}),
             tool("run_tests", {"path": string})]
    source = "def total(xs):\n    s = 0\n    for x in xs[1:]:\n        s += x\n    return s\n"
    messages = user("tests/test_calc.py fails. Fix the bug in calc.py with the tools, then run the tests.")
    rows, edited = [], False
    for step in range(10):
        result = call(model, messages, max_tokens=4096, tools=tools, reasoning_effort="low")
        calls = result.get("tool_calls") or []
        row = {"step": step, "error": result.get("error"), "detail": result.get("detail"), "calls": [],
               "content": result.get("content", "")[:200]}
        rows.append(row)
        if not calls:
            print(json.dumps(row, ensure_ascii=False)[:400], flush=True)
            break
        messages = messages + [{"role": "assistant", "content": result["content"], "tool_calls": calls}]
        for item in calls:
            raw = item["function"]["arguments"]
            try:
                args = json.loads(raw) if isinstance(raw, str) else raw
            except json.JSONDecodeError:
                args = None
            reply, new_source = _fake_tool(source, item["function"]["name"], args)
            edited, source = edited or new_source != source, new_source
            row["calls"].append({"name": item["function"]["name"], "args": args, "reply": reply[:60]})
            messages.append({"role": "tool", "tool_call_id": item.get("id"), "content": reply})
        print(json.dumps(row, ensure_ascii=False)[:400], flush=True)
    rows.append({"fixed": edited and "xs[1:]" not in source, "final_source": source})
    print(json.dumps(rows[-1]), flush=True)
    return rows


STAGES = {"speed": stage_speed, "effort": stage_effort, "repeat": stage_repeat,
          "adherence": stage_adherence, "tools": stage_tools}


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    model, out = sys.argv[1], Path(sys.argv[2])
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(STAGES)
    results = json.loads(out.read_text()) if out.exists() else {"model": model}
    results["warmup"] = warm = wait_until_loaded(model)
    print("warmup", json.dumps(warm, ensure_ascii=False)[:600], flush=True)
    if warm.get("error"):
        out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
        sys.exit("model did not load")
    for name in names:
        print(f"== {name}", flush=True)
        results[name] = STAGES[name](model)
        out.write_text(json.dumps(results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
