# Tests: proxy/normalize.py
# Tags: scope:issue-specific
#
# L3 gap (what this test suite does NOT catch — explicitly deferred):
# - Real asyncio TLS handshake behavior with mkcert certificates
# - Actual SSE streaming under CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK=1
# - End-to-end chunked transfer between real client and upstream ds4 server
# Closest-to-action mitigation: this gap is checked at WORKFLOW_USER_VERIFIED
# preflight via bin/check-verification-gate.sh category: pwsh-required

import copy
import json

import pytest

from proxy import normalize
from proxy.tee import TeeLogger

from test_integration import _build_request, _FakeClient, _make_config, _run_handle


# ===========================================================================
# proxy/normalize.py — sort_tools
# ===========================================================================

def test_13_sort_tools_mixed_order():
    body = {
        "tools": [
            {"name": "Write"},
            {"name": "Bash"},
            {"name": "Read"},
        ]
    }
    out = normalize.sort_tools(body, shape="anthropic")
    assert [t["name"] for t in out["tools"]] == ["Bash", "Read", "Write"]


def test_14_sort_tools_no_tools_key():
    body = {"system": "hi"}
    out = normalize.sort_tools(body, shape="anthropic")
    assert out == body


def test_15_sort_tools_idempotent():
    body = {
        "tools": [
            {"name": "Write"},
            {"name": "Bash"},
            {"name": "Read"},
        ]
    }
    once = normalize.sort_tools(body, shape="anthropic")
    twice = normalize.sort_tools(once, shape="anthropic")
    assert once == twice


# --- C8: sort_tools edge cases ---------------------------------------------

def test_15a_sort_tools_empty_list():
    body = {"tools": []}
    out = normalize.sort_tools(body, shape="anthropic")
    assert out["tools"] == []


def test_15b_sort_tools_duplicate_names_stable():
    # Duplicate names: both appear; Python's sorted() is stable, so the two
    # "A" entries keep their original relative order (id 1 before id 2).
    body = {
        "tools": [
            {"name": "A", "id": 1},
            {"name": "A", "id": 2},
            {"name": "B", "id": 3},
        ]
    }
    out = normalize.sort_tools(body, shape="anthropic")
    assert [(t["name"], t["id"]) for t in out["tools"]] == [
        ("A", 1),
        ("A", 2),
        ("B", 3),
    ]


def test_15c_sort_tools_missing_name_key():
    # Actual behavior: t.get('name', '') treats a missing name as the empty
    # string, which sorts BEFORE any real name. No crash; the tool is kept.
    body = {
        "tools": [
            {"name": "Write"},
            {"noname": "x"},
            {"name": "Bash"},
        ]
    }
    out = normalize.sort_tools(body, shape="anthropic")
    names = [t.get("name") for t in out["tools"]]
    assert names == [None, "Bash", "Write"]
    # The nameless tool is preserved intact, not dropped.
    assert {"noname": "x"} in out["tools"]


def test_15d_sort_tools_explicit_none_name():
    # When a tool has {"name": None}, t.get('name', '') returns None (the stored
    # value, not the default ''), because the key IS present. Python 3 cannot
    # compare None < str, so sorted() raises TypeError.
    # This test documents the actual behavior: sort_tools propagates the error.
    body = {
        "tools": [
            {"name": "Write"},
            {"name": None},
            {"name": "Bash"},
        ]
    }
    with pytest.raises(TypeError):
        normalize.sort_tools(body, shape="anthropic")


def test_15e_non_dict_tool_entry_raises():
    # Same: a non-dict tool entry causes AttributeError in the sort lambda.
    body = {"tools": ["not-a-dict", {"name": "Bash"}]}
    with pytest.raises(AttributeError):
        normalize.sort_tools(body, shape="anthropic")


# ===========================================================================
# proxy/normalize.py — immutability (C9)
# ===========================================================================

