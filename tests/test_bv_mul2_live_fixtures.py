"""Captured current MUL 2.0 page-shape regression fixtures.

Expected values were checked against Catalyst MUL 2.0 pages on 2026-12-28.
"""
from battletech_companion.storage.bv import parse_mul2_bv


def test_current_mul2_atlas_page_shape_extracts_base_bv_not_alpha_strike_pv():
    html = """<html><head><title>Atlas AS7-D · BattleTech</title></head>
    <body><h2>Details</h2><p>Type BattleMech · Standard BattleMech
    Tonnage 100 t Intro Year 2755 (Star League) Tech Base Inner Sphere
    BV 1,897 PV 52 Role Juggernaut</p><h2>Alpha Strike Stats</h2>
    <p>PV 52 Size 4</p></body></html>"""
    title, value = parse_mul2_bv(html, "Atlas AS7-D")
    assert title == "Atlas AS7-D · BattleTech"
    assert value == 1897


def test_current_mul2_locust_page_shape_extracts_bv():
    html = """<html><head><title>Locust LCT-1V · BattleTech</title></head>
    <body><h2>Details</h2><p>Type BattleMech · Standard BattleMech
    Tonnage 20 t Intro Year 2499 (Age of War) Tech Base Inner Sphere
    BV 432 PV 18 Role Scout</p><h2>Alpha Strike Stats</h2>
    <p>PV 18 Size 1</p></body></html>"""
    title, value = parse_mul2_bv(html, "Locust LCT-1V")
    assert title == "Locust LCT-1V · BattleTech"
    assert value == 432


def test_mul2_parser_rejects_missing_details_bv():
    html = """<html><head><title>Atlas AS7-D · BattleTech</title></head>
    <body><h2>Details</h2><p>Type BattleMech Tonnage 100 t PV 52</p>
    </body></html>"""
    import pytest
    with pytest.raises(ValueError, match="no published BV"):
        parse_mul2_bv(html, "Atlas AS7-D")
