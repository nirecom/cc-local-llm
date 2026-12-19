#!/usr/bin/env bash
# Tests: scripts/lib/lifecycle.sh
# Tags: lifecycle, serverctl, scope:issue-specific
#
# Scenario: _ds4_cmd server emits the exact launch flags for DeepSeek-V4.1-Flash-1214
# (explicit --model, --ssd-streaming, --ctx 131072, KV dir kv-v4.1-flash-1214,
# 8192 MB, continued interval 50000); the proxy branch is locked symmetrically.
# Skips (exit 77) until scripts/lib/lifecycle.sh exists.
# TL3 gap: not caught here - whether the real binary accepts --model/--ssd-streaming
# and loads the 365.7 GB GGUF within 128 GB, or whether launchd picks up the flags.
# Mitigated by a `ds4-server --help` check and `ps -o args=` after the restart.
set -u

# REPO comes from $0's logical location (no symlink resolution — see
# test-repo-derivation.sh); export REPO=<path> to use another checkout.
REPO="${REPO:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)}"
LIFECYCLE="$REPO/scripts/lib/lifecycle.sh"

[ -f "$LIFECYCLE" ] || { echo "SKIP: $LIFECYCLE not found (implementation pending)"; exit 77; }

fail() { echo "FAIL: $*" >&2; exit 1; }

WORK="$(mktemp -d)"
# Pinned into this test's tmpdir so the real dotenv is never read; the stub
# token is there so the start guard sees a value.
export DOTENV_FILE="$WORK/dotenv"
printf 'CCGW_PROXY_AUTH_TOKEN=test-token\n' > "$DOTENV_FILE"
trap 'rm -rf "$WORK"' EXIT

# _ds4_cmd server interpolates $HOME and $HOST; both are pinned so the expected
# literal is deterministic, and unsetting DS4_SERVER_HOST takes the default.
export HOME="$WORK/home"
mkdir -p "$HOME"
unset DS4_SERVER_HOST

# lifecycle.sh's `set -eu` would leak into this shell if sourced directly, so
# it is isolated in a subshell and only the command string is captured.
CMD="$(bash -c '. "$1"; _ds4_cmd server' _ "$LIFECYCLE")" || fail "_ds4_cmd server exited non-zero"

EXPECT="caffeinate -ism ./ds4-server --model gguf/DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf --metal --ssd-streaming --ctx 131072 --kv-disk-dir \"$HOME/Library/Caches/ds4-server/kv-v4.1-flash-1214\" --kv-disk-space-mb 8192 --kv-cache-cold-max-tokens 90000 --kv-cache-continued-interval-tokens 50000 --host \"127.0.0.1\""

# --- A. Full-string equality lock (primary) ---------------------------------
# Catches flag addition, removal, reordering, and value changes in one shot.
[ "$CMD" = "$EXPECT" ] || fail "_ds4_cmd server command string does not match the expected launch flags
  expected: $EXPECT
  actual:   $CMD
  If the ds4-server flags were changed intentionally, this test's expected value must be updated too."

# --- B. Per-flag diagnostic assertions --------------------------------------
# Deliberately overlapping with A: A reports the whole diff, B names the flag.
case "$CMD" in
    *"--ssd-streaming"*) ;;
    *) fail "--ssd-streaming is missing: without it the 365.7 GB model tries to load fully into 128 GB of memory" ;;
esac

case "$CMD" in
    *"--model gguf/DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf"*) ;;
    *) fail "explicit --model gguf/DeepSeek-V4.1-Flash-1214-IQ2_XXS-Q2_K-imatrix.gguf is missing: the default ds4flash.gguf symlink gets repointed by downloads" ;;
esac

case "$CMD" in
    *"--kv-cache-continued-interval-tokens 50000"*) ;;
    *) fail "--kv-cache-continued-interval-tokens 50000 is missing from the ds4-server launch command" ;;
esac

case "$CMD" in
    *"--kv-cache-continued-interval-tokens 25000"*)
        fail "--kv-cache-continued-interval-tokens is still 25000 (expected 50000)" ;;
esac

# --- C. Sibling lock: the proxy branch (CPR-ORTH) ---------------------------
# _ds4_cmd has exactly two branches; locking only `server` would be asymmetric.
PROXY_CMD="$(bash -c '. "$1"; _ds4_cmd proxy' _ "$LIFECYCLE")" || fail "_ds4_cmd proxy exited non-zero"
PROXY_EXPECT="env PYTHONUNBUFFERED=1 uv run python -m proxy.server"
[ "$PROXY_CMD" = "$PROXY_EXPECT" ] || fail "_ds4_cmd proxy command string changed
  expected: $PROXY_EXPECT
  actual:   $PROXY_CMD
  If the proxy launch command was changed intentionally, this test's expected value must be updated too."

echo "PASS: test-server-flags"
