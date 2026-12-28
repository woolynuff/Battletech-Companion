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


def test_bundled_record_sheets_import_all_catalogue_entries_and_are_idempotent(tmp_path):
    import json
    from pathlib import Path

    root = Path(__file__).parents[1]
    catalogue = Catalogue(
        tmp_path / "record-sheets.sqlite3",
        root / "src" / "battletech_companion" / "storage" / "schema.sql",
    )
    starter = root / "src" / "battletech_companion" / "storage" / "starter_catalogue.json"
    sheets_path = (
        root / "src" / "battletech_companion" / "storage" / "suggested_record_sheets.json"
    )
    catalogue.seed_if_empty(starter)
    sheets = json.loads(sheets_path.read_text(encoding="utf-8"))
    assert len(sheets) == 39
    assert {sheet["unit_id"] for sheet in sheets} == {
        unit["unit_id"] for unit in json.loads(starter.read_text(encoding="utf-8"))
    }

    # Simulate an older local database that already has a suggested sheet.
    old_suggestion = next(
        dict(sheet) for sheet in sheets if sheet["unit_id"] == "griffin-grf-1s"
    )
    old_suggestion["record_sheet_status"] = "suggested"
    for weapon in old_suggestion.get("weapons", []):
        weapon["verification_status"] = "unverified"
    for location in old_suggestion.get("locations", []):
        for slot in location.get("critical_slots", []):
            slot["verification_status"] = "unverified"
    catalogue.import_record_sheet(old_suggestion)
    assert catalogue.get_unit("griffin-grf-1s")["record_sheet_status"] == "suggested"

    assert catalogue.import_bundled_record_sheets(sheets_path) == 39
    assert catalogue.import_bundled_record_sheets(sheets_path) == 0

    locust = catalogue.get_unit("locust-lct-1e")
    assert locust["record_sheet_status"] == "verified"
    assert len(locust["locations"]) == 10
    assert len(locust["weapons"]) == 4
    assert locust["locations"][0]["critical_slots"][0]["verification_status"] == "verified"

    # Official complete sheets upgrade older suggestions to Verified.
    griffin = catalogue.get_unit("griffin-grf-1s")
    assert griffin["record_sheet_status"] == "verified"
    assert len(griffin["weapons"]) == 3
    assert catalogue.get_unit("griffin-grf-1n")["record_sheet_status"] == "verified"

    # An older local Partial sheet is also upgraded to the complete official version.
    old_partial = next(
        dict(sheet) for sheet in sheets if sheet["unit_id"] == "marauder-mad-3r"
    )
    old_partial["record_sheet_status"] = "partial"
    catalogue.import_record_sheet(old_partial)
    assert catalogue.get_unit("marauder-mad-3r")["record_sheet_status"] == "partial"
    assert catalogue.import_bundled_record_sheets(sheets_path) == 1
    assert catalogue.get_unit("marauder-mad-3r")["record_sheet_status"] == "verified"
    assert catalogue.import_bundled_record_sheets(sheets_path) == 0

    # Every catalogue unit now has a complete critical table, with explicit Roll Again slots.
    for unit in catalogue.search_units():
        sheet = catalogue.get_unit(unit["unit_id"])
        assert sheet["record_sheet_status"] == "verified"
        critical_locations = {
            location["location_code"]: location["critical_slots"]
            for location in sheet["locations"]
            if location["location_code"] in {"HD", "LA", "RA", "LT", "RT", "CT", "LL", "RL"}
        }
        assert set(critical_locations) == {"HD", "LA", "RA", "LT", "RT", "CT", "LL", "RL"}
        for code, slots in critical_locations.items():
            expected = 12 if code in {"LA", "RA", "LT", "RT", "CT"} else 6
            if unit["unit_id"] == "locust-lct-1e" and code in {"LA", "RA"}:
                expected = 6
            assert len(slots) == expected
            assert [slot["slot_number"] for slot in slots] == list(range(1, expected + 1))
            assert all(slot["verification_status"] == "verified" for slot in slots)
            assert all(slot["equipment"] for slot in slots)

    def slot(unit_id, location_code, slot_number):
        unit = catalogue.get_unit(unit_id)
        location = next(
            item for item in unit["locations"]
            if item["location_code"] == location_code
        )
        return location["critical_slots"][slot_number - 1]["equipment"]

    # Spot-check non-obvious placements against the official PDFs.
    assert slot("atlas-as7-k", "RT", 10) == "Gauss Rifle"
    assert slot("atlas-as7-k", "RA", 9) == "Ammo (Gauss) 8"
    assert slot("shadow-hawk-shd-2h", "HD", 4) == "SRM 2"
    assert slot("shadow-hawk-shd-2d", "RT", 7) == "Ammo (SRM 2) 50"
    assert slot("firestarter-fs9-h", "CT", 11) == "Flamer"
    assert slot("firestarter-fs9-h", "LA", 4) == "Medium Laser"
    assert slot("stalker-stk-3f", "LA", 8) == "Ammo (LRM 10) 12"
    assert slot("panther-pnt-9r", "CT", 11) == "SRM 4"
    assert slot("rifleman-rfl-3n", "CT", 11) == "Ammo (AC/5) 20"



