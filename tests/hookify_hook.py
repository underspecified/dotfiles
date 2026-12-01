"""Run one hookify rule through hookify's real PreToolUse hook.

The hook is the installed copy's hooks/pretooluse.py, started as its hooks.json
starts it (python3 and CLAUDE_PLUGIN_ROOT). The cwd is a tmp project that holds
only a copy of the rule file, and HOME is an empty dir, so the global ~/.claude
rules stay out.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

INSTALLED = Path.home() / ".claude/plugins/installed_plugins.json"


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

needs_hookify = pytest.mark.skipif(
    ROOT is None or PYTHON3 is None,
    reason="needs hookify installed under ~/.claude/plugins, and python3",
)


def verdict(rule: Path, command: str, tmp_path: Path) -> str:
    """Run the hook on a Bash command: 'block', 'allow', or what it said instead."""
    if ROOT is None or PYTHON3 is None:
        pytest.skip("needs hookify and python3")
    home = tmp_path / "home"
    rules = tmp_path / "project/.claude"
    home.mkdir(exist_ok=True)
    rules.mkdir(parents=True, exist_ok=True)
    shutil.copy(rule, rules / rule.name)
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
        cwd=tmp_path / "project",
        env={
            **os.environ,
            "HOME": str(home),
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
        },
    )
    out = json.loads(result.stdout)
    if out == {}:
        return "allow"
    if out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
        return "block"
    return f"unexpected output: {out}"
