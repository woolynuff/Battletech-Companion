# Record-sheet-first unit data model

## Authority and responsibilities

The BattleTech Companion must use official Classic BattleTech sources without recreating unit data from memory.

- **Official Catalyst / Master Unit List record sheet:** primary source for the exact unit configuration and its printed reference information.
- **Official MUL unit detail page:** primary source for catalogue identity and metadata such as chassis, variant, tonnage, Battle Value (BV), tech base, and introduction year.
- **Designated official rules profile:** authority for how attacks, damage, critical hits, heat, shutdown, ammunition explosions, and other game effects are resolved. The project currently designates Total Warfare and applicable official errata as the standard rules authority. A record sheet does not override that rules authority.
- **Suggested record sheet:** only when an official sheet cannot be obtained. Cross-reference multiple independent secondary sources, record agreement and disagreements, cite every source, and mark the result Suggested. Suggested data is not official and must not drive authoritative automatic calculations.

## Record-sheet fields to capture

The data importer and catalogue should be able to preserve the following fields when printed on the official sheet:

### Unit identity and construction
- Chassis and exact variant
- Unit type, tonnage, BV, tech base, rules level, introduction year
- Engine type and rating
- Walk, run, and jump movement points
- Internal structure type and per-location points
- Armor type and per-location front/rear armor points
- Heat sink type, count, and heat dissipation
- Maximum heat / dissipation values printed on the sheet

### Weapons and equipment
- Exact equipment name, quantity, and mounted location
- Heat, damage, minimum range, and short/medium/long ranges
- Ammunition type, location, and quantity
- Rear-facing weapons and other mounting notes
- Physical attack reference values where printed

### Critical-hit data
- Every critical slot, by location and slot number
- Equipment/component occupying each slot
- Empty slots and roll-again entries
- Critical-hit table grouping or special notes exactly as represented on the sheet
- Component identity needed to apply verified rules consequences (engine, gyro, actuators, sensors, life support, cockpit, ammunition, weapons, heat sinks)

### Heat data
- Heat scale and overflow
- Heat sink count/type and dissipation
- Weapon heat generation
- Printed heat-effect reference table
- Current heat, heat generated, heat dissipated, and heat carried into the next turn belong to the active battle state, not the immutable base record.

## Runtime behavior

1. The base catalogue stores immutable, source-attributed unit data.
2. Each active battle snapshots the chosen unit's exact variant and record-sheet revision.
3. Armor, internal structure, critical damage, ammunition state, and heat are tracked separately per active mech in the battle save.
4. Critical-hit resolution uses the selected mech's actual critical table and slot map. It must not use a generic slot layout.
5. Heat calculations use the selected mech's heat sinks and mounted weapon heat values, while the effects and timing are implemented from the selected verified rules profile.
6. A catalogue refresh must not rewrite an existing battle's snapshot or current damage/heat state.
7. Missing or conflicting fields remain null/unknown. Do not infer values merely to make a sheet look complete.

## Verification states

- **Official:** transcribed or imported from the exact official Classic record sheet; source title and exact sheet/page URL recorded.
- **Partial:** an official sheet is available but only some fields have been transcribed or verified.
- **Suggested:** common values supported by multiple independent secondary sources; each source is recorded and disagreements are described.
- **Unverified / unavailable:** no adequate data source yet.

Only Official/Partial values that have been checked against the designated rules/data requirements may feed authoritative automatic calculations. Suggested values may be shown as provisional references but must remain excluded from authoritative calculations.

## Implementation order

1. Preserve the current 39-entry catalogue; do not add variants or mechs without the user's approval.
2. Retain the official MUL metadata already populated for all 39 entries (tonnage, BV, tech base, introduction year).
3. Extend the record-sheet import model for engine/movement, armor and internal structure types, heat sinks/dissipation, ammo, and full critical tables.
4. Import official MUL record sheets first wherever the official sheet is available.
5. For missing official sheets, build suggested sheets only after multi-source comparison and mark every unsupported/conflicting field.
6. Add battle-owned critical-hit state and heat tracking after the record-sheet data model can supply the correct per-variant information.
7. Verify the generic critical-hit and heat procedures against the project's designated official rules profile before enabling automatic outcomes.

## Source references

- Catalyst Game Labs Master Unit List: https://masterunitlist.battletech.com/
- Example official MUL unit page and linked Classic record sheet: https://masterunitlist.battletech.com/units/atlas-as7-d
- Official record-sheet product catalogue: https://store.catalystgamelabs.com/collections/battletech-record-sheets
