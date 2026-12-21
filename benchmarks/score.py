"""Scoring for agent.py runs. Every hidden test runs in its own sandboxed process, so one hang cannot hide the rest.

Usage:
  uv run benchmarks/score.py check               score each task's start/ and fixed/ trees, and confirm the sandbox
                                            hides the hidden tests; run it after editing a task
  uv run benchmarks/score.py rescore <dir>...    rescore finished runs, e.g. benchmarks/work/<model>@<effort>/<task>-<seed>
  uv run benchmarks/score.py show <json>...      one line per run from agent.py output, then totals per model
"""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import TASK_DIR, WORK_ROOT, sandboxed

TEST_TIMEOUT_S = 180
RUN_ONE = """
import json, sys
sys.path.insert(0, sys.argv[1])
ns = {"__name__": "hidden"}
exec(compile(open(sys.argv[2]).read(), "hidden", "exec"), ns)
if sys.argv[3] == "--list":
    print("RESULT" + json.dumps([n for n in ns if n.startswith("test_")]))
else:
    try:
        ns[sys.argv[3]](); print("RESULT" + json.dumps(None))
    except BaseException as err:
        print("RESULT" + json.dumps(repr(err)[:200]))
"""


def score(work: Path, task: str) -> dict:
    """Return {test name: None if passed, else the error}, or {"import": error} when the tests cannot load."""
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    hidden, runner = WORK_ROOT / f"hidden_{task}.py", WORK_ROOT / "runner_one.py"
    hidden.write_text((TASK_DIR / task / "hidden.py").read_text())
    runner.write_text(RUN_ONE)

    def one(name: str) -> object:
        output = sandboxed([str(runner), str(work), str(hidden), name], work, TEST_TIMEOUT_S)
        return json.loads(output.rsplit("RESULT", 1)[1].splitlines()[0]) if "RESULT" in output else output[-300:]

    try:
        names = one("--list")
        if not isinstance(names, list):
            return {"import": names}
        with ThreadPoolExecutor(4) as pool:
            return dict(zip(names, pool.map(one, names)))
    finally:
        hidden.unlink()


def report(label: str, results: dict) -> None:
    failed = {k: v for k, v in results.items() if v is not None}
    print(f"{label}: {len(results) - len(failed)}/{len(results)}  {json.dumps(failed, ensure_ascii=False)}")


def check() -> None:
    """A task is sound when start/ fails some hidden tests, fixed/ passes them all, and the sandbox hides both."""
    root = WORK_ROOT / "check"
    for folder in sorted(p for p in TASK_DIR.iterdir() if p.is_dir()):
        task = folder.name
        for kind in ("start", "fixed"):
            if not (folder / kind).is_dir():
                continue
            work = root / f"{task}-{kind}"
            shutil.rmtree(work, ignore_errors=True)
            shutil.copytree(folder / "start", work) if (folder / "start").is_dir() else work.mkdir(parents=True)
            if kind == "fixed":
                shutil.copytree(folder / "fixed", work, dirs_exist_ok=True)
            if (work / f"test_{task}.py").exists():
                print(task, kind, "existing tests:", sandboxed([f"test_{task}.py"], work, 60).strip()[-200:])
            report(f"{task} {kind}", score(work, task))
            for secret in (folder / "hidden.py", root):
                code = f"import os; p = {str(secret)!r}; print(os.listdir(p) if os.path.isdir(p) else open(p).read())"
                print("  reading", secret.name, "->", sandboxed(["-c", code], work, 60).strip().splitlines()[-1][:120])
    shutil.rmtree(root)


def show(paths: list[str]) -> None:
    totals = {}
    for path in paths:
        for r in json.loads(Path(path).read_text()):
            key = f"{r['model']}@{r['effort']}"
            total = totals.setdefault(key, {"passed": 0, "total": 0, "wall_s": 0})
            for field in total:
                total[field] += r[field]
            print(key, f"{r['task']}-{r['seed']}", f"{r['passed']}/{r['total']}", r["end"], f"{r['wall_s']}s",
                  "steps", r["steps"], "tok", r["out_tokens"], "errs", r["tool_errors"],
                  json.dumps(r["failed"], ensure_ascii=False)[:500])
    for key, total in totals.items():
        print("TOTAL", key, json.dumps(total))


def main() -> None:
    mode, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if mode == "check":
        check()
    elif mode == "rescore" and args:
        for arg in args:
            work = Path(arg).resolve()
            report(str(work.relative_to(WORK_ROOT)), score(work, work.name.rsplit("-", 1)[0]))
    elif mode == "show" and args:
        show(args)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
