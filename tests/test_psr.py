import pytest

from battletech_companion.rules.psr import new_phase


def test_damage_causes_only_one_psr_at_20_plus_per_phase():
    phase = new_phase("weapon_attack", 5)
    assert phase.record_damage(12) is None
    trigger = phase.record_damage(8)
    assert trigger is not None
    assert trigger.target_number == 6
    assert phase.record_damage(20) is None
    assert len(phase.records) == 1


def test_multiple_triggers_have_cumulative_phase_modifiers():
    phase = new_phase("weapon_attack", 5)
    damage = phase.record_damage(20)
    actuator_a = phase.add_trigger("Left leg actuator damaged", 1)
    actuator_b = phase.add_trigger("Right leg actuator damaged", 1)
    assert damage.target_number == 6
    assert actuator_a.target_number == 7
    assert actuator_b.target_number == 8


def test_physical_dice_result_is_entered_by_player():
    phase = new_phase("movement", 5)
    trigger = phase.add_trigger("Attempted to stand", 0)
    assert phase.resolve(trigger, 7).success is True
    assert phase.resolve(trigger, 4).success is False


def test_invalid_dice_result_rejected():
    phase = new_phase("movement", 5)
    trigger = phase.add_trigger("Attempted to stand", 0)
    with pytest.raises(ValueError):
        phase.resolve(trigger, 13)


def test_automatic_fall_is_not_saved_by_roll():
    phase = new_phase("movement", 5)
    trigger = phase.add_trigger("Gyro destroyed", automatic_fall=True)
    outcome = phase.resolve(trigger, 12)
    assert outcome.success is False
    assert "Automatic fall" in outcome.message
