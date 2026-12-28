import pytest

from battletech_companion.rules.gator import (
    AttackerMovement,
    GatorInput,
    Modifier,
    WeaponRanges,
    calculate_gator,
    range_bracket_and_modifier,
    target_movement_modifier,
)


RANGES = WeaponRanges(short=3, medium=6, long=9, minimum=2, verified=True, source="test fixture")


@pytest.mark.parametrize(
    ("hexes", "expected"),
    [(0, 0), (2, 0), (3, 1), (4, 1), (5, 2), (6, 2), (7, 3),
     (9, 3), (10, 4), (17, 4), (18, 5), (24, 5), (25, 6), (40, 6)],
)
def test_target_movement_bands(hexes, expected):
    assert target_movement_modifier(hexes) == expected


def test_jumping_target_adds_one():
    assert target_movement_modifier(5, jumped=True) == 3


def test_range_and_minimum_range():
    assert range_bracket_and_modifier(2, RANGES) == ("short", 1)
    assert range_bracket_and_modifier(5, RANGES) == ("medium", 2)
    assert range_bracket_and_modifier(8, RANGES) == ("long", 4)


def test_beyond_long_range_is_invalid():
    with pytest.raises(ValueError):
        range_bracket_and_modifier(10, RANGES)


def test_gator_sums_independent_components_but_stays_provisional():
    result = calculate_gator(GatorInput(
        gunnery=4,
        attacker_movement=AttackerMovement.WALKING,
        target_hexes_moved=5,
        target_jumped=False,
        range_hexes=5,
        weapon_ranges=RANGES,
        other_modifiers=(Modifier("Woods", 1, "test", True),),
    ))
    assert result.valid
    assert result.target_number == 10
    assert result.all_modifiers_verified is False



@pytest.mark.parametrize(
    ("target", "expected"),
    [(2, 100.0), (4, 91.6666666667), (7, 58.3333333333),
     (8, 41.6666666667), (10, 16.6666666667), (12, 2.7777777778),
     (13, 0.0)],
)
def test_two_d6_probability(target, expected):
    from battletech_companion.rules.gator import two_d6_probability
    assert two_d6_probability(target) == pytest.approx(expected)
