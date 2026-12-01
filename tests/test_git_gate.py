"""Tests for the doc reminder in .claude/hooks/git_gate.sh.

Each case runs the real hook as Claude Code does: the Bash command arrives as
JSON on stdin, and the hook's JSON (or nothing) comes back on stdout. The
commands point at a tmp git repo with a CLAUDE.md, which is what makes the hook
remind.

Run: uv run --with pytest pytest tests/test_git_gate.py -v
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude/hooks/git_gate.sh"
OVER_100MB = 100 * 1024 * 1024 + 1

pytestmark = pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("bash", "git", "jq")),
    reason="needs bash, git and jq",
)

# A commit whose pathspec is only priorities.md files gets no reminder (#51).
# "{repo}" is the tmp repo.
PRIORITIES_ONLY = [
    'git -C {repo} commit -m "priorities: x" -- priorities.md',
    'git -C {repo} commit -m "a; b && c | d" -m "e -- f" -- priorities.md',
    'git -C {repo} commit -m "line one\nline two; more" -- priorities.md',
    "git -C {repo} commit -m 'it is \"quoted\"' -- priorities.md",
    'git -C {repo} commit -q -m "x" -- priorities.md && git -C {repo} push -q',
    'git -C {repo} commit -q -m "x" -- priorities.md; git -C {repo} log -1 | cat',
    'cd {repo} && git commit -q -m "x" -- priorities.md && git log --oneline -1',
    'git -C {repo} commit -m "x" -- planning/priorities.md',
    'git -C {repo} commit -m "x" -- a/priorities.md b/priorities.md',
    'git -C "{repo}" commit -m "x" -- priorities.md',
]

REMINDED = [
    # No pathspec: the hook can't tell what the commit takes.
    'git -C {repo} commit -m "x"',
    'git -C {repo} commit -am "x"',
    'git -C {repo} add code.sh && git -C {repo} commit -m "x"',
    # A pathspec with anything else in it.
    'git -C {repo} commit -m "x" -- code.sh',
    'git -C {repo} commit -m "x" -- priorities.md CLAUDE.md',
    'git -C {repo} commit -m "x" -- CLAUDE.md priorities.md',
    'git -C {repo} commit -m "x" -- my-priorities.md',
    'git -C {repo} commit -m "x" -- priorities.md.bak',
    'git -C {repo} commit -m "x" -- *',
    'git -C {repo} commit -m "x" -- ',
    # priorities.md is named, but not as this commit's pathspec.
    'git -C {repo} commit -m "tidy -- priorities.md"',
    "git -C {repo} commit -m 'tidy -- priorities.md'",
    "git -C {repo} commit -m x && git -C {repo} log -- priorities.md",
    # Priorities-only, in a shape the hook doesn't parse: it stays on the safe side.
    "git -C {repo} commit -m \"$(cat <<'EOF'\nmsg\nEOF\n)\" -- priorities.md",
    'git -C {repo} commit -m "x" -- "priorities.md"',
    'git -C {repo} commit -m "x" -- priorities.md 2>&1',
]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, timeout=30)
    (tmp_path / "CLAUDE.md").write_text("doc\n")
    return tmp_path


def run_hook(repo: Path, command: str) -> dict:
    """The hook's JSON for a Bash command, or {} when it prints nothing."""
    payload = json.dumps(
        {
            "tool_input": {"command": command.replace("{repo}", str(repo))},
            "cwd": str(repo),
        }
    )
    result = subprocess.run(
        ["bash", str(HOOK)],
        input=payload,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    return json.loads(result.stdout) if result.stdout.strip() else {}


def reminded(out: dict) -> bool:
    return "additionalContext" in out.get("hookSpecificOutput", {})


@pytest.mark.parametrize("command", PRIORITIES_ONLY)
def test_priorities_only_commit_passes_silently(repo: Path, command: str) -> None:
    """Nothing at all: no reminder, and no cd rewrite either."""
    assert run_hook(repo, command) == {}


@pytest.mark.parametrize("command", REMINDED)
def test_other_commits_are_reminded(repo: Path, command: str) -> None:
    assert reminded(run_hook(repo, command))


def test_size_guard_still_runs_first(repo: Path) -> None:
    """A staged file over GitHub's limit blocks even a priorities-only commit."""
    big = repo / "priorities.md"
    with big.open("wb") as f:
        f.truncate(OVER_100MB)
    subprocess.run(
        ["git", "-C", str(repo), "add", "priorities.md"], check=True, timeout=120
    )
    out = run_hook(repo, 'git -C {repo} commit -m "x" -- priorities.md')
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
