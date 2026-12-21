"""Tests for macos.lnk/.local/bin/snitch_push.

Every model here is synthetic. Never put a real Little Snitch export, or any
name from one, into this file: the repo is public (dotfiles#69).

Run: uv run --with pytest pytest tests/test_snitch_push.py -v
"""

import importlib.util
import json
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "macos.lnk/.local/bin/snitch_push"
DOMAINS_URL = "https://lists.example/domains.txt"
HOSTS_URL = "https://lists.example/hosts"
FAKE_APP = "/Applications/Fake.app/Contents/MacOS/Fake"
MESSAGE = "littlesnitch: snitch_push from fakehost"


@pytest.fixture
def sync(monkeypatch):
    loader = SourceFileLoader("snitch_push", str(SCRIPT))
    spec = importlib.util.spec_from_loader("snitch_push", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "snitch_push", mod)
    loader.exec_module(mod)
    return mod


def live_model() -> dict:
    """A small export: a domain list, a hosts file, a built-in group, one app rule."""
    updated = {
        "lastSuccessfulUpdate": "2026-12-20T00:00:00Z",
        "lastFailedUpdate": "2026-12-01T00:00:00Z",
        "lastModifyingUpdate": "2026-12-20T00:00:00Z",
        "lastModifyingUpdateCachingIdentifier": "etag-1",
        "lastModifyingUpdateModification": 1,
        "lastModifyingUpdateRulesAddedCount": 4,
        "lastModifyingUpdateRulesRemovedCount": 2,
        "lastUpdateInvalidDomainsCount": 0,
        "wasBlocklistOnLastUpdate": True,
    }
    return {
        "blocklistStatistics": {
            "ads.example": {"lastUsed": 1.0, "useCount": 3},
            "h/track.test": {"lastUsed": 2.0, "useCount": 1},
        },
        "bundleVersion": 7000,
        "codeRequirements": {
            "com.fake.app": {"requirement": "identifier com.fake.app"}
        },
        "developerTeamNames": {"FAKE000001": "Fake Developer"},
        "disabledDomainsInLists": ["zeta.example", "ads.example"],
        "disabledHostNamesInLists": ["track.test"],
        "disabledIPAddressRangesInLists": [],
        "globalDefaults": {
            "allowCommandLineAccess": True,
            "networkFilterEnabled": True,
            "ipAddressDatabaseLastUpdateCheck": 1.0,
            "ipAddressDatabaseLastUpdateCheckResult": 0,
        },
        "groups": {
            "aaaaaa": {
                "type": "loadedFromURL",
                "loadFromURL": DOMAINS_URL,
                "userProvidedName": "Fake Domains",
                "isActive": True,
                "updateInterval": 86400,
                **updated,
            },
            "bbbbbb": {
                "type": "loadedFromURL",
                "loadFromURL": HOSTS_URL,
                "factoryName": "Fake Hosts",
                "isActive": True,
                "updateInterval": 86400,
                **updated,
            },
            "cccccc": {
                "type": "builtinMacOSServices",
                "factoryName": "Fake Services",
                "isActive": True,
            },
        },
        "knownNEs": ["com.fake.ne2", "com.fake.ne1"],
        "lastSeenExecutableByCodeIdentifier": {"com.fake.app": FAKE_APP},
        "rules": [
            {
                "action": "deny",
                "creationDate": "2026-12-01T00:00:00Z",
                "group": "aaaaaa",
                "lastUsed": 5.0,
                "modificationDate": "2026-12-20T00:00:00Z",
                "origin": "frontend",
                "remote": "list",
                "remote-list": {
                    "domainNames": ["ads.example", "more.example", "zeta.example"]
                },
                "useCount": 9,
            },
            {
                "action": "deny",
                "creationDate": "2026-12-01T00:00:00Z",
                "group": "bbbbbb",
                "modificationDate": "2026-12-20T00:00:00Z",
                "origin": "frontend",
                "remote": "list",
                "remote-list": {
                    "hostNames": ["track.test"],
                    "unapprovedHostNames": ["fresh.test"],
                },
            },
            {
                "action": "allow",
                "creationDate": "2025-01-01T00:00:00Z",
                "lastUsed": 7.0,
                "modificationDate": "2025-01-02T00:00:00Z",
                "origin": "alert",
                "process": FAKE_APP,
                "remote": "any",
                "remote-hosts": "api.fake.example",
                "useCount": 2,
            },
        ],
        "statisticsModelCreationDate": 1.0,
        "users": [
            {
                "uid": 501,
                "shortName": "fake",
                "defaults": {
                    "monitorWindowFloating": False,
                    "pidOfLSCShowingWelcomeWindow": 123,
                    "pidOfLSCShowingEndpointSecuritySetup": 124,
                    "geoViewMyLocationLatitude": 1.5,
                    "geoViewMyLocationLongitude": 2.5,
                },
            },
            {"uid": 0, "shortName": "root", "defaults": {}},
        ],
    }


