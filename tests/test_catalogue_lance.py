import pytest

from battletech_companion.battle import (
    load_battle, new_battle, save_battle, set_battle_mech, validate_battle,
)
from battletech_companion.storage.catalogue import Catalogue


def make_catalogue(tmp_path):
    schema = __import__("pathlib").Path(__file__).parents[1] / "src" / "battletech_companion" / "storage" / "schema.sql"
    catalogue = Catalogue(tmp_path / "catalogue.sqlite3", schema)
    catalogue.import_units([{
        "unit_id": "atlas-as7d",
        "chassis": "Atlas",
        "variant": "AS7-D",
        "tonnage": 100,
        "battle_value": 1890,
        "tech_base": "Inner Sphere",
        "record_sheet_status": "unverified",
        "source_title": "Official Record Sheet",
    }])
    return catalogue


def test_catalogue_search_and_unit_lookup(tmp_path):
    catalogue = make_catalogue(tmp_path)
    assert catalogue.search_units("Atlas")[0]["unit_id"] == "atlas-as7d"
    assert catalogue.search_units()[0]["variant"] == "AS7-D"
    assert catalogue.get_unit("atlas-as7d")["chassis"] == "Atlas"


def test_catalogue_unit_can_be_added_to_lance_and_saved(tmp_path):
    catalogue = make_catalogue(tmp_path)
    unit = catalogue.get_unit("atlas-as7d")
    battle = new_battle("total_warfare")
    set_battle_mech(battle, 1, unit)
    path = tmp_path / "lance.btbattle"
    save_battle(battle, path)
    loaded = load_battle(path)
    assert loaded["mechs"][0]["unit_id"] == "atlas-as7d"
    assert loaded["mechs"][0]["variant"] == "AS7-D"
    assert loaded["mechs"][1:] == [None, None, None]


def test_lance_slot_bounds_and_snapshot_validation():
    battle = new_battle("core_2026")
    with pytest.raises(ValueError):
        set_battle_mech(battle, 5, None)
    battle["mechs"][0] = {"unit_id": "x"}
    with pytest.raises(ValueError):
        validate_battle(battle)



def test_bundled_starter_catalogue_seeds_empty_database_only(tmp_path):
    from pathlib import Path

    root = Path(__file__).parents[1]
    catalogue = Catalogue(
        tmp_path / "starter.sqlite3",
        root / "src" / "battletech_companion" / "storage" / "schema.sql",
    )
    seed = root / "src" / "battletech_companion" / "storage" / "starter_catalogue.json"

    imported = catalogue.seed_if_empty(seed)
    assert imported >= 30
    assert catalogue.search_units("Atlas")
    assert catalogue.search_units("Rifleman")
    assert catalogue.search_units("Thunderbolt")
    assert catalogue.search_units("Atlas")[0]["battle_value"] is None
    assert catalogue.search_units("Atlas")[0]["record_sheet_status"] == "unverified"

    # Seeding is idempotent and never overwrites an existing local catalogue.
    assert catalogue.seed_if_empty(seed) == 0
    assert len(catalogue.search_units()) == imported
