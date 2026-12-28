# GATOR and PSR Engine Milestone

## GATOR

GATOR is calculated independently for each weapon attack:

`Gunnery + Attacker Movement + Target Movement + Other Modifiers + Range`

Implemented:
- Gunnery base target number.
- Attacker movement: stationary 0, walking +1, running +2, jumping +3, prone +2.
- Target movement bands: 0–2 (0), 3–4 (+1), 5–6 (+2), 7–9 (+3), 10–17 (+4), 18–24 (+5), 25+ (+6); jumping adds +1.
- Range brackets: short 0, medium +2, long +4.
- Minimum-range calculation is separate from range bracket and represented as its own component.
- Arbitrary additional modifiers can be entered with a label and source.
- A blocked line of sight or a target beyond long range prevents a target number from being returned.

**Source-profile warning:** the movement/range baseline is currently attributed to Catalyst's official *A Game of Armored Combat* Reference Card (7th printing), not yet reconciled against the project's designated *Total Warfare* rules profile or the 2026 *Core Rulebook*. It is therefore an explicitly named baseline profile, not yet the final authoritative project profile. Optional and advanced modifiers are not inferred.

## PSR

Implemented:
- Per-phase PSR event tracking.
- 20+ total damage in one phase triggers one damage-related PSR at +1, regardless of higher damage totals.
- Independent PSR triggers can be added separately.
- Modifiers accumulate within the phase; each subsequent PSR record captures the cumulative target number at that point.
- Automatic-fall events can be recorded.
- The player rolls physical 2D6 and enters the result; the engine evaluates success/failure.

**Scope limitation:** this is an event/roll engine, not yet a complete automatic PSR trigger detector. Terrain, actuator/gyro, charge/push/kick, standing, displacement and other event tables must be added only after the project's selected official rulebook/errata profile has been checked.

## Source references

- Catalyst official *A Game of Armored Combat* rulebook, PSR discussion: https://battletech.com/wp-content/uploads/2025/07/BattleTech-A-Game-of-Armored-Combat-Rulebook-1st-SLDF-Print.pdf
- Catalyst official *A Game of Armored Combat* Reference Card, 7th printing: https://battletech.com/wp-content/uploads/2025/03/AGOAC-Reference-Card-7th-printing.pdf
- Catalyst official *Total Warfare*: https://store.catalystgamelabs.com/products/battletech-total-warfare-pdf
- Catalyst official *BattleTech Core Rulebook*: https://store.catalystgamelabs.com/products/battletech-core-rulebook
