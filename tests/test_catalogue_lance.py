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
    with pytest.raises(TypeError):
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


def test_bundled_official_metadata_updates_all_existing_mechs_without_sheet_data(tmp_path):
    import json
    from pathlib import Path

    root = Path(__file__).parents[1]
    catalogue = Catalogue(
        tmp_path / "official-metadata.sqlite3",
        root / "src" / "battletech_companion" / "storage" / "schema.sql",
    )
    starter = root / "src" / "battletech_companion" / "storage" / "starter_catalogue.json"
    metadata_path = (
        root / "src" / "battletech_companion" / "storage" / "official_unit_metadata.json"
    )
    catalogue.seed_if_empty(starter)
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    assert len(metadata) == 39
    assert catalogue.update_unit_metadata(metadata) == 39
    atlas = catalogue.get_unit("atlas-as7-d")
    assert atlas["tonnage"] == 100
    assert atlas["battle_value"] == 1897
    assert atlas["metadata_source_title"] == "Catalyst Game Labs Master Unit List — unit detail page"
    assert atlas["source_title"] is None
    jenner = catalogue.get_unit("jenner-jnr-7d")
    assert jenner["variant"] == "JR7-D"
    assert jenner["record_sheet_status"] == "unverified"


def test_bundled_suggested_sheets_import_only_for_existing_catalogue_entries(tmp_path):
    from pathlib import Path

    root = Path(__file__).parents[1]
    catalogue = Catalogue(
        tmp_path / "suggested-sheets.sqlite3",
        root / "src" / "battletech_companion" / "storage" / "schema.sql",
    )
    starter = root / "src" / "battletech_companion" / "storage" / "starter_catalogue.json"
    suggestions_path = (
        root / "src" / "battletech_companion" / "storage" / "suggested_record_sheets.json"
    )
    catalogue.seed_if_empty(starter)
    assert catalogue.import_bundled_record_sheets(suggestions_path) == 7
    assert catalogue.import_bundled_record_sheets(suggestions_path) == 0

    locust = catalogue.get_unit("locust-lct-1e")
    assert locust["record_sheet_status"] == "suggested"
    assert len(locust["locations"]) == 11
    assert len(locust["weapons"]) == 4
    assert locust["locations"][0]["critical_slots"][0]["verification_status"] == "unverified"
    griffin = catalogue.get_unit("griffin-grf-1s")
    assert griffin["record_sheet_status"] == "suggested"
    assert catalogue.get_unit("griffin-grf-1n")["record_sheet_status"] == "unverified"
