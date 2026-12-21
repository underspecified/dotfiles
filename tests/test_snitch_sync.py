"""Tests for macos.lnk/.local/bin/snitch_sync (snitch_export, snitch_import).

Every model here is synthetic. Never put a real Little Snitch export, or any
name from one, into this file: the repo is public (dotfiles#69).

Run: uv run --with pytest pytest tests/test_snitch_sync.py -v
"""

import copy
import importlib.util
import json
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "macos.lnk/.local/bin/snitch_sync"
DOMAINS_URL = "https://lists.example/domains.txt"
HOSTS_URL = "https://lists.example/hosts"
NEW_URL = "https://lists.example/new.txt"
FAKE_APP = "/Applications/Fake.app/Contents/MacOS/Fake"


@pytest.fixture
def sync(monkeypatch):
    loader = SourceFileLoader("snitch_sync", str(SCRIPT))
    spec = importlib.util.spec_from_loader("snitch_sync", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "snitch_sync", mod)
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
    assert sync.diff(later, sync.strip(live_model())) == []
    merged, _ = sync.merge(later, sync.strip(live_model()))
    assert merged["developerTeamNames"] == {"FAKE000001": "Fake Developer, Inc."}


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
    kept = copy.deepcopy(b)
    assert sync.dump(sync.strip(a)) == sync.dump(sync.strip(b))
    assert sync.diff(a, b) == []
    assert b == kept


def test_dump_sorts_keys_and_ends_with_newline(sync):
    text = sync.dump({"b": 1, "a": {"d": 2, "c": 3}})
    assert text == '{\n  "a": {\n    "c": 3,\n    "d": 2\n  },\n  "b": 1\n}\n'


# --- merge -------------------------------------------------------------------


def test_merge_keeps_live_entries_for_unchanged_urls(sync):
    live = live_model()
    merged, new = sync.merge(live, sync.strip(live))
    assert new == []
    for group in ("aaaaaa", "bbbbbb"):
        assert (
            list_rule(merged, group)["remote-list"]
            == list_rule(live, group)["remote-list"]
        )
        assert list_rule(merged, group)["modificationDate"] == "2026-12-20T00:00:00Z"


def test_merge_matches_a_list_by_url_under_a_new_key(sync):
    live = live_model()
    saved = sync.strip(live)
    saved["groups"]["dddddd"] = saved["groups"].pop("aaaaaa")
    list_rule(saved, "aaaaaa")["group"] = "dddddd"
    merged, new = sync.merge(live, saved)
    assert new == []
    assert "aaaaaa" not in merged["groups"]
    assert (
        list_rule(merged, "dddddd")["remote-list"]
        == list_rule(live, "aaaaaa")["remote-list"]
    )
    assert merged["groups"]["dddddd"]["lastSuccessfulUpdate"] == "2026-12-20T00:00:00Z"


def test_merge_takes_the_saved_settings(sync):
    live = live_model()
    saved = sync.strip(live)
    saved["disabledDomainsInLists"] = ["more.example"]
    del saved["groups"]["bbbbbb"]["isActive"]
    list_rule(saved, "bbbbbb")["disabled"] = True
    saved["rules"].remove(app_rule(saved))
    saved["globalDefaults"]["networkFilterEnabled"] = False
    merged, _ = sync.merge(live, saved)
    assert merged["disabledDomainsInLists"] == ["more.example"]
    assert "isActive" not in merged["groups"]["bbbbbb"]
    assert list_rule(merged, "bbbbbb")["disabled"] is True
    assert all(r.get("process") != FAKE_APP for r in merged["rules"])
    assert merged["globalDefaults"]["networkFilterEnabled"] is False
    assert sync.strip(merged) == sync.strip(saved)


def test_merge_carries_what_strip_dropped_from_live(sync):
    live = live_model()
    merged, _ = sync.merge(live, sync.strip(live))
    for key in sync.VOLATILE_TOP:
        assert merged[key] == live[key]
    assert merged["globalDefaults"] == live["globalDefaults"]
    assert merged["groups"] == live["groups"]
    assert app_rule(merged)["useCount"] == 2
    assert list_rule(merged, "aaaaaa")["useCount"] == 9
    user = next(u for u in merged["users"] if u["uid"] == 501)
    assert user["defaults"]["geoViewMyLocationLatitude"] == 1.5


def test_merge_leaves_its_inputs_alone(sync):
    live, saved = live_model(), sync.strip(live_model())
    kept = copy.deepcopy(saved)
    sync.merge(live, saved)
    assert live == live_model()
    assert saved == kept


