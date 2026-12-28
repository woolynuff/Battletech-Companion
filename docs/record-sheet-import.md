# Record-sheet JSON import format

The Database menu includes **Import Record Sheet JSON…**. This imports one
record sheet for a unit already present in the local catalogue. It does not add
or expand the mech catalogue. The application also refreshes official MUL unit
metadata and installs bundled suggested sheets only when a unit has no existing
sourced sheet. Existing verified/partial sheets and battle saves are preserved.

Official and partial sheets should be transcribed from an official Classic BattleTech
record sheet. Suggested sheets may be assembled from multiple independent secondary
references when an official sheet cannot be obtained. The application does not
automatically verify source documents; suggested data remains provisional. The status must be `verified` or
`partial`, and both source fields are required. Catalogue metadata imports cannot
mark a record sheet verified; only this sourced record-sheet import can do so.

Example structure (replace every example value with data from the actual sheet):

```json
{
  "unit_id": "exact-existing-catalogue-unit-id",
  "record_sheet_status": "partial",
  "source_title": "Official record-sheet product or publication title",
  "source_reference": "Exact URL, publication, and page/sheet reference",
  "verification_notes": "Describe which values were checked and what remains incomplete.",
  "locations": [
    {
      "location_code": "CT",
      "location_name": "Center Torso",
      "armor_max": null,
      "internal_max": null,
      "critical_slots": [
        {
          "slot_number": 1,
          "equipment": "Equipment label exactly as shown",
          "verification_status": "verified",
          "source_reference": "Exact page or sheet reference"
        }
      ]
    }
  ],
  "weapons": [
    {
      "name": "Weapon name exactly as shown",
      "location": "Location name exactly as shown",
      "quantity": 1,
      "damage": "source value",
      "heat": 0,
      "minimum_range": null,
      "short_range": null,
      "medium_range": null,
      "long_range": null,
      "verification_status": "verified"
    }
  ]
}
```

## Important rules

- `unit_id` must exactly match an existing catalogue entry.
- Keep the actual location order from the official record sheet.
- Use `null` or omit a field when a value is unknown; do not estimate it.
- Every location needs a unique code and name. Armor and internal structure
  maxima are separate values.
- Critical slots are listed individually using the actual slot numbers and
  equipment labels. Do not create generic three-slot groups.
- Weapon range and damage fields are optional, but if included they must match
  the source. They are not used by the GATOR engine in this development stage.
- A partial sheet may contain only the fields that have been verified.
- A suggested sheet must be visibly identified as provisional and must never be
  treated as an official rules source. Record disagreements and single-source fields
  in `verification_notes`; omit unsupported values rather than guessing.
- Suggested sheets cannot mark individual weapons or critical slots as verified or
  partial; those field statuses must remain `unverified`.
- A suggested sheet cannot replace an existing verified or partial sheet. The mech
  panel displays its source references as selectable text so they can be copied and checked.
- Importing a sheet updates the local catalogue. It does not rewrite existing
  battle saves. Reselect the unit in an active battle to snapshot the new sheet.
- Current armor, internal structure, and destroyed critical marks belong to the
  battle save, not the base catalogue. Reset restores the imported maxima.
- The example uses null maxima and illustrative labels; it is a format guide,
  not a playable record sheet.
