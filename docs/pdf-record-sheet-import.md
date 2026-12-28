# PDF record-sheet import

The Database menu provides **Import Record Sheet PDF…**. The importer is a guided, table-based transcription and review workflow for an exact variant already present in the local catalogue.

## Player workflow

1. Choose the Classic BattleTech record-sheet PDF.
2. Select the exact chassis and variant from the existing catalogue.
3. Use **Open Original PDF** to view the source sheet while entering values.
4. Review the **Armor & Structure**, **Weapons & Equipment**, and **Critical Slots** tabs. Existing catalogue values are only a starting point; check each one against the selected PDF. Add or remove rows as needed.
5. Use **PDF Text Reference** for selectable text extracted from the PDF. It is a reading aid, not an automatically interpreted record sheet.
6. Enter the source title/reference and choose **Partial** unless every field has been checked against the exact official sheet. Use **Verified** only after that comparison.
7. Select **Review Record Sheet**. Correct any validation errors and review the counts and missing armor/internal values.
8. Compare the tables with the PDF and check the confirmation box. Any later edit invalidates the review and requires reviewing again.
9. Select **Confirm & Import**. The reviewed sheet replaces the record-sheet data for that existing catalogue variant only.

## Limitations and safeguards

- PDF extraction uses pypdf to read selectable text. It is not OCR and does not reliably interpret arbitrary record-sheet tables, diagrams, armor pips, or critical-slot grids. Scanned PDFs require manual transcription.
- The importer never claims that extracted text has been recognized as authoritative game data. Users must compare the values against the visible original PDF.
- The guided tables cover locations, armor/internal maximums, weapon/equipment entries, and critical slots. Existing technical specification details are retained from the template; this importer does not automatically derive missing technical specifications from the PDF.
- Empty critical slots should be entered as **Roll Again**, matching the record-sheet display rule.
- The confirmation checkbox records the user's review; it is not an automated authenticity check.
- The unit must already exist in the frozen 39-entry catalogue. The importer cannot create a mech, add a variant, or expand the catalogue.
- Only the selected catalogue record sheet is updated. Existing battle saves and current damage state are not overwritten. Reselect the unit in an active battle to refresh its saved sheet snapshot.
- The original PDF is never modified.
