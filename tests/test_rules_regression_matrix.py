"""Cross-module regression checks for deterministic BattleTech workflows.

These tests validate the current implementation contract. They are not official
rules-reference cases unless a test explicitly cites a Catalyst publication.
"""
from battletech_companion.battle import new_battle, save_battle, load_battle
from battletech_companion.damage import (
    adjust_damage, create_damage_state, set_critical_destroyed,
)
from battletech_companion.rules.gator import (
    AttackerMovement, GatorInput, WeaponRanges, calculate_gator,
)
from battletech_companion.rules.psr import new_phase


def test_gator_blocked_line_of_sight_is_not_a_valid_attack():
    result = calculate_gator(GatorInput(
        gunnery=4,
        attacker_movement=AttackerMovement.STATIONARY,
        target_hexes_moved=0,
        target_jumped=False,
        range_hexes=3,
        weapon_ranges=WeaponRanges(short=3, medium=6, long=9),
        line_of_sight_clear=False,
    ))
    assert result.valid is False
    assert result.target_number is None
    assert "blocked" in result.message.lower()


def test_gator_immobile_target_uses_immobile_modifier():
    result = calculate_gator(GatorInput(
        gunnery=4,
        attacker_movement=AttackerMovement.STATIONARY,
        target_hexes_moved=0,
        target_jumped=False,
        range_hexes=3,
        weapon_ranges=WeaponRanges(short=3, medium=6, long=9),
        target_immobile=True,
    ))
    assert result.valid
    assert result.target_number == 0
    assert any(item.name == "Immobile target" and item.value == -4
               for item in result.components)


def test_psr_below_damage_threshold_does_not_create_record():
    phase = new_phase("regression_below_threshold", 5)
    assert phase.record_damage(19) is None
    assert phase.finalize() == ()


def test_psr_exact_threshold_creates_one_damage_record():
    phase = new_phase("regression_exact_threshold", 5)
    trigger = phase.record_damage(20)
    assert trigger is not None
    assert trigger.target_number == 6
    assert len(phase.finalize()) == 1


def test_damage_critical_and_save_load_round_trip(tmp_path):
    sheet = {
        "locations": [{
            "location_code": "CT", "location_name": "Center Torso",
            "armor_max": 10, "internal_max": 10,
            "critical_slots": [{"slot_number": 1, "equipment": "Engine"}],
        }]
    }
    battle = new_battle("total_warfare")
    battle["mechs"][0] = {
        "unit_id": "regression-mech", "chassis": "Regression", "variant": "R-1",
        "record_sheet": sheet, "damage": create_damage_state(sheet),
    }
    adjust_damage(battle["mechs"][0]["damage"], "CT", "armor", -4)
    set_critical_destroyed(battle["mechs"][0]["damage"], "CT", 1, True)
    path = tmp_path / "regression.btbattle"
    save_battle(battle, path)
    restored = load_battle(path)
    damage = restored["mechs"][0]["damage"]
    assert damage["locations"]["CT"]["armor_current"] == 6
    assert damage["critical_slots"]["CT"]["1"] is True
    assert [event["type"] for event in damage["history"]] == [
        "point_adjustment", "critical_slot"
    ]
