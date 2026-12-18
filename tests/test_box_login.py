"""Tests for macos.lnk/.local/bin/box_login.

The script is loaded as a module, and a fake Mac stands in for `ps`, `open`,
`sudo`, `os.kill` and `time.sleep`. No test lists, kills or opens anything real.

Run: uv run --with pytest pytest tests/test_box_login.py -v
"""

import importlib.util
import os
import signal
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "macos.lnk/.local/bin/box_login"
ME = os.getuid()
OTHER = ME + 1


@pytest.fixture
def box(monkeypatch):
    loader = SourceFileLoader("box_login", str(SCRIPT))
    spec = importlib.util.spec_from_loader("box_login", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "box_login", mod)
    loader.exec_module(mod)
    return mod


def test_kills_only_own_launchd_children(box, monkeypatch):
    procs = [
        box.Proc(10, 1, ME, "LegacyImporterHost"),
        box.Proc(11, 1, ME, "SetStoreUpdateService"),
        box.Proc(20, 1, 0, "LegacyImporterHost"),
        box.Proc(21, 1, 0, "SetStoreUpdateService"),
        box.Proc(30, 4242, ME, "LegacyImporterHost"),
        box.Proc(31, 4242, ME, "SetStoreUpdateService"),
        box.Proc(40, 1, ME, "Safari"),
    ]
    kills = []
    monkeypatch.setattr(box.os, "kill", lambda pid, sig: kills.append((pid, sig)))
    counts = box.kill_leakers({p.pid: p for p in procs})
    assert kills == [(10, signal.SIGKILL), (11, signal.SIGKILL)]
    assert counts == {"LegacyImporterHost": 1, "SetStoreUpdateService": 1}


def test_kill_survives_vanished_process(box, monkeypatch):
    procs = [
        box.Proc(10, 1, ME, "LegacyImporterHost"),
        box.Proc(11, 1, ME, "LegacyImporterHost"),
    ]

    def kill(pid, _sig):
        if pid == 10:
            raise ProcessLookupError(pid)

    monkeypatch.setattr(box.os, "kill", kill)
    counts = box.kill_leakers({p.pid: p for p in procs})
    assert counts == {"LegacyImporterHost": 1, "SetStoreUpdateService": 0}
