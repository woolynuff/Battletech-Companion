"""SQLite catalogue access for official unit records."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable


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
        """Load bundled identity-only starter records into a brand-new catalogue.

        Existing local catalogue contents are never overwritten or deleted.
        """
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
                    """SELECT w.name, uw.location, uw.quantity, uw.notes,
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
                       FROM unit_locations WHERE unit_id = ? ORDER BY location_code""",
                    (unit_id,),
                ).fetchall()
            ]
            return unit

    def import_units(self, records: Iterable[dict[str, Any]]) -> int:
        """Import catalogue unit metadata from a documented JSON array.

        This imports only unit identity/metadata. Weapon/location/critical details
        remain separate and must be supplied by a future verified record-sheet import.
        """
        count = 0
        with self.connect() as db:
            for item in records:
                required = ("unit_id", "chassis", "variant")
                if any(not isinstance(item.get(key), str) or not item[key].strip() for key in required):
                    raise ValueError("Each unit needs non-empty unit_id, chassis, and variant.")
                status = item.get("record_sheet_status", "unavailable")
                if status not in {"verified", "partial", "unverified", "unavailable"}:
                    raise ValueError(f"Invalid record_sheet_status: {status}")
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
