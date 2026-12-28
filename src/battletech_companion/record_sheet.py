"""Validation for imported Classic BattleTech record-sheet data."""
from __future__ import annotations

from typing import Any

VERIFICATION_STATUSES = {"verified", "partial", "unverified"}


def validate_record_sheet(data: Any) -> dict[str, Any]:
    """Validate a sourced record-sheet payload without filling missing values."""
    if not isinstance(data, dict):
        raise TypeError("Record sheet must be a JSON object.")
    if not isinstance(data.get("unit_id"), str):
        raise TypeError("Record sheet unit_id must be a string.")
    if not data["unit_id"].strip():
        raise ValueError("Record sheet requires a non-empty unit_id.")
    status = data.get("record_sheet_status")
    if status not in {"verified", "partial", "suggested"}:
        raise ValueError("Imported record sheets must be marked verified, partial, or suggested.")
    for field in ("source_title", "source_reference"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            raise ValueError(f"Record sheet requires a non-empty {field} for provenance.")

    locations = data.get("locations")
    if not isinstance(locations, list):
        raise TypeError("Record sheet locations must be an array.")
    if not locations:
        raise ValueError("Record sheet requires at least one location.")
    seen: set[str] = set()
    for location in locations:
        if not isinstance(location, dict):
            raise TypeError("Each location must be an object.")
        code, name = location.get("location_code"), location.get("location_name")
        if not isinstance(code, str):
            raise TypeError("Each location location_code must be a string.")
        if not code.strip():
            raise ValueError("Each location requires a non-empty location_code.")
        if not isinstance(name, str):
            raise TypeError("Each location location_name must be a string.")
        if not name.strip():
            raise ValueError("Each location requires a non-empty location_name.")
        if code in seen:
            raise ValueError(f"Duplicate location code: {code}")
        seen.add(code)
        for field in ("armor_max", "internal_max"):
            value = location.get(field)
            if value is not None and not isinstance(value, int):
                raise TypeError(f"{field} must be an integer or null.")
            if value is not None and value < 0:
                raise ValueError(f"{field} cannot be negative.")
        slots = location.get("critical_slots", [])
        if not isinstance(slots, list):
            raise TypeError("critical_slots must be an array.")
        slot_numbers: set[int] = set()
        for slot in slots:
            if not isinstance(slot, dict):
                raise TypeError("Each critical slot must be an object.")
            number = slot.get("slot_number")
            if not isinstance(number, int):
                raise TypeError("Critical slot numbers must be integers.")
            if number < 1 or number in slot_numbers:
                raise ValueError("Critical slot numbers must be unique positive integers per location.")
            slot_numbers.add(number)
            slot_status = slot.get("verification_status", "unverified")
            if slot_status not in VERIFICATION_STATUSES:
                raise ValueError("Invalid critical-slot verification status.")
            if status == "suggested" and slot_status != "unverified":
                raise ValueError("Suggested sheets cannot mark critical slots verified or partial.")

    weapons = data.get("weapons", [])
    if not isinstance(weapons, list):
        raise TypeError("weapons must be an array.")
    for weapon in weapons:
        if not isinstance(weapon, dict):
            raise TypeError("Each weapon entry must be an object.")
        if not isinstance(weapon.get("name"), str):
            raise TypeError("Each weapon name must be a string.")
        if not weapon["name"].strip():
            raise ValueError("Each weapon requires a non-empty name.")
        if not isinstance(weapon.get("location"), str):
            raise TypeError("Weapon location must be a string.")
        if not weapon["location"].strip():
            raise ValueError("Each weapon requires its record-sheet location.")
        if not isinstance(weapon.get("quantity", 1), int):
            raise TypeError("Weapon quantity must be an integer.")
        if weapon.get("quantity", 1) < 1:
            raise ValueError("Weapon quantity must be positive.")
        weapon_status = weapon.get("verification_status", "unverified")
        if weapon_status not in VERIFICATION_STATUSES:
            raise ValueError("Invalid weapon verification status.")
        if status == "suggested" and weapon_status != "unverified":
            raise ValueError("Suggested sheets cannot mark weapons verified or partial.")
    return data
