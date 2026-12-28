# Catalogue Record-Sheet Coverage

The catalogue remains frozen at 39 entries. No chassis or variants were added.

## Current coverage

The bundled `storage/suggested_record_sheets.json` contains one complete official Classic record sheet for every catalogue ID.

| Status | Count | Meaning |
|---|---:|---|
| Verified | 39 | Official Catalyst Game Labs / Master Unit List record sheet transcribed, including all critical-slot tables |

Each entry includes mech specifications, movement, engine, heat, armor, internal structure, weapons, physical attacks, and all critical slots. Empty critical slots are stored explicitly as `Roll Again`.

## Source and rules policy

- These are Classic BattleMech record sheets, not Alpha Strike cards.
- Official PDFs are the authority for mech-specific values and critical-slot placement.
- Pilot identity, gunnery, and piloting skills remain player/battle data, not mech catalogue data.
- Rear armor locations do not have critical-slot tables; critical tables are attached to the eight normal hit locations.
- The catalogue importer upgrades older Partial and Suggested local records to the complete bundled official sheets. It does not overwrite an already Verified sheet, and repeated startup imports are idempotent.

## Validation still required

The data has been structurally checked for complete slot counts and explicit Roll Again entries. CI run 200 passed on both Windows and Ubuntu: 62 tests passed on each platform and Ruff checks passed. A manual visual spot-check in the desktop application remains before calling the catalogue release-validated.
