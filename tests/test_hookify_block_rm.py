"""Tests for .claude/hookify.block-rm.local.md.

Each case goes through hookify's real PreToolUse hook: the installed copy's
hooks/pretooluse.py, started as its hooks.json starts it (python3 and
CLAUDE_PLUGIN_ROOT). The cwd is a tmp project that holds only a copy of the rule
file, and HOME is an empty dir, so the global ~/.claude rules stay out.

Run: uv run --with pytest pytest tests/test_hookify_block_rm.py -v
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RULE = Path(__file__).resolve().parents[1] / ".claude/hookify.block-rm.local.md"
INSTALLED = Path.home() / ".claude/plugins/installed_plugins.json"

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


def hookify_root() -> Path | None:
    """The installed hookify copy, from HOOKIFY_ROOT or Claude Code's plugin list."""
    override = os.environ.get("HOOKIFY_ROOT")
    if override:
        return Path(override)
    try:
        plugins = json.loads(INSTALLED.read_text())["plugins"]
    except (OSError, ValueError, KeyError):
        return None
    for name, installs in plugins.items():
        if not name.startswith("hookify@"):
            continue
        for install in installs:
            root = Path(install["installPath"])
            if (root / "hooks/pretooluse.py").is_file():
                return root
    return None


ROOT = hookify_root()
PYTHON3 = shutil.which("python3")

pytestmark = pytest.mark.skipif(
    ROOT is None or PYTHON3 is None,
    reason="needs hookify installed under ~/.claude/plugins, and python3",
)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project whose only hookify rule is this repo's block-rm rule."""
    (tmp_path / "home").mkdir()
    rules = tmp_path / "project/.claude"
    rules.mkdir(parents=True)
    shutil.copy(RULE, rules / RULE.name)
    return tmp_path


def verdict(project: Path, command: str) -> str:
    """Run the hook on a Bash command: 'block', 'allow', or what it said instead."""
    if ROOT is None or PYTHON3 is None:
        pytest.skip("needs hookify and python3")
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    result = subprocess.run(
        [PYTHON3, str(ROOT / "hooks/pretooluse.py")],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
        cwd=project / "project",
        env={
            **os.environ,
            "HOME": str(project / "home"),
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
        },
    )
    out = json.loads(result.stdout)
    if out == {}:
        return "allow"
    if out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
        return "block"
    return f"unexpected output: {out}"


@pytest.mark.parametrize("command", BLOCKED)
def test_rm_is_blocked(project: Path, command: str) -> None:
    assert verdict(project, command) == "block"


@pytest.mark.parametrize("command", ALLOWED)
def test_not_an_rm_is_allowed(project: Path, command: str) -> None:
    assert verdict(project, command) == "allow"