def new_list(sync, *, active: bool = True) -> dict:
    saved = sync.strip(live_model())
    saved["groups"]["eeeeee"] = {
        "type": "loadedFromURL",
        "loadFromURL": NEW_URL,
        "userProvidedName": "Fake New",
        "updateInterval": 86400,
        **({"isActive": True} if active else {}),
    }
    saved["rules"].append({"action": "deny", "group": "eeeeee", "remote": "list"})
    saved["disabledDomainsInLists"].append("only-in-new.example")
    return saved


def test_merge_flags_a_new_list_and_leaves_its_rule_out(sync):
    merged, new = sync.merge(live_model(), new_list(sync))
    assert new == [{"name": "Fake New", "url": NEW_URL, "active": True}]
    assert "eeeeee" in merged["groups"]
    assert all(r.get("group") != "eeeeee" for r in merged["rules"])


def test_merge_flags_a_new_list_that_is_off_as_inactive(sync):
    _, new = sync.merge(live_model(), new_list(sync, active=False))
    assert new == [{"name": "Fake New", "url": NEW_URL, "active": False}]


def test_merge_keeps_the_rule_of_a_live_list_with_no_rule_yet(sync):
    saved = new_list(sync)
    live = live_model()
    live["groups"]["eeeeee"] = copy.deepcopy(saved["groups"]["eeeeee"])
    merged, new = sync.merge(live, saved)
    assert new == []
    assert list_rule(merged, "eeeeee") == {
        "action": "deny",
        "group": "eeeeee",
        "remote": "list",
    }


# --- diff --------------------------------------------------------------------


def test_diff_of_equal_settings_is_empty(sync):
    live = live_model()
    assert sync.diff(live, sync.strip(live)) == []


def test_diff_names_a_group_switched_off(sync):
    saved = sync.strip(live_model())
    del saved["groups"]["bbbbbb"]["isActive"]
    assert sync.diff(live_model(), saved) == [
        'group "Fake Hosts": isActive: true → (none)'
    ]


def test_diff_names_exceptions_added_and_removed(sync):
    saved = sync.strip(live_model())
    saved["disabledDomainsInLists"] = ["ads.example", "more.example"]
    assert sync.diff(live_model(), saved) == [
        "disabledDomainsInLists: + more.example",
        "disabledDomainsInLists: - zeta.example",
    ]


def test_diff_names_rules_added_and_removed(sync):
    saved = sync.strip(live_model())
    rule = app_rule(saved)
    rule["action"] = "deny"
    rule["disabled"] = True
    assert sync.diff(live_model(), saved) == [
        "- rule allow Fake → api.fake.example",
        "+ rule deny Fake → api.fake.example (off)",
    ]


def test_diff_names_a_list_rule_by_its_group(sync):
    saved = sync.strip(live_model())
    list_rule(saved, "aaaaaa")["disabled"] = True
    assert sync.diff(live_model(), saved) == [
        '- rule deny any process → list "Fake Domains"',
        '+ rule deny any process → list "Fake Domains" (off)',
    ]


def test_diff_names_groups_added_and_removed(sync):
    saved = sync.strip(live_model())
    saved["groups"]["ffffff"] = saved["groups"].pop("cccccc")
    assert sync.diff(live_model(), saved) == [
        'group "Fake Services": removed',
        'group "Fake Services": added',
    ]


def test_diff_gives_a_path_for_anything_else(sync):
    saved = sync.strip(live_model())
    saved["globalDefaults"]["networkFilterEnabled"] = False
    next(u for u in saved["users"] if u["uid"] == 501)["defaults"][
        "monitorWindowFloating"
    ] = True
    assert sync.diff(live_model(), saved) == [
        "globalDefaults.networkFilterEnabled: true → false",
        "users.uid=501.defaults.monitorWindowFloating: false → true",
    ]


def test_diff_cuts_long_values(sync):
    saved = sync.strip(live_model())
    saved["codeRequirements"]["com.fake.app"]["requirement"] = "x" * 200
    (line,) = sync.diff(live_model(), saved)
    assert line.startswith("codeRequirements.com.fake.app.requirement: ")
    assert len(line) < 250
    assert line.endswith("…")


# --- snitch_export / snitch_import -------------------------------------------


