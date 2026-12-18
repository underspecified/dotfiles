"""Tests for macos.lnk/.local/bin/box_login.

The script is loaded as a module, and a fake Mac stands in for `ps`, `open`,
`sudo`, `os.kill` and `time.sleep`. No test lists, kills or opens anything real.

Run: uv run --with pytest pytest tests/test_box_login.py -v
"""

import importlib.util
import os
import re
import signal
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "macos.lnk/.local/bin/box_login"
ME = os.getuid()
FALCON = (90, 1, 0, "/Library/SystemExtensions/x/com.crowdstrike.falcon.Agent")
DEVICE_TRUST = (
    91,
    1,
    ME,
    "/Applications/Box Device Trust.app/Contents/MacOS/Box Device Trust",
)


def apps(name: str, count: int, first_pid: int) -> list[tuple[int, int, int, str]]:
    """`count` launchd-parented copies of an app owned by the current user."""
    return [(first_pid + i, 1, ME, f"/Applications/{name}") for i in range(count)]


class FakeMac:
    """Answers the commands box_login runs; `procs` holds (pid, ppid, uid, path)."""

    def __init__(self, procs, *, sudo_rc=0, open_rc=0, tty=True):
        self.procs = {p[0]: p for p in procs}
        self.calls: list[list[str]] = []
        self.kills: list[tuple[int, int]] = []
        self.sudo_rc, self.open_rc, self.tty = sudo_rc, open_rc, tty

    def install(self, box, monkeypatch):
        monkeypatch.setattr(box.subprocess, "run", self.run)
        monkeypatch.setattr(box.os, "kill", self.kill)
        monkeypatch.setattr(box.time, "sleep", lambda _s: None)
        monkeypatch.setattr(box.sys, "stdin", self)
        monkeypatch.setattr(box.sys, "argv", ["box_login"])

    def isatty(self) -> bool:
        return self.tty

    def axc(self) -> str:
        rows = "".join(
            f"{pid:>5} ??  S      0:00.01 {Path(path).name[:15]}\n"
            for pid, _ppid, _uid, path in self.procs.values()
        )
        return "  PID   TT  STAT      TIME COMMAND\n" + rows

    def run(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        rc, out = 0, ""
        if cmd[:2] == ["/bin/ps", "-A"]:
            out = "".join(
                f"{pid:>6} {ppid:>6} {uid:>5} {path}\n"
                for pid, ppid, uid, path in self.procs.values()
            )
        elif cmd == ["/bin/ps", "-axc"]:
            out = self.axc()
        elif cmd[0] == "sudo":
            rc = self.sudo_rc
            if rc == 0:  # falconctl load starts the sensor
                self.procs[FALCON[0]] = FALCON
        elif cmd[0] == "open":
            rc = self.open_rc
        else:
            raise AssertionError(f"unexpected command: {cmd}")
        if kwargs.get("check") and rc:
            raise subprocess.CalledProcessError(rc, cmd)
        stdout = out if kwargs.get("text") else out.encode()
        return subprocess.CompletedProcess(cmd, rc, stdout=stdout, stderr="")

    def kill(self, pid, sig):
        self.kills.append((pid, sig))
        del self.procs[pid]


def run_main(box, monkeypatch, capsys, fake) -> list[str]:
    fake.install(box, monkeypatch)
    assert box.main() == 0
    return capsys.readouterr().out.strip().splitlines()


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


def test_open_names_chrome(box, monkeypatch, capsys):
    fake = FakeMac([FALCON, DEVICE_TRUST])
    run_main(box, monkeypatch, capsys, fake)
    opens = [c for c in fake.calls if box.BOX_URL in c]
    assert opens == [["open", "-a", "Google Chrome", box.BOX_URL]]


def test_piled_up_helpers_killed_then_ok(box, monkeypatch, capsys):
    helpers = [
        (
            1000 + i,
            1,
            ME,
            "/S/L/LegacyImporterHost.appex/Contents/MacOS/LegacyImporterHost",
        )
        for i in range(1300)
    ] + [
        (
            5000 + i,
            1,
            ME,
            "/S/L/SetStoreUpdateService.xpc/Contents/MacOS/SetStoreUpdateService",
        )
        for i in range(700)
    ]
    fake = FakeMac([FALCON, DEVICE_TRUST, *helpers, *apps("Slack", 50, 9000)])
    assert len(fake.axc()) > box.LIMIT
    lines = run_main(box, monkeypatch, capsys, fake)
    assert len(fake.kills) == 2000
    assert (
        "Leaked helpers killed: LegacyImporterHost 1300, SetStoreUpdateService 700"
        in lines
    )
    assert not any(ln.startswith("Close to free") for ln in lines)
    m = re.fullmatch(r"OK: (\d+) bytes, Box opened", lines[-1])
    assert m and int(m[1]) == len(fake.axc()) <= box.LIMIT


def test_over_lists_top_three(box, monkeypatch, capsys):
    procs = [
        FALCON,
        DEVICE_TRUST,
        *apps("BigApp", 1200, 10000),
        *apps("MidApp", 600, 20000),
        *apps("SmallApp", 300, 30000),
        *apps("Tiny", 5, 40000),
    ]
    fake = FakeMac(procs)
    lines = run_main(box, monkeypatch, capsys, fake)
    assert fake.kills == []
    assert any(ln.startswith("Close to free") for ln in lines)
    m = re.fullmatch(r"OVER: (\d+) bytes; close: BigApp, MidApp, SmallApp", lines[-1])
    assert m and int(m[1]) == len(fake.axc()) > box.LIMIT
    assert ["open", "-a", "Google Chrome", box.BOX_URL] in fake.calls


def test_failed_open_says_not_opened(box, monkeypatch, capsys):
    fake = FakeMac([FALCON, DEVICE_TRUST], open_rc=1)
    lines = run_main(box, monkeypatch, capsys, fake)
    m = re.fullmatch(
        rf"OK: (\d+) bytes, Box not opened; open {re.escape(box.BOX_URL)} in Chrome",
        lines[-1],
    )
    assert m


LEAKED = (
    70,
    1,
    ME,
    "/S/L/SetStoreUpdateService.xpc/Contents/MacOS/SetStoreUpdateService",
)


def test_no_tty_never_waits_on_sudo(box, monkeypatch, capsys):
    fake = FakeMac([DEVICE_TRUST, LEAKED], sudo_rc=1, tty=False)
    lines = run_main(box, monkeypatch, capsys, fake)
    assert [c for c in fake.calls if c[0] == "sudo"] == [
        ["sudo", "-n", box.FALCONCTL, "load"]
    ]
    assert any("Terminal" in ln for ln in lines[:-1])
    assert lines[-1] == "FALCON: not running; run box_login in Terminal"
    assert fake.kills == []
    assert not [c for c in fake.calls if box.BOX_URL in c]


def test_tty_keeps_password_prompt(box, monkeypatch, capsys):
    fake = FakeMac([DEVICE_TRUST], tty=True)
    lines = run_main(box, monkeypatch, capsys, fake)
    assert [c for c in fake.calls if c[0] == "sudo"] == [
        ["sudo", box.FALCONCTL, "load"]
    ]
    assert "Falcon sensor: running" in lines
    assert re.fullmatch(r"OK: \d+ bytes, Box opened", lines[-1])
