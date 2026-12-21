"""Agentic coding harness: the model works on a task with file and Python tools, then hidden tests score it.

Usage: uv run benchmarks/agent.py <out.json> <runs> <effort> <model-key>... [--tasks name,name]

A task is a directory under benchmarks/tasks/: prompt.txt, hidden.py (tests the model never sees), an optional start/
tree copied into the work directory, and an optional fixed/ reference used only by `score.py check`.
Model-written code runs under sandbox-exec: no network, writes only inside its own work directory, and no reads of
benchmarks/ (hidden tests, reference fixes, other runs) or of the repository's .git.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from client import call, user, wait_until_loaded

BENCH = Path(__file__).resolve().parent
TASK_DIR = BENCH / "tasks"
WORK_ROOT = BENCH / "work"
LIMIT_S = 1200
MAX_STEPS = 60


def load_tasks(names: list[str] | None = None) -> dict:
    tasks = {}
    for folder in sorted(p for p in TASK_DIR.iterdir() if p.is_dir()):
        if names and folder.name not in names:
            continue
        start = folder / "start"
        files = {str(p.relative_to(start)): p.read_text() for p in sorted(start.rglob("*"))
                 if p.is_file() and "__pycache__" not in p.parts} if start.is_dir() else {}
        tasks[folder.name] = {"prompt": (folder / "prompt.txt").read_text(), "files": files,
                              "tests": (folder / "hidden.py").read_text()}
    return tasks


def sandboxed(args: list[str], work: Path, timeout: int) -> str:
    """Run Python under sandbox-exec in `work`. Only arguments under WORK_ROOT (the scoring files) become readable."""
    scoring = "".join(f' (literal "{arg}")' for arg in args if arg.startswith(f"{WORK_ROOT}/"))
    profile = (
        "(version 1)(allow default)(deny network*)(deny file-write*)"
        f'(allow file-write* (subpath "{work}") (literal "/dev/null"))'
        f'(deny file-read-data (subpath "{BENCH}") (subpath "{BENCH.parent / ".git"}"))'
        f'(allow file-read-data (subpath "{work}"){scoring})'
    )
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(work), "HOME": str(work)}
    try:
        done = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, sys.executable, *args],
                              cwd=work, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return f"error: timed out after {timeout}s"
    return (done.stdout + done.stderr) or f"(no output, exit code {done.returncode})"


def tool(name: str, description: str, *params: str) -> dict:
    schema = {"type": "object", "properties": {p: {"type": "string"} for p in params}, "required": list(params)}
    return {"type": "function", "function": {"name": name, "description": description, "parameters": schema}}


TOOLS = [
    tool("list_files", "List every file in the project."),
    tool("read_file", "Read a file.", "path"),
    tool("write_file", "Create or overwrite a file.", "path", "content"),
    tool("edit_file", "Replace old_string, which must occur exactly once, with new_string.", "path", "old_string", "new_string"),
    tool("run_python", "Run Python code in the project directory and return its output. 60 second limit.", "code"),
]


def use_tool(work: Path, name: str, args: dict) -> str:
    if name == "list_files":
        return "\n".join(str(p.relative_to(work)) for p in sorted(work.rglob("*")) if p.is_file()) or "(empty)"
    if name == "run_python":
        return sandboxed(["-c", "import sys; sys.path.insert(0, '.')\n" + args["code"]], work, 60)[-12_000:]
    path = (work / args["path"]).resolve()
    if not path.is_relative_to(work):
        return "error: path is outside the project"
    if name == "read_file":
        return path.read_text()
    if name == "write_file":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args["content"])
        return "ok"
    if name == "edit_file":
        text = path.read_text()
        if text.count(args["old_string"]) != 1:
            return f"error: old_string occurs {text.count(args['old_string'])} times"
        path.write_text(text.replace(args["old_string"], args["new_string"]))
        return "ok"
    return f"error: unknown tool {name}"


def converse(model: str, task: dict, work: Path, seed: int, effort: str, row: dict) -> list[dict]:
    """Run the tool loop until the model stops calling tools, an error, MAX_STEPS or LIMIT_S. Fills `row`."""
    system = "You are a careful software engineer working in a project directory. Use the tools to do the task."
    messages = [{"role": "system", "content": system}, *user(task["prompt"])]
    start = time.time()
    for _ in range(MAX_STEPS):
        if time.time() - start > LIMIT_S:
            row["end"] = "time"
            break
        # temperature None removes the client default, so each server applies its model's own sampling values.
        result = call(model, messages, temperature=None, seed=seed, max_tokens=32_000, tools=TOOLS, reasoning_effort=effort)
        if result.get("error"):
            row["end"], row["detail"] = "error", result.get("detail")
            break
        row["steps"] += 1
        row["out_tokens"] += (result["usage"] or {}).get("completion_tokens", 0)
        calls = result["tool_calls"] or []
        if not calls:
            row["end"] = "done" if result["finish"] == "stop" else result["finish"]
            row["final"] = result["content"][-600:]
            break
        messages.append({"role": "assistant", "content": result["content"],
                         "reasoning_content": result["reasoning"], "tool_calls": calls})
        for item in calls:
            raw = item["function"]["arguments"]
            try:
                args = json.loads(raw) if isinstance(raw, str) else raw
                reply = use_tool(work, item["function"]["name"], args)
            except (json.JSONDecodeError, KeyError, TypeError, AttributeError, OSError, UnicodeDecodeError) as err:
                reply = f"error: {err!r}"
            row["tool_errors"] += reply.startswith("error:")
            messages.append({"role": "tool", "tool_call_id": item.get("id"), "content": reply})
    row["wall_s"] = round(time.time() - start)
    return messages


def run_task(model: str, name: str, task: dict, seed: int, effort: str) -> dict:
    from score import score  # score imports this module, so import it late

    work = WORK_ROOT / f"{model}@{effort}" / f"{name}-{seed}"
    work.mkdir(parents=True)
    for rel, text in task["files"].items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    row = {"model": model, "effort": effort, "task": name, "seed": seed, "steps": 0, "tool_errors": 0,
           "out_tokens": 0, "end": "steps"}
    messages = converse(model, task, work, seed, effort, row)
    tests = score(work, name)
    row["passed"] = sum(v is None for v in tests.values())
    row["failed"] = {k: v for k, v in tests.items() if v is not None}
    row["total"] = task["tests"].count("def test_")
    (work / "transcript.json").write_text(json.dumps(messages, ensure_ascii=False, indent=1))
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("runs", type=int)
    parser.add_argument("effort")
    parser.add_argument("models", nargs="+")
    parser.add_argument("--tasks", help="comma-separated task names (default: every task)")
    opts = parser.parse_args()
    if opts.out.exists():
        sys.exit(f"{opts.out} already exists")
    tasks = load_tasks(opts.tasks.split(",") if opts.tasks else None)
    rows = []
    for model in opts.models:
        warm = wait_until_loaded(model)
        if warm.get("error"):
            sys.exit(f"{model} did not load: {warm}")
        for seed in range(1, opts.runs + 1):
            for name, task in tasks.items():
                rows.append(run_task(model, name, task, seed, opts.effort))
                opts.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
                print(json.dumps(rows[-1], ensure_ascii=False)[:1500], flush=True)
                if rows[-1]["end"] == "error" and rows[-1]["steps"] <= 2:
                    sys.exit("early request error: probably the harness, not the model")


if __name__ == "__main__":
    main()