class FakeSnitch:
    """Stands in for `subprocess.run`: `sudo littlesnitch`, and nothing else.

    Every command lands in `calls`; anything but littlesnitch (git, say) gets
    exit 1 and nothing more.

    export-model prints `live`. restore-model loads its file the way Little
    Snitch does (measured 12/19): a switched-off entry that no loaded list
    holds is dropped, then an active list with no rule downloads from
    `catalog`. Keys in `pinned` are globalDefaults a restore can't change.
    """

    def __init__(self, sync, live: dict, *, catalog=None, pinned=None):
        self.sync, self.live = sync, live
        self.catalog = (
            {NEW_URL: ["only-in-new.example", "other-new.example"]}
            if catalog is None
            else catalog
        )
        self.pinned = pinned or {}
        self.exports = 0
        self.restores: list[dict] = []
        self.calls: list[list[str]] = []

    def run(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        if cmd[:2] != ["sudo", self.sync.CLI]:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
        if cmd[2] == "export-model":
            self.exports += 1
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(self.live).encode()
            )
        assert cmd[2:4] == ["restore-model", "-t"], cmd
        model = json.loads(Path(cmd[4]).read_text())
        self.restores.append(copy.deepcopy(model))
        self.live = self.load(model)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"")

    def load(self, model: dict) -> dict:
        listed = {
            name
            for rule in model["rules"]
            for names in (rule.get("remote-list") or {}).values()
            for name in names
        }
        for key in ("disabledDomainsInLists", "disabledHostNamesInLists"):
            model[key] = [n for n in model.get(key, []) if n in listed]
        model["globalDefaults"].update(self.pinned)
        for key, group in model["groups"].items():
            url = group.get("loadFromURL")
            has_rule = any(
                r.get("group") == key and r.get("remote") == "list"
                for r in model["rules"]
            )
            if group.get("isActive") and url in self.catalog and not has_rule:
                remote_list = {"domainNames": self.catalog[url]}
                model["rules"].append(
                    {
                        "action": "deny",
                        "group": key,
                        "remote": "list",
                        "remote-list": remote_list,
                    }
                )
                group["lastSuccessfulUpdate"] = "2026-12-21T00:00:00Z"
        return model


@pytest.fixture
def home(sync, tmp_path, monkeypatch):
    """A fake CLI path, a fake TMPDIR, SNITCH_DIR = tmp_path/repo/littlesnitch
    (it exists, as in a cloned private repo), not root."""
    cli = tmp_path / "littlesnitch"
    cli.touch()
    monkeypatch.setattr(sync, "CLI", str(cli))
    monkeypatch.setattr(sync.os, "geteuid", lambda: 501)
    monkeypatch.setattr(sync.time, "sleep", lambda _s: None)
    (tmp_path / "repo/littlesnitch").mkdir(parents=True)
    monkeypatch.setenv("SNITCH_DIR", str(tmp_path / "repo/littlesnitch"))
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(sync.tempfile, "tempdir", str(tmp_path / "tmp"))
    return tmp_path


def run(sync, monkeypatch, fake: FakeSnitch, *argv: str, answer: str = "y") -> int:
    monkeypatch.setattr(sync.subprocess, "run", fake.run)
    monkeypatch.setattr(sys, "argv", [f"/fake/bin/{argv[0]}", *argv[1:]])
    monkeypatch.setattr("builtins.input", lambda _prompt="": answer)
    return sync.main()


def save(home: Path, model: dict) -> Path:
    path = home / "repo/littlesnitch/model.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model))
    return path


def backups(home: Path) -> list[Path]:
    return sorted((home / "tmp").glob("snitch_import.*/backup.json"))


def test_export_writes_model_json_for_eric_only(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_export") == 0
    path = home / "repo/littlesnitch/model.json"
    assert path.read_text() == sync.dump(sync.strip(live_model()))
    assert path.stat().st_mode & 0o777 == 0o600
    assert capsys.readouterr().out == f"{path}: written\n"


def test_export_twice_is_unchanged(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake, "snitch_export")
    capsys.readouterr()
    fake.live["rules"].reverse()
    app_rule(fake.live)["useCount"] = 50
    run(sync, monkeypatch, fake, "snitch_export")
    path = home / "repo/littlesnitch/model.json"
    assert capsys.readouterr().out == f"{path}: unchanged\n"


def test_a_changed_export_is_updated(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake, "snitch_export")
    del fake.live["groups"]["bbbbbb"]["isActive"]
    capsys.readouterr()
    run(sync, monkeypatch, fake, "snitch_export")
    path = home / "repo/littlesnitch/model.json"
    assert capsys.readouterr().out == f"{path}: updated\n"
    assert "isActive" not in json.loads(path.read_text())["groups"]["bbbbbb"]


@pytest.mark.parametrize("argv", [["snitch_export"], ["snitch_import"]])
def test_refuses_to_run_as_root(sync, home, monkeypatch, capsys, argv):
    monkeypatch.setattr(sync.os, "geteuid", lambda: 0)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, *argv) == 1
    assert "as yourself" in capsys.readouterr().err
    assert fake.exports == 0


def test_import_dry_run_prints_the_diff_and_restores_nothing(
    sync, home, monkeypatch, capsys
):
    saved = sync.strip(live_model())
    del saved["groups"]["bbbbbb"]["isActive"]
    save(home, saved)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import", "--dry-run") == 0
    assert 'group "Fake Hosts": isActive: true → (none)' in capsys.readouterr().out
    assert fake.restores == []
    assert backups(home) == []