def list_rule(model: dict, group: str) -> dict:
    return next(
        r for r in model["rules"] if r.get("remote") == "list" and r["group"] == group
    )


def app_rule(model: dict) -> dict:
    return next(r for r in model["rules"] if r.get("process") == FAKE_APP)


# --- strip -------------------------------------------------------------------


def test_strip_drops_statistics_and_downloaded_entries(sync):
    out = sync.strip(live_model())
    assert "blocklistStatistics" not in out
    assert all("remote-list" not in r for r in out["rules"])


def test_strip_drops_fields_that_move_on_their_own(sync):
    out = sync.strip(live_model())
    for key in (
        "developerTeamNames",
        "lastSeenExecutableByCodeIdentifier",
        "statisticsModelCreationDate",
    ):
        assert key not in out
    for group in out["groups"].values():
        assert not set(sync.VOLATILE_GROUP) & group.keys()
    for rule in out["rules"]:
        assert "lastUsed" not in rule and "useCount" not in rule
    assert "modificationDate" not in list_rule(out, "aaaaaa")
    assert "ipAddressDatabaseLastUpdateCheck" not in out["globalDefaults"]
    assert "ipAddressDatabaseLastUpdateCheckResult" not in out["globalDefaults"]
    defaults = next(u for u in out["users"] if u["uid"] == 501)["defaults"]
    assert defaults == {"monitorWindowFloating": False}


def test_strip_keeps_settings(sync):
    live = live_model()
    out = sync.strip(live)
    assert out["groups"].keys() == live["groups"].keys()
    assert out["groups"]["bbbbbb"]["isActive"] is True
    assert out["groups"]["aaaaaa"]["loadFromURL"] == DOMAINS_URL
    assert out["disabledDomainsInLists"] == ["ads.example", "zeta.example"]
    assert out["disabledHostNamesInLists"] == ["track.test"]
    assert len(out["rules"]) == 3
    assert app_rule(out)["modificationDate"] == "2025-01-02T00:00:00Z"
    assert app_rule(out)["remote-hosts"] == "api.fake.example"
    assert out["codeRequirements"] == live["codeRequirements"]
    assert out["globalDefaults"]["networkFilterEnabled"] is True


def test_strip_is_stable(sync):
    once = sync.dump(sync.strip(live_model()))
    assert sync.dump(sync.strip(sync.strip(live_model()))) == once


def test_strip_ignores_order_and_counters(sync):
    shuffled = live_model()
    for key in ("rules", "users", "knownNEs", "disabledDomainsInLists"):
        shuffled[key].reverse()
    app_rule(shuffled)["useCount"] = 99
    shuffled["groups"]["aaaaaa"]["lastSuccessfulUpdate"] = "2026-12-21T00:00:00Z"
    list_rule(shuffled, "aaaaaa")["modificationDate"] = "2026-12-21T00:00:00Z"
    assert sync.dump(sync.strip(shuffled)) == sync.dump(sync.strip(live_model()))


