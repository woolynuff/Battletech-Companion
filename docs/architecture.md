# Architecture

## Goals

1. Keep the application usable offline during tabletop play.
2. Minimize rebuilds by separating application code from catalogue and rules data.
3. Preserve battle saves across application and data updates.
4. Support Windows first and Linux second from one Python/PySide6 codebase.
5. Keep all automatic game calculations grounded in verified official Classic BattleTech rules.

## Components

- **Desktop UI** — PySide6 windows, lance tabs, GATOR, PSR, damage and critical controls.
- **Rules engine** — pure calculation/domain functions with explicit rule references and tests.
- **Catalogue repository** — SQLite access layer for unit identities, variants, record-sheet metadata, weapons, armor, internal structure, and critical slots.
- **Battle service** — active lance state, per-mech state, damage/critical history, and save/load.
- **Update service** — validates and applies signed/versioned data packages without overwriting battle saves.
- **Packaging** — PyInstaller-based Windows and Linux build workflows.

## Local storage

Use the operating system's standard per-user application-data directory:

- SQLite catalogue and rules data live locally.
- Battle saves live in a separate local directory.
- Application updates must not replace either location.
- Database migrations must be versioned, backed up, and reversible where feasible.

The repository must not contain personal battle saves or a user's mutable local database.

## Data separation

- Official base mech records are immutable at runtime.
- Active battle state is stored separately and may be edited during play.
- Resetting a mech restores the baseline values for the selected official record sheet.
- Each active battle records the data/ruleset version used to initialize it.

## Testing

Rules calculations require unit tests against documented official examples or independently verified expected results. UI tests must not be used as a substitute for rules verification. Unknown or incomplete data must fail closed rather than produce authoritative-looking results.


## Ruleset profiles and defaults

- The application supports selectable official Classic rules profiles: *2026 Core Rulebook*, *Total Warfare*, *BattleMech Manual*, and *A Game of Armored Combat*.
- The user-configured default is **2026 Core Rulebook** for newly created battles.
- The default is a preference only: a new battle copies the selected profile into its own saved battle metadata.
- Changing the preference later affects future battles only; it must not rewrite existing battle rulesets.
- A battle uses exactly one rules profile at a time. Rules data and modifiers must not be mixed across profiles.
- Each profile has its own verification status and source provenance. Unverified rules stay disabled for authoritative automatic calculations.

## Battle creation and save format

- Creating a battle snapshots the current `battle/default_ruleset` preference into the battle's `ruleset.id` and display name.
- The snapshot is battle-owned metadata. Changing the application preference does not mutate an open or previously saved battle.
- Battle files use the `.btbattle` extension and a versioned JSON envelope. JSON is used so saves are portable and inspectable.
- The envelope includes a stable battle ID, format version, timestamps, ruleset identity, four active mech slots, and a metadata object for future battle state.
- Save writes use a temporary file followed by an atomic replace. Opening validates the format version, four-slot limit, and supported ruleset identity before replacing the active battle.
- Save files are user data and live wherever the user chooses; they are not stored in the Git repository or the catalogue database.
- The current UI connects New, Save, Save As, and Open. Mech selection and in-battle GATOR/PSR/damage state are future additions to the same save envelope.

## Catalogue-backed active lance

- The local SQLite catalogue is initialized in the operating system's per-user application-data directory, separately from battle saves.
- Four active lance slots select units by stable catalogue `unit_id`. The battle save also stores a small chassis/variant/tonnage/BV/record-sheet-status snapshot so the lance remains identifiable if catalogue records are later updated or unavailable.
- Opening a battle restores all four slot identities from the save; it does not silently substitute a different variant.
- The catalogue browser supports searching chassis, variant, and unit ID. Catalogue metadata can be imported from a JSON array through Database → Import Catalogue JSON.
- Import records require `unit_id`, `chassis`, and `variant`. Optional fields include `unit_type`, `tonnage`, `battle_value`, `tech_base`, `introduction_year`, `record_sheet_status`, `source_title`, `source_reference`, and `verification_notes`.
- Example record:
  ```json
  [{
    "unit_id": "atlas-as7d",
    "chassis": "Atlas",
    "variant": "AS7-D",
    "unit_type": "BattleMech",
    "tonnage": 100,
    "battle_value": 1890,
    "tech_base": "Inner Sphere",
    "record_sheet_status": "verified",
    "source_title": "Official record sheet",
    "source_reference": "Publisher/source locator"
  }]
  ```
- This importer currently handles unit identity and catalogue metadata only. It does not claim to import or verify weapons, armor, internal structure, critical slots, or record-sheet configurations. Those remain separate verified-data work.
- The repository currently contains the schema and import workflow, not a populated comprehensive official unit dataset. The picker will be empty until catalogue metadata is imported.



## Official BV2 data and updates

- The current authoritative online BV source is Catalyst Game Labs' Master Unit List 2.0 at
  `https://masterunitlist.battletech.com`. The retired MUL 1.0 host and its QuickList endpoint
  are not used.
- `units.battle_value` is the cached current base BV2 for the exact unit variant. The base
  value assumes Gunnery 4 / Piloting 5; Alpha Strike Point Values are never imported as BV.
- `unit_bv_history` stores each successful official check with its exact unit-page URL, source
  version, and UTC retrieval timestamp. A later BV change does not erase prior values.
- Database → Check Official BV2 Updates fetches the current official MUL 2.0 detail page for
  each catalogue variant. The updater requires an exact page-title match and a BV field in the
  Details section. Failed or ambiguous pages are left unchanged.
- The updater presents changes for confirmation before applying them. It does not run silently
  at startup and does not modify record sheets or battle-save files.
- The official site provides a force builder that calculates skill-adjusted BV. Local
  skill-adjusted BV calculations remain disabled until the applicable current Core Rulebook
  multiplier table is verified and implemented as a separately sourced rules dataset.
