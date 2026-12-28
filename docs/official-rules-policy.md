# Official Classic BattleTech Rules and Data Policy

## Authority

BattleTech Companion uses official **Classic BattleTech** rules as its sole rules authority.

- Standard tabletop combat: *Total Warfare* and applicable official errata.
- Construction and equipment definitions: *TechManual* and applicable official technical references.
- Mech statistics and critical-slot layouts: official Classic BattleTech record sheets and applicable official record-sheet errata.
- Unit identity, variant relationships, tonnage, technology base, and availability metadata: Catalyst Game Labs' official Master Unit List (MUL), cross-checked against Classic record sheets where relevant.

## Prohibited substitutions

- Alpha Strike rules, cards, PV, or simplified statistics must never be substituted for Classic BattleTech data.
- Unofficial, homebrew, or community interpretations must not be treated as authoritative rules.
- Missing values must not be guessed or silently inferred.

## Verification states

Every rules or unit-data item used by the application must carry a verification state:

- **Verified** — checked against an identified official source.
- **Partial** — some fields are verified, but required fields are missing.
- **Unverified** — source or interpretation has not been confirmed.
- **Unavailable** — no suitable official Classic record-sheet data is available.

Only verified data may drive authoritative automatic calculations. Partial data may be displayed with clear warnings, but must not enable calculations that depend on missing fields.

## Provenance

Store source title, publisher, publication/printing where known, page or record-sheet identifier, URL where legitimately available, and verification notes with each rule/data entry.

Copyrighted record sheets should be linked or referenced rather than republished in this repository unless redistribution is expressly permitted.

## Rules changes

When an official erratum or new official publication changes a rule, record the source and effective scope. Do not silently change existing saved battles; preserve the rules/data version used by each battle where practical.


## Selectable official rules profiles

The application offers separate profiles for:

- *2026 Core Rulebook* — default for new battles.
- *Total Warfare*.
- *BattleMech Manual*.
- *A Game of Armored Combat*.

The profile selection is explicit per battle. The user preference controls only the initial selection for a newly created battle; saved battles retain the profile with which they were created. Profile availability in the interface does not imply that every rule in that profile has been verified or implemented. Each rule must be verified against the selected profile and its applicable official errata before it can drive authoritative calculations. Rules from different profiles must never be combined in one battle.
