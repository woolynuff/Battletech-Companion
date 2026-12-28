from pathlib import Path

import pytest

from battletech_companion.battle import (
    load_battle, new_battle, reset_mech_damage, save_battle, set_battle_mech,
)
from battletech_companion.damage import (
    adjust_damage, create_damage_state, set_critical_destroyed,
)
from battletech_companion.record_sheet import validate_record_sheet
from battletech_companion.storage.catalogue import Catalogue


def make_catalogue(tmp_path):
    root = Path(__file__).parents[1]
    catalogue = Catalogue(
        tmp_path / "catalogue.sqlite3",
        root / "src" / "battletech_companion" / "storage" / "schema.sql",
    )
    catalogue.import_units([{
        "unit_id": "test-mech",
        "chassis": "TestMech",
        "variant": "TM-1",
        "record_sheet_status": "unverified",
    }])
    return catalogue


def sample_sheet():
    return {
        "unit_id": "test-mech",
        "record_sheet_status": "verified",
        "source_title": "Official Classic BattleTech record sheet",
        "source_reference": "Official source reference",
        "verification_notes": "Test fixture only.",
        "locations": [
            {
                "location_code": "CT",
                "location_name": "Center Torso",
                "armor_max": 32,
                "internal_max": 20,
                "critical_slots": [
                    {"slot_number": 1, "equipment": "Engine", "verification_status": "verified"},
                    {"slot_number": 2, "equipment": "Gyro", "verification_status": "verified"},
                ],
            },
            {
                "location_code": "LA",
                "location_name": "Left Arm",
                "armor_max": 8,
                "internal_max": 8,
                "critical_slots": [
                    {"slot_number": 1, "equipment": "Medium Laser", "verification_status": "verified"},
                ],
            },
        ],
        "weapons": [
            {
                "name": "Medium Laser",
                "location": "Left Arm",
                "quantity": 1,
                "damage": "5",
                "heat": 3,
                "short_range": 3,
                "medium_range": 6,
                "long_range": 9,
                "verification_status": "verified",
            }
        ],
    }


def test_metadata_only_import_cannot_mark_record_sheet_verified(tmp_path):
    catalogue = make_catalogue(tmp_path)
    with pytest.raises(ValueError):
        catalogue.import_units([{
            "unit_id": "test-mech",
            "chassis": "TestMech",
            "variant": "TM-1",
            "record_sheet_status": "verified",
        }])


