"""Piloting Skill Roll (PSR) event tracker.

This module tracks independent PSR triggers and phase modifiers. It does not roll dice:
players roll physical 2D6 and enter the result. Phase-end PSRs are finalized together so
every roll receives all modifiers that have accrued by the end of that phase.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class PSRRecord:
    phase_id: str
    trigger: str
    modifier_added: int
    cumulative_modifier: int
    piloting_skill: int
    target_number: int
    automatic_fall: bool = False
    notes: str = ""


@dataclass(frozen=True)
class PSROutcome:
    record: PSRRecord
    dice_total: int | None
    success: bool | None
    message: str


@dataclass
class PSRPhase:
    phase_id: str
    piloting_skill: int
    cumulative_modifier: int = 0
    damage_total: int = 0
    damage_triggered: bool = False
    finalized: bool = False
    records: list[PSRRecord] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.piloting_skill < 0:
            raise ValueError("Piloting skill cannot be negative.")

    def add_trigger(
        self,
        trigger: str,
        modifier: int = 0,
        *,
        notes: str = "",
        automatic_fall: bool = False,
    ) -> PSRRecord:
        if self.finalized:
            raise RuntimeError("Cannot add PSR triggers after the phase is finalized.")
        if not trigger.strip():
            raise ValueError("A PSR trigger must have a description.")
        self.cumulative_modifier += modifier
        record = PSRRecord(
            phase_id=self.phase_id,
            trigger=trigger,
            modifier_added=modifier,
            cumulative_modifier=self.cumulative_modifier,
            piloting_skill=self.piloting_skill,
            target_number=self.piloting_skill + self.cumulative_modifier,
            automatic_fall=automatic_fall,
            notes=notes,
        )
        self.records.append(record)
        return record

    def record_damage(self, damage: int) -> PSRRecord | None:
        """Record damage received in this phase; 20+ total creates one damage PSR."""
        if self.finalized:
            raise RuntimeError("Cannot record damage after the phase is finalized.")
        if damage < 0:
            raise ValueError("Damage cannot be negative.")
        self.damage_total += damage
        if self.damage_total >= 20 and not self.damage_triggered:
            self.damage_triggered = True
            return self.add_trigger(
                "20+ damage received in one phase",
                1,
                notes=f"{self.damage_total} total damage recorded when threshold was reached.",
            )
        return None

    def finalize(self) -> tuple[PSRRecord, ...]:
        """Freeze phase inputs and apply all phase modifiers to each phase-end PSR."""
        if not self.finalized:
            final_target = self.piloting_skill + self.cumulative_modifier
            self.records = [
                replace(
                    record,
                    cumulative_modifier=self.cumulative_modifier,
                    target_number=final_target,
                )
                for record in self.records
            ]
            self.finalized = True
        return tuple(self.records)

    def resolve(self, record: PSRRecord, dice_total: int) -> PSROutcome:
        if not self.finalized:
            raise RuntimeError("Finalize the phase before resolving its phase-end PSRs.")
        if record not in self.records:
            raise ValueError("PSR record does not belong to this phase.")
        if not 2 <= dice_total <= 12:
            raise ValueError("A 2D6 result must be between 2 and 12.")
        if record.automatic_fall:
            return PSROutcome(record, dice_total, False, "Automatic fall; no roll can prevent it.")
        success = dice_total >= record.target_number
        return PSROutcome(
            record,
            dice_total,
            success,
            "PSR succeeded." if success else "PSR failed; resolve the fall under the rules.",
        )


def new_phase(phase_id: str, piloting_skill: int) -> PSRPhase:
    if not phase_id.strip():
        raise ValueError("Phase ID cannot be blank.")
    return PSRPhase(phase_id=phase_id, piloting_skill=piloting_skill)
