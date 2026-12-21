"""Chat-completions client shared by the probes and the coding harness."""

import json
import os
import time
import urllib.error
import urllib.request

# llama-swap's own port, not the gateway: the probes measure the model server, not the proxy in front of it.
URL = os.environ.get("BENCH_URL", "http://127.0.0.1:18080/v1/chat/completions")


def call(model: str, messages: list[dict], **extra) -> dict:
    """POST one request. A None value in `extra` drops that key, so the server's own default applies."""
    body = {"model": model, "messages": messages, "stream": False, "temperature": 0, **extra}
    body = {key: value for key, value in body.items() if value is not None}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    start = time.time()
    try:
        with urllib.request.urlopen(req, timeout=3600) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as err:
        return {"error": err.code, "detail": err.read().decode(errors="replace")[:600]}
    except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
        return {"error": "connection", "detail": str(err)}
    choice = data["choices"][0]
    msg = choice["message"]
    return {
        "wall_s": round(time.time() - start, 2),
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
        "tool_calls": msg.get("tool_calls"),
        "finish": choice.get("finish_reason"),
        "usage": data.get("usage"),
        "timings": data.get("timings"),
    }


def user(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


def wait_until_loaded(model: str, limit_s: int = 900) -> dict:
    """Send a short request until llama-swap stops answering 503 model_loading. Returns the last reply."""
    start = time.time()
    while True:
        warm = call(model, user("Say hello."), max_tokens=32, enable_thinking=False)
        loading = warm.get("error") == 503 and "model_loading" in warm.get("detail", "")
        if not loading or time.time() - start > limit_s:
            warm["ready_after_s"] = round(time.time() - start, 1)
            return warm
        time.sleep(1)
