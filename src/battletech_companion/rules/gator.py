"""GATOR attack target-number calculator.

The engine is data-driven: it performs arithmetic and validates inputs, while weapon
statistics and optional/advanced modifiers must come from verified data. The baseline
modifier table is taken from Catalyst's official AGoAC reference card (7th printing).
It has NOT yet been reconciled with this project's designated Total Warfare profile,
so results are displayed as provisional until the project profile is fully verified.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable


class AttackerMovement(str, Enum):
    STATIONARY = "stationary"
    WALKING = "walking"
    RUNNING = "running"
    JUMPING = "jumping"
    PRONE = "prone"


class RangeBracket(str, Enum):
    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


PROFILE_NAME = "agoc_reference_card_7th_printing"
PROFILE_AUTHORITY_VERIFIED = False

ATTACKER_MOVEMENT_MODIFIERS = {
    AttackerMovement.STATIONARY: 0,
    AttackerMovement.WALKING: 1,
    AttackerMovement.RUNNING: 2,
    AttackerMovement.JUMPING: 3,
    AttackerMovement.PRONE: 2,
}

TARGET_MOVEMENT_BANDS = (
    (2, 0), (4, 1), (6, 2), (9, 3), (17, 4), (24, 5), (None, 6),
)

RANGE_MODIFIERS = {
    RangeBracket.SHORT: 0,
    RangeBracket.MEDIUM: 2,
    RangeBracket.LONG: 4,
}


@dataclass(frozen=True)
class WeaponRanges:
    """Weapon ranges in hexes, taken from a verified Classic record sheet/reference."""

    short: int
    medium: int
    long: int
    minimum: int = 0
    verified: bool = False
    source: str = ""

    def __post_init__(self) -> None:
        if min(self.short, self.medium, self.long, self.minimum) < 0:
            raise ValueError("Weapon ranges cannot be negative.")
        if not (0 < self.short <= self.medium <= self.long):
            raise ValueError("Ranges must satisfy 0 < short <= medium <= long.")
        if self.minimum > self.long:
            raise ValueError("Minimum range cannot exceed long range.")


@dataclass(frozen=True)
class Modifier:
    name: str
    value: int
    source: str = ""
    verified: bool = False


@dataclass(frozen=True)
class GatorInput:
    gunnery: int
    attacker_movement: AttackerMovement
    target_hexes_moved: int
    target_jumped: bool
    range_hexes: int
    weapon_ranges: WeaponRanges
    other_modifiers: tuple[Modifier, ...] = field(default_factory=tuple)
    target_immobile: bool = False
    line_of_sight_clear: bool = True


@dataclass(frozen=True)
class GatorResult:
    target_number: int | None
    components: tuple[Modifier, ...]
    valid: bool
    message: str
    all_modifiers_verified: bool
    profile: str = PROFILE_NAME


def target_movement_modifier(hexes_moved: int, jumped: bool = False) -> int:
    if hexes_moved < 0:
        raise ValueError("Hexes moved cannot be negative.")
    for upper, modifier in TARGET_MOVEMENT_BANDS:
        if upper is None or hexes_moved <= upper:
            return modifier + (1 if jumped else 0)
    raise AssertionError("Unreachable movement band.")


def range_bracket_and_modifier(distance: int, ranges: WeaponRanges) -> tuple[RangeBracket, int]:
    if distance < 1:
        raise ValueError("Range must be at least one hex.")
    if distance > ranges.long:
        raise ValueError("Target is beyond this weapon's long range.")
    if distance <= ranges.short:
        bracket = RangeBracket.SHORT
    elif distance <= ranges.medium:
        bracket = RangeBracket.MEDIUM
    else:
        bracket = RangeBracket.LONG
    minimum_modifier = max(0, ranges.minimum - distance + 1)
    return bracket, RANGE_MODIFIERS[bracket] + minimum_modifier


def calculate_gator(data: GatorInput) -> GatorResult:
    if data.gunnery < 0:
        raise ValueError("Gunnery skill cannot be negative.")
    if data.target_hexes_moved < 0:
        raise ValueError("Target hexes moved cannot be negative.")
    if data.range_hexes < 1:
        raise ValueError("Range must be at least one hex.")
    if not data.line_of_sight_clear:
        return GatorResult(None, (), False, "Line of sight is blocked.", False)

    components: list[Modifier] = [
        Modifier("Gunnery skill", data.gunnery, "Pilot skill setting", True),
        Modifier(
            f"Attacker movement ({data.attacker_movement.value})",
            ATTACKER_MOVEMENT_MODIFIERS[data.attacker_movement],
            "Catalyst AGoAC Reference Card, 7th printing",
            True,
        ),
    ]

    if data.target_immobile:
        components.append(Modifier("Immobile target", -4, "Catalyst AGoAC Reference Card", True))
    else:
        components.append(Modifier(
            "Target movement",
            target_movement_modifier(data.target_hexes_moved, data.target_jumped),
            "Catalyst AGoAC Reference Card, 7th printing",
            True,
        ))

    try:
        bracket, _ = range_bracket_and_modifier(data.range_hexes, data.weapon_ranges)
    except ValueError as exc:
        return GatorResult(None, tuple(components), False, str(exc), False)

    components.append(Modifier(
        f"Range ({bracket.value})",
        RANGE_MODIFIERS[bracket],
        "Catalyst AGoAC Reference Card, 7th printing",
        True,
    ))
    minimum_mod = max(0, data.weapon_ranges.minimum - data.range_hexes + 1)
    if minimum_mod:
        components.append(Modifier(
            "Minimum range",
            minimum_mod,
            "Minimum-range formula; awaiting selected-profile verification",
            False,
        ))

    components.extend(data.other_modifiers)
    total = sum(item.value for item in components)
    verified = (
        PROFILE_AUTHORITY_VERIFIED
        and all(item.verified for item in components)
        and data.weapon_ranges.verified
    )
    return GatorResult(
        total,
        tuple(components),
        True,
        "Calculated using the AGoAC reference-card baseline; modifier profile remains provisional pending full project verification.",
        verified,
    )


def sum_modifiers(modifiers: Iterable[Modifier]) -> int:
    return sum(modifier.value for modifier in modifiers)



def two_d6_probability(target_number: int) -> float:
    """Return the exact percentage chance that 2d6 meets or exceeds a target number."""
    if target_number <= 2:
        return 100.0
    if target_number > 12:
        return 0.0
    successful = sum(
        1 for first in range(1, 7) for second in range(1, 7)
        if first + second >= target_number
    )
    return successful / 36 * 100
