import json

import pytest

from battletech_companion.battle import (
    load_battle, new_battle, save_battle, validate_battle,
)


@pytest.mark.parametrize("profile", [
    "core_2026", "total_warfare", "battlemech_manual", "agoac"
])
def test_new_battle_copies_selected_ruleset(profile):
    battle = new_battle(profile)
    assert battle["ruleset"]["id"] == profile
    assert len(battle["mechs"]) == 4


def test_unknown_profile_is_rejected():
    with pytest.raises(ValueError):
        new_battle("unknown")


def test_ruleset_is_preserved_in_save_and_load(tmp_path):
    battle = new_battle("total_warfare")
    path = tmp_path / "test.btbattle"
    save_battle(battle, path)
    loaded = load_battle(path)
    assert loaded["ruleset"] == battle["ruleset"]


def test_changing_default_does_not_mutate_existing_battle():
    battle = new_battle("agoac")
    later_battle = new_battle("core_2026")
    assert battle["ruleset"]["id"] == "agoac"
    assert later_battle["ruleset"]["id"] == "core_2026"


def test_invalid_save_profile_is_rejected():
    battle = new_battle("core_2026")
    battle["ruleset"]["id"] = "not-a-profile"
    with pytest.raises(ValueError):
        validate_battle(battle)
