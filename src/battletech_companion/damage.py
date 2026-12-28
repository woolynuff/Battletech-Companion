"""Record-sheet validation and damage-state helpers.

Only supplied, explicitly sourced record-sheet values are used. Missing values
remain absent; no generic BattleMech layout or critical-slot allocation is inferred.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

RECORD_SHEET_STATUSES = {"verified", "partial", "unverified", "unavailable"}
VERIFICATION_STATUSES = {"verified", "partial", "unverified"}


def validate_record_sheet(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise TypeError("Record sheet must be a JSON object.")
    if not isinstance(data.get("unit_id"), str) or not data["unit_id"].strip():
        raise ValueError("Record sheet requires a unit_id.")
    status = data.get("record_sheet_status")
    if status not in {"verified", "partial"}:
        raise ValueError("Imported record sheets must be marked verified or partial.")
    locations = data.get("locations")
    if not isinstance(locations, list) or not locations:
        raise ValueError("Record sheet requires a non-empty locations array.")
    seen: set[str] = set()
    for location in locations:
        if not isinstance(location, dict):
            raise ValueError("Each location must be an object.")
        code, name = location.get("location_code"), location.get("location_name")
        if not isinstance(code, str) or not code.strip() or not isinstance(name, str) or not name.strip():
            raise ValueError("Each location requires location_code and location_name.")
        if code in seen:
            raise ValueError(f"Duplicate location code: {code}")
        seen.add(code)
        for field in ("armor_max", "internal_max"):
            value = location.get(field)
            if value is not None and (not isinstance(value, int) or value < 0):
                raise ValueError(f"{field} must be a non-negative integer or null.")
        slots = location.get("critical_slots", [])
        if not isinstance(slots, list):
            raise ValueError("critical_slots must be an array.")
        slot_numbers: set[int] = set()
        for slot in slots:
            number = slot.get("slot_number")
            if not isinstance(number, int) or number < 1 or number in slot_numbers:
                raise ValueError("Critical slot numbers must be unique positive integers per location.")
            slot_numbers.add(number)
            if slot.get("verification_status", "unverified") not in VERIFICATION_STATUSES:
                raise ValueError("Invalid critical-slot verification status.")
    weapons = data.get("weapons", [])
    if not isinstance(weapons, list):
        raise ValueError("weapons must be an array.")
    for weapon in weapons:
        if not isinstance(weapon, dict) or not isinstance(weapon.get("name"), str):
            raise ValueError("Each weapon requires a name.")
        if not isinstance(weapon.get("location"), str) or not weapon["location"].strip():
            raise ValueError("Each weapon requires its record-sheet location.")
        if not isinstance(weapon.get("quantity", 1), int) or weapon.get("quantity", 1) < 1:
            raise ValueError("Weapon quantity must be a positive integer.")
    return data


def create_damage_state(record_sheet: dict[str, Any] | None) -> dict[str, Any]:
    """Create battle-local current damage from the supplied record-sheet maxima."""
    locations: dict[str, dict[str, int | None]] = {}
    critical_slots: dict[str, dict[str, bool]] = {}
    if not record_sheet:
        return {"locations": locations, "critical_slots": critical_slots, "history": []}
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
    return {"locations": locations, "critical_slots": critical_slots}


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
    return create_damage_state(record_sheet)
