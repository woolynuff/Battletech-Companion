"""Desktop application entry point."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QPlainTextEdit,
    QSpinBox,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from battletech_companion.battle import (
    SUPPORTED_RULESETS,
    load_battle,
    new_battle,
    reset_mech_damage,
    save_battle,
    set_battle_mech,
)
from battletech_companion.damage import adjust_damage, set_critical_destroyed
from battletech_companion.storage.catalogue import Catalogue
from battletech_companion.pdf_import import (
    build_record_sheet_template, extract_pdf_text, parse_record_sheet_json,
)
from battletech_companion.record_sheet import validate_record_sheet
from battletech_companion.rules.gator import (
    AttackerMovement, GatorInput, Modifier, WeaponRanges, calculate_gator,
    two_d6_probability,
)

RULESET_PROFILES = SUPPORTED_RULESETS
DEFAULT_RULESET_ID = "core_2026"
BATTLE_FILTER = "BattleTech Companion saves (*.btbattle *.json)"


class UnitPicker(QDialog):
    """Search and select one unit from the local catalogue."""

    def __init__(self, catalogue: Catalogue, parent=None) -> None:
        super().__init__(parent)
        self.catalogue = catalogue
        self.selected_unit: dict | None = None
        self.setWindowTitle("Select BattleMech from Official Catalogue")
        self.resize(620, 480)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Search chassis, variant, or catalogue ID:"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("e.g. Atlas, AS7-D")
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda _item: self.choose())
        layout.addWidget(self.results)
        self.details = QLabel("Select a catalogue entry to view its data status.")
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        buttons = QHBoxLayout()
        choose = QPushButton("Select Mech")
        choose.clicked.connect(self.choose)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(choose)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        self.results.currentItemChanged.connect(self.show_details)
        self.refresh()

    def refresh(self) -> None:
        self.results.clear()
        for unit in self.catalogue.search_units(self.search.text()):
            label = f"{unit['chassis']} {unit['variant']}  |  {unit.get('tonnage') or '?'} t"
            item = QListWidgetItem(label)
            item.setData(256, unit["unit_id"])
            self.results.addItem(item)

    def show_details(self, current, _previous) -> None:
        if current is None:
            self.details.setText("No catalogue entry selected.")
            return
        unit = self.catalogue.get_unit(current.data(256))
        if unit is None:
            return
        self.details.setText(
            f"ID: {unit['unit_id']}\nType: {unit['unit_type']} | "
            f"Tonnage: {unit.get('tonnage') or 'Unknown'} | "
            f"BV: {unit.get('battle_value') or 'Unknown'}\n"
            f"Record sheet: {unit['record_sheet_status']} | "
            f"Locations: {len(unit['locations'])} | Weapons: {len(unit['weapons'])}\n"
            f"Record-sheet source: {unit.get('source_title') or 'Not recorded'}\n"
            f"Metadata source: {unit.get('metadata_source_title') or 'Not recorded'}\n"
            f"Metadata reference: {unit.get('metadata_source_reference') or 'Not recorded'}"
        )

    def choose(self) -> None:
        current = self.results.currentItem()
        if current is None:
            return
        self.selected_unit = self.catalogue.get_unit(current.data(256))
        if self.selected_unit is not None:
            self.accept()



class GatorDialog(QDialog):
    """Manual GATOR worksheet with a 2d6 probability result."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("GATOR — To-Hit Calculator")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        intro = QLabel(
            "Enter the attacker's and target's values, then calculate the "
            "modified target number and the chance of rolling it on 2d6."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QGridLayout()
        layout.addLayout(form)

        self.gunnery = self._spin(0, 20, 4)
        self.attacker_movement = QComboBox()
        for movement, label in (
            (AttackerMovement.STATIONARY, "Stationary"),
            (AttackerMovement.WALKING, "Walking"),
            (AttackerMovement.RUNNING, "Running"),
            (AttackerMovement.JUMPING, "Jumping"),
            (AttackerMovement.PRONE, "Prone"),
        ):
            self.attacker_movement.addItem(label, movement.value)
        self.target_hexes = self._spin(0, 99, 0)
        self.target_jumped = QCheckBox("Target jumped")
        self.target_immobile = QCheckBox("Target is immobile")
        self.range_hexes = self._spin(1, 999, 3)
        self.short_range = self._spin(1, 999, 3)
        self.medium_range = self._spin(1, 999, 6)
        self.long_range = self._spin(1, 999, 9)
        self.minimum_range = self._spin(0, 999, 0)
        self.other_modifier = self._spin(-99, 99, 0)
        self.line_of_sight = QCheckBox("Line of sight is clear")
        self.line_of_sight.setChecked(True)

        fields = [
            ("Attacker gunnery:", self.gunnery),
            ("Attacker movement:", self.attacker_movement),
            ("Target hexes moved:", self.target_hexes),
            ("Target movement:", self.target_jumped),
            ("Target status:", self.target_immobile),
            ("Range to target (hexes):", self.range_hexes),
            ("Weapon short range:", self.short_range),
            ("Weapon medium range:", self.medium_range),
            ("Weapon long range:", self.long_range),
            ("Weapon minimum range:", self.minimum_range),
            ("Other modifiers (signed total):", self.other_modifier),
            ("Line of sight:", self.line_of_sight),
        ]
        for row, (label, control) in enumerate(fields):
            form.addWidget(QLabel(label), row, 0)
            form.addWidget(control, row, 1)

        self.result = QLabel("To hit: —")
        self.result.setStyleSheet("font-size: 22px; font-weight: bold; padding: 8px;")
        self.breakdown = QLabel("Enter values and select Calculate.")
        self.breakdown.setWordWrap(True)
        layout.addWidget(self.result)
        layout.addWidget(self.breakdown)
        buttons = QHBoxLayout()
        calculate = QPushButton("Calculate")
        calculate.clicked.connect(self.calculate)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(calculate)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    @staticmethod
    def _spin(minimum: int, maximum: int, value: int) -> QSpinBox:
        control = QSpinBox()
        control.setRange(minimum, maximum)
        control.setValue(value)
        return control

    def calculate(self) -> None:
        try:
            movement = AttackerMovement(self.attacker_movement.currentData())
            ranges = WeaponRanges(
                short=self.short_range.value(),
                medium=self.medium_range.value(),
                long=self.long_range.value(),
                minimum=self.minimum_range.value(),
            )
            result = calculate_gator(GatorInput(
                gunnery=self.gunnery.value(),
                attacker_movement=movement,
                target_hexes_moved=self.target_hexes.value(),
                target_jumped=self.target_jumped.isChecked(),
                range_hexes=self.range_hexes.value(),
                weapon_ranges=ranges,
                other_modifiers=(Modifier(
                    "Other modifiers", self.other_modifier.value(),
                    "Manual entry", False,
                ),),
                target_immobile=self.target_immobile.isChecked(),
                line_of_sight_clear=self.line_of_sight.isChecked(),
            ))
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid GATOR input", str(exc))
            return

        if not result.valid or result.target_number is None:
            self.result.setText("To hit: —")
            self.breakdown.setText(result.message)
            return
        chance = two_d6_probability(result.target_number)
        self.result.setText(f"To hit: {chance:.1f}%  (need {result.target_number}+)")
        lines = [f"{item.name}: {item.value:+d}" for item in result.components]
        lines.append(f"Total target number: {result.target_number}+")
        lines.append(
            "Modifier profile is provisional; confirm the applicable AGoAC "
            "rules and situational modifiers before using this as a final ruling."
        )
        self.breakdown.setText("\n".join(lines))