def test_a_team_name_rewritten_at_runtime_is_no_change(sync):
    """developerTeamNames is a cache Little Snitch rewrites (#70 live test 4)."""
    later = live_model()
    later["developerTeamNames"]["FAKE000001"] = "Fake Developer, Inc."
    assert sync.dump(sync.strip(later)) == sync.dump(sync.strip(live_model()))


def test_strip_leaves_its_input_alone(sync):
    live = live_model()
    sync.strip(live)
    assert live == live_model()


DNS_EXCEPTIONS = [{"domainName": "one.example"}, {"domainName": "two.example"}]
DOMAINS = ["one.example", "two.example"]

# Lists that are sets: Little Snitch exports them in no fixed order (live
# test 1 on #70 saw two DNS exceptions swap between pulls).
SETS = [
    pytest.param(
        lambda m, v: m.update(
            noProfilePseudoProfile={"name": "Fake", "dnsEncryptionExceptions": v}
        ),
        DNS_EXCEPTIONS,
        id="no-profile DNS exceptions",
    ),
    pytest.param(
        lambda m, v: m.update(
            profiles={"Fake Profile": {"dnsEncryptionExceptions": v}}
        ),
        DNS_EXCEPTIONS,
        id="profile DNS exceptions",
    ),
    pytest.param(
        lambda m, v: m.update(profiles=[{"dnsEncryptionExceptions": v}]),
        DNS_EXCEPTIONS,
        id="profile DNS exceptions, profiles as a list",
    ),
    pytest.param(
        lambda m, v: m["globalDefaults"].update(dnsEncryptionEnabledConfigurations=v),
        ["config-one", "config-two"],
        id="enabled DNS configurations",
    ),
    pytest.param(
        lambda m, v: app_rule(m).update({"remote-domains": v}),
        DOMAINS,
        id="a rule's domains",
    ),
]


@pytest.mark.parametrize(("put", "items"), SETS)
def test_strip_ignores_the_order_of_sets(sync, put, items):
    a, b = live_model(), live_model()
    put(a, list(items))
    put(b, list(reversed(items)))
    assert sync.dump(sync.strip(a)) == sync.dump(sync.strip(b))


def test_dump_sorts_keys_and_ends_with_newline(sync):
    text = sync.dump({"b": 1, "a": {"d": 2, "c": 3}})
    assert text == '{\n  "a": {\n    "c": 3,\n    "d": 2\n  },\n  "b": 1\n}\n'


# --- snitch_push -------------------------------------------------------------

REAL_RUN = subprocess.run


class FakeSnitch:
    """Stands in for `sudo littlesnitch`, runs git for real, records each call."""

    def __init__(self, sync, live: dict):
        self.sync, self.live = sync, live
        self.calls: list[list[str]] = []

    @property
    def exports(self) -> int:
        return sum(
            1 for c in self.calls if c[:3] == ["sudo", self.sync.CLI, "export-model"]
        )

    @property
    def git_commands(self) -> list[str]:
        """Each git call's subcommand (the word after `git -C <folder>`)."""
        return [c[3] for c in self.calls if c[0] == "git"]

    def run(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        if cmd[0] == "git":
            return REAL_RUN(cmd, **kwargs)
        assert cmd == ["sudo", self.sync.CLI, "export-model"], cmd
        return subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps(self.live).encode()
        )


