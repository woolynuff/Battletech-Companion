import pytest

from battletech_companion.rules.psr import new_phase


def test_damage_causes_only_one_psr_at_20_plus_per_phase():
    phase = new_phase("weapon_attack", 5)
    assert phase.record_damage(12) is None
    trigger = phase.record_damage(8)
    assert trigger is not None
    assert phase.record_damage(20) is None
    records = phase.finalize()
    assert records[0].target_number == 6
    assert len(records) == 1


def test_all_phase_end_rolls_include_all_modifiers_accrued_in_phase():
    phase = new_phase("weapon_attack", 5)
    phase.record_damage(20)
    phase.add_trigger("Left leg actuator damaged", 1)
    phase.add_trigger("Right leg actuator damaged", 1)
    records = phase.finalize()
    assert len(records) == 3
    assert [record.target_number for record in records] == [8, 8, 8]


def test_physical_dice_result_is_entered_by_player():
    phase = new_phase("movement", 5)
    phase.add_trigger("Attempted to stand", 0)
    trigger = phase.finalize()[0]
    assert phase.resolve(trigger, 7).success is True
    assert phase.resolve(trigger, 4).success is False


def test_invalid_dice_result_rejected():
    phase = new_phase("movement", 5)
    phase.add_trigger("Attempted to stand", 0)
    trigger = phase.finalize()[0]
    with pytest.raises(ValueError):
        phase.resolve(trigger, 13)


def test_automatic_fall_is_not_saved_by_roll():
    phase = new_phase("movement", 5)
    phase.add_trigger("Gyro destroyed", automatic_fall=True)
    trigger = phase.finalize()[0]
    outcome = phase.resolve(trigger, 12)
    assert outcome.success is False
    assert "Automatic fall" in outcome.message


def test_cannot_add_events_after_phase_finalization():
    phase = new_phase("movement", 5)
    phase.finalize()
    with pytest.raises(RuntimeError):
        phase.add_trigger("late event", 1)
