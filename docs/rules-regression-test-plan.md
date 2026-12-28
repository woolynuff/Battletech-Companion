# Rules and Battle-State Regression Test Plan

This plan separates arithmetic regression coverage from official-rules verification. A passing unit test proves code behavior against its test, not that the expected value is an official ruling.

## Test layers
1. Unit tests — deterministic calculations and validation behavior; run on every pull request.
2. Official reference cases — expected outputs transcribed from an identified Catalyst publication, including ruleset, page/section, printing, and source locator.
3. Integration tests — complete damage/critical/battle-save sequences across modules.
4. Manual tabletop acceptance — verify the UI while resolving an actual tabletop turn.

## Current coverage and remaining work

| Area | Existing automated coverage | Additional cases required | Official verification status |
|---|---|---|---|
| GATOR | Movement, target movement bands, jump bonus, range brackets, minimum-range arithmetic, out-of-range validation, modifier sum, 2D6 probabilities | Blocked LOS, immobile target, range boundaries, invalid ranges, each supported rules profile | Provisional; AGoAC reference-card baseline needs full profile cross-check |
| PSR | 20+ damage trigger, one trigger per phase, cumulative modifiers, physical dice input, invalid dice, automatic fall, finalized-phase guard | Below-threshold 19 damage, exact 20 boundary, multiple damage increments, multiple phase-end rolls | Provisional; cross-check trigger/modifiers against each selected profile |
| Damage | Armor/internal adjustment, clamping, critical toggles, history, reset, save/load integration | No-op changes, invalid pools/locations/slots, history idempotency, destroyed-location behavior, transfer/overflow edge cases | Data mechanics tests do not replace Total Warfare / BattleMech Manual rules validation |
| Critical hits | Slot state tracking, Roll Again display/import handling, history, save/load persistence | Multi-slot hits, special critical effects, engine/gyro/cockpit consequences, ammunition explosion resolution | Special effects require source-backed rules before automatic resolution |
| Battle persistence | Ruleset snapshot, four-slot validation, damage and critical persistence | Corrupt/truncated files, unknown future versions, catalogue changes after battle starts, repeated save/load | Format behavior tested; ruleset behavior requires separate reference checks |
| BV2 | Official source validation, parser identity check, history snapshots, metadata protection | Current live-page fixtures, failed-page report, duplicate checks, all-catalogue validation report | MUL 2.0 is base BV2 source; skill-adjusted BV deferred |

## Required format for an official reference case

Every authoritative rule case must record:
- Stable test-case ID.
- Ruleset ID (agoac, total_warfare, battlemech_manual, or core_2026).
- Catalyst publication title and printing/errata revision.
- Page, table, or named section.
- Source URL or local source-document identifier.
- Input state, expected result, and a short explanation.

Do not copy one expected result across rulesets unless the source confirms the rule is unchanged. Do not label an arithmetic fixture as an official reference case.

## CI completion gates
- All unit and integration tests pass on Windows and Ubuntu.
- Lint passes.
- No provisional rule is presented as an authoritative automatic result.
- Each newly enabled automatic rule has at least one official reference case and boundary tests.
- Unresolved interpretations remain marked blocked, not silently assumed.

## Next additions
1. Finish live MUL 2.0 validation for the 39 bundled catalogue entries.
2. Add a reference-case ledger as official source cases are verified.
3. Expand damage/critical integration scenarios before automatic special-critical effects.
4. Add per-ruleset acceptance scenarios before changing provisional GATOR or PSR rules.