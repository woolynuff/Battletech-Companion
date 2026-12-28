# BattleTech Companion

A lightweight desktop companion for **Classic BattleTech** tabletop play, designed to keep attention on rolling dice and moving miniatures instead of searching across multiple references.

## Project direction

- Windows is the primary release; Linux is supported as a secondary platform.
- Desktop application built with PySide6.
- Official **Classic BattleTech** rules only. Alpha Strike rules and statistics are never substitutes.
- Four active BattleMech slots per lance.
- GATOR weapon attack calculations and per-mech Piloting Skill Roll (PSR) tracking.
- Mech-specific armor, internal structure, and critical-hit tracking.
- Comprehensive official unit catalogue, with record-sheet completeness and verification clearly identified.
- Local SQLite catalogue/rules data and local battle saves. Internet access is not required during play.
- Application code, rules, catalogue data, and battle saves are kept separate so data updates do not require rebuilding the desktop application.

## Repository layout

- `src/` — desktop application and domain modules
- `data/` — versioned seed data and schemas (no user battle saves)
- `docs/` — architecture, rules policy, and development notes
- `tests/` — automated tests
- `.github/workflows/` — automated validation and platform builds
- `packaging/` — Windows and Linux packaging configuration

The SQLite database and battle saves are stored in the user's local application-data directory, not in this repository.

## Downloads

Windows builds are published on the repository's [GitHub Releases page](https://github.com/woolynuff/Battletech-Companion/releases). Each release provides the main **BattleTech Companion Windows ZIP**. When a redistributable image pack is available, it is published as a separate, optional **Mech Images Pack ZIP** attached to the same release.

To install optional images, download the image pack and use **Settings → Install Mech Images Pack…** in the application. The app stores the images locally and never downloads mech artwork while running. The Art / Sketch setting applies to all four lance tabs. The application works normally without the optional pack.

Image packs use a versioned `manifest.json` and image files named by the existing catalogue unit IDs. Only images cleared for redistribution should be added to `assets/mech_images/`; the release workflow omits the optional image-pack download when the manifest contains no images.

## Rules and data integrity

See [the official rules policy](docs/official-rules-policy.md). Unverified rules or mech data must be marked as unverified and must not silently feed authoritative calculations.

## Development status

The repository is the master source for the modular v4 rebuild. Early milestones establish the application shell, data schemas, test infrastructure, and packaging pipeline before verified game data is added.
