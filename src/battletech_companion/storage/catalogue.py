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
            columns = {row["name"] for row in db.execute("PRAGMA table_info(units)")}
            if "metadata_source_title" not in columns:
                db.execute("ALTER TABLE units ADD COLUMN metadata_source_title TEXT")
            if "metadata_source_reference" not in columns:
                db.execute("ALTER TABLE units ADD COLUMN metadata_source_reference TEXT")

    def seed_if_empty(self, seed_path: str | Path) -> int:
        """Load bundled identity-only starter records into a brand-new catalogue."""
        with self.connect() as db:
            existing = db.execute("SELECT COUNT(*) FROM units").fetchone()[0]
        if existing:
            return 0
        records = json.loads(Path(seed_path).read_text(encoding="utf-8"))
        if not isinstance(records, list):
            raise TypeError("Bundled starter catalogue must be a JSON array.")
        return self.import_units(records)

    def search_units(self, query: str = "") -> list[dict[str, Any]]:
        pattern = f"%{query.strip()}%"
        match_all = not query.strip()
        with self.connect() as db:
            rows = db.execute(
                """SELECT u.unit_id, u.chassis, u.variant, u.unit_type, u.tonnage, u.battle_value,
                          u.tech_base, u.introduction_year,
                          COALESCE(q.status, u.record_sheet_status) AS record_sheet_status,
                          u.source_title, u.source_reference, u.verification_notes,
                          u.metadata_source_title, u.metadata_source_reference
                   FROM units u
                   LEFT JOIN record_sheet_quality q ON q.unit_id = u.unit_id
                   WHERE ? OR u.chassis LIKE ? OR u.variant LIKE ? OR u.unit_id LIKE ?
                   ORDER BY u.chassis COLLATE NOCASE, u.variant COLLATE NOCASE""",
                (match_all, pattern, pattern, pattern),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_unit(self, unit_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM units WHERE unit_id = ?", (unit_id,)).fetchone()
            if row is None:
                return None
            unit = dict(row)
            quality = db.execute(
                "SELECT status FROM record_sheet_quality WHERE unit_id = ?", (unit_id,)
            ).fetchone()
            if quality is not None:
                unit["record_sheet_status"] = quality["status"]
            detail_row = db.execute(
                "SELECT details_json FROM unit_record_sheet_details WHERE unit_id = ?",
                (unit_id,),
            ).fetchone()
            unit["record_sheet_details"] = (
                json.loads(detail_row["details_json"]) if detail_row is not None else {}
            )
            bv_row = db.execute(
                """SELECT battle_value, source_title, source_reference, source_version,
                          retrieved_at
                   FROM unit_bv_history WHERE unit_id = ?
                   ORDER BY retrieved_at DESC, bv_history_id DESC LIMIT 1""",
                (unit_id,),
            ).fetchone()
            unit["battle_value_source"] = dict(bv_row) if bv_row is not None else None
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
                         battle_value=CASE
                           WHEN EXISTS (
                             SELECT 1 FROM unit_bv_history h WHERE h.unit_id = units.unit_id
                           ) THEN units.battle_value ELSE excluded.battle_value END,
                         tech_base=excluded.tech_base,
                         introduction_year=excluded.introduction_year,
                         record_sheet_status=CASE
                           WHEN units.record_sheet_status IN ('verified', 'partial')
                             OR EXISTS (
                               SELECT 1 FROM record_sheet_quality q
                               WHERE q.unit_id = units.unit_id
                             )
                           THEN units.record_sheet_status ELSE excluded.record_sheet_status END,
                         source_title=CASE
                           WHEN units.record_sheet_status IN ('verified', 'partial')
                             OR EXISTS (
                               SELECT 1 FROM record_sheet_quality q
                               WHERE q.unit_id = units.unit_id
                             )
                           THEN units.source_title ELSE excluded.source_title END,
                         source_reference=CASE
                           WHEN units.record_sheet_status IN ('verified', 'partial')
                             OR EXISTS (
                               SELECT 1 FROM record_sheet_quality q
                               WHERE q.unit_id = units.unit_id
                             )
                           THEN units.source_reference ELSE excluded.source_reference END,
                         verification_notes=CASE
                           WHEN units.record_sheet_status IN ('verified', 'partial')
                             OR EXISTS (
                               SELECT 1 FROM record_sheet_quality q
                               WHERE q.unit_id = units.unit_id
                             )
                           THEN units.verification_notes ELSE excluded.verification_notes END""",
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

    def update_unit_metadata(self, records: Iterable[dict[str, Any]]) -> int:
        """Refresh official identity metadata without touching record sheets or battle saves."""
        count = 0
        with self.connect() as db:
            for item in records:
                unit_id = item.get("unit_id")
                if not isinstance(unit_id, str) or not unit_id.strip():
                    raise ValueError("Official metadata needs a non-empty unit_id.")
                for field in ("chassis", "variant", "source_title", "source_reference"):
                    if not isinstance(item.get(field), str) or not item[field].strip():
                        raise ValueError(f"Official metadata needs a non-empty {field}.")
                for field in ("tonnage", "battle_value", "introduction_year"):
                    if not isinstance(item.get(field), int) or item[field] <= 0:
                        raise ValueError(f"Official metadata {field} must be a positive integer.")
                if not isinstance(item.get("tech_base"), str) or not item["tech_base"].strip():
                    raise ValueError("Official metadata needs a non-empty tech_base.")
                cursor = db.execute(
                    """UPDATE units SET chassis = ?, variant = ?, unit_type = ?,
                       tonnage = ?,
                       battle_value = CASE
                           WHEN EXISTS (
                               SELECT 1 FROM unit_bv_history h WHERE h.unit_id = units.unit_id
                           ) THEN units.battle_value ELSE ? END,
                       tech_base = ?, introduction_year = ?,
                       metadata_source_title = ?, metadata_source_reference = ?,
                       source_title = CASE
                           WHEN record_sheet_status IN ('unverified', 'unavailable')
                           THEN NULL ELSE source_title END,
                       source_reference = CASE
                           WHEN record_sheet_status IN ('unverified', 'unavailable')
                           THEN NULL ELSE source_reference END,
                       verification_notes = CASE
                           WHEN record_sheet_status IN ('unverified', 'unavailable')
                           THEN 'Official MUL unit metadata loaded; no Classic record-sheet data imported.'
                           ELSE verification_notes END
                       WHERE unit_id = ?""",
                    (
                        item["chassis"], item["variant"], item.get("unit_type", "BattleMech"),
                        item["tonnage"], item["battle_value"], item["tech_base"],
                        item["introduction_year"], item["source_title"],
                        item["source_reference"], unit_id,
                    ),
                )
                if cursor.rowcount != 1:
                    raise ValueError(f"Official metadata references unknown unit_id: {unit_id}")
                count += 1
        return count

    def import_official_bv_records(self, records: Iterable[dict[str, Any]]) -> int:
        """Apply validated MUL 2.0 BV2 snapshots while preserving every prior check."""
        from urllib.parse import urlparse

        prepared = list(records)
        for item in prepared:
            if not isinstance(item.get("unit_id"), str) or not item["unit_id"].strip():
                raise ValueError("Official BV record needs a unit_id.")
            if not isinstance(item.get("battle_value"), int) or item["battle_value"] <= 0:
                raise ValueError("Official BV must be a positive integer.")
            if item.get("source_title") != "Catalyst Game Labs Master Unit List 2.0":
                raise ValueError("BV source must be the official Catalyst MUL 2.0.")
            parsed = urlparse(item.get("source_reference") or "")
            if (parsed.scheme != "https" or parsed.hostname != "masterunitlist.battletech.com"
                    or not parsed.path.startswith("/units/")):
                raise ValueError("BV source URL must be an official MUL 2.0 unit page.")
            if not isinstance(item.get("retrieved_at"), str) or not item["retrieved_at"].strip():
                raise ValueError("Official BV record needs a retrieval timestamp.")
            if item.get("source_version") != "MUL 2.0":
                raise ValueError("Unsupported official BV source version.")

        with self.connect() as db:
            for item in prepared:
                if db.execute(
                    "SELECT 1 FROM units WHERE unit_id = ?", (item["unit_id"],)
                ).fetchone() is None:
                    raise ValueError(f"Official BV references unknown unit: {item['unit_id']}")
            for item in prepared:
                prior = db.execute(
                    """SELECT battle_value, metadata_source_reference FROM units
                       WHERE unit_id = ?""",
                    (item["unit_id"],),
                ).fetchone()
                has_history = db.execute(
                    "SELECT 1 FROM unit_bv_history WHERE unit_id = ? LIMIT 1",
                    (item["unit_id"],),
                ).fetchone()
                if prior["battle_value"] is not None and has_history is None:
                    db.execute(
                        """INSERT OR IGNORE INTO unit_bv_history
                           (unit_id, battle_value, source_title, source_reference,
                            source_version, retrieved_at)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (item["unit_id"], prior["battle_value"],
                         "Pre-MUL 2.0 local catalogue baseline",
                         prior["metadata_source_reference"] or item["source_reference"],
                         "local-baseline", item["retrieved_at"]),
                    )
                db.execute(
                    """INSERT OR IGNORE INTO unit_bv_history
                       (unit_id, battle_value, source_title, source_reference,
                        source_version, retrieved_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (item["unit_id"], item["battle_value"], item["source_title"],
                     item["source_reference"], item["source_version"], item["retrieved_at"]),
                )
                db.execute(
                    """UPDATE units SET battle_value = ?, metadata_source_title = ?,
                       metadata_source_reference = ? WHERE unit_id = ?""",
                    (item["battle_value"], item["source_title"], item["source_reference"],
                     item["unit_id"]),
                )
        return len(prepared)

    def get_bv_history(self, unit_id: str) -> list[dict[str, Any]]:
        """Return official BV checks newest first."""
        with self.connect() as db:
            rows = db.execute(
                """SELECT battle_value, source_title, source_reference, source_version,
                          retrieved_at
                   FROM unit_bv_history WHERE unit_id = ?
                   ORDER BY retrieved_at DESC, bv_history_id DESC""",
                (unit_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def import_bundled_record_sheets(self, sheets_path: str | Path) -> int:
        """Install bundled sheets and upgrade older suggestions without replacing sourced sheets."""
        sheets = json.loads(Path(sheets_path).read_text(encoding="utf-8"))
        if not isinstance(sheets, list):
            raise TypeError("Bundled suggested record sheets must be a JSON array.")
        imported = 0
        for sheet in sheets:
            unit = self.get_unit(sheet.get("unit_id", ""))
            if unit is None:
                raise ValueError(f"Bundled suggested sheet references unknown unit: {sheet.get('unit_id')}")
            existing_status = unit["record_sheet_status"]
            incoming_status = sheet.get("record_sheet_status")
            if existing_status == "verified":
                continue
            if existing_status == "partial" and incoming_status != "verified":
                continue
            if existing_status == "suggested" and incoming_status not in {"partial", "verified"}:
                continue
            self.import_record_sheet(sheet)
            imported += 1
        return imported

    def import_record_sheet(self, payload: dict[str, Any]) -> None:
        """Replace one unit's structured sheet only after strict validation."""
        sheet = validate_record_sheet(payload)
        unit_id = sheet["unit_id"]
        with self.connect() as db:
            existing = db.execute(
                """SELECT COALESCE(q.status, u.record_sheet_status) AS status
                   FROM units u LEFT JOIN record_sheet_quality q ON q.unit_id = u.unit_id
                   WHERE u.unit_id = ?""",
                (unit_id,),
            ).fetchone()
            if existing is None:
                raise ValueError(f"Unknown catalogue unit_id: {unit_id}")
            if sheet["record_sheet_status"] == "suggested" and existing["status"] in {
                "verified", "partial"
            }:
                raise ValueError(
                    "A suggested sheet cannot replace an existing verified or partial sheet."
                )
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
                weapon_values = (
                    weapon_id, weapon["name"], weapon.get("damage"), weapon.get("heat"),
                    weapon.get("minimum_range"), weapon.get("short_range"),
                    weapon.get("medium_range"), weapon.get("long_range"),
                    sheet.get("source_title"), weapon.get("verification_status", "unverified"),
                )
                if sheet["record_sheet_status"] == "suggested":
                    db.execute(
                        """INSERT OR IGNORE INTO weapons
                           (weapon_id, name, damage, heat, minimum_range, short_range,
                            medium_range, long_range, source_title, verification_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        weapon_values,
                    )
                else:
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
                        weapon_values,
                    )
                db.execute(
                    """INSERT INTO unit_weapons (unit_id, weapon_id, location, quantity, notes)
                       VALUES (?, ?, ?, ?, ?)""",
                    (unit_id, weapon_id, weapon["location"], weapon.get("quantity", 1),
                     weapon.get("notes")),
                )
            detail_fields = {
                key: sheet[key] for key in (
                    "engine", "engine_type", "movement", "heat", "maximum_heat",
                    "heat_dissipation", "single_heat_sinks", "armor_type",
                    "internal_structure_type", "physical_attacks",
                    "record_sheet_data_note",
                ) if key in sheet
            }
            db.execute(
                """INSERT INTO unit_record_sheet_details (unit_id, details_json)
                   VALUES (?, ?)
                   ON CONFLICT(unit_id) DO UPDATE SET details_json=excluded.details_json""",
                (unit_id, json.dumps(detail_fields)),
            )
            legacy_status = (
                "partial" if sheet["record_sheet_status"] == "suggested"
                else sheet["record_sheet_status"]
            )
            db.execute(
                """UPDATE units SET record_sheet_status = ?, source_title = ?,
                   source_reference = ?, verification_notes = ? WHERE unit_id = ?""",
                (legacy_status, sheet.get("source_title"),
                 sheet.get("source_reference"), sheet.get("verification_notes"), unit_id),
            )
            db.execute(
                """INSERT INTO record_sheet_quality
                   (unit_id, status, source_title, source_reference, verification_notes)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(unit_id) DO UPDATE SET
                     status = excluded.status, source_title = excluded.source_title,
                     source_reference = excluded.source_reference,
                     verification_notes = excluded.verification_notes""",
                (unit_id, sheet["record_sheet_status"], sheet["source_title"],
                 sheet["source_reference"], sheet.get("verification_notes")),
            )
