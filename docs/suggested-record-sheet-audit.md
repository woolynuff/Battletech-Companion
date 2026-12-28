# Suggested record-sheet audit

This document records the basis and limits of the bundled suggested sheets. These
are **secondary-source suggestions**, not official Catalyst record sheets.

## Source method

For each suggested variant, the bundled file cross-references:

1. The matching BattleMech data file in [MegaMek mm-data](https://github.com/MegaMek/mm-data).
2. The matching canonical unit distribution or technical readout in Mordel.Net.

The common points are the chassis/model identity, tonnage, equipment, weapon locations,
and critical-slot layout. Internal structure values are derived from the standard
Inner Sphere BattleMech internal-structure table for the published tonnage. No
Alpha Strike PV or Alpha Strike damage values are imported.

## Bundled suggestions

| Variant | Cross-reference | Confidence notes |
|---|---|---|
| Locust LCT-1E | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/Locust%20LCT-1E.mtf) · [Mordel distribution](https://www.mordel.net/tro.php?a=vt&id=30&ut=bm) | Weapon placement and critical slots agree. Per-location armor is omitted because the second source does not confirm the location-by-location values. |
| JagerMech JM6-S | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/JagerMech%20JM6-S.mtf) · [Mordel technical readout](https://www.mordel.net/tro.php?a=vt&id=104&ut=bm) | Armor, internal structure, equipment and critical layout agree across both references. |
| Marauder MAD-3M | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/Marauder%20MAD-3M.mtf) · [Mordel technical readout](https://www.mordel.net/tro.php?a=vt&id=78&ut=bm) | Armor, internal structure, equipment and critical layout agree across both references. |
| Zeus ZEU-6S | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/Zeus%20ZEU-6S.mtf) · [Mordel distribution](https://www.mordel.net/tro.php?a=vtbm&id=55) | Weapon placement and critical slots agree. Per-location armor is omitted because the second source does not confirm the location-by-location values. |
| Thunderbolt TDR-5SE | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/Thunderbolt%20TDR-5SE.mtf) · [Mordel distribution](https://mordel.net/tro.php?a=vtbm&id=106) | Weapon placement and critical slots agree. Per-location armor is omitted because the second source does not confirm the location-by-location values. |
| Rifleman RFL-3C | [MegaMek MTF](https://github.com/MegaMek/mm-data/blob/main/data/mekfiles/meks/3039u/Rifleman%20RFL-3C.mtf) · [Mordel distribution](https://mordel.net/tro.php?a=vt&id=122&ut=bm) | Weapon placement and critical slots agree. Per-location armor is omitted because the second source does not confirm the location-by-location values. |

## Held back / pending

- **Griffin GRF-1S** remains unverified. The available secondary result was not a clean
  canonical match for this exact variant, so no suggested sheet was added.
- The other 32 catalogue entries have official MUL unit metadata, but their Classic
  record-sheet values have not yet been transcribed into the local catalogue.
- An official MUL record-sheet link is not the same as a sheet having been transcribed,
  checked, and imported. These entries remain unverified until that work is completed.

## How the application treats suggestions

- Suggested sheets are visibly labelled **Suggested** in the mech damage panel.
- Suggested fields cannot be marked verified or partial during import.
- The damage panel can display and track the provisional values, but the warning remains
  visible and these values are not a source of authoritative rules calculations.
- Bundled suggestions are installed only when the local unit has no sourced record sheet.
  Existing verified or partial sheets are never overwritten.
- Application metadata refreshes do not alter battle saves.