class MechSlot(QWidget):
    """One lance slot with a snapshot-backed record sheet and damage controls."""

    def __init__(self, slot: int, on_choose, on_clear, on_damage, on_location_damage,
                 on_critical, on_reset, on_gator, parent=None) -> None:
        super().__init__(parent)
        self.slot = slot
        self.selected_location_code: str | None = None
        self.on_choose = on_choose
        self.on_clear = on_clear
        self.on_damage = on_damage
        self.on_location_damage = on_location_damage
        self.on_critical = on_critical
        self.on_reset = on_reset
        self.on_gator = on_gator
        layout = QVBoxLayout(self)
        self.title = QLabel(f"Active Lance Slot {slot}")
        self.title.setStyleSheet("font-weight: bold; font-size: 16px;")
        layout.addWidget(self.title)
        self.identity = QLabel("Empty — choose a BattleMech from the catalogue.")
        self.identity.setWordWrap(True)
        layout.addWidget(self.identity)
        buttons = QHBoxLayout()
        choose = QPushButton("Choose BattleMech…")
        choose.clicked.connect(lambda: self.on_choose(self.slot))
        clear = QPushButton("Clear Slot")
        clear.clicked.connect(lambda: self.on_clear(self.slot))
        buttons.addWidget(choose)
        buttons.addWidget(clear)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.sheet_content = QWidget()
        self.sheet_layout = QVBoxLayout(self.sheet_content)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.sheet_content)
        layout.addWidget(scroll, 1)

    def _clear_sheet(self) -> None:
        while self.sheet_layout.count():
            item = self.sheet_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def display_unit(self, unit: dict | None) -> None:
        self._clear_sheet()
        if unit is None:
            self.identity.setText("Empty — choose a BattleMech from the catalogue.")
            return
        self.identity.setText(
            f"<b>{unit['chassis']} {unit['variant']}</b>  |  "
            f"{unit.get('unit_type') or 'BattleMech'}  |  "
            f"{unit.get('tonnage') if unit.get('tonnage') is not None else 'Unknown'} tons  |  "
            f"BV {unit.get('battle_value') if unit.get('battle_value') is not None else 'Unknown'}"
        )
        self.identity.setStyleSheet(
            "QLabel { background: #292d32; color: #f4f0e7; border: 2px solid #b58a35; "
            "padding: 10px; font-size: 16px; font-weight: bold; }"
        )
        sheet = unit.get("record_sheet") or {}
        status = sheet.get("record_sheet_status", unit.get("record_sheet_status", "unavailable"))
        source = sheet.get("source_title") or "No record-sheet source recorded"
        self.sheet_layout.addWidget(QLabel(f"Record sheet: {status} — {source}"))
        if status == "suggested":
            warning = QLabel(
                "SUGGESTED DATA — cross-referenced secondary sources; not verified against a "
                "direct official Catalyst source. Treat these values as provisional, "
                "not as an authoritative rules source."
            )
            warning.setWordWrap(True)
            warning.setStyleSheet("QLabel { color: #a66a00; font-weight: bold; }")
            self.sheet_layout.addWidget(warning)
        notes = sheet.get("verification_notes")
        if notes:
            note = QLabel(notes)
            note.setWordWrap(True)
            self.sheet_layout.addWidget(note)
        references = sheet.get("source_reference")
        if references:
            source_label = QLabel(f"Sources (select and copy):\n{references}")
            source_label.setWordWrap(True)
            source_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.sheet_layout.addWidget(source_label)

        weapons = sheet.get("weapons", [])
        weapon_group = QGroupBox("Weapons")
        weapon_layout = QVBoxLayout(weapon_group)
        if weapons:
            for weapon in weapons:
                weapon_layout.addWidget(QLabel(
                    f"{weapon.get('quantity', 1)}× {weapon['name']} — "
                    f"{weapon.get('location', 'location unknown')} | "
                    f"Damage {weapon.get('damage') or '?'} | "
                    f"Ranges {weapon.get('short_range') or '?'}/"
                    f"{weapon.get('medium_range') or '?'}/"
                    f"{weapon.get('long_range') or '?'} | "
                    f"{'suggested' if status == 'suggested' else weapon.get('verification_status', 'unverified')}"
                ))
        else:
            weapon_layout.addWidget(QLabel("No weapon entries supplied for this variant."))
        gator_button = QPushButton("GATOR — Calculate To-Hit %")
        gator_button.clicked.connect(lambda: self.on_gator(self.slot))
        weapon_layout.addWidget(gator_button)
        self.sheet_layout.addWidget(weapon_group)


        specs_group = QGroupBox("Specs")
        specs_layout = QGridLayout(specs_group)
        details_data = sheet.get("details") or {}
        if details_data:
            row = 0
            engine = details_data.get("engine") or {}
            engine_text = (
                f"{engine.get('rating', '?')} {engine.get('type', 'Engine')}"
                if engine else details_data.get("engine_type", "Unknown")
            )
            specs_layout.addWidget(QLabel("Engine:"), row, 0)
            specs_layout.addWidget(QLabel(str(engine_text)), row, 1)
            row += 1
            movement = details_data.get("movement") or {}
            movement_text = (
                f"Walk {movement.get('walking', '?')}  |  "
                f"Run {movement.get('running', '?')}  |  "
                f"Jump {movement.get('jumping', '?')}"
            )
            specs_layout.addWidget(QLabel("Movement:"), row, 0)
            specs_layout.addWidget(QLabel(movement_text), row, 1)
            row += 1
            heat = details_data.get("heat") or {}
            heat_text = (
                f"{heat.get('single_heat_sinks', details_data.get('single_heat_sinks', '?'))} "
                f"single heat sinks  |  "
                f"Dissipation {heat.get('dissipation', details_data.get('heat_dissipation', '?'))} "
                f"per turn  |  "
                f"Max heat {heat.get('maximum_heat', details_data.get('maximum_heat', '?'))}"
            )
            specs_layout.addWidget(QLabel("Heat:"), row, 0)
            specs_layout.addWidget(QLabel(heat_text), row, 1)
            row += 1
            specs_layout.addWidget(QLabel("Armor / Structure:"), row, 0)
            specs_layout.addWidget(QLabel(
                f"{details_data.get('armor_type', 'Unknown')} armor  |  "
                f"{details_data.get('internal_structure_type', 'Unknown')} internal structure"
            ), row, 1)
            row += 1
            heat_scale = heat.get("heat_scale", [])
            if heat_scale:
                heat_label = QLabel("Heat Scale: " + "  |  ".join(
                    f"{entry.get('level')}: {entry.get('effect')}" for entry in heat_scale
                ))
                heat_label.setWordWrap(True)
                specs_layout.addWidget(heat_label, row, 0, 1, 2)
                row += 1
            physical = details_data.get("physical_attacks", [])
            if physical:
                physical_label = QLabel("Physical Attacks: " + "  |  ".join(
                    f"{entry.get('attack')}: {entry.get('damage', '?')}"
                    for entry in physical
                ))
                physical_label.setWordWrap(True)
                specs_layout.addWidget(physical_label, row, 0, 1, 2)
                row += 1
            note = details_data.get("record_sheet_data_note")
            if note:
                note_label = QLabel(note)
                note_label.setWordWrap(True)
                specs_layout.addWidget(note_label, row, 0, 1, 2)
        self.sheet_layout.addWidget(specs_group)

        damage_group = QGroupBox("Mech Damage")
        damage_layout = QVBoxLayout(damage_group)
        locations = sheet.get("locations", [])
        if not locations:
            missing = QLabel(
                "No record-sheet location data is available for this variant yet. "
                "Armor, internal structure, and critical-slot controls will appear "
                "when a sourced record sheet is imported. No generic layout is assumed."
            )
            missing.setWordWrap(True)
            damage_layout.addWidget(missing)
        else:
            damage = unit.get("damage") or {}
            current_locations = damage.get("locations", {})
            critical_state = damage.get("critical_slots", {})

            # The mech outline is the damage interface. Select a body location
            # directly on either diagram to reveal its tracking controls below.
            outline_group = QGroupBox("Mech Damage Outline — select a location")
            outline_layout = QVBoxLayout(outline_group)
            diagrams = QHBoxLayout()

            armor_group = QGroupBox("Armor")
            armor_grid = QGridLayout(armor_group)
            armor_positions = {
                "HD": (0, 2), "LT": (1, 1), "RT": (1, 3), "CT": (2, 2),
                "LA": (2, 0), "RA": (2, 4), "LL": (3, 1), "RL": (3, 3),
                "LTR": (4, 1), "RTR": (4, 3),
            }
            internal_group = QGroupBox("Internal Structure")
            internal_grid = QGridLayout(internal_group)
            internal_positions = {
                "HD": (0, 2), "LT": (1, 1), "RT": (1, 3), "CT": (2, 2),
                "LA": (2, 0), "RA": (2, 4), "LL": (3, 1), "RL": (3, 3),
            }

            detail_group = QGroupBox("Select a location on the outline")
            detail_layout = QVBoxLayout(detail_group)

            def show_location(code):
                self.selected_location_code = code
                while detail_layout.count():
                    item = detail_layout.takeAt(0)
                    widget = item.widget()
                    if widget is not None:
                        widget.deleteLater()
                location = next((entry for entry in locations
                                 if entry["location_code"] == code), None)
                if location is None:
                    return
                current = current_locations.get(code, {})
                detail_group.setTitle(f"{location['location_name']} ({code}) — Damage Tracking")
                pool_row = QHBoxLayout()
                armor_max = location.get("armor_max")
                internal_max = location.get("internal_max")
                armor_now = current.get("armor_current", armor_max)
                internal_now = current.get("internal_current", internal_max)
                pool_row.addWidget(QLabel(
                    f"Armor: {armor_now}/{armor_max if armor_max is not None else '—'}"
                    f"    Internal: {internal_now}/{internal_max if internal_max is not None else '—'}"
                ))
                for amount in (1, 3, 5, 10):
                    button = QPushButton(f"−{amount}")
                    button.setMaximumWidth(54)
                    button.setToolTip(
                        f"Apply {amount} damage to this location: armor first, "
                        "then any remaining damage to internal structure."
                    )
                    button.clicked.connect(
                        lambda _checked=False, s=self.slot, c=code, a=amount:
                        self.on_location_damage(s, c, a)
                    )
                    pool_row.addWidget(button)
                detail_layout.addLayout(pool_row)

                slots = location.get("critical_slots", [])
                if slots:
                    detail_layout.addWidget(QLabel("Critical slots"))
                    slots_grid = QGridLayout()
                    current_slots = critical_state.get(code, {})
                    for index, critical in enumerate(slots):
                        number = critical["slot_number"]
                        equipment = critical.get("equipment")
                        if equipment is None or not str(equipment).strip() or str(equipment).strip().lower() == "roll again":
                            slot_label = QLabel(f"{number}: Roll Again")
                            slot_label.setStyleSheet("color: #8b8579; font-style: italic;")
                            slots_grid.addWidget(slot_label, index // 3, index % 3)
                            continue
                        verification = (
                            "official" if status == "verified"
                            else critical.get("verification_status", "unverified")
                        )
                        checkbox = QCheckBox(f"{number}: {equipment} [{verification}]")
                        checkbox.setChecked(bool(current_slots.get(str(number), False)))
                        checkbox.toggled.connect(
                            lambda checked, s=self.slot, c=code, n=number:
                            self.on_critical(s, c, n, checked)
                        )
                        slots_grid.addWidget(checkbox, index // 3, index % 3)
                    detail_layout.addLayout(slots_grid)
                else:
                    detail_layout.addWidget(QLabel("No critical-slot data supplied."))

            def add_location_button(grid, location, pool):
                code = location["location_code"]
                maximum = location.get(f"{pool}_max")
                if maximum is None:
                    return
                current = current_locations.get(code, {})
                value = current.get(f"{pool}_current", maximum)
                title = "Armor" if pool == "armor" else "Internal"
                button = QPushButton(
                    f"{location['location_name']} ({code})\n{value}/{maximum}"
                )
                button.setMinimumSize(112, 58)
                if pool == "armor":
                    # Armor locations use a subtle condition tint: green while
                    # any armor remains, light red when depleted.
                    condition_color = "#dcebdc" if value > 0 else "#f2dada"
                    text_color = "#243324" if value > 0 else "#482727"
                    button_style = (
                        f"QPushButton {{ background: {condition_color}; color: {text_color}; "
                        "border: 2px solid #817b70; border-radius: 5px; padding: 5px; }"
                        "QPushButton:hover { border-color: #a77b28; }"
                    )
                else:
                    # Keep internal-structure locations neutral.
                    button_style = (
                        "QPushButton { background: #34383d; color: #f4f0e7; "
                        "border: 2px solid #817b70; border-radius: 5px; padding: 5px; }"
                        "QPushButton:hover { border-color: #d2ad55; background: #454a50; }"
                    )
                button.setStyleSheet(button_style)
                button.setToolTip(f"Select {location['location_name']} {title.lower()} and track damage")
                button.clicked.connect(lambda _checked=False, c=code: show_location(c))
                position = armor_positions.get(code) if pool == "armor" else internal_positions.get(code)
                if position is not None:
                    grid.addWidget(button, position[0], position[1])

            for location in locations:
                add_location_button(armor_grid, location, "armor")
                add_location_button(internal_grid, location, "internal")

            diagrams.addWidget(armor_group)
            diagrams.addWidget(internal_group)
            outline_layout.addLayout(diagrams)
            outline_layout.addWidget(detail_group)
            damage_layout.addWidget(outline_group)

            if self.selected_location_code and any(
                entry["location_code"] == self.selected_location_code
                for entry in locations
            ):
                show_location(self.selected_location_code)

            reset = QPushButton("Reset Damage to Record-Sheet Values")
            reset.clicked.connect(lambda: self.on_reset(self.slot))
            damage_layout.addWidget(reset)

        self.sheet_layout.addWidget(damage_group)

        history_group = QGroupBox("Damage / Critical History")
        history_layout = QVBoxLayout(history_group)
        history = (unit.get("damage") or {}).get("history", [])
        if history:
            for event in history[-10:]:
                event_type = event.get("type")
                if event_type == "point_adjustment":
                    label = (
                        f"{event.get('location_code')} {event.get('pool')}: "
                        f"{event.get('before')} → {event.get('after')} "
                        f"({event.get('delta', 0):+})"
                    )
                elif event_type == "critical_slot":
                    state = "destroyed" if event.get("destroyed") else "restored"
                    label = (
                        f"{event.get('location_code')} critical slot "
                        f"{event.get('slot_number')} {state}"
                    )
                else:
                    label = event.get("note", "Damage state reset")
                history_layout.addWidget(QLabel(f"{event.get('at', '')} — {label}"))
        else:
            history_layout.addWidget(QLabel("No damage or critical changes recorded."))
        self.sheet_layout.addWidget(history_group)
        self.sheet_layout.addStretch(1)


class PdfRecordSheetImportDialog(QDialog):
    """Extract PDF text, edit a JSON record sheet, preview, and explicitly verify."""

    def __init__(self, catalogue: Catalogue, pdf_path: str | Path, parent=None) -> None:
        super().__init__(parent)
        self.catalogue = catalogue
        self.pdf_path = Path(pdf_path)
        self.page_count = 0
        self.setWindowTitle("PDF Record-Sheet Import — Preview & Verify")
        self.resize(1100, 760)
        layout = QVBoxLayout(self)

        identity_row = QHBoxLayout()
        identity_row.addWidget(QLabel("Existing catalogue variant:"))
        self.unit_picker = QComboBox()
        for unit in self.catalogue.search_units():
            self.unit_picker.addItem(
                f"{unit['chassis']} {unit['variant']} ({unit['unit_id']})",
                unit["unit_id"],
            )
        identity_row.addWidget(self.unit_picker, 1)
        layout.addLayout(identity_row)

        self.pdf_status = QLabel(f"PDF: {self.pdf_path.name}")
        self.pdf_status.setWordWrap(True)
        layout.addWidget(self.pdf_status)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        source_panel = QWidget()
        source_layout = QVBoxLayout(source_panel)
        source_layout.addWidget(QLabel("Extracted PDF text — reference only"))
        self.source_text = QPlainTextEdit()
        self.source_text.setReadOnly(True)
        self.source_text.setPlaceholderText(
            "No selectable text found. This may be a scanned PDF; transcribe it manually."
        )
        source_layout.addWidget(self.source_text)
        json_panel = QWidget()
        json_layout = QVBoxLayout(json_panel)
        json_layout.addWidget(QLabel("Editable record-sheet JSON"))
        self.json_editor = QPlainTextEdit()
        self.json_editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        json_layout.addWidget(self.json_editor)
        splitter.addWidget(source_panel)
        splitter.addWidget(json_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        self.verification_check = QCheckBox(
            "I compared the JSON values, locations, weapons, and critical slots against the PDF."
        )
        layout.addWidget(self.verification_check)
        self.preview = QLabel(
            "Choose an existing variant. The importer will create a partial JSON template; "
            "review and complete it before importing."
        )
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.preview)

        buttons = QHBoxLayout()
        load_json = QPushButton("Load Existing JSON…")
        load_json.clicked.connect(self.load_json_file)
        buttons.addWidget(load_json)
        validate_button = QPushButton("Validate & Preview")
        validate_button.clicked.connect(self.validate_and_preview)
        buttons.addWidget(validate_button)
        buttons.addStretch(1)
        import_button = QPushButton("Import Verified JSON")
        import_button.clicked.connect(self.import_json)
        buttons.addWidget(import_button)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        try:
            extracted, self.page_count = extract_pdf_text(self.pdf_path)
            self.source_text.setPlainText(extracted)
            if not extracted:
                self.pdf_status.setText(
                    f"PDF loaded ({self.page_count} pages), but no selectable text was found. "
                    "This may be a scanned sheet; manual transcription is required."
                )
            else:
                self.pdf_status.setText(
                    f"PDF loaded: {self.pdf_path.name} — {self.page_count} page(s). "
                    "Text extraction is a reference aid, not automatic recognition."
                )
        except Exception as exc:
            self.pdf_status.setText(f"PDF extraction warning: {exc}")
            self.source_text.setPlainText(
                "PDF text could not be extracted. You can still transcribe into the JSON editor "
                "using the visible PDF as your reference."
            )
        self.unit_picker.currentIndexChanged.connect(self.create_template)
        if self.unit_picker.count():
            self.create_template()

    def create_template(self) -> None:
        unit_id = self.unit_picker.currentData()
        if not unit_id:
            self.json_editor.clear()
            self.preview.setText("No existing catalogue units are available.")
            return
        unit = self.catalogue.get_unit(unit_id)
        if unit is None:
            return
        payload = build_record_sheet_template(unit, self.pdf_path, self.page_count)
        self.json_editor.setPlainText(json.dumps(payload, indent=2))
        self.verification_check.setChecked(False)
        self.preview.setText(
            f"Template created for {unit['chassis']} {unit['variant']}. "
            "The template reuses known catalogue sheet data as a starting point. "
            "Check every field against this PDF before importing."
        )

    def load_json_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Load Record-Sheet JSON", str(Path.home()), "JSON files (*.json)"
        )
        if not filename:
            return
        try:
            self.json_editor.setPlainText(Path(filename).read_text(encoding="utf-8"))
            self.verification_check.setChecked(False)
            self.validate_and_preview()
        except OSError as exc:
            QMessageBox.critical(self, "Could not load JSON", str(exc))

    def validate_and_preview(self) -> dict | None:
        try:
            payload = parse_record_sheet_json(self.json_editor.toPlainText())
            validate_record_sheet(payload)
            if any(
                location.get("location_code") == "REPLACE"
                or location.get("location_name", "").startswith("Replace with")
                for location in payload["locations"]
            ):
                raise ValueError(
                    "The template still contains a placeholder location. Replace it with "
                    "the exact location data from the record sheet before previewing."
                )
            unit = self.catalogue.get_unit(payload["unit_id"])
            if unit is None:
                raise ValueError(
                    "This importer only accepts an exact unit_id already in the catalogue. "
                    "It cannot add or expand the 39-mech catalogue."
                )
            summary = (
                f"VALID JSON — {unit['chassis']} {unit['variant']} | "
                f"Status: {payload['record_sheet_status']} | "
                f"Locations: {len(payload['locations'])} | "
                f"Weapons: {len(payload.get('weapons', []))} | "
                f"Critical slots: {sum(len(x.get('critical_slots', [])) for x in payload['locations'])}. "
                f"Source: {payload['source_title']} — {payload['source_reference']}. "
                "No catalogue changes have been made yet."
            )
            self.preview.setText(summary)
            return payload
        except (ValueError, TypeError, KeyError) as exc:
            self.preview.setText(f"NOT READY — {exc}")
            return None

    def import_json(self) -> None:
        payload = self.validate_and_preview()
        if payload is None:
            QMessageBox.warning(self, "Record sheet needs correction", self.preview.text())
            return
        if not self.verification_check.isChecked():
            QMessageBox.warning(
                self, "Source verification required",
                "Compare the JSON against the PDF and check the verification box before importing.",
            )
            return
        try:
            self.catalogue.import_record_sheet(payload)
        except (ValueError, TypeError, KeyError) as exc:
            QMessageBox.critical(self, "Record-sheet import failed", str(exc))
            return
        self.accept()


class MainWindow(QMainWindow):
    """Desktop shell with catalogue-backed lance slots and battle persistence."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("BattleTech Companion", "BattleTech Companion")
        self.active_battle: dict | None = None
        self.active_battle_path: Path | None = None
        data_dir = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        ))
        schema_path = Path(__file__).parent / "storage" / "schema.sql"
        self.catalogue = Catalogue(data_dir / "catalogue.sqlite3", schema_path)
        storage_dir = Path(__file__).parent / "storage"
        starter_path = storage_dir / "starter_catalogue.json"
        metadata_path = storage_dir / "official_unit_metadata.json"
        suggested_sheets_path = storage_dir / "suggested_record_sheets.json"
        try:
            self.catalogue.seed_if_empty(starter_path)
            if metadata_path.exists():
                self.catalogue.update_unit_metadata(
                    json.loads(metadata_path.read_text(encoding="utf-8"))
                )
            if suggested_sheets_path.exists():
                self.catalogue.import_bundled_record_sheets(suggested_sheets_path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            QMessageBox.critical(
                self, "Catalogue setup failed",
                f"The built-in starter catalogue could not be loaded.\n\n{exc}"
            )

        self.setWindowTitle("BattleTech Companion v4 — Development")
        self.resize(1400, 900)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #d8d4ca; color: #242424; }
            QMenuBar, QMenu { background: #292d32; color: #f2eee5; }
            QMenuBar::item:selected, QMenu::item:selected { background: #555b61; }
            QTabWidget::pane { border: 1px solid #77736b; background: #e9e5da; }
            QTabBar::tab { background: #c6c1b6; padding: 8px 18px; border: 1px solid #77736b; }
            QTabBar::tab:selected { background: #eeeae0; border-bottom: 2px solid #b58a35; }
            QGroupBox { background: #eeeae0; border: 1px solid #77736b; margin-top: 12px; padding: 8px; font-weight: bold; }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 5px; color: #37332d; }
            QPushButton { background: #ded9ce; border: 1px solid #77736b; padding: 5px 8px; }
            QPushButton:hover { background: #f4e5bf; border-color: #a77b28; }
            QScrollArea { border: 1px solid #77736b; background: #e9e5da; }
            QCheckBox { spacing: 6px; }
        """)
        file_menu = self.menuBar().addMenu("&File")
        new_action = QAction("&New Active Battle", self)
        new_action.triggered.connect(self.create_new_battle)
        file_menu.addAction(new_action)
        self.save_action = QAction("&Save Active Battle", self)
        self.save_action.setEnabled(False)
        self.save_action.triggered.connect(self.save_active_battle)
        file_menu.addAction(self.save_action)
        self.save_as_action = QAction("Save Active Battle &As…", self)
        self.save_as_action.setEnabled(False)
        self.save_as_action.triggered.connect(self.save_active_battle_as)
        file_menu.addAction(self.save_as_action)
        self.open_action = QAction("&Open Active Battle…", self)
        self.open_action.triggered.connect(self.open_active_battle)
        file_menu.addAction(self.open_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        settings_menu = self.menuBar().addMenu("&Settings")
        ruleset_menu = settings_menu.addMenu("Default ruleset for new battles")
        self.ruleset_actions = QActionGroup(self)
        self.ruleset_actions.setExclusive(True)
        self.ruleset_actions.triggered.connect(self._save_default_ruleset)
        selected = self.settings.value("battle/default_ruleset", DEFAULT_RULESET_ID)
        if selected not in RULESET_PROFILES:
            selected = DEFAULT_RULESET_ID
        for profile_id, label in RULESET_PROFILES.items():
            action = QAction(label, self, checkable=True)
            action.setData(profile_id)
            action.setChecked(profile_id == selected)
            self.ruleset_actions.addAction(action)
            ruleset_menu.addAction(action)

        database_menu = self.menuBar().addMenu("&Database")
        browse_action = QAction("&Browse Official Catalogue", self)
        browse_action.triggered.connect(self.browse_catalogue)
        database_menu.addAction(browse_action)
        import_action = QAction("Import Catalogue Metadata JSON…", self)
        import_action.triggered.connect(self.import_catalogue)
        database_menu.addAction(import_action)
        record_sheet_action = QAction("Import Record Sheet JSON…", self)
        record_sheet_action.triggered.connect(self.import_record_sheet)
        database_menu.addAction(record_sheet_action)
        pdf_import_action = QAction("Import Record Sheet PDF…", self)
        pdf_import_action.triggered.connect(self.import_record_sheet_pdf)
        database_menu.addAction(pdf_import_action)

        self.tabs = QTabWidget()
        self.slots: list[MechSlot] = []
        for index in range(1, 5):
            slot_widget = MechSlot(
                index, self.choose_mech, self.clear_mech, self.adjust_mech_damage,
                self.adjust_location_damage, self.toggle_critical, self.reset_mech,
                self.open_gator,
            )
            self.slots.append(slot_widget)
            self.tabs.addTab(slot_widget, f"Mech {index}")
        self.setCentralWidget(self.tabs)
        self._refresh_status()

    def show_startup_prompt(self) -> None:
        """Offer the player the usual New Battle / Open Battle entry point."""
        prompt = QMessageBox(self)
        prompt.setWindowTitle("BattleTech Companion")
        prompt.setText("What would you like to do?")
        prompt.setInformativeText("Start a new battle or continue from a saved battle.")
        start_button = prompt.addButton(
            "Start New Battle", QMessageBox.ButtonRole.AcceptRole
        )
        open_button = prompt.addButton(
            "Open Existing Battle", QMessageBox.ButtonRole.ActionRole
        )
        prompt.addButton("Not Now", QMessageBox.ButtonRole.RejectRole)
        prompt.setDefaultButton(start_button)
        prompt.exec()

        clicked = prompt.clickedButton()
        if clicked is start_button:
            self.create_new_battle()
        elif clicked is open_button:
            self.open_active_battle()

    def _default_ruleset(self) -> str:
        selected = self.settings.value("battle/default_ruleset", DEFAULT_RULESET_ID)
        return selected if selected in RULESET_PROFILES else DEFAULT_RULESET_ID

    def _save_default_ruleset(self, action: QAction) -> None:
        profile_id = action.data()
        if profile_id not in RULESET_PROFILES:
            return
        self.settings.setValue("battle/default_ruleset", profile_id)
        self.settings.sync()
        self._refresh_status("Default changed. Existing battles keep their saved ruleset.")

    def create_new_battle(self) -> None:
        if self.active_battle is not None:
            answer = QMessageBox.question(
                self, "Start a new battle",
                "Replace the active battle? Save it first if you want to keep it.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.active_battle = new_battle(self._default_ruleset())
        self.active_battle_path = None
        self._render_lance()
        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)
        self._refresh_status("New battle created.")

    def choose_mech(self, slot: int) -> None:
        if self.active_battle is None:
            QMessageBox.information(self, "No active battle", "Create a new battle first.")
            return
        picker = UnitPicker(self.catalogue, self)
        if picker.exec() == QDialog.DialogCode.Accepted and picker.selected_unit:
            set_battle_mech(self.active_battle, slot, picker.selected_unit)
            self._render_lance()
            self._refresh_status(
                f"Selected {picker.selected_unit['chassis']} "
                f"{picker.selected_unit['variant']} in slot {slot}."
            )

    def clear_mech(self, slot: int) -> None:
        if self.active_battle is None:
            return
        set_battle_mech(self.active_battle, slot, None)
        self._render_lance()
        self._refresh_status(f"Cleared lance slot {slot}.")

    def open_gator(self, slot: int) -> None:
        mech = self.active_battle["mechs"][slot - 1] if self.active_battle else None
        if mech is None:
            QMessageBox.information(self, "No BattleMech selected", "Select a BattleMech before calculating an attack.")
            return
        GatorDialog(self).exec()

    def adjust_location_damage(self, slot: int, location: str, amount: int) -> None:
        """Apply damage to a location's armor first, then internal structure."""
        if self.active_battle is None:
            return
        mech = self.active_battle["mechs"][slot - 1]
        if mech is None:
            return
        pools = mech["damage"].get("locations", {}).get(location)
        if pools is None:
            return
        remaining = max(0, amount)
        armor = pools.get("armor_current")
        if armor is not None and remaining > 0:
            absorbed = min(armor, remaining)
            adjust_damage(mech["damage"], location, "armor", -absorbed)
            remaining -= absorbed

        if remaining > 0:
            # Rear torso armor is tracked separately, but overflow damages
            # the corresponding torso's internal structure.
            internal_location = {"LTR": "LT", "RTR": "RT"}.get(location, location)
            try:
                internal_pools = mech["damage"].get("locations", {}).get(internal_location)
                if internal_pools and internal_pools.get("internal_current") is not None:
                    adjust_damage(mech["damage"], internal_location, "internal", -remaining)
            except (KeyError, ValueError) as exc:
                QMessageBox.warning(self, "Damage adjustment unavailable", str(exc))
                return

        self._render_lance()

    def adjust_mech_damage(self, slot: int, location: str, pool: str, delta: int) -> None:
        if self.active_battle is None:
            return
        mech = self.active_battle["mechs"][slot - 1]
        if mech is None:
            return
        try:
            adjust_damage(mech["damage"], location, pool, delta)
        except (KeyError, ValueError) as exc:
            QMessageBox.warning(self, "Damage adjustment unavailable", str(exc))
            return
        self._render_lance()

    def toggle_critical(self, slot: int, location: str, number: int, destroyed: bool) -> None:
        if self.active_battle is None:
            return
        mech = self.active_battle["mechs"][slot - 1]
        if mech is None:
            return
        try:
            set_critical_destroyed(mech["damage"], location, number, destroyed)
        except KeyError as exc:
            QMessageBox.warning(self, "Critical slot unavailable", str(exc))
            return
        self._render_lance()

    def reset_mech(self, slot: int) -> None:
        if self.active_battle is None:
            return
        reset_mech_damage(self.active_battle, slot)
        self._render_lance()

    def _render_lance(self) -> None:
        for index, widget in enumerate(self.slots):
            saved_unit = self.active_battle["mechs"][index] if self.active_battle else None
            widget.display_unit(saved_unit)

    def browse_catalogue(self) -> None:
        picker = UnitPicker(self.catalogue, self)
        picker.exec()

    def import_catalogue(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import Catalogue Metadata", str(Path.home()), "JSON files (*.json)"
        )
        if not filename:
            return
        try:
            payload = json.loads(Path(filename).read_text(encoding="utf-8"))
            if not isinstance(payload, list):
                raise TypeError("Catalogue metadata import must be a JSON array.")
            count = self.catalogue.import_units(payload)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Catalogue import failed", str(exc))
            return
        QMessageBox.information(
            self, "Catalogue imported",
            f"Imported or updated {count} unit records. Existing battle saves were not changed."
        )

    def import_record_sheet_pdf(self) -> None:
        """Open the PDF-to-JSON preview and verification workflow."""
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select Classic BattleTech Record Sheet PDF",
            str(Path.home()), "PDF files (*.pdf)",
        )
        if not filename:
            return
        dialog = PdfRecordSheetImportDialog(self.catalogue, filename, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            QMessageBox.information(
                self, "Record sheet imported",
                "The verified record sheet was saved to the local catalogue. "
                "Existing battle saves were not overwritten.",
            )

    def import_record_sheet(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import Verified Record Sheet", str(Path.home()), "JSON files (*.json)"
        )
        if not filename:
            return
        try:
            payload = json.loads(Path(filename).read_text(encoding="utf-8"))
            self.catalogue.import_record_sheet(payload)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Record-sheet import failed", str(exc))
            return
        QMessageBox.information(
            self, "Record sheet imported",
            "The record sheet is saved in the local catalogue. Reselect this variant in an active "
            "battle to refresh its saved sheet snapshot. Existing battle saves were not overwritten."
        )

    def save_active_battle(self) -> None:
        if self.active_battle is None:
            return
        if self.active_battle_path is None:
            self.save_active_battle_as()
            return
        try:
            save_battle(self.active_battle, self.active_battle_path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return
        self._refresh_status(f"Saved: {self.active_battle_path.name}")

    def save_active_battle_as(self) -> None:
        if self.active_battle is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Battle", str(Path.home() / "Untitled.btbattle"), BATTLE_FILTER
        )
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".btbattle")
        try:
            save_battle(self.active_battle, path)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return
        self.active_battle_path = path
        self._refresh_status(f"Saved: {path.name}")

    def open_active_battle(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Battle", str(Path.home()), BATTLE_FILTER
        )
        if not filename:
            return
        try:
            battle = load_battle(filename)
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Could not open battle", str(exc))
            return
        self.active_battle = battle
        self.active_battle_path = Path(filename)
        self._render_lance()
        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)
        self._refresh_status(f"Opened: {self.active_battle_path.name}")

    def _refresh_status(self, message: str | None = None) -> None:
        if self.active_battle is None:
            default_id = self._default_ruleset()
            text = f"No active battle | New-battle default: {RULESET_PROFILES[default_id]}"
        else:
            profile = self.active_battle["ruleset"]["name"]
            count = sum(unit is not None for unit in self.active_battle["mechs"])
            text = (
                f"Active battle: {self.active_battle['name']} | "
                f"Ruleset: {profile} | Lance: {count}/4"
            )
        self.statusBar().showMessage(message or text)


def _configure_error_logging() -> Path:
    """Create a persistent application log before any Qt startup work."""
    if os.name == "nt":
        base_dir = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base_dir = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    log_dir = base_dir / "BattleTech Companion" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "error.log"
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )

    def handle_uncaught_exception(exc_type, exc_value, exc_traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logging.getLogger("battletech_companion").critical(
            "Uncaught application exception",
            exc_info=(exc_type, exc_value, exc_traceback),
        )

    sys.excepthook = handle_uncaught_exception
    logging.getLogger("battletech_companion").info(
        "Starting BattleTech Companion; Python %s; executable %s",
        sys.version.replace("\\n", " "),
        sys.executable,
    )
    return log_path


def run() -> int:
    log_path = _configure_error_logging()
    logger = logging.getLogger("battletech_companion")
    try:
        app = QApplication(sys.argv)
        app.setApplicationName("BattleTech Companion")
        window = MainWindow()
        window.show()
        window.show_startup_prompt()
    except Exception:
        logger.exception("Application failed during startup")
        try:
            QMessageBox.critical(
                None,
                "BattleTech Companion startup failed",
                f"The application could not start.\n\n"
                f"An error report was saved to:\n{log_path}",
            )
        except Exception:
            pass
        return 1

    logger.info("Main window displayed successfully")
    exit_code = app.exec()
    logger.info("Application exited with code %s", exit_code)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run())