def test_official_bv2_import_preserves_history_and_current_value(tmp_path):
    catalogue = make_catalogue(tmp_path)
    first = {
        "unit_id": "atlas-as7d", "battle_value": 1897,
        "source_title": "Catalyst Game Labs Master Unit List 2.0",
        "source_reference": "https://masterunitlist.battletech.com/units/atlas-as7-d",
        "source_version": "MUL 2.0",
        "retrieved_at": "2026-12-28T12:00:00+00:00",
    }
    assert catalogue.import_official_bv_records([first]) == 1
    assert catalogue.get_unit("atlas-as7d")["battle_value"] == 1897
    second = dict(first, battle_value=1901, retrieved_at="2026-12-29T12:00:00+00:00")
    assert catalogue.import_official_bv_records([second]) == 1
    unit = catalogue.get_unit("atlas-as7d")
    assert unit["battle_value"] == 1901
    assert unit["battle_value_source"]["source_version"] == "MUL 2.0"
    assert [row["battle_value"] for row in catalogue.get_bv_history("atlas-as7d")] == [
        1901, 1897, 1890
    ]
    assert catalogue.get_bv_history("atlas-as7d")[-1]["source_version"] == "local-baseline"


def test_official_bv2_import_rejects_non_official_source(tmp_path):
    catalogue = make_catalogue(tmp_path)
    record = {
        "unit_id": "atlas-as7d", "battle_value": 1897,
        "source_title": "Fan database", "source_reference": "https://example.com/atlas",
        "source_version": "MUL 2.0", "retrieved_at": "2026-12-28T12:00:00+00:00",
    }
    with pytest.raises(ValueError):
        catalogue.import_official_bv_records([record])


def test_mul2_parser_requires_exact_unit_identity_and_reads_bv():
    from battletech_companion.storage.bv import parse_mul2_bv
    html = (
        "<html><head><title>Atlas AS7-D · BattleTech</title></head>"
        "<body><h2>Details</h2><p>Type BattleMech · Tonnage 100 t "
        "Intro Year 2755 Tech Base Inner Sphere BV 1,897 PV 52</p></body></html>"
    )
    title, value = parse_mul2_bv(html, "Atlas AS7-D")
    assert title == "Atlas AS7-D · BattleTech"
    assert value == 1897
    with pytest.raises(ValueError):
        parse_mul2_bv(html, "Atlas AS7-K")



def test_bundled_metadata_does_not_overwrite_verified_mul2_bv(tmp_path):
    catalogue = make_catalogue(tmp_path)
    record = {
        "unit_id": "atlas-as7d", "battle_value": 1897,
        "source_title": "Catalyst Game Labs Master Unit List 2.0",
        "source_reference": "https://masterunitlist.battletech.com/units/atlas-as7-d",
        "source_version": "MUL 2.0", "retrieved_at": "2026-12-28T12:00:00+00:00",
    }
    catalogue.import_official_bv_records([record])
    metadata = {
        "unit_id": "atlas-as7d", "chassis": "Atlas", "variant": "AS7-D",
        "tonnage": 100, "battle_value": 1700, "tech_base": "Inner Sphere",
        "introduction_year": 2755, "source_title": "Legacy bundled metadata",
        "source_reference": "https://masterunitlist.battletech.com/units/atlas-as7-d",
    }
    assert catalogue.update_unit_metadata([metadata]) == 1
    assert catalogue.get_unit("atlas-as7d")["battle_value"] == 1897
