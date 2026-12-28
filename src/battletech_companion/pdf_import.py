"""PDF text extraction and JSON-template helpers for record-sheet imports.

PDF extraction is deliberately conservative: it extracts selectable text only.
It does not claim to recognize or verify game statistics from arbitrary layouts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def extract_pdf_text(path: str | Path) -> tuple[str, int]:
    """Extract selectable text from a PDF; scanned PDFs require OCR/manual review."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "PDF support is not installed. Reinstall BattleTech Companion so pypdf is available."
        ) from exc

    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(pdf_path)
    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF record sheet.")
    reader = PdfReader(str(pdf_path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("This PDF is password-protected and could not be opened.") from exc
    pages: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append(f"--- Page {index} ---\\n{text.strip()}")
    return "\\n\\n".join(pages).strip(), len(reader.pages)


def build_record_sheet_template(unit: dict[str, Any], pdf_path: str | Path,
                                page_count: int) -> dict[str, Any]:
    """Build an editable import template from an existing catalogue unit."""
    if not isinstance(unit.get("unit_id"), str) or not unit["unit_id"]:
        raise ValueError("Select an existing catalogue unit before creating a template.")
    details = unit.get("record_sheet_details") or {}
    locations = []
    for location in unit.get("locations", []):
        locations.append({
            "location_code": location["location_code"],
            "location_name": location["location_name"],
            "armor_max": location.get("armor_max"),
            "internal_max": location.get("internal_max"),
            "critical_slots": location.get("critical_slots", []),
        })
    weapons = []
    for weapon in unit.get("weapons", []):
        weapons.append({
            key: weapon[key] for key in (
                "weapon_id", "name", "location", "quantity", "damage", "heat",
                "minimum_range", "short_range", "medium_range", "long_range",
                "verification_status",
            ) if key in weapon
        })
    payload: dict[str, Any] = {
        "unit_id": unit["unit_id"],
        "record_sheet_status": "partial",
        "source_title": "Classic BattleTech record sheet (PDF)",
        "source_reference": f"{Path(pdf_path).name}; {page_count} page(s)",
        "verification_notes": (
            "PDF text was extracted for reference. Check every value against the visible "
            "record sheet; extraction is not automatic verification."
        ),
        "locations": locations or [{
            "location_code": "REPLACE",
            "location_name": "Replace with exact record-sheet location",
            "armor_max": None,
            "internal_max": None,
            "critical_slots": [],
        }],
        "weapons": weapons,
    }
    for key, value in details.items():
        if key not in payload and key != "record_sheet_data_note":
            payload[key] = value
    return payload


def parse_record_sheet_json(text: str) -> dict[str, Any]:
    """Parse a JSON object for the review screen without importing it."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON error on line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise ValueError("Record-sheet JSON must contain one object, not an array.")
    return payload