def test_import_with_no_diff_restores_nothing(sync, home, monkeypatch, capsys):
    save(home, sync.strip(live_model()))
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import") == 0
    assert "No diff" in capsys.readouterr().out
    assert fake.restores == []


def test_import_declined_restores_nothing(sync, home, monkeypatch, capsys):
    saved = sync.strip(live_model())
    saved["globalDefaults"]["networkFilterEnabled"] = False
    save(home, saved)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import", answer="") == 0
    assert "Nothing changed." in capsys.readouterr().out
    assert fake.restores == []


def test_import_backs_up_applies_and_checks(sync, home, monkeypatch, capsys):
    saved = sync.strip(live_model())
    saved["disabledDomainsInLists"].remove("zeta.example")
    saved["globalDefaults"]["networkFilterEnabled"] = False
    save(home, saved)
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import") == 0
    out = capsys.readouterr().out
    (backup,) = backups(home)
    assert json.loads(backup.read_text()) == live_model()
    assert backup.stat().st_mode & 0o777 == 0o600
    assert f"restore-model -t {backup}" in out
    assert len(fake.restores) == 1
    assert sync.diff(fake.live, saved) == []
    assert (
        list_rule(fake.live, "aaaaaa")["remote-list"]
        == list_rule(live_model(), "aaaaaa")["remote-list"]
    )
    assert "matches" in out


def test_import_restores_twice_for_a_new_list(sync, home, monkeypatch, capsys):
    save(home, new_list(sync))
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import") == 0
    assert len(fake.restores) == 2
    assert all(r.get("group") != "eeeeee" for r in fake.restores[0]["rules"])
    assert "only-in-new.example" in fake.live["disabledDomainsInLists"]
    assert "matches" in capsys.readouterr().out


def test_import_says_which_list_never_downloaded(sync, home, monkeypatch, capsys):
    save(home, new_list(sync))
    fake = FakeSnitch(sync, live_model(), catalog={})
    assert run(sync, monkeypatch, fake, "snitch_import") == 1
    out = capsys.readouterr().out
    assert 'list "Fake New" has not downloaded' in out
    assert "still differs: disabledDomainsInLists: + only-in-new.example" in out


def test_import_reports_what_did_not_stick(sync, home, monkeypatch, capsys):
    saved = sync.strip(live_model())
    saved["globalDefaults"]["networkFilterEnabled"] = False
    save(home, saved)
    fake = FakeSnitch(sync, live_model(), pinned={"networkFilterEnabled": True})
    assert run(sync, monkeypatch, fake, "snitch_import") == 1
    out = capsys.readouterr().out
    assert "still differs: globalDefaults.networkFilterEnabled: true → false" in out


def test_import_without_a_saved_copy(sync, home, monkeypatch, capsys):
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, "snitch_import") == 1
    assert "run snitch_export first" in capsys.readouterr().err
    assert fake.exports == 0


def test_import_stops_on_an_unexpected_layout(sync, home, monkeypatch, capsys):
    save(home, sync.strip(live_model()))
    live = live_model()
    live["groups"]["not-six"] = live["groups"].pop("cccccc")
    fake = FakeSnitch(sync, live)
    assert run(sync, monkeypatch, fake, "snitch_import") == 1
    assert "6-letter" in capsys.readouterr().err
    assert fake.restores == []


@pytest.mark.parametrize("name", ["snitch_sync", "snitch_pull", "snitch_push"])
def test_another_name_is_refused(sync, home, monkeypatch, capsys, name):
    """The old names must not run: their direction was the reverse of today's."""
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, name) == 2
    assert "snitch_export or snitch_import" in capsys.readouterr().err
    assert fake.calls == []


def test_neither_command_runs_git(sync, home, monkeypatch):
    """Git stays Eric's, so a command never runs halfway through a git step."""
    fake = FakeSnitch(sync, live_model())
    run(sync, monkeypatch, fake, "snitch_export")
    save(home, new_list(sync))
    run(sync, monkeypatch, fake, "snitch_import", "--dry-run")
    assert run(sync, monkeypatch, fake, "snitch_import") == 0
    assert len(fake.restores) == 2
    assert [c for c in fake.calls if c[0] != "sudo"] == []


@pytest.mark.parametrize("argv", [["snitch_export"], ["snitch_import"]])
def test_refuses_a_missing_folder(sync, home, monkeypatch, capsys, argv):
    """No private clone: say so, and write nothing into the tree around it."""
    folder = home / "nowhere/littlesnitch"
    monkeypatch.setenv("SNITCH_DIR", str(folder))
    fake = FakeSnitch(sync, live_model())
    assert run(sync, monkeypatch, fake, *argv) == 1
    assert f"no {folder}: is the private repo cloned?" in capsys.readouterr().err
    assert fake.calls == []
    assert not folder.parent.exists()
