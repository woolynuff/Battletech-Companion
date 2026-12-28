# Catalogue Record-Sheet Coverage

The catalogue remains frozen at 39 entries. This document tracks record-sheet coverage without authorizing new chassis or variants.

## Current coverage

The bundled `storage/suggested_record_sheets.json` contains one entry for every one of the 39 catalogue IDs.

| Status | Count | Meaning |
|---|---:|---|
| Verified | 1 | Complete official record-sheet transcription, including critical slots |
| Partial | 38 | Official Master Unit List / Catalyst record sheet used; specifications, weapons, armor, internal structure, movement, engine, heat and physical attacks transcribed; critical-slot grids still need transcription |

All 39 catalogue entries now have sourced base data. The 38 Partial entries are intentionally not promoted to Verified until their critical-slot tables have been entered and checked.

## Important limitations

- A Partial entry is not a complete record sheet. Critical-hit resolution may lack the correct location-specific critical-slot layout until those grids are transcribed.
- Empty critical slots on the official sheets must be represented as `Roll Again`, not left blank or made into destroyable equipment.
- Pilot name, gunnery, and piloting values are intentionally not treated as mech specifications.
- The official Master Unit List PDFs are Classic BattleMech record sheets. Alpha Strike PV/cards are not used as substitutes for Classic BV, weapons, armor, structure, or criticals.
- Do not add catalogue entries or variants while completing this data.

## Next data-completion work

1. Transcribe and verify critical-slot grids for the 38 Partial official sheets, preserving every empty critical slot as `Roll Again`.
2. Validate each completed entry against its source PDF and the catalogue import validator before promoting it to Verified.

The catalogue import test verifies that older Suggested entries are upgraded to official Partial sheets and that repeated launches do not re-import already sourced sheets.