def test_record_sheet_import_populates_variant_locations_weapons_and_criticals(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    unit = catalogue.get_unit("test-mech")
    assert unit["record_sheet_status"] == "verified"
    assert unit["locations"][0]["location_code"] == "CT"
    assert unit["locations"][0]["armor_max"] == 32
    assert unit["locations"][0]["critical_slots"][1]["equipment"] == "Gyro"
    assert unit["weapons"][0]["name"] == "Medium Laser"
    assert unit["weapons"][0]["long_range"] == 9


def test_record_sheet_import_rejects_unknown_unit_and_duplicate_locations(tmp_path):
    catalogue = make_catalogue(tmp_path)
    sheet = sample_sheet()
    sheet["unit_id"] = "not-in-catalogue"
    with pytest.raises(ValueError):
        catalogue.import_record_sheet(sheet)
    sheet = sample_sheet()
    sheet["locations"].append(dict(sheet["locations"][0]))
    with pytest.raises(ValueError):
        validate_record_sheet(sheet)


def test_damage_adjustments_are_clamped_and_critical_slots_toggle():
    state = create_damage_state(sample_sheet())
    adjust_damage(state, "CT", "armor", -5)
    assert state["locations"]["CT"]["armor_current"] == 27
    adjust_damage(state, "CT", "armor", 50)
    assert state["locations"]["CT"]["armor_current"] == 32
    adjust_damage(state, "CT", "internal", -50)
    assert state["locations"]["CT"]["internal_current"] == 0
    set_critical_destroyed(state, "CT", 2, True)
    assert state["critical_slots"]["CT"]["2"] is True


def test_battle_snapshots_exact_sheet_and_damage_through_save_load(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    unit = catalogue.get_unit("test-mech")
    battle = new_battle("total_warfare")
    set_battle_mech(battle, 1, unit)
    mech = battle["mechs"][0]
    assert mech["record_sheet"]["locations"][0]["armor_max"] == 32
    adjust_damage(mech["damage"], "CT", "armor", -7)
    set_critical_destroyed(mech["damage"], "CT", 1, True)
    path = tmp_path / "sheet-test.btbattle"
    save_battle(battle, path)
    loaded = load_battle(path)
    restored = loaded["mechs"][0]
    assert restored["damage"]["locations"]["CT"]["armor_current"] == 25
    assert restored["damage"]["critical_slots"]["CT"]["1"] is True
    assert restored["record_sheet"]["weapons"][0]["name"] == "Medium Laser"
    assert [event["type"] for event in restored["damage"]["history"]] == [
        "point_adjustment", "critical_slot"
    ]


def test_reselecting_same_mech_preserves_damage_and_reset_restores_sheet(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    unit = catalogue.get_unit("test-mech")
    battle = new_battle("core_2026")
    set_battle_mech(battle, 1, unit)
    adjust_damage(battle["mechs"][0]["damage"], "CT", "armor", -10)
    unit["locations"].append({
        "location_code": "HD",
        "location_name": "Head",
        "armor_max": 9,
        "internal_max": 3,
        "critical_slots": [{"slot_number": 1, "equipment": "Cockpit"}],
    })
    set_battle_mech(battle, 1, unit)
    assert battle["mechs"][0]["damage"]["locations"]["CT"]["armor_current"] == 22
    assert battle["mechs"][0]["damage"]["locations"]["HD"]["armor_current"] == 9
    assert len(battle["mechs"][0]["damage"]["history"]) == 1
    reset_mech_damage(battle, 1)
    assert battle["mechs"][0]["damage"]["locations"]["CT"]["armor_current"] == 32
    assert battle["mechs"][0]["damage"]["history"][-1]["type"] == "reset"


def test_suggested_record_sheet_status_is_preserved_and_visible_in_battle(tmp_path):
    catalogue = make_catalogue(tmp_path)
    sheet = sample_sheet()
    sheet["record_sheet_status"] = "suggested"
    for location in sheet["locations"]:
        for slot in location.get("critical_slots", []):
            slot["verification_status"] = "unverified"
    for weapon in sheet["weapons"]:
        weapon["verification_status"] = "unverified"
    sheet["source_title"] = "Cross-referenced secondary-source suggestion"
    sheet["source_reference"] = "MegaMek MTF; Mordel canonical distribution"
    sheet["verification_notes"] = "Suggested only; not an official record sheet."
    catalogue.import_record_sheet(sheet)

    unit = catalogue.get_unit("test-mech")
    assert unit["record_sheet_status"] == "suggested"
    assert unit["locations"][0]["armor_max"] == 32
    assert unit["weapons"][0]["verification_status"] == "unverified"

    battle = new_battle("total_warfare")
    set_battle_mech(battle, 1, unit)
    assert battle["mechs"][0]["record_sheet_status"] == "suggested"
    assert battle["mechs"][0]["record_sheet"]["record_sheet_status"] == "suggested"


def test_official_metadata_refresh_preserves_existing_record_sheet(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    updated = catalogue.update_unit_metadata([{
        "unit_id": "test-mech",
        "chassis": "TestMech",
        "variant": "TM-1",
        "tonnage": 50,
        "battle_value": 1000,
        "tech_base": "Inner Sphere",
        "introduction_year": 3025,
        "source_title": "Catalyst Game Labs Master Unit List",
        "source_reference": "https://masterunitlist.battletech.com/units/test-tm-1",
    }])
    assert updated == 1
    unit = catalogue.get_unit("test-mech")
    assert unit["tonnage"] == 50
    assert unit["battle_value"] == 1000
    assert unit["record_sheet_status"] == "verified"
    assert unit["locations"][0]["armor_max"] == 32
    assert unit["metadata_source_title"] == "Catalyst Game Labs Master Unit List"


def test_bundled_suggestions_do_not_overwrite_existing_sourced_sheets(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    suggestion = sample_sheet()
    suggestion["record_sheet_status"] = "suggested"
    suggestion["source_title"] = "Secondary source suggestion"
    suggestion["source_reference"] = "Source A; Source B"
    suggestion["locations"][0]["armor_max"] = 99
    path = tmp_path / "suggestions.json"
    import json
    path.write_text(json.dumps([suggestion]), encoding="utf-8")

    assert catalogue.import_bundled_record_sheets(path) == 0
    unit = catalogue.get_unit("test-mech")
    assert unit["record_sheet_status"] == "verified"
    assert unit["locations"][0]["armor_max"] == 32


def test_suggested_sheet_cannot_mark_any_field_verified():
    sheet = sample_sheet()
    sheet["record_sheet_status"] = "suggested"
    with pytest.raises(ValueError, match="Suggested sheets cannot mark"):
        validate_record_sheet(sheet)


def test_suggested_sheet_cannot_overwrite_verified_sheet(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    suggestion = sample_sheet()
    suggestion["record_sheet_status"] = "suggested"
    for location in suggestion["locations"]:
        for slot in location.get("critical_slots", []):
            slot["verification_status"] = "unverified"
    for weapon in suggestion["weapons"]:
        weapon["verification_status"] = "unverified"
    suggestion["source_title"] = "Secondary-source suggestion"
    suggestion["source_reference"] = "Source A; Source B"

    with pytest.raises(ValueError, match="cannot replace an existing"):
        catalogue.import_record_sheet(suggestion)
    assert catalogue.get_unit("test-mech")["record_sheet_status"] == "verified"


def test_suggested_sheet_does_not_downgrade_shared_verified_weapon(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    catalogue.import_units([{
        "unit_id": "test-mech-2",
        "chassis": "TestMech",
        "variant": "TM-2",
        "record_sheet_status": "unverified",
    }])
    suggestion = sample_sheet()
    suggestion["unit_id"] = "test-mech-2"
    suggestion["record_sheet_status"] = "suggested"
    for location in suggestion["locations"]:
        for slot in location.get("critical_slots", []):
            slot["verification_status"] = "unverified"
    for weapon in suggestion["weapons"]:
        weapon["verification_status"] = "unverified"
    suggestion["source_title"] = "Secondary-source suggestion"
    suggestion["source_reference"] = "Source A; Source B"
    catalogue.import_record_sheet(suggestion)

    with catalogue.connect() as db:
        status = db.execute(
            "SELECT verification_status FROM weapons WHERE weapon_id = ?",
            ("medium-laser",),
        ).fetchone()["verification_status"]
    assert status == "verified"


def test_metadata_import_does_not_overwrite_sourced_record_sheet_provenance(tmp_path):
    catalogue = make_catalogue(tmp_path)
    catalogue.import_record_sheet(sample_sheet())
    catalogue.import_units([{
        "unit_id": "test-mech",
        "chassis": "TestMech",
        "variant": "TM-1",
        "tonnage": 50,
        "battle_value": 1000,
        "record_sheet_status": "unverified",
        "source_title": "Generic catalogue metadata",
        "source_reference": "https://example.invalid/metadata",
        "verification_notes": "Metadata only.",
    }])

    unit = catalogue.get_unit("test-mech")
    assert unit["record_sheet_status"] == "verified"
    assert unit["source_title"] == "Official Classic BattleTech record sheet"
    assert unit["source_reference"] == "Official source reference"
    assert unit["locations"][0]["armor_max"] == 32


def test_damage_history_records_only_real_changes():
    state = create_damage_state(sample_sheet())
    adjust_damage(state, "CT", "armor", 0)
    adjust_damage(state, "CT", "armor", -5)
    adjust_damage(state, "CT", "armor", -5)
    assert len(state["history"]) == 2
    first, second = state["history"]
    assert first["before"] == 32
    assert first["after"] == 27
    assert first["delta"] == -5
    assert first["type"] == "point_adjustment"
    assert second["before"] == 27
    assert second["after"] == 22
    assert second["delta"] == -5
    assert second["type"] == "point_adjustment"


def test_critical_history_does_not_duplicate_unchanged_state():
    state = create_damage_state(sample_sheet())
    set_critical_destroyed(state, "CT", 1, True)
    set_critical_destroyed(state, "CT", 1, True)
    set_critical_destroyed(state, "CT", 1, False)
    assert [event["destroyed"] for event in state["history"]] == [True, False]


def test_invalid_damage_pool_and_location_are_rejected():
    state = create_damage_state(sample_sheet())
    with pytest.raises(ValueError, match="Damage pool"):
        adjust_damage(state, "CT", "heat", -1)
    with pytest.raises(KeyError, match="Unknown record-sheet location"):
        adjust_damage(state, "UNKNOWN", "armor", -1)


def test_critical_slot_must_exist_on_selected_location():
    state = create_damage_state(sample_sheet())
    with pytest.raises(KeyError, match="Unknown critical slot"):
        set_critical_destroyed(state, "CT", 99, True)


def test_reset_damage_state_restores_sheet_maxima_and_clears_history():
    from battletech_companion.damage import reset_damage_state

    state = create_damage_state(sample_sheet())
    adjust_damage(state, "CT", "armor", -10)
    reset = reset_damage_state(sample_sheet())
    assert reset["locations"]["CT"]["armor_current"] == 32
    assert reset["locations"]["CT"]["internal_current"] == 20
    assert reset["history"] == []
