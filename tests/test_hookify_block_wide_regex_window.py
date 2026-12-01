"""Tests for .claude/hookify.block-wide-regex-window.local.md (#55).

Claude Code's grep is ugrep, which rejects a pattern with a window on both
sides of the match as "exceeds complexity limits", from about 16 characters a
window, whatever the file size. One window of any width passes, and so do
`grep -P` and `rg`. Each case goes through hookify's real PreToolUse hook
(tests/hookify_hook.py).

Run: uv run --with pytest pytest tests/test_hookify_block_wide_regex_window.py -v
"""

from pathlib import Path

import pytest
from hookify_hook import needs_hookify, verdict

RULE = (
    Path(__file__).resolve().parents[1]
    / ".claude/hookify.block-wide-regex-window.local.md"
)

BLOCKED = [
    # Two windows of 16 or more: ugrep fails each of these (measured, 7.8.4).
    "grep -o -E '.{0,400}X.{0,400}' f.jsonl",
    "grep -oE '.{0,100}X.{0,100}' f",
    "grep -oE '.{5,120}X.{5,120}' f",
    "grep -oE '.{0,80}X.{0,80}' f",
    "grep -oE '.{0,99}X.{0,99}' f",
    "grep -oE '.{0,16}X.{0,16}' f",
    "grep -oE '.{0,40}(X|Y).{0,40}' f",
    "grep -oE '[^\"]{0,40}X[^\"]{0,40}' f",
    "grep -oE 'X.{0,20}Y.{0,20}' f",
    "grep -o '.\\{0,40\\}X.\\{0,40\\}' f",
    "jq -c . f | grep -oE '.{0,40}X.{0,40}'",
    "egrep -o '.{0,100}X.{0,100}' f",
    "ugrep -o -E '.{0,100}X.{0,100}' f",
    "GREP -oE '.{0,40}X.{0,40}' f",
    # Known edge, kept visible: a command that only mentions such a grep on
    # one line is blocked too.
    "echo \"grep '.{0,40}X.{0,40}'\"",
]

ALLOWED = [
    # ugrep passes these.
    "grep -oE '.{0,15}X.{0,15}' f",
    "grep -oE 'X.{0,1000}' f",
    "grep -oE '.{0,400}X' f",
    "grep -oE '.{40}X.{40}' f",
    "grep -c X f",
    # The fixes the block message gives.
    "grep -oP '.{0,400}X.{0,400}' f",
    "grep -o -P '.{0,400}X.{0,400}' f",
    "grep -o --perl-regexp '.{0,400}X.{0,400}' f",
    "rg -o '.{0,400}X.{0,400}' f",
    "jq -r 'select(.type == \"user\") | .message' f.jsonl",
    # Not ugrep.
    "git grep -E '.{0,400}X.{0,400}'",
    "pgrep -l '.{0,400}X.{0,400}'",
    "echo {1..100}",
    # A heredoc script: grep and the windows aren't on one line.
    "python3 - <<'EOF'\nimport re  # not grep\nre.findall(r'.{0,40}X.{0,40}', s)\nEOF",
    # Known edge, kept visible: ugrep fails this asymmetric pair, but the rule
    # lets it through (only one window is 16 or more).
    "grep -oE '.{0,10}X.{0,400}' f",
]

pytestmark = needs_hookify


@pytest.mark.parametrize("command", BLOCKED)
def test_two_sided_window_is_blocked(tmp_path: Path, command: str) -> None:
    assert verdict(RULE, command, tmp_path) == "block"


@pytest.mark.parametrize("command", ALLOWED)
def test_other_command_is_allowed(tmp_path: Path, command: str) -> None:
    assert verdict(RULE, command, tmp_path) == "allow"
