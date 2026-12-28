"""Battle creation and portable JSON save/load.

Battle files are user data and are deliberately stored outside the application
repository and catalogue database.
"""
from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from battletech_companion.damage import create_damage_state, reset_damage_state

BATTLE_FORMAT_VERSION = 1
SUPPORTED_RULESETS = {
    "core_2026": "2026 Core Rulebook",
    "total_warfare": "Total Warfare",
    "battlemech_manual": "BattleMech Manual",
    "agoac": "A Game of Armored Combat",
}


def new_battle(ruleset_id: str, name: str | None = None) -> dict[str, Any]:
    """Create a fresh battle snapshot using the chosen rules profile."""
    if ruleset_id not in SUPPORTED_RULESETS:
        raise ValueError(f"Unsupported ruleset profile: {ruleset_id}")
    now = datetime.now(UTC).isoformat()
    return {
        "format_version": BATTLE_FORMAT_VERSION,
        "battle_id": str(uuid4()),
        "name": name or "Untitled Battle",
        "created_at": now,
        "updated_at": now,
        "ruleset": {"id": ruleset_id, "name": SUPPORTED_RULESETS[ruleset_id]},
        "mechs": [None, None, None, None],
        "metadata": {},
    }


def validate_battle(data: Any) -> dict[str, Any]:
    """Validate the save envelope while accepting older v1 mech snapshots."""
    if not isinstance(data, dict):
        raise TypeError("Battle save must contain a JSON object.")
    if data.get("format_version") != BATTLE_FORMAT_VERSION:
        raise ValueError("Unsupported battle save format version.")
    ruleset = data.get("ruleset")
    if not isinstance(ruleset, dict) or ruleset.get("id") not in SUPPORTED_RULESETS:
        raise ValueError("Battle save has a missing or unsupported ruleset profile.")
    if ruleset.get("name") != SUPPORTED_RULESETS[ruleset["id"]]:
        raise ValueError("Battle save ruleset metadata does not match its profile ID.")
    if not isinstance(data.get("mechs"), list) or len(data["mechs"]) != 4:
        raise ValueError("Battle save must contain exactly four active mech slots.")
    if not isinstance(data.get("battle_id"), str) or not data["battle_id"]:
        raise ValueError("Battle save is missing its battle ID.")
    for index, mech in enumerate(data["mechs"], start=1):
        if mech is None:
            continue
        if not isinstance(mech, dict) or not isinstance(mech.get("unit_id"), str) or not mech["unit_id"]:
            raise ValueError(f"Mech slot {index} must contain a catalogue unit ID or be empty.")
        if not isinstance(mech.get("chassis"), str) or not isinstance(mech.get("variant"), str):
            raise TypeError(f"Mech slot {index} chassis and variant must be strings.")
        if "damage" in mech and not isinstance(mech["damage"], dict):
            raise ValueError(f"Mech slot {index} has invalid damage state.")
    return data


def set_battle_mech(data: dict[str, Any], slot: int, unit: dict[str, Any] | None) -> None:
    """Set one 1-based active lance slot and snapshot its exact record sheet."""
    validate_battle(data)
    if slot not in range(1, 5):
        raise ValueError("Active lance slot must be between 1 and 4.")
    if unit is None:
        data["mechs"][slot - 1] = None
        return
    required = ("unit_id", "chassis", "variant")
    if any(not isinstance(unit.get(key), str) or not unit[key].strip() for key in required):
        raise ValueError("Catalogue unit is missing its stable ID, chassis, or variant.")
    previous = data["mechs"][slot - 1]
    same_unit = isinstance(previous, dict) and previous.get("unit_id") == unit["unit_id"]
    record_sheet = {
        "record_sheet_status": unit.get("record_sheet_status", "unavailable"),
        "tonnage": unit.get("tonnage"),
        "battle_value": unit.get("battle_value"),
        "source_title": unit.get("source_title"),
        "source_reference": unit.get("source_reference"),
        "verification_notes": unit.get("verification_notes"),
        "details": copy.deepcopy(unit.get("record_sheet_details", {})),
        "weapons": copy.deepcopy(unit.get("weapons", [])),
        "locations": copy.deepcopy(unit.get("locations", [])),
    }
    if same_unit and isinstance(previous.get("damage"), dict):
        damage = create_damage_state(record_sheet)
        old_damage = previous["damage"]
        damage["history"] = list(old_damage.get("history", []))
        for code, pools in damage["locations"].items():
            old_pools = old_damage.get("locations", {}).get(code, {})
            for pool in ("armor", "internal"):
                current_key, maximum_key = f"{pool}_current", f"{pool}_max"
                old_value = old_pools.get(current_key)
                maximum = pools[maximum_key]
                if old_value is not None and maximum is not None:
                    pools[current_key] = max(0, min(maximum, old_value))
        for code, slots in damage["critical_slots"].items():
            old_slots = old_damage.get("critical_slots", {}).get(code, {})
            for number in slots:
                if number in old_slots:
                    slots[number] = bool(old_slots[number])
    else:
        damage = create_damage_state(record_sheet)
    data["mechs"][slot - 1] = {
        "unit_id": unit["unit_id"],
        "chassis": unit["chassis"],
        "variant": unit["variant"],
        "unit_type": unit.get("unit_type", "BattleMech"),
        "tonnage": unit.get("tonnage"),
        "battle_value": unit.get("battle_value"),
        "record_sheet_status": unit.get("record_sheet_status", "unavailable"),
        "record_sheet": record_sheet,
        "damage": damage,
    }


def reset_mech_damage(data: dict[str, Any], slot: int) -> None:
    """Restore armor/internal structure and critical marks for a lance slot."""
    validate_battle(data)
    if slot not in range(1, 5):
        raise ValueError("Active lance slot must be between 1 and 4.")
    mech = data["mechs"][slot - 1]
    if mech is None:
        return
    previous_history = list(mech.get("damage", {}).get("history", []))
    mech["damage"] = reset_damage_state(mech.get("record_sheet"))
    mech["damage"]["history"] = previous_history + [{
        "at": datetime.now(UTC).isoformat(),
        "type": "reset",
        "note": "Damage and critical marks reset to record-sheet values.",
    }]


def save_battle(data: dict[str, Any], path: str | Path) -> Path:
    """Atomically write a battle file without touching catalogue data."""
    battle = validate_battle(data)
    destination = Path(path).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    battle["updated_at"] = datetime.now(UTC).isoformat()
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.write_text(
        json.dumps(battle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    temporary.replace(destination)
    return destination


def load_battle(path: str | Path) -> dict[str, Any]:
    """Load and validate a battle file."""
    source = Path(path).expanduser()
    data = json.loads(source.read_text(encoding="utf-8"))
    return validate_battle(data)
