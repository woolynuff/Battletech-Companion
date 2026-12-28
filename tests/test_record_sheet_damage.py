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
