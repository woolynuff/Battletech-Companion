# GATOR and PSR Engine Milestone

## GATOR

GATOR is calculated independently for each weapon attack:

`Gunnery + Attacker Movement + Target Movement + Other Modifiers + Range`

Implemented:
- Gunnery base target number.
- Attacker movement baseline: stationary 0, walking +1, running +2, jumping +3, prone +2.
- Target movement baseline: 0–2 (0), 3–4 (+1), 5–6 (+2), 7–9 (+3), 10–17 (+4), 18–24 (+5), 25+ (+6); jumping adds +1.
- Range brackets: short 0, medium +2, long +4.
- Minimum range is a separate modifier component.
- Additional modifiers can be entered with a label and source.
- Blocked line of sight and targets beyond long range prevent a target number from being returned.

**Important authority status:** the baseline table is taken from Catalyst's official *A Game of Armored Combat* Reference Card (7th printing). It has not yet been cross-checked against the project's designated *Total Warfare* rules profile and errata. The engine therefore deliberately reports `all_modifiers_verified = false` even when the individual entered values have sources. It must not yet be treated as an authoritative in-game calculator.

## PSR

Implemented:
- Per-phase PSR event tracking.
- The 20+ damage trigger is represented as one damage-related PSR per phase at +1.
- Independent PSR triggers can be added separately.
- At phase finalization, all phase-end PSRs receive the full cumulative modifier from every applicable event in that phase.
- Automatic-fall events can be recorded.
- Players roll physical 2D6 and enter the result; the engine evaluates success/failure.

**Important authority status:** the damage trigger baseline is taken from Catalyst's official *A Game of Armored Combat* rulebook. It has not yet been cross-checked against the project's designated *Total Warfare* rules profile and errata. Other PSR triggers are intentionally entered as events rather than inferred automatically. Terrain, actuator/gyro, charge/push/kick, standing, displacement, and other event tables must be verified before being automated.

## Rulebook selection

The project's existing rule-authority decision remains *Total Warfare* as the primary standard-combat rules source. Catalyst has also released a new official *BattleTech Core Rulebook* in 2026. The project should not silently switch rule profiles; any change to the selected authority must be explicit and reflected in the versioned rules data.

## Source references

- Catalyst official *A Game of Armored Combat* rulebook, PSR discussion: https://battletech.com/wp-content/uploads/2025/07/BattleTech-A-Game-of-Armored-Combat-Rulebook-1st-SLDF-Print.pdf
- Catalyst official *A Game of Armored Combat* Reference Card, 7th printing: https://battletech.com/wp-content/uploads/2025/03/AGOAC-Reference-Card-7th-printing.pdf
- Catalyst official *Total Warfare*: https://store.catalystgamelabs.com/products/battletech-total-warfare-pdf
- Catalyst official *BattleTech Core Rulebook*: https://store.catalystgamelabs.com/products/battletech-core-rulebook