def _dynamic_body():
    return {
        "system": (
            "You are helpful.\n"
            "Working directory: C:\\git\\ds4-ops\n"
            "Today's date is 2026-07-11T09:36:00Z\n"
            "<system-reminder>hidden</system-reminder>\n"
        ),
        "messages": [{"role": "user", "content": "run"}],
        "tools": [{"name": "Write"}, {"name": "Bash"}],
    }


def test_immutable_move_dynamic_sections():
    body = _dynamic_body()
    snapshot = copy.deepcopy(body)
    normalize.move_dynamic_sections(body, shape="anthropic")
    assert body == snapshot


def test_immutable_normalize_date():
    body = _dynamic_body()
    snapshot = copy.deepcopy(body)
    normalize.normalize_date(body, shape="anthropic")
    assert body == snapshot


def test_immutable_strip_system_reminders():
    body = _dynamic_body()
    snapshot = copy.deepcopy(body)
    normalize.strip_system_reminders(body, shape="anthropic")
    assert body == snapshot


def test_immutable_sort_tools():
    body = _dynamic_body()
    snapshot = copy.deepcopy(body)
    normalize.sort_tools(body, shape="anthropic")
    assert body == snapshot


# === Idempotency ===


def _idempotency_body():
    """A body that exercises all four normalization rules at once."""
    return {
        "system": (
            "You are helpful.\n"
            "Working directory: C:\\git\\ds4-ops\n"
            "Today's date is 2026-07-11T09:36:00Z\n"
            "<system-reminder>hidden</system-reminder>\n"
        ),
        "messages": [{"role": "user", "content": "run"}],
        "tools": [{"name": "Write"}, {"name": "Bash"}],
    }


def test_idempotent_move_dynamic_sections():
    body = _idempotency_body()
    first = normalize.move_dynamic_sections(body, shape="anthropic")
    second = normalize.move_dynamic_sections(first, shape="anthropic")
    # Second call must not re-append dynamic sections into user content.
    assert second["system"] == first["system"]
    assert second["messages"][0]["content"] == first["messages"][0]["content"]


def test_idempotent_normalize_date():
    body = _idempotency_body()
    first = normalize.normalize_date(body, shape="anthropic")
    second = normalize.normalize_date(first, shape="anthropic")
    assert second == first


def test_idempotent_strip_system_reminders():
    body = _idempotency_body()
    first = normalize.strip_system_reminders(body, shape="anthropic")
    second = normalize.strip_system_reminders(first, shape="anthropic")
    assert second == first


def test_idempotent_apply_all():
    body = _idempotency_body()
    first = normalize.apply_all(body, shape="anthropic")
    second = normalize.apply_all(first, shape="anthropic")
    assert second == first


# ===========================================================================
# proxy/normalize.py — apply_all
# ===========================================================================

def test_16_apply_all_order_and_all_rules():
    body = {
        "system": (
            "You are helpful.\n"
            "Working directory: C:\\git\\ds4-ops\n"
            "Today's date is 2026-07-11T09:36:00Z\n"
            "<system-reminder>hidden</system-reminder>\n"
        ),
        "messages": [{"role": "user", "content": "run"}],
        "tools": [
            {"name": "Write"},
            {"name": "Bash"},
        ],
    }
    out = normalize.apply_all(body, shape="anthropic")
    # A: dynamic section lifted out of system, into user message.
    assert "Working directory:" not in out["system"]
    assert "Working directory: C:\\git\\ds4-ops" in out["messages"][0]["content"]
    # B: date normalized.
    assert "Today's date is 2026-07-11" in out["system"]
    assert "T09:36:00Z" not in out["system"]
    # C: system-reminder stripped.
    assert "system-reminder" not in out["system"]
    # D: tools sorted.
    assert [t["name"] for t in out["tools"]] == ["Bash", "Write"]


def test_17_apply_all_empty_body():
    out = normalize.apply_all({}, shape="anthropic")
    assert out == {}


# ===========================================================================
# proxy/normalize.py — strip_system_reminders scope (issue #103)
#
# Only the leading system prompt is stripped. Reminders inside the conversation
# carry completion notices, CLAUDE.md and hook feedback, so they must survive.
# ===========================================================================

