"""Tests for macos.lnk/.local/bin/snitch_sync (snitch_pull, snitch_push).

Every model here is synthetic. Never put a real Little Snitch export, or any
name from one, into this file: the repo is public (dotfiles#69).

Run: uv run --with pytest pytest tests/test_snitch_sync.py -v
"""

import importlib.util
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
    for key in ("lastSeenExecutableByCodeIdentifier", "statisticsModelCreationDate"):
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


def test_strip_leaves_its_input_alone(sync):
    live = live_model()
    sync.strip(live)
    assert live == live_model()


def test_dump_sorts_keys_and_ends_with_newline(sync):
    text = sync.dump({"b": 1, "a": {"d": 2, "c": 3}})
    assert text == '{\n  "a": {\n    "c": 3,\n    "d": 2\n  },\n  "b": 1\n}\n'
