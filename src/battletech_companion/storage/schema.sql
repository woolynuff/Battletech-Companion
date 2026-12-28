-- Local catalogue schema foundation.
-- User battle saves are stored separately and never committed to this repository.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS units (
    unit_id TEXT PRIMARY KEY,
    chassis TEXT NOT NULL,
    variant TEXT NOT NULL,
    unit_type TEXT NOT NULL DEFAULT 'BattleMech',
    tonnage REAL,
    battle_value INTEGER,
    tech_base TEXT,
    introduction_year INTEGER,
    record_sheet_status TEXT NOT NULL DEFAULT 'unavailable'
        CHECK (record_sheet_status IN ('verified', 'partial', 'unverified', 'unavailable')),
    source_title TEXT,
    source_reference TEXT,
    verification_notes TEXT,
    metadata_source_title TEXT,
    metadata_source_reference TEXT,
    UNIQUE (chassis, variant)
);

CREATE TABLE IF NOT EXISTS record_sheet_quality (
    unit_id TEXT PRIMARY KEY REFERENCES units(unit_id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('verified', 'partial', 'suggested')),
    source_title TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    verification_notes TEXT
);

CREATE TABLE IF NOT EXISTS weapons (
    weapon_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    damage TEXT,
    heat INTEGER,
    minimum_range INTEGER,
    short_range INTEGER,
    medium_range INTEGER,
    long_range INTEGER,
    source_title TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'partial', 'unverified'))
);

CREATE TABLE IF NOT EXISTS unit_weapons (
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    weapon_id TEXT NOT NULL REFERENCES weapons(weapon_id),
    location TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    notes TEXT,
    PRIMARY KEY (unit_id, weapon_id, location)
);

CREATE TABLE IF NOT EXISTS unit_locations (
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    location_code TEXT NOT NULL,
    location_name TEXT NOT NULL,
    armor_max INTEGER,
    internal_max INTEGER,
    PRIMARY KEY (unit_id, location_code)
);

CREATE TABLE IF NOT EXISTS critical_slots (
    unit_id TEXT NOT NULL,
    location_code TEXT NOT NULL,
    slot_number INTEGER NOT NULL,
    equipment TEXT,
    source_reference TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'partial', 'unverified')),
    PRIMARY KEY (unit_id, location_code, slot_number),
    FOREIGN KEY (unit_id, location_code)
        REFERENCES unit_locations(unit_id, location_code) ON DELETE CASCADE
);


-- Full sheet-specific fields retained as structured JSON for forward-compatible migrations.
CREATE TABLE IF NOT EXISTS unit_record_sheet_details (
    unit_id TEXT PRIMARY KEY REFERENCES units(unit_id) ON DELETE CASCADE,
    details_json TEXT NOT NULL
);


-- Official Battle Value 2.0 snapshots. Each successful MUL 2.0 check is retained.
CREATE TABLE IF NOT EXISTS unit_bv_history (
    bv_history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    battle_value INTEGER NOT NULL CHECK (battle_value > 0),
    source_title TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    source_version TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    UNIQUE (unit_id, battle_value, retrieved_at)
);
CREATE INDEX IF NOT EXISTS idx_unit_bv_history_latest
    ON unit_bv_history(unit_id, retrieved_at DESC);
