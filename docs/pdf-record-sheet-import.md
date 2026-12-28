# PDF record-sheet import

The Database menu provides **Import Record Sheet PDF…**. This workflow extracts selectable PDF text as a reference, creates an editable JSON template for an exact existing catalogue unit, and offers validation/preview before import.

## Workflow

1. Select a Classic BattleTech record-sheet PDF.
2. Select the exact existing catalogue chassis/variant.
3. Review the extracted PDF text. If the PDF is scanned or text extraction returns nothing, transcribe the sheet manually into the JSON editor.
4. Complete or correct the JSON. The template reuses any currently stored locations, critical slots, weapons, and technical details as a starting point.
5. Select **Validate & Preview**. The importer checks JSON structure and the existing record-sheet validation rules, confirms the unit ID exists, and summarizes locations, weapons, and critical slots.
6. Compare every value with the visible PDF and check the source-verification box.
7. Select **Import Verified JSON** to write the reviewed record sheet to the existing catalogue entry.

## Important limitations and safeguards

- PDF extraction uses pypdf and extracts selectable text only. It is not OCR and does not reliably interpret arbitrary record-sheet tables, diagrams, or critical-slot grids. Scanned PDFs need manual transcription or a future OCR workflow.
- Extracted text is never automatically converted into authoritative game statistics. The JSON editor is the structured transcription step; users must compare it against the PDF before import.
- The default template status is partial. Change it to verified only when the exact official record sheet has been checked. Suggested data remains subject to existing validation and cannot be treated as official.
- The verification checkbox is an explicit user confirmation, not an automated source authenticity check.
- The unit ID must already exist in the catalogue. This PDF importer cannot create a unit, add a variant, or expand the frozen 39-entry catalogue.
- Import changes only the selected catalogue record sheet. It does not overwrite battle saves or current damage state. Reselect the unit in an active battle to snapshot the updated record sheet.
- The original PDF is not modified. Keep it as the source document; the JSON remains a separate editable data artifact.
