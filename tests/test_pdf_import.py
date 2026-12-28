import json

import pytest

from battletech_companion.pdf_import import (
    build_record_sheet_template,
    extract_pdf_text,
    parse_record_sheet_json,
)


def sample_unit():
    return {
        "unit_id": "atlas-as7-d",
        "locations": [{
            "location_code": "HD",
            "location_name": "Head",
            "armor_max": 9,
            "internal_max": 3,
            "critical_slots": [{"slot_number": 1, "equipment": "Cockpit"}],
        }],
        "weapons": [{
            "name": "Medium Laser",
            "location": "Left Arm",
            "quantity": 1,
            "verification_status": "verified",
        }],
        "record_sheet_details": {"movement": {"walking": 3, "running": 5, "jumping": 0}},
    }


def test_template_is_bound_to_existing_catalogue_unit_and_defaults_partial(tmp_path):
    pdf = tmp_path / "atlas.pdf"
    template = build_record_sheet_template(sample_unit(), pdf, 2)
    assert template["unit_id"] == "atlas-as7-d"
    assert template["record_sheet_status"] == "partial"
    assert template["locations"][0]["critical_slots"][0]["equipment"] == "Cockpit"
    assert template["weapons"][0]["name"] == "Medium Laser"
    assert template["movement"]["walking"] == 3
    assert "atlas.pdf" in template["source_reference"]


def test_json_parser_accepts_object_and_rejects_array():
    assert parse_record_sheet_json('{"unit_id":"atlas-as7-d"}')["unit_id"] == "atlas-as7-d"
    with pytest.raises(ValueError, match="one object"):
        parse_record_sheet_json("[]")
    with pytest.raises(ValueError, match="line 1"):
        parse_record_sheet_json("{broken}")


def test_pdf_extraction_rejects_non_pdf(tmp_path):
    file_path = tmp_path / "not-a-pdf.txt"
    file_path.write_text("not pdf", encoding="utf-8")
    with pytest.raises(ValueError, match="Choose a PDF"):
        extract_pdf_text(file_path)
