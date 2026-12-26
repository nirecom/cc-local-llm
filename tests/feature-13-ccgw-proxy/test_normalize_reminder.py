# Tests: proxy/normalize.py
# Tags: scope:issue-specific
#
# L3 gap (what this test suite does NOT catch — explicitly deferred):
# - Real asyncio TLS handshake behavior with mkcert certificates
# - Actual SSE streaming under CLAUDE_CODE_DISABLE_NONSTREAMING_FALLBACK=1
# - End-to-end chunked transfer between real client and upstream ds4 server
# Closest-to-action mitigation: this gap is checked at WORKFLOW_USER_VERIFIED
# preflight via bin/check-verification-gate.sh category: pwsh-required

import pytest

from proxy import normalize


# ===========================================================================
# proxy/normalize.py — move_dynamic_sections: image block edge case
# ===========================================================================

def test_image_block_preserved_by_move_dynamic():
    """Non-text blocks (image) in user content are preserved by move_dynamic_sections.

    The dynamic section is appended as a new text block; the existing image
    block at index 0 is untouched.
    """
    body = {
        "system": "You are helpful.\nWorking directory: C:\\git\\ds4-ops\n",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/png", "data": "abc"},
                    },
                    {"type": "text", "text": "hi"},
                ],
            }
        ],
    }
    out = normalize.move_dynamic_sections(body, shape="anthropic")
    # System is cleaned.
    assert "Working directory:" not in out["system"]
    # Image block is still present at index 0.
    content = out["messages"][0]["content"]
    assert isinstance(content, list)
    assert content[0]["type"] == "image"
    assert content[0]["source"]["data"] == "abc"
    # Dynamic section was appended as a new text block.
    combined = " ".join(b.get("text", "") for b in content)
    assert "Working directory: C:\\git\\ds4-ops" in combined


# ===========================================================================
# proxy/normalize.py — strip_system_reminders (table-driven)
# ===========================================================================

_STRIP_REMINDER_CASES = [
    (
        "single_reminder",
        "before<system-reminder>secret</system-reminder>after",
        "beforeafter",
    ),
    (
        "multiple_reminders",
        (
            "a<system-reminder>one</system-reminder>"
            "b<system-reminder>two</system-reminder>c"
        ),
        "abc",
    ),
    (
        "multiline_dotall",
        "start<system-reminder>\nline one\nline two\n</system-reminder>end",
        "startend",
    ),
    (
        "no_reminder",
        "no reminders here",
        "no reminders here",
    ),
]


@pytest.mark.parametrize(
    "name, system_text, expected",
    _STRIP_REMINDER_CASES,
    ids=[c[0] for c in _STRIP_REMINDER_CASES],
)
def test_09_strip_system_reminders_table(name, system_text, expected):
    body = {"system": system_text}
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert out["system"] == expected
    assert "system-reminder" not in out["system"]


def test_09b_strip_reminders_list_shaped_system():
    """strip_system_reminders strips reminder from list-shaped system blocks."""
    body = {
        "system": [
            {"type": "text", "text": "keep<system-reminder>hidden</system-reminder>me"},
            {"type": "text", "text": "no reminder here"},
        ]
    }
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert out["system"][0]["text"] == "keepme"
    assert out["system"][1]["text"] == "no reminder here"


def test_09c_strip_reminders_skips_non_text_block():
    # Non-text content blocks (e.g. cache_control) carry no "text" field;
    # they must be preserved unchanged and not cause a crash.
    body = {
        "system": [
            {"type": "text", "text": "before<system-reminder>x</system-reminder>after"},
            {"type": "cache_control", "ttl": 3600},
        ]
    }
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert out["system"][0]["text"] == "beforeafter"
    assert out["system"][1] == {"type": "cache_control", "ttl": 3600}


def test_11a_strip_nested_system_reminders():
    # Nested: <system-reminder>a<system-reminder>b</system-reminder>c</system-reminder>
    # The lazy regex matches the FIRST close tag, so it strips
    # "<system-reminder>a<system-reminder>b</system-reminder>" in one pass,
    # leaving "c</system-reminder>end". The orphan-close pass then removes
    # the dangling "</system-reminder>", yielding "cend". Content ("a", "b")
    # inside the outer tag is dropped; "c" between the inner close and the
    # outer close survives because the lazy match consumed the outer open tag
    # together with "a" and the inner open tag.
    body = {"system": "<system-reminder>a<system-reminder>b</system-reminder>c</system-reminder>end"}
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert "system-reminder" not in out["system"]
    assert out["system"] == "cend"


def test_11b_strip_unclosed_system_reminder_tag():
    # An unclosed <system-reminder> tag does not match the complete-pair regex
    # and is left in place. This is the safe/conservative behavior: do not
    # accidentally strip content when the close tag is missing.
    body = {"system": "before<system-reminder>unclosed content"}
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert out["system"] == body["system"]


# --- strip_system_reminders leaves message content alone -------------------

def test_12h_complete_reminder_pair_in_user_message_is_preserved():
    content = "Hi.<system-reminder>INJECTED CONTEXT</system-reminder>Hello."
    body = {"messages": [{"role": "user", "content": content}]}
    out = normalize.strip_system_reminders(body, shape="anthropic")
    assert out["messages"][0]["content"] == content