def git(repo: Path, *args: str) -> str:
    """Runs git in `repo` under the test's own git config; returns stdout."""
    return REAL_RUN(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout


@pytest.fixture
def home(sync, tmp_path, monkeypatch):
    """A repo with one commit at tmp_path/repo, SNITCH_DIR = repo/littlesnitch.

    git reads only tmp_path/gitconfig: no signing, no hooks, a test user. The
    CLI path is fake, the user isn't root, and the host is "fakehost".
    """
    config = tmp_path / "gitconfig"
    config.write_text(
        "[user]\n\tname = t\n\temail = t@t\n"
        "[commit]\n\tgpgsign = false\n"
        "[core]\n\thooksPath = /dev/null\n"
        "[init]\n\tdefaultBranch = main\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    (repo / "littlesnitch").mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "other").write_text("committed\n")
    git(repo, "add", "other")
    git(repo, "commit", "-qm", "init")
    monkeypatch.setenv("SNITCH_DIR", str(repo / "littlesnitch"))
    cli = tmp_path / "littlesnitch"
    cli.touch()
    monkeypatch.setattr(sync, "CLI", str(cli))
    monkeypatch.setattr(sync.os, "geteuid", lambda: 501)
    monkeypatch.setattr(sync.socket, "gethostname", lambda: "fakehost.local")
    return repo


def run(sync, monkeypatch, fake: FakeSnitch, *args: str) -> int:
    monkeypatch.setattr(sync.subprocess, "run", fake.run)
    monkeypatch.setattr(sys, "argv", ["/fake/bin/snitch_push", *args])
    return sync.main()


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def test_first_run_writes_and_commits_model_json(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 0
    path = home / "littlesnitch/model.json"
    assert path.read_text() == sync.dump(sync.strip(live_model()))
    assert path.stat().st_mode & 0o777 == 0o600
    assert git(home, "log", "-1", "--format=%s").strip() == MESSAGE
    assert git(home, "show", "--name-only", "--format=", "HEAD").split() == [
        "littlesnitch/model.json"
    ]
    out = capsys.readouterr().out
    assert f"{path}: new" in out
    assert f"Committed {git(home, 'rev-parse', '--short', 'HEAD').strip()}" in out


def test_it_leaves_other_dirty_files_alone(sync, home, monkeypatch):
    (home / "other").write_text("staged\n")
    git(home, "add", "other")
    (home / "other").write_text("unstaged\n")
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 0
    assert git(home, "show", "--name-only", "--format=", "HEAD").split() == [
        "littlesnitch/model.json"
    ]
    assert git(home, "status", "--porcelain").splitlines() == ["MM other"]
    assert git(home, "show", ":other") == "staged\n"
    assert (home / "other").read_text() == "unstaged\n"


def test_a_changed_export_commits_again(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake)
    first = head(home)
    del fake.live["groups"]["bbbbbb"]["isActive"]
    capsys.readouterr()
    assert run(sync, monkeypatch, fake) == 0
    out = capsys.readouterr().out
    assert "model.json: updated" in out
    assert '-      "isActive": true,' in out
    assert git(home, "rev-parse", "HEAD~1").strip() == first
    assert git(home, "show", "--name-only", "--format=", "HEAD").split() == [
        "littlesnitch/model.json"
    ]
    assert git(home, "status", "--porcelain") == ""


def test_no_change_commits_nothing(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake)
    before = head(home)
    fake.live["rules"].reverse()
    app_rule(fake.live)["useCount"] = 50
    capsys.readouterr()
    assert run(sync, monkeypatch, fake) == 0
    assert "unchanged, nothing committed" in capsys.readouterr().out
    assert head(home) == before
    assert git(home, "status", "--porcelain") == ""


def edit_unstaged(path: Path) -> None:
    path.write_text("{}\n")


def edit_staged(path: Path) -> None:
    path.write_text("{}\n")
    git(path.parent, "add", path.name)


@pytest.mark.parametrize(
    ("committed", "edit", "state"),
    [
        (True, edit_unstaged, "unstaged"),
        (True, edit_staged, "staged"),
        (False, edit_unstaged, "untracked"),
    ],
)
def test_refuses_uncommitted_edits(
    sync, home, monkeypatch, capsys, committed, edit, state
):
    path = home / "littlesnitch/model.json"
    if committed:
        run(sync, monkeypatch, FakeSnitch(sync, live_model()))
    edit(path)
    before = head(home)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    err = capsys.readouterr().err
    assert f"{path} has uncommitted edits ({state})" in err
    assert "commit or discard them first" in err
    assert fake.exports == 0
    assert path.read_text() == "{}\n"
    assert head(home) == before


def test_never_pushes(sync, home, monkeypatch, tmp_path):
    remote = tmp_path / "remote.git"
    REAL_RUN(["git", "init", "-q", "--bare", str(remote)], check=True, timeout=60)
    git(home, "remote", "add", "origin", str(remote))
    git(home, "push", "-q", "-u", "origin", "main")
    pushed = git(remote, "rev-parse", "main").strip()
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake)
    del fake.live["groups"]["bbbbbb"]["isActive"]
    run(sync, monkeypatch, fake)
    assert git(home, "rev-list", "--count", "origin/main..HEAD").strip() == "2"
    assert git(remote, "rev-parse", "main").strip() == pushed
    assert "push" not in fake.git_commands


def test_refuses_a_missing_folder(sync, home, monkeypatch, capsys):
    folder = home / "nowhere"
    monkeypatch.setenv("SNITCH_DIR", str(folder))
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    assert f"no folder {folder}" in capsys.readouterr().err
    assert fake.exports == 0
    assert not folder.exists()


def test_refuses_a_folder_outside_git(sync, home, monkeypatch, capsys, tmp_path):
    folder = tmp_path / "plain/littlesnitch"
    folder.mkdir(parents=True)
    monkeypatch.setenv("SNITCH_DIR", str(folder))
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    assert "not in a git repo" in capsys.readouterr().err
    assert fake.exports == 0


def test_refuses_a_model_json_the_repo_ignores(sync, home, monkeypatch, capsys):
    """As when private/ isn't cloned and the public lnk tree is the repo."""
    (home / ".gitignore").write_text("/littlesnitch/\n")
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    assert "gitignored" in capsys.readouterr().err
    assert fake.exports == 0
    assert not (home / "littlesnitch/model.json").exists()


def test_a_failed_commit_exits_1_and_leaves_model_json_uncommitted(
    sync, home, monkeypatch, capsys
):
    hooks = home / "failing-hooks"
    hooks.mkdir()
    (hooks / "pre-commit").write_text("#!/bin/sh\necho refused by hook >&2\nexit 1\n")
    (hooks / "pre-commit").chmod(0o755)
    git(home, "config", "core.hooksPath", str(hooks))
    before = head(home)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    err = capsys.readouterr().err
    assert "git commit failed" in err
    assert "refused by hook" in err
    assert head(home) == before
    assert git(home, "status", "--porcelain", "--", "littlesnitch/model.json") != ""
    assert run(sync, monkeypatch, FakeSnitch(sync, live_model())) == 1
    assert "uncommitted edits" in capsys.readouterr().err


def test_stops_on_an_unexpected_layout(sync, home, monkeypatch, capsys):
    live = live_model()
    live["groups"]["not-six"] = live["groups"].pop("cccccc")
    before = head(home)
    assert run(sync, monkeypatch, FakeSnitch(sync, live)) == 1
    assert "6-letter" in capsys.readouterr().err
    assert not (home / "littlesnitch/model.json").exists()
    assert head(home) == before


def test_a_git_timeout_is_a_clean_error(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    real = fake.run

    def slow(cmd, **kwargs):
        if cmd[0] == "git":
            raise subprocess.TimeoutExpired(cmd, 60)
        return real(cmd, **kwargs)

    monkeypatch.setattr(fake, "run", slow)
    assert run(sync, monkeypatch, fake) == 1
    assert "snitch_push: git rev-parse took over 60 s" in capsys.readouterr().err


def test_refuses_to_run_as_root(sync, home, monkeypatch, capsys):
    monkeypatch.setattr(sync.os, "geteuid", lambda: 0)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake) == 1
    assert "as yourself" in capsys.readouterr().err
    assert fake.calls == []


def test_stray_arguments_are_refused(sync, home, monkeypatch):
    """`--dry-run` belonged to the old apply command; it must not commit."""
    fake = FakeSnitch(sync, live_model())
    with pytest.raises(SystemExit) as exc:
        run(sync, monkeypatch, fake, "--dry-run")
    assert exc.value.code == 2
    assert fake.calls == []
