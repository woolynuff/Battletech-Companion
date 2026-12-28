"""Battle-local armor, internal-structure, and critical damage tracking."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def create_damage_state(record_sheet: dict[str, Any] | None) -> dict[str, Any]:
    """Create battle-local current damage from supplied record-sheet maxima."""
    locations: dict[str, dict[str, int | None]] = {}
    critical_slots: dict[str, dict[str, bool]] = {}
    if record_sheet:
        for location in record_sheet.get("locations", []):
            code = location["location_code"]
            armor = location.get("armor_max")
            internal = location.get("internal_max")
            locations[code] = {
                "armor_current": armor,
                "armor_max": armor,
                "internal_current": internal,
                "internal_max": internal,
            }
            critical_slots[code] = {
                str(slot["slot_number"]): False
                for slot in location.get("critical_slots", [])
            }
    return {"locations": locations, "critical_slots": critical_slots, "history": []}


def adjust_damage(state: dict[str, Any], location_code: str, pool: str, delta: int) -> None:
    """Adjust remaining armor or internal points; positive adds, negative removes."""
    if pool not in {"armor", "internal"}:
        raise ValueError("Damage pool must be armor or internal.")
    location = state.get("locations", {}).get(location_code)
    if location is None:
        raise KeyError(f"Unknown record-sheet location: {location_code}")
    current_key, maximum_key = f"{pool}_current", f"{pool}_max"
    current, maximum = location[current_key], location[maximum_key]
    if current is None or maximum is None:
        raise ValueError(f"No verified {pool} value is available for {location_code}.")
    updated = max(0, min(maximum, current + delta))
    location[current_key] = updated
    if updated != current:
        state.setdefault("history", []).append({
            "at": datetime.now(UTC).isoformat(),
            "type": "point_adjustment",
            "location_code": location_code,
            "pool": pool,
            "delta": updated - current,
            "before": current,
            "after": updated,
        })


def set_critical_destroyed(
    state: dict[str, Any], location_code: str, slot_number: int, destroyed: bool
) -> None:
    slots = state.get("critical_slots", {}).get(location_code)
    if slots is None or str(slot_number) not in slots:
        raise KeyError(f"Unknown critical slot {location_code} {slot_number}.")
    key = str(slot_number)
    previous = bool(slots[key])
    slots[key] = bool(destroyed)
    if previous != bool(destroyed):
        state.setdefault("history", []).append({
            "at": datetime.now(UTC).isoformat(),
            "type": "critical_slot",
            "location_code": location_code,
            "slot_number": slot_number,
            "destroyed": bool(destroyed),
        })


def reset_damage_state(record_sheet: dict[str, Any] | None) -> dict[str, Any]:
    """Return undamaged values from the saved record sheet."""
    return create_damage_state(record_sheet)
