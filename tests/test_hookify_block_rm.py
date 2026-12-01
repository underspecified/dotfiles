"""Tests for .claude/hookify.block-rm.local.md.

Each case goes through hookify's real PreToolUse hook (tests/hookify_hook.py).

Run: uv run --with pytest pytest tests/test_hookify_block_rm.py -v
"""

from pathlib import Path

import pytest
from hookify_hook import needs_hookify, verdict

RULE = Path(__file__).resolve().parents[1] / ".claude/hookify.block-rm.local.md"

BLOCKED = [
    # The issue's list (#51): the guard keeps its purpose.
    "rm x",
    "rm -rf x",
    "sudo rm x",
    "cd d && rm x",
    "x; rm y",
    "ls | xargs rm -f",
    "ls | xargs rm\n",
    "git rm x",
    "git rm -f x",
    "git rm -r --cached x",
    # Other ways to reach rm.
    "/bin/rm x",
    "\\rm x",
    "command rm x",
    "find . -name y -exec rm {} +",
    "(rm x)",
    "echo $(rm x)",
    "x|rm y",
    "x&&rm y",
    "RM x",
    "rm\tx",
    "ls\nrm x",
    'sh -c "rm x"',
    # rm as the last word: nothing follows it, but xargs feeds it.
    "ls | xargs rm",
    "find . -name y -print0 | xargs -0 rm",
    # The price of that, kept visible: a command that only ends in the word rm,
    # or in ".rm", is blocked too.
    "which rm",
    "ls *.rm",
]

ALLOWED = [
    "git rm --cached x",
    "trash x",
    "npm run format x",
    "echo arm x",
    "echo arm",
    # Scratch directories.
    "rm -rf /tmp/x",
    "rm -rf /private/tmp/claude-502/s/scratchpad/x",
    # --rm is a flag, not the command (#51).
    "dispatch -C 'd' send --file x --rm --json",
    "dispatch send --file x --rm",
    "docker run --rm img",
    'dispatch send "the --rm flag deletes the file"',
    "x -rm y",
    "some-rm x",
]


pytestmark = needs_hookify


@pytest.mark.parametrize("command", BLOCKED)
def test_rm_is_blocked(tmp_path: Path, command: str) -> None:
    assert verdict(RULE, command, tmp_path) == "block"


@pytest.mark.parametrize("command", ALLOWED)
def test_not_an_rm_is_allowed(tmp_path: Path, command: str) -> None:
    assert verdict(RULE, command, tmp_path) == "allow"