_REMINDER = "<system-reminder>hidden context</system-reminder>"
_WITH_REMINDER = f"before{_REMINDER}after"
_STRIPPED = "beforeafter"

_CONVERSATION_TEXTS = {
    "complete_pair": "a<system-reminder>agent finished</system-reminder>b",
    "unclosed_open_tag": "a<system-reminder>agent finished",
    "orphan_close_tag": "agent finished</system-reminder>b",
}

_IMAGE_BLOCK = {
    "type": "image",
    "source": {"type": "base64", "media_type": "image/png", "data": "abc"},
}


def _tool_result_message(content):
    return {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "t1", "content": content}],
    }


def _text_parts(text):
    return [{"type": "text", "text": text}, {"type": "text", "text": "plain"}]


_ANTHROPIC_PLACES = {
    "user_string": lambda t: {"role": "user", "content": t},
    "assistant_string": lambda t: {"role": "assistant", "content": t},
    "text_block_list": lambda t: {"role": "user", "content": _text_parts(t)},
    "tool_result_string": _tool_result_message,
    "tool_result_list": lambda t: _tool_result_message(
        [{"type": "text", "text": t}, _IMAGE_BLOCK]
    ),
    "system_role_in_messages": lambda t: {"role": "system", "content": t},
}

_OPENAI_PLACES = {
    "user_string": lambda t: {"role": "user", "content": t},
    "assistant_string": lambda t: {"role": "assistant", "content": t},
    "tool_role": lambda t: {"role": "tool", "tool_call_id": "c1", "content": t},
    "content_parts": lambda t: {"role": "user", "content": _text_parts(t)},
}


@pytest.mark.parametrize("text", _CONVERSATION_TEXTS.values(), ids=_CONVERSATION_TEXTS.keys())
@pytest.mark.parametrize("make_message", _ANTHROPIC_PLACES.values(), ids=_ANTHROPIC_PLACES.keys())
def test_anthropic_conversation_reminder_is_preserved(make_message, text):
    body = {"system": _WITH_REMINDER, "messages": [make_message(text)]}

    out = normalize.strip_system_reminders(body, shape="anthropic")

    assert out["system"] == _STRIPPED
    assert out["messages"] == [make_message(text)]


@pytest.mark.parametrize("text", _CONVERSATION_TEXTS.values(), ids=_CONVERSATION_TEXTS.keys())
@pytest.mark.parametrize("make_message", _OPENAI_PLACES.values(), ids=_OPENAI_PLACES.keys())
def test_openai_conversation_reminder_is_preserved(make_message, text):
    body = {
        "messages": [{"role": "system", "content": _WITH_REMINDER}, make_message(text)]
    }

    out = normalize.strip_system_reminders(body, shape="openai")

    assert out["messages"] == [
        {"role": "system", "content": _STRIPPED},
        make_message(text),
    ]


def _system(content):
    return {"role": "system", "content": content}


_USER = {"role": "user", "content": "go"}
_ASSISTANT = {"role": "assistant", "content": "ok"}
_KEPT = _system(_WITH_REMINDER)
_CLEANED = _system(_STRIPPED)
_KEPT_LIST = _system([{"type": "text", "text": _WITH_REMINDER}])
_CLEANED_LIST = _system([{"type": "text", "text": _STRIPPED}])
_NO_CONTENT = {"role": "system"}

_LEADING_RUN_CASES = {
    "mid_system_kept": ([_KEPT, _USER, _KEPT], [_CLEANED, _USER, _KEPT]),
    "two_leading_systems_cleaned": (
        [_KEPT, _KEPT, _USER, _KEPT],
        [_CLEANED, _CLEANED, _USER, _KEPT],
    ),
    "contentless_system_does_not_end_run": (
        [_NO_CONTENT, _KEPT, _USER],
        [_NO_CONTENT, _CLEANED, _USER],
    ),
    "assistant_ends_run": ([_KEPT, _ASSISTANT, _KEPT], [_CLEANED, _ASSISTANT, _KEPT]),
    "no_leading_system": ([_USER, _KEPT], [_USER, _KEPT]),
    "system_only": ([_KEPT], [_CLEANED]),
    "list_shaped_content": (
        [_KEPT_LIST, _USER, _KEPT_LIST],
        [_CLEANED_LIST, _USER, _KEPT_LIST],
    ),
}


