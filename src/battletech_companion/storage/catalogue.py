"""SQLite catalogue access for official unit and record-sheet data."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from battletech_companion.record_sheet import validate_record_sheet


class Catalogue:
    def __init__(self, database_path: str | Path, schema_path: str | Path) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.schema_path = Path(schema_path)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        schema = self.schema_path.read_text(encoding="utf-8")
        with self.connect() as db:
            db.executescript(schema)

    def seed_if_empty(self, seed_path: str | Path) -> int:
        """Load bundled identity-only starter records into a brand-new catalogue."""
        with self.connect() as db:
            existing = db.execute("SELECT COUNT(*) FROM units").fetchone()[0]
        if existing:
            return 0
        records = json.loads(Path(seed_path).read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise ValueError("Bundled starter catalogue must be a JSON array.")
        return self.import_units(records)

    def search_units(self, query: str = "") -> list[dict[str, Any]]:
        pattern = f"%{query.strip()}%"
        match_all = not query.strip()
        with self.connect() as db:
            rows = db.execute(
                """SELECT unit_id, chassis, variant, unit_type, tonnage, battle_value,
                          tech_base, introduction_year, record_sheet_status,
                          source_title, source_reference, verification_notes
                   FROM units
                   WHERE ? OR chassis LIKE ? OR variant LIKE ? OR unit_id LIKE ?
                   ORDER BY chassis COLLATE NOCASE, variant COLLATE NOCASE""",
                (match_all, pattern, pattern, pattern),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_unit(self, unit_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM units WHERE unit_id = ?", (unit_id,)).fetchone()
            if row is None:
                return None
            unit = dict(row)
            unit["weapons"] = [
                dict(item) for item in db.execute(
                    """SELECT w.weapon_id, w.name, uw.location, uw.quantity, uw.notes,
                              w.damage, w.heat, w.minimum_range, w.short_range,
                              w.medium_range, w.long_range, w.verification_status
                       FROM unit_weapons uw JOIN weapons w USING (weapon_id)
                       WHERE uw.unit_id = ? ORDER BY uw.location, w.name""",
                    (unit_id,),
                ).fetchall()
            ]
            unit["locations"] = [
                dict(item) for item in db.execute(
                    """SELECT location_code, location_name, armor_max, internal_max
                       FROM unit_locations WHERE unit_id = ? ORDER BY rowid""",
                    (unit_id,),
                ).fetchall()
            ]
            for location in unit["locations"]:
                location["critical_slots"] = [
                    dict(item) for item in db.execute(
                        """SELECT slot_number, equipment, source_reference, verification_status
                           FROM critical_slots
                           WHERE unit_id = ? AND location_code = ? ORDER BY slot_number""",
                        (unit_id, location["location_code"]),
                    ).fetchall()
                ]
            return unit

    def import_units(self, records: Iterable[dict[str, Any]]) -> int:
        """Import identity/metadata only; this never fabricates record-sheet details."""
        count = 0
        with self.connect() as db:
            for item in records:
                required = ("unit_id", "chassis", "variant")
                if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
                    raise ValueError("Each unit needs non-empty unit_id, chassis, and variant.")
                status = item.get("record_sheet_status", "unavailable")
                if status not in {"unverified", "unavailable"}:
                    raise ValueError(
                        "Catalogue metadata cannot mark a record sheet verified; "
                        "use the sourced record-sheet import instead."
                    )
                db.execute(
                    """INSERT INTO units
                       (unit_id, chassis, variant, unit_type, tonnage, battle_value,
                        tech_base, introduction_year, record_sheet_status, source_title,
                        source_reference, verification_notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(unit_id) DO UPDATE SET
                         chassis=excluded.chassis, variant=excluded.variant,
                         unit_type=excluded.unit_type, tonnage=excluded.tonnage,
                         battle_value=excluded.battle_value, tech_base=excluded.tech_base,
                         introduction_year=excluded.introduction_year,
                         record_sheet_status=excluded.record_sheet_status,
                         source_title=excluded.source_title,
                         source_reference=excluded.source_reference,
                         verification_notes=excluded.verification_notes""",
                    (
                        item["unit_id"], item["chassis"], item["variant"],
                        item.get("unit_type", "BattleMech"), item.get("tonnage"),
                        item.get("battle_value"), item.get("tech_base"),
                        item.get("introduction_year"), status, item.get("source_title"),
                        item.get("source_reference"), item.get("verification_notes"),
                    ),
                )
                count += 1
        return count

    def import_record_sheet(self, payload: dict[str, Any]) -> None:
        """Replace one unit's structured sheet only after strict validation."""
        sheet = validate_record_sheet(payload)
        unit_id = sheet["unit_id"]
        with self.connect() as db:
            if db.execute("SELECT 1 FROM units WHERE unit_id = ?", (unit_id,)).fetchone() is None:
                raise ValueError(f"Unknown catalogue unit_id: {unit_id}")
            db.execute("DELETE FROM unit_weapons WHERE unit_id = ?", (unit_id,))
            db.execute("DELETE FROM unit_locations WHERE unit_id = ?", (unit_id,))
            for location in sheet["locations"]:
                code = location["location_code"]
                db.execute(
                    """INSERT INTO unit_locations
                       (unit_id, location_code, location_name, armor_max, internal_max)
                       VALUES (?, ?, ?, ?, ?)""",
                    (unit_id, code, location["location_name"],
                     location.get("armor_max"), location.get("internal_max")),
                )
                for slot in location.get("critical_slots", []):
                    db.execute(
                        """INSERT INTO critical_slots
                           (unit_id, location_code, slot_number, equipment,
                            source_reference, verification_status)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (unit_id, code, slot["slot_number"], slot.get("equipment"),
                         slot.get("source_reference", sheet.get("source_reference")),
                         slot.get("verification_status", "unverified")),
                    )
            for weapon in sheet.get("weapons", []):
                weapon_id = weapon.get("weapon_id") or re.sub(
                    r"[^a-z0-9]+", "-", weapon["name"].lower()
                ).strip("-")
                db.execute(
                    """INSERT INTO weapons
                       (weapon_id, name, damage, heat, minimum_range, short_range,
                        medium_range, long_range, source_title, verification_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(weapon_id) DO UPDATE SET
                         name=excluded.name, damage=excluded.damage, heat=excluded.heat,
                         minimum_range=excluded.minimum_range, short_range=excluded.short_range,
                         medium_range=excluded.medium_range, long_range=excluded.long_range,
                         source_title=excluded.source_title,
                         verification_status=excluded.verification_status""",
                    (weapon_id, weapon["name"], weapon.get("damage"), weapon.get("heat"),
                     weapon.get("minimum_range"), weapon.get("short_range"),
                     weapon.get("medium_range"), weapon.get("long_range"),
                     sheet.get("source_title"), weapon.get("verification_status", "unverified")),
                )
                db.execute(
                    """INSERT INTO unit_weapons (unit_id, weapon_id, location, quantity, notes)
                       VALUES (?, ?, ?, ?, ?)""",
                    (unit_id, weapon_id, weapon["location"], weapon.get("quantity", 1),
                     weapon.get("notes")),
                )
            db.execute(
                """UPDATE units SET record_sheet_status = ?, source_title = ?,
                   source_reference = ?, verification_notes = ? WHERE unit_id = ?""",
                (sheet["record_sheet_status"], sheet.get("source_title"),
                 sheet.get("source_reference"), sheet.get("verification_notes"), unit_id),
            )