@pytest.mark.parametrize(
    "messages, expected", _LEADING_RUN_CASES.values(), ids=_LEADING_RUN_CASES.keys()
)
def test_openai_only_leading_system_run_is_stripped(messages, expected):
    # Copy per message: deepcopy of the whole list keeps repeated constants shared.
    body = {"messages": [copy.deepcopy(m) for m in messages]}

    out = normalize.strip_system_reminders(body, shape="openai")

    assert out["messages"] == expected


def test_openai_unclosed_reminder_in_leading_system_is_preserved():
    text = "before<system-reminder>unclosed content"
    body = {"messages": [_system(_WITH_REMINDER), _system(text), dict(_USER)]}

    out = normalize.strip_system_reminders(body, shape="openai")

    assert out["messages"] == [_CLEANED, _system(text), _USER]


# The leading-only limit belongs to strip_system_reminders alone; the other two
# system-prompt rules keep processing mid-conversation system messages.

_DYNAMIC_LINE = "Working directory: /Users/dev/project"


def _mid_system_body():
    return {
        "messages": [
            _system(f"stable{_REMINDER}"),
            {"role": "user", "content": "go"},
            _system(
                f"mid\n{_DYNAMIC_LINE}\n"
                f"Today's date is 2026-12-26T09:36:00Z\n{_REMINDER}"
            ),
        ]
    }


def test_openai_move_dynamic_sections_still_reads_mid_system_message():
    out = normalize.move_dynamic_sections(_mid_system_body(), shape="openai")

    assert "Working directory:" not in out["messages"][2]["content"]
    assert out["messages"][1]["content"] == f"go\n{_DYNAMIC_LINE}"


def test_openai_normalize_date_still_reads_mid_system_message():
    out = normalize.normalize_date(_mid_system_body(), shape="openai")

    assert "Today's date is 2026-12-26\n" in out["messages"][2]["content"]


def test_openai_apply_all_keeps_mid_system_reminder():
    out = normalize.apply_all(_mid_system_body(), shape="openai")

    leading, user, mid = (m["content"] for m in out["messages"])
    assert leading == "stable"
    assert user == f"go\n{_DYNAMIC_LINE}"
    assert "Working directory:" not in mid
    assert "Today's date is 2026-12-26\n" in mid
    assert _REMINDER in mid


def test_openai_strip_reminders_is_pure_and_idempotent_with_mid_system():
    body = _mid_system_body()

    once = normalize.strip_system_reminders(body, shape="openai")
    twice = normalize.strip_system_reminders(once, shape="openai")

    assert once["messages"][0]["content"] == "stable"
    assert body == _mid_system_body()
    assert twice == once


# --- regression: a notice-only user message reached the model empty ---------

@pytest.mark.parametrize(
    "path", ["/v1/messages", "/v1/chat/completions", "/chat/completions"]
)
async def test_handle_forwards_notice_only_user_message_intact(tmp_path, path):
    notice = "<system-reminder>\nBackground agent finished\n</system-reminder>"
    user = {"role": "user", "content": notice}
    if path == "/v1/messages":
        body = {"system": _WITH_REMINDER, "messages": [user]}
    else:
        body = {"messages": [_KEPT, user]}
    client = _FakeClient()

    await _run_handle(
        _build_request("POST", path, body_dict=body),
        _make_config(),
        client,
        TeeLogger(enabled=False, log_dir=tmp_path),
    )

    sent = json.loads(client.captured["content"])
    assert sent["messages"][-1] == user
    system = sent["system"] if path == "/v1/messages" else sent["messages"][0]["content"]
    assert system == _STRIPPED
