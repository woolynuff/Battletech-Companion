"""Desktop application entry point."""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import zipfile
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QPixmap, QImage, QColor
from pypdf.errors import PdfReadError

from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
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
    QTableWidget,
    QTableWidgetItem,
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
from battletech_companion.storage.bv import fetch_official_bv_updates
from battletech_companion.pdf_import import (
    build_record_sheet_template, extract_pdf_text, parse_record_sheet_json,
)
from battletech_companion.record_sheet import validate_record_sheet
from battletech_companion.rules.psr import new_phase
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
        bv_source = unit.get("battle_value_source")
        bv_provenance = (
            f"BV source: {bv_source['source_title']} | "
            f"Checked: {bv_source['retrieved_at']}\n"
            f"BV reference: {bv_source['source_reference']}"
            if bv_source else
            "BV source: bundled catalogue value; not yet checked against MUL 2.0"
        )
        self.details.setText(
            f"ID: {unit['unit_id']}\nType: {unit['unit_type']} | "
            f"Tonnage: {unit.get('tonnage') or 'Unknown'} | "
            f"BV: {unit.get('battle_value') or 'Unknown'}\n"
            f"{bv_provenance}\n"
            f"Record sheet: {unit['record_sheet_status']} | "
            f"Locations: {len(unit['locations'])} | Weapons: {len(unit['weapons'])}\n"
            f"Record-sheet source: {unit.get('source_title') or 'Not recorded'}"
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



class PSRDialog(QDialog):
    """Manual PSR worksheet using physical dice and the PSR rules engine."""

    def __init__(self, piloting_skill: int = 5, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PSR — Piloting Skill Roll")
        self.setMinimumWidth(520)
        self.phase = new_phase("current_phase", piloting_skill)
        self.pending_records = []
        root = QVBoxLayout(self)
        intro = QLabel(
            "Track PSR events for one phase. Add each trigger and its modifier; "
            "all phase-end PSRs use the final cumulative modifier. Roll physical 2D6."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        form = QFormLayout()
        self.piloting_skill = QSpinBox()
        self.piloting_skill.setRange(0, 20)
        self.piloting_skill.setValue(piloting_skill)
        self.phase_name = QLineEdit("Current phase")
        form.addRow("Phase:", self.phase_name)
        form.addRow("Piloting skill:", self.piloting_skill)
        root.addLayout(form)

        damage_group = QGroupBox("Damage received this phase")
        damage_form = QFormLayout(damage_group)
        self.damage = QSpinBox()
        self.damage.setRange(0, 999)
        self.damage.setSingleStep(5)
        damage_form.addRow("Total damage:", self.damage)
        damage_form.addRow(QLabel("Current engine: one +1 PSR when phase damage reaches 20."))
        root.addWidget(damage_group)

        trigger_group = QGroupBox("Other PSR trigger")
        trigger_form = QFormLayout(trigger_group)
        self.trigger_name = QLineEdit()
        self.trigger_name.setPlaceholderText("e.g. Leg actuator damaged")
        self.trigger_modifier = QSpinBox()
        self.trigger_modifier.setRange(-20, 20)
        self.automatic_fall = QCheckBox("Automatic fall — no roll can prevent it")
        trigger_form.addRow("Event:", self.trigger_name)
        trigger_form.addRow("Modifier:", self.trigger_modifier)
        trigger_form.addRow(self.automatic_fall)
        root.addWidget(trigger_group)

        add = QPushButton("Build Phase PSRs")
        add.clicked.connect(self.update_phase)
        root.addWidget(add)
        self.summary = QLabel("Enter phase events, then build the PSR list.")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        resolve_row = QHBoxLayout()
        self.dice = QSpinBox()
        self.dice.setRange(2, 12)
        self.dice.setValue(7)
        self.resolve_button = QPushButton("Resolve Next PSR")
        self.resolve_button.setEnabled(False)
        self.resolve_button.clicked.connect(self.resolve)
        resolve_row.addWidget(QLabel("Physical 2D6 result:"))
        resolve_row.addWidget(self.dice)
        resolve_row.addWidget(self.resolve_button)
        root.addLayout(resolve_row)
        self.outcome = QLabel("No roll entered.")
        self.outcome.setWordWrap(True)
        root.addWidget(self.outcome)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        root.addWidget(close)

    def update_phase(self) -> None:
        try:
            phase = new_phase(self.phase_name.text().strip() or "current_phase",
                              self.piloting_skill.value())
            phase.record_damage(self.damage.value())
            if self.trigger_name.text().strip():
                phase.add_trigger(
                    self.trigger_name.text().strip(),
                    self.trigger_modifier.value(),
                    automatic_fall=self.automatic_fall.isChecked(),
                )
            records = phase.finalize()
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "PSR input", str(exc))
            return
        self.phase = phase
        self.pending_records = list(records)
        if not records:
            self.summary.setText("No PSR was triggered in this phase.")
            self.resolve_button.setEnabled(False)
            return
        lines = [
            f"{index + 1}. {record.trigger} — target {record.target_number}+ "
            f"(cumulative modifier {record.cumulative_modifier:+d})"
            for index, record in enumerate(records)
        ]
        lines += [
            "All listed PSRs use the final cumulative phase modifier.",
            "Rule profile is provisional; confirm the applicable rulebook."
        ]
        self.summary.setText("\n".join(lines))
        self.resolve_button.setEnabled(True)
        self.outcome.setText("Enter a physical 2D6 result to resolve the next PSR.")

    def resolve(self) -> None:
        if not self.pending_records:
            return
        record = self.pending_records.pop(0)
        try:
            result = self.phase.resolve(record, self.dice.value())
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "PSR resolution", str(exc))
            return
        status = "AUTOMATIC FALL" if record.automatic_fall else (
            "SUCCESS" if result.success else "FAILED — resolve the fall under the rules"
        )
        self.outcome.setText(
            f"{record.trigger}: rolled {self.dice.value()} vs {record.target_number}+ — {status}. "
            f"{len(self.pending_records)} PSR(s) remain."
        )
        self.resolve_button.setEnabled(bool(self.pending_records))


class MechSlot(QWidget):
    """One lance slot with a snapshot-backed record sheet and damage controls."""

    def __init__(self, slot: int, on_choose, on_clear, on_damage, on_location_damage,
                 on_critical, on_reset, on_gator, on_psr, parent=None) -> None:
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
        self.on_psr = on_psr
        layout = QVBoxLayout(self)
        self.title = QLabel(f"Active Lance Slot {slot}")
        self.title.setStyleSheet("font-weight: bold; font-size: 16px;")
        layout.addWidget(self.title)
        header = QHBoxLayout()
        self.identity = QLabel("Empty — choose a BattleMech from the catalogue.")
        self.identity.setWordWrap(True)
        self.identity.setMinimumHeight(76)
        header.addWidget(self.identity, 3)
        self.mech_image = QLabel("Mech image")
        self.mech_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mech_image.setFixedSize(180, 76)
        self.mech_image.setStyleSheet(
            "QLabel { background: #eeeae0; color: #555; border: 1px solid #77736b; }"
        )
        header.addWidget(self.mech_image, 0)
        layout.addLayout(header)
        self.image_style = "art"
        self._image_unit_id = None
        self._image_cache = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation
        )) / "mech_images"
        self._image_cache.mkdir(parents=True, exist_ok=True)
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

    def set_image_style(self, style: str) -> None:
        self.image_style = style if style in ("art", "sketch") else "art"
        if self._image_unit_id:
            self._load_mech_image(self._image_unit_id)

    def _find_mech_image(self, unit_id: str) -> Path | None:
        for suffix in (".webp", ".png", ".jpg", ".jpeg"):
            candidate = self._image_cache / f"{unit_id}{suffix}"
            if candidate.is_file():
                return candidate
        return None

    def _show_mech_image(self, data: bytes, unit_id: str) -> None:
        if unit_id != self._image_unit_id:
            return
        image = QImage.fromData(data)
        if image.isNull():
            self.mech_image.setText("Image unavailable")
            return
        pixmap = QPixmap.fromImage(image).scaled(
            self.mech_image.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if self.image_style == "sketch":
            sketch = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB32)
            for y in range(sketch.height()):
                for x in range(sketch.width()):
                    shade = sketch.pixelColor(x, y).red()
                    if shade > 242:
                        color = QColor(239, 232, 216)
                    else:
                        ink = max(24, 68 - (255 - shade) // 7)
                        color = QColor(ink, max(20, ink - 8), max(16, ink - 17))
                    sketch.setPixelColor(x, y, color)
            pixmap = QPixmap.fromImage(sketch)
        self.mech_image.setPixmap(pixmap)
        self.mech_image.setToolTip(
            "Locally installed mech illustration" if self.image_style == "art"
            else "Monochrome sketch view of the locally installed illustration"
        )

    def _load_mech_image(self, unit_id: str) -> None:
        self._image_unit_id = unit_id
        self.mech_image.clear()
        image_path = self._find_mech_image(unit_id)
        if image_path is None:
            self.mech_image.setText("No image installed\nUse Settings to install the optional pack")
            self.mech_image.setToolTip("Mech images are an optional separate download.")
            return
        try:
            self._show_mech_image(image_path.read_bytes(), unit_id)
        except OSError:
            self.mech_image.setText("Image unavailable")

    def display_unit(self, unit: dict | None) -> None:
        self._clear_sheet()
        if unit is None:
            self._image_unit_id = None
            self.identity.setText("Empty — choose a BattleMech from the catalogue.")
            self.mech_image.setPixmap(QPixmap())
            self.mech_image.setText("Mech image")
            return
        self._load_mech_image(unit.get("unit_id", ""))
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
        psr_button = QPushButton("PSR — Piloting Skill Roll")
        psr_button.clicked.connect(lambda: self.on_psr(self.slot))
        weapon_layout.addWidget(psr_button)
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
                # Give each location proportions that better suggest its place
                # on a BattleMech silhouette: compact head, broad torso,
                # upright arms, and taller legs. Keep the same grid positions
                # and click targets so this remains a visual-only change.
                location_sizes = {
                    "HD": (78, 48),
                    "LT": (104, 62), "CT": (118, 68), "RT": (104, 62),
                    "LA": (78, 94), "RA": (78, 94),
                    "LL": (88, 86), "RL": (88, 86),
                    "LTR": (104, 44), "RTR": (104, 44),
                }
                button.setFixedSize(*location_sizes.get(code, (104, 62)))
                if pool == "armor":
                    # Armor locations use a subtle condition tint: green while
                    # any armor remains, light red when depleted.
                    condition_color = "#dcebdc" if value > 0 else "#f2dada"
                    text_color = "#243324" if value > 0 else "#482727"
                    button_style = (
                        f"QPushButton {{ background: {condition_color}; color: {text_color}; "
                        "border: 2px solid #817b70; border-radius: 9px; padding: 4px; }"
                        "QPushButton:hover { border-color: #a77b28; }"
                    )
                else:
                    # Keep internal-structure locations neutral.
                    button_style = (
                        "QPushButton { background: #34383d; color: #f4f0e7; "
                        "border: 2px solid #817b70; border-radius: 9px; padding: 4px; }"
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
        if len(history) > 10:
            view_history = QPushButton(f"View all {len(history)} history events")
            def open_full_history():
                dialog = QDialog(self)
                dialog.setWindowTitle("Complete Damage / Critical History")
                dialog.resize(760, 520)
                dialog_layout = QVBoxLayout(dialog)
                history_text = QPlainTextEdit()
                history_text.setReadOnly(True)
                lines = []
                for event in history:
                    event_type = event.get("type")
                    if event_type == "point_adjustment":
                        description = (
                            f"{event.get('location_code')} {event.get('pool')}: "
                            f"{event.get('before')} → {event.get('after')} "
                            f"({event.get('delta', 0):+})"
                        )
                    elif event_type == "critical_slot":
                        state = "destroyed" if event.get("destroyed") else "restored"
                        description = (
                            f"{event.get('location_code')} critical slot "
                            f"{event.get('slot_number')} {state}"
                        )
                    else:
                        description = event.get("note", "Damage state reset")
                    lines.append(f"{event.get('at', '')} — {description}")
                history_text.setPlainText("\\n".join(lines))
                dialog_layout.addWidget(history_text)
                close = QPushButton("Close")
                close.clicked.connect(dialog.accept)
                dialog_layout.addWidget(close)
                dialog.exec()
            view_history.clicked.connect(open_full_history)
            history_layout.addWidget(view_history)

class RecordSheetPreviewDialog(QDialog):
    """Readable, record-sheet-style review of values before import."""

    def __init__(self, unit: dict, payload: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Review Record Sheet")
        self.resize(900, 680)
        root = QVBoxLayout(self)
        title = QLabel(f"{unit['chassis']} {unit['variant']} — Record Sheet Review")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        root.addWidget(title)
        root.addWidget(QLabel("Compare these values with the original PDF. Missing values are not guessed."))
        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        location_page = QWidget()
        location_layout = QVBoxLayout(location_page)
        location_table = QTableWidget(len(payload["locations"]), 4)
        location_table.setHorizontalHeaderLabels(["Location", "Armor", "Internal Structure", "Critical Slots"])
        location_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        location_table.setAlternatingRowColors(True)
        location_table.horizontalHeader().setStretchLastSection(True)
        for row, location in enumerate(payload["locations"]):
            values = [
                f"{location['location_name']} ({location['location_code']})",
                "MISSING" if location["armor_max"] is None else str(location["armor_max"]),
                "MISSING" if location["internal_max"] is None else str(location["internal_max"]),
                str(len(location["critical_slots"])),
            ]
            for col, value in enumerate(values):
                location_table.setItem(row, col, QTableWidgetItem(value))
        location_layout.addWidget(location_table)
        tabs.addTab(location_page, "Armor & Structure")

        weapon_page = QWidget()
        weapon_layout = QVBoxLayout(weapon_page)
        weapon_table = QTableWidget(len(payload["weapons"]), 6)
        weapon_table.setHorizontalHeaderLabels(["Weapon / Equipment", "Location", "Qty", "Damage", "Heat", "Ranges"])
        weapon_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        weapon_table.setAlternatingRowColors(True)
        weapon_table.horizontalHeader().setStretchLastSection(True)
        for row, weapon in enumerate(payload["weapons"]):
            ranges = "/".join("—" if weapon.get(key) is None else str(weapon[key])
                             for key in ("short_range", "medium_range", "long_range"))
            values = [weapon["name"], weapon["location"], str(weapon.get("quantity", 1)),
                      str(weapon.get("damage") or "—"),
                      str(weapon.get("heat") if weapon.get("heat") is not None else "—"), ranges]
            for col, value in enumerate(values):
                weapon_table.setItem(row, col, QTableWidgetItem(value))
        weapon_layout.addWidget(weapon_table)
        tabs.addTab(weapon_page, "Weapons & Equipment")

        critical_rows = [
            (location["location_code"], slot["slot_number"], slot.get("equipment") or "Roll Again")
            for location in payload["locations"] for slot in location["critical_slots"]
        ]
        critical_page = QWidget()
        critical_layout = QVBoxLayout(critical_page)
        critical_table = QTableWidget(len(critical_rows), 3)
        critical_table.setHorizontalHeaderLabels(["Location", "Slot", "Equipment / Result"])
        critical_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        critical_table.setAlternatingRowColors(True)
        critical_table.horizontalHeader().setStretchLastSection(True)
        for row, values in enumerate(critical_rows):
            for col, value in enumerate(values):
                critical_table.setItem(row, col, QTableWidgetItem(str(value)))
        critical_layout.addWidget(critical_table)
        tabs.addTab(critical_page, "Critical Slots")

        missing = sum(loc["armor_max"] is None or loc["internal_max"] is None
                      for loc in payload["locations"])
        footer = QLabel(
            f"{len(payload['locations'])} locations • {len(payload['weapons'])} weapons/equipment • "
            f"{len(critical_rows)} critical slots • {missing} locations with missing values\n"
            f"Source: {payload['source_title']} — {payload['source_reference']}"
        )
        footer.setWordWrap(True)
        root.addWidget(footer)
        close = QPushButton("Back to Import")
        close.clicked.connect(self.accept)
        root.addWidget(close)


class PdfRecordSheetImportDialog(QDialog):
    """Guided, table-based record-sheet transcription and verification."""

    def __init__(self, catalogue: Catalogue, pdf_path: str | Path, parent=None) -> None:
        super().__init__(parent)
        self.catalogue = catalogue
        self.pdf_path = Path(pdf_path)
        self.page_count = 0
        self.extracted_text = ""
        self.base_payload: dict = {}
        self.setWindowTitle("Guided Record Sheet Import")
        self.resize(1120, 820)
        self.setMinimumSize(900, 680)

        root = QVBoxLayout(self)
        heading = QLabel("Import a Classic BattleTech record sheet")
        heading.setStyleSheet("font-size: 20px; font-weight: bold;")
        root.addWidget(heading)
        intro = QLabel(
            "Choose the exact variant, check the values against the PDF, then review the "
            "finished record sheet. Existing catalogue entries only — this will not add a mech."
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        identity = QFormLayout()
        self.unit_picker = QComboBox()
        for unit in self.catalogue.search_units():
            self.unit_picker.addItem(
                f"{unit['chassis']} {unit['variant']}", unit["unit_id"]
            )
        identity.addRow("Catalogue variant:", self.unit_picker)
        root.addLayout(identity)

        source_row = QHBoxLayout()
        self.pdf_status = QLabel(self.pdf_path.name)
        self.pdf_status.setWordWrap(True)
        source_row.addWidget(self.pdf_status, 1)
        open_pdf = QPushButton("Open Original PDF")
        open_pdf.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pdf_path.resolve())))
        )
        source_row.addWidget(open_pdf)
        root.addLayout(source_row)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        location_page = QWidget()
        location_layout = QVBoxLayout(location_page)
        location_layout.addWidget(QLabel(
            "Enter the maximum armor and internal structure exactly as printed on the sheet."
        ))
        self.location_table = self._table(
            ["Location", "Name", "Armor max", "Internal max"]
        )
        location_layout.addWidget(self.location_table, 1)
        location_buttons = QHBoxLayout()
        add_location = QPushButton("Add Location")
        add_location.clicked.connect(lambda: self._add_row(self.location_table, ["", "", "", ""]))
        remove_location = QPushButton("Remove Selected")
        remove_location.clicked.connect(lambda: self._remove_rows(self.location_table))
        location_buttons.addWidget(add_location)
        location_buttons.addWidget(remove_location)
        location_buttons.addStretch(1)
        location_layout.addLayout(location_buttons)
        self.tabs.addTab(location_page, "1. Armor & Structure")

        weapon_page = QWidget()
        weapon_layout = QVBoxLayout(weapon_page)
        weapon_layout.addWidget(QLabel(
            "List each weapon or equipment item and its mounted location. Leave unknown "
            "numbers blank rather than guessing."
        ))
        self.weapon_table = self._table([
            "Weapon / Equipment", "Location", "Qty", "Damage", "Heat",
            "Min", "Short", "Medium", "Long",
        ])
        weapon_layout.addWidget(self.weapon_table, 1)
        weapon_buttons = QHBoxLayout()
        add_weapon = QPushButton("Add Weapon / Equipment")
        add_weapon.clicked.connect(lambda: self._add_row(
            self.weapon_table, ["", "", "1", "", "", "", "", "", ""]
        ))
        remove_weapon = QPushButton("Remove Selected")
        remove_weapon.clicked.connect(lambda: self._remove_rows(self.weapon_table))
        weapon_buttons.addWidget(add_weapon)
        weapon_buttons.addWidget(remove_weapon)
        weapon_buttons.addStretch(1)
        weapon_layout.addLayout(weapon_buttons)
        self.tabs.addTab(weapon_page, "2. Weapons & Equipment")

        critical_page = QWidget()
        critical_layout = QVBoxLayout(critical_page)
        critical_layout.addWidget(QLabel(
            "Enter every critical slot. Use “Roll Again” for empty slots, exactly as the "
            "record sheet indicates. Slot numbers restart for each location."
        ))
        self.critical_table = self._table([
            "Location", "Slot #", "Equipment / Result"
        ])
        critical_layout.addWidget(self.critical_table, 1)
        critical_buttons = QHBoxLayout()
        add_critical = QPushButton("Add Critical Slot")
        add_critical.clicked.connect(lambda: self._add_row(
            self.critical_table, ["", "", ""]
        ))
        remove_critical = QPushButton("Remove Selected")
        remove_critical.clicked.connect(lambda: self._remove_rows(self.critical_table))
        critical_buttons.addWidget(add_critical)
        critical_buttons.addWidget(remove_critical)
        critical_buttons.addStretch(1)
        critical_layout.addLayout(critical_buttons)
        self.tabs.addTab(critical_page, "3. Critical Slots")

        source_page = QWidget()
        source_layout = QVBoxLayout(source_page)
        source_layout.addWidget(QLabel(
            "Source text is a reading aid only. Compare the actual PDF visually; extracted "
            "text may omit or scramble table and diagram content."
        ))
        self.source_text = QPlainTextEdit()
        self.source_text.setReadOnly(True)
        self.source_text.setPlaceholderText(
            "No selectable text was found. This may be a scanned PDF; use Open Original PDF "
            "and transcribe the values into the tables."
        )
        source_layout.addWidget(self.source_text, 1)
        self.tabs.addTab(source_page, "PDF Text Reference")

        provenance = QGroupBox("Source & verification")
        provenance_layout = QFormLayout(provenance)
        self.source_title = QLineEdit("Classic BattleTech record sheet (PDF)")
        self.source_reference = QLineEdit(
            f"{self.pdf_path.name}; source PDF"
        )
        self.status_picker = QComboBox()
        self.status_picker.addItem("Partial — some details may be incomplete", "partial")
        self.status_picker.addItem("Verified — checked against the exact official sheet", "verified")
        provenance_layout.addRow("Source title:", self.source_title)
        provenance_layout.addRow("Source reference:", self.source_reference)
        provenance_layout.addRow("Record-sheet status:", self.status_picker)
        root.addWidget(provenance)

        self.review = QLabel(
            "Step 1: Select the exact catalogue variant. Then review the three data tabs "
            "against the original PDF."
        )
        self.review.setWordWrap(True)
        self.review.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.review.setStyleSheet(
            "QLabel { background: #f4f0e7; border: 1px solid #8b8579; padding: 9px; }"
        )
        root.addWidget(self.review)

        self.verify_check = QCheckBox(
            "I compared the entered locations, armor, structure, weapons, and critical slots "
            "against the original record sheet."
        )
        root.addWidget(self.verify_check)

        buttons = QHBoxLayout()
        self.review_button = QPushButton("Review Record Sheet")
        self.review_button.clicked.connect(self.review_record_sheet)
        buttons.addWidget(self.review_button)
        buttons.addStretch(1)
        self.import_button = QPushButton("Confirm & Import")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.import_record_sheet)
        buttons.addWidget(self.import_button)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        root.addLayout(buttons)

        self.verify_check.toggled.connect(self._update_import_enabled)
        self.unit_picker.currentIndexChanged.connect(self.create_template)
        if self.unit_picker.count():
            self.create_template()
        else:
            self.review.setText("No existing catalogue variants are available to import.")
        for table in (self.location_table, self.weapon_table, self.critical_table):
            table.itemChanged.connect(self._invalidate_review)
            table.model().rowsInserted.connect(self._invalidate_review)
            table.model().rowsRemoved.connect(self._invalidate_review)
        self.source_title.textChanged.connect(self._invalidate_review)
        self.source_reference.textChanged.connect(self._invalidate_review)
        self.status_picker.currentIndexChanged.connect(self._invalidate_review)

        try:
            self.extracted_text, self.page_count = extract_pdf_text(self.pdf_path)
            self.source_text.setPlainText(self.extracted_text)
            if self.extracted_text:
                self.pdf_status.setText(
                    f"{self.pdf_path.name} — {self.page_count} page(s). Selectable text found; "
                    "it is not automatically interpreted as game data."
                )
            else:
                self.pdf_status.setText(
                    f"{self.pdf_path.name} — {self.page_count} page(s). No selectable text; "
                    "possibly scanned. Manual transcription required."
                )
        except (OSError, ValueError, RuntimeError, PdfReadError) as exc:
            self.pdf_status.setText(f"PDF reference warning: {exc}")
            self.source_text.setPlainText(
                "The PDF could not be text-extracted. You can still use the original PDF "
                "and enter values manually."
            )
        # Rebuild the starter provenance now that the actual page count is known.
        if self.unit_picker.count():
            self.create_template()

    @staticmethod
    def _table(headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    @staticmethod
    def _add_row(table: QTableWidget, values: list[str]) -> None:
        row = table.rowCount()
        table.insertRow(row)
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(str(value)))

    @staticmethod
    def _remove_rows(table: QTableWidget) -> None:
        rows = sorted({index.row() for index in table.selectionModel().selectedRows()},
                      reverse=True)
        for row in rows:
            table.removeRow(row)

    @staticmethod
    def _cell(table: QTableWidget, row: int, column: int) -> str:
        item = table.item(row, column)
        return item.text().strip() if item else ""

    @staticmethod
    def _optional_int(value: str, label: str) -> int | None:
        if not value:
            return None
        try:
            number = int(value)
        except ValueError as exc:
            raise ValueError(f"{label} must be a whole number or left blank.") from exc
        if number < 0:
            raise ValueError(f"{label} cannot be negative.")
        return number

    def _populate_table(self, table: QTableWidget, rows: list[list[str]]) -> None:
        table.setRowCount(0)
        for row in rows:
            self._add_row(table, row)

    def create_template(self) -> None:
        unit_id = self.unit_picker.currentData()
        if not unit_id:
            return
        unit = self.catalogue.get_unit(unit_id)
        if unit is None:
            return
        self.base_payload = build_record_sheet_template(
            unit, self.pdf_path, self.page_count
        )
        self.source_title.setText(self.base_payload["source_title"])
        self.source_reference.setText(self.base_payload["source_reference"])
        sheet = unit.get("record_sheet") or {}
        status = sheet.get("record_sheet_status", unit.get("record_sheet_status", "unverified"))
        status_index = self.status_picker.findData(
            "verified" if status == "verified" else "partial"
        )
        self.status_picker.setCurrentIndex(max(0, status_index))

        locations = self.base_payload.get("locations", [])
        self._populate_table(self.location_table, [
            [
                str(item.get("location_code", "")),
                str(item.get("location_name", "")),
                "" if item.get("armor_max") is None else str(item["armor_max"]),
                "" if item.get("internal_max") is None else str(item["internal_max"]),
            ] for item in locations if item.get("location_code") != "REPLACE"
        ])
        weapons = self.base_payload.get("weapons", [])
        self._populate_table(self.weapon_table, [[
            str(item.get("name", "")), str(item.get("location", "")),
            str(item.get("quantity", 1)), str(item.get("damage", "")),
            str(item.get("heat", "")), str(item.get("minimum_range", "")),
            str(item.get("short_range", "")), str(item.get("medium_range", "")),
            str(item.get("long_range", "")),
        ] for item in weapons])

        critical_rows = []
        for location in locations:
            for slot in location.get("critical_slots", []):
                critical_rows.append([
                    str(location.get("location_code", "")),
                    str(slot.get("slot_number", "")),
                    str(slot.get("equipment", "Roll Again")),
                ])
        self._populate_table(self.critical_table, critical_rows)
        self.verify_check.setChecked(False)
        self.import_button.setEnabled(False)
        self.review.setText(
            f"Loaded the currently stored information for {unit['chassis']} "
            f"{unit['variant']} as a starting point. It has not been read from this PDF. "
            "Check and correct every row against the selected sheet."
        )

    def _build_payload(self) -> dict:
        unit_id = self.unit_picker.currentData()
        unit = self.catalogue.get_unit(unit_id) if unit_id else None
        if unit is None:
            raise ValueError("Select an existing catalogue variant first.")
        payload = dict(self.base_payload)
        payload["unit_id"] = unit_id
        payload["record_sheet_status"] = self.status_picker.currentData()
        payload["source_title"] = self.source_title.text().strip()
        payload["source_reference"] = self.source_reference.text().strip()
        payload["verification_notes"] = (
            "Entered and reviewed by the user against the selected source PDF. "
            "PDF text extraction is a reference aid and does not automatically verify values."
        )

        locations = []
        location_by_code = {}
        for row in range(self.location_table.rowCount()):
            code = self._cell(self.location_table, row, 0).upper()
            name = self._cell(self.location_table, row, 1)
            if not code and not name:
                continue
            if not code or not name:
                raise ValueError(f"Location row {row + 1}: enter both a location code and name.")
            entry = {
                "location_code": code,
                "location_name": name,
                "armor_max": self._optional_int(
                    self._cell(self.location_table, row, 2), f"{code} armor"
                ),
                "internal_max": self._optional_int(
                    self._cell(self.location_table, row, 3), f"{code} internal structure"
                ),
                "critical_slots": [],
            }
            locations.append(entry)
            location_by_code[code] = entry
        if not locations:
            raise ValueError("Add the locations shown on the record sheet.")

        for row in range(self.critical_table.rowCount()):
            code = self._cell(self.critical_table, row, 0).upper()
            number_text = self._cell(self.critical_table, row, 1)
            equipment = self._cell(self.critical_table, row, 2) or "Roll Again"
            if not code and not number_text and not equipment:
                continue
            if code not in location_by_code:
                raise ValueError(
                    f"Critical slot row {row + 1}: location {code or '(blank)'} "
                    "is not in the locations table."
                )
            try:
                number = int(number_text)
            except ValueError as exc:
                raise ValueError(f"Critical slot row {row + 1}: enter a slot number.") from exc
            if number < 1:
                raise ValueError("Critical slot numbers start at 1.")
            location_by_code[code]["critical_slots"].append({
                "slot_number": number,
                "equipment": equipment,
                "verification_status": "verified" if payload["record_sheet_status"] == "verified"
                                       else "partial",
                "source_reference": payload["source_reference"],
            })

        weapons = []
        for row in range(self.weapon_table.rowCount()):
            name = self._cell(self.weapon_table, row, 0)
            location = self._cell(self.weapon_table, row, 1)
            if not name and not location:
                continue
            if not name or not location:
                raise ValueError(f"Weapon row {row + 1}: enter both item name and location.")
            quantity_text = self._cell(self.weapon_table, row, 2) or "1"
            try:
                quantity = int(quantity_text)
            except ValueError as exc:
                raise ValueError(f"Weapon row {row + 1}: quantity must be a whole number.") from exc
            if quantity < 1:
                raise ValueError(f"Weapon row {row + 1}: quantity must be at least 1.")
            weapons.append({
                "name": name, "location": location, "quantity": quantity,
                "damage": self._cell(self.weapon_table, row, 3) or None,
                "heat": self._optional_int(self._cell(self.weapon_table, row, 4),
                                           f"Weapon row {row + 1} heat"),
                "minimum_range": self._optional_int(self._cell(self.weapon_table, row, 5),
                                                    f"Weapon row {row + 1} minimum range"),
                "short_range": self._optional_int(self._cell(self.weapon_table, row, 6),
                                                  f"Weapon row {row + 1} short range"),
                "medium_range": self._optional_int(self._cell(self.weapon_table, row, 7),
                                                   f"Weapon row {row + 1} medium range"),
                "long_range": self._optional_int(self._cell(self.weapon_table, row, 8),
                                                 f"Weapon row {row + 1} long range"),
                "verification_status": "verified" if payload["record_sheet_status"] == "verified"
                                       else "partial",
                "source_reference": payload["source_reference"],
            })
        payload["locations"] = locations
        payload["weapons"] = weapons
        validate_record_sheet(payload)
        return payload

    def review_record_sheet(self) -> None:
        self.verify_check.setChecked(False)
        self.import_button.setEnabled(False)
        try:
            payload = self._build_payload()
            unit = self.catalogue.get_unit(payload["unit_id"])
            critical_count = sum(len(item["critical_slots"]) for item in payload["locations"])
            missing_armor = sum(item["armor_max"] is None for item in payload["locations"])
            missing_internal = sum(item["internal_max"] is None for item in payload["locations"])
            RecordSheetPreviewDialog(unit, payload, self).exec()
            self.review.setText(
                f"REVIEWED — {unit['chassis']} {unit['variant']}\\n"
                f"{len(payload['locations'])} locations • {len(payload['weapons'])} weapons/equipment • "
                f"{critical_count} critical slots\\n"
                f"Missing armor values: {missing_armor} • Missing internal values: {missing_internal}\\n"
                "Compare the preview with the original PDF, then confirm below. "
                "No catalogue changes have been made yet."
            )
            self._reviewed_payload = payload
        except (ValueError, TypeError, KeyError) as exc:
            self.review.setText(f"NOT READY — {exc}")
            self._reviewed_payload = None

    def _invalidate_review(self, *_args) -> None:
        self._reviewed_payload = None
        self.import_button.setEnabled(False)
        if self.verify_check.isChecked():
            self.verify_check.setChecked(False)

    def _update_import_enabled(self, checked: bool) -> None:
        self.import_button.setEnabled(
            checked and getattr(self, "_reviewed_payload", None) is not None
        )

    def import_record_sheet(self) -> None:
        if not self.verify_check.isChecked() or not getattr(self, "_reviewed_payload", None):
            QMessageBox.warning(
                self, "Review required",
                "Review the record sheet and confirm that you checked it against the PDF."
            )
            return
        try:
            self.catalogue.import_record_sheet(self._reviewed_payload)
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

        image_style_menu = settings_menu.addMenu("Mech image style")
        self.image_style_actions = QActionGroup(self)
        self.image_style_actions.setExclusive(True)
        self.image_style_actions.triggered.connect(self._save_mech_image_style)
        selected_image_style = self.settings.value("display/mech_image_style", "art")
        if selected_image_style not in ("art", "sketch"):
            selected_image_style = "art"
        for style_id, label in (("art", "Art"), ("sketch", "Sketch")):
            action = QAction(label, self, checkable=True)
            action.setData(style_id)
            action.setChecked(style_id == selected_image_style)
            self.image_style_actions.addAction(action)
            image_style_menu.addAction(action)
        settings_menu.addSeparator()
        install_images_action = QAction("Install Mech Images Pack…", self)
        install_images_action.triggered.connect(self._install_mech_images_pack)
        settings_menu.addAction(install_images_action)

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
        database_menu.addSeparator()
        bv_update_action = QAction("Check Official BV2 Updates…", self)
        bv_update_action.triggered.connect(self.check_official_bv_updates)
        database_menu.addAction(bv_update_action)

        self.tabs = QTabWidget()
        self.slots: list[MechSlot] = []
        for index in range(1, 5):
            slot_widget = MechSlot(
                index, self.choose_mech, self.clear_mech, self.adjust_mech_damage,
                self.adjust_location_damage, self.toggle_critical, self.reset_mech,
                self.open_gator, self.open_psr,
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

    def _save_mech_image_style(self, action: QAction) -> None:
        """Persist the global mech image preference for all lance tabs."""
        style = action.data()
        if style not in ("art", "sketch"):
            return
        self.settings.setValue("display/mech_image_style", style)
        self.settings.sync()
        self._render_lance()
        self._refresh_status(f"Mech image style set to {style.title()}.")

    def _install_mech_images_pack(self) -> None:
        """Validate and install a separately downloaded mech image ZIP."""
        filename, _ = QFileDialog.getOpenFileName(
            self, "Install Mech Images Pack", str(Path.home()), "ZIP archives (*.zip)"
        )
        if not filename:
            return

        image_dir = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation
        )) / "mech_images"
        allowed_suffixes = {".webp", ".png", ".jpg", ".jpeg"}
        installed = 0
        try:
            with zipfile.ZipFile(filename) as archive:
                manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                if not isinstance(manifest, dict):
                    raise TypeError("The image pack manifest must contain a JSON object.")
                entries = manifest.get("images")
                if manifest.get("format_version") != 1 or not isinstance(entries, list):
                    raise ValueError("This is not a supported BattleTech Companion image pack.")

                image_dir.mkdir(parents=True, exist_ok=True)
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise TypeError("The image pack manifest contains an invalid entry.")
                    unit_id = str(entry.get("unit_id", ""))
                    file_name = str(entry.get("file", ""))
                    suffix = Path(file_name).suffix.lower()
                    if (
                        not re.fullmatch(r"[A-Za-z0-9_.-]+", unit_id)
                        or Path(file_name).name != file_name
                        or suffix not in allowed_suffixes
                    ):
                        raise ValueError("The image pack contains an unsafe or unsupported file entry.")
                    data = archive.read(file_name)
                    if QImage.fromData(data).isNull():
                        raise ValueError(f"The image for {unit_id} is not a readable image.")
                    destination = image_dir / f"{unit_id}{suffix}"
                    for old_suffix in allowed_suffixes:
                        old_path = image_dir / f"{unit_id}{old_suffix}"
                        if old_path.exists() and old_path != destination:
                            old_path.unlink()
                    destination.write_bytes(data)
                    installed += 1
                (image_dir / "manifest.json").write_text(
                    json.dumps(manifest, indent=2), encoding="utf-8"
                )
        except (OSError, zipfile.BadZipFile, KeyError, json.JSONDecodeError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Image pack installation failed", str(exc))
            return

        self._render_lance()
        QMessageBox.information(
            self, "Mech images installed",
            f"Installed {installed} mech image(s). Art and Sketch styles are available in Settings."
        )
        self._refresh_status(f"Installed {installed} mech image(s).")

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

    def open_psr(self, slot: int) -> None:
        mech = self.active_battle["mechs"][slot - 1] if self.active_battle else None
        if mech is None:
            QMessageBox.information(self, "No BattleMech selected", "Select a BattleMech before tracking a PSR.")
            return
        # Pilot skill is entered here until pilot settings are stored in battle state.
        PSRDialog(parent=self).exec()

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
        style = self.settings.value("display/mech_image_style", "art")
        for index, widget in enumerate(self.slots):
            widget.set_image_style(style)
            saved_unit = self.active_battle["mechs"][index] if self.active_battle else None
            widget.display_unit(saved_unit)

    def browse_catalogue(self) -> None:
        picker = UnitPicker(self.catalogue, self)
        picker.exec()

    def check_official_bv_updates(self) -> None:
        """Check exact MUL 2.0 unit pages, review changes, then apply them explicitly."""
        units = self.catalogue.search_units()
        self.statusBar().showMessage("Checking official Master Unit List 2.0 BV values…")
        QApplication.processEvents()
        try:
            records, failures = fetch_official_bv_updates(units)
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            self.statusBar().showMessage("Official BV check failed.")
            QMessageBox.critical(self, "Official BV update failed", str(exc))
            return

        current = {unit["unit_id"]: unit for unit in units}
        changed = [
            (current[item["unit_id"]], item)
            for item in records
            if current[item["unit_id"]].get("battle_value") != item["battle_value"]
        ]
        changed_ids = {
            item["unit_id"] for item in records
            if current[item["unit_id"]].get("battle_value") != item["battle_value"]
        }
        report_lines = []
        for item in records:
            unit = current[item["unit_id"]]
            old_value = unit.get("battle_value")
            status = "CHANGED" if item["unit_id"] in changed_ids else "UNCHANGED"
            report_lines.append(
                f"{status:9} {unit['chassis']} {unit['variant']}: "
                f"stored {old_value if old_value is not None else '—'} | "
                f"official {item['battle_value']} | {item['source_reference']}"
            )
        summary = (
            f"Successfully checked {len(records)} of {len(units)} catalogue variants "
            f"against Catalyst's current MUL 2.0.\\n"
            f"Changed: {len(changed)} | Unchanged: {len(records) - len(changed)} | "
            f"Unavailable / failed: {len(failures)}.\\n\\n"
            + "\\n".join(report_lines)
        )
        if failures:
            summary += "\\n\\nFAILED — left unchanged:\\n" + "\\n".join(failures)
        answer = QMessageBox.question(
            self, "Review Official BV2 Updates",
            summary + "\n\nApply the verified values and preserve their history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.statusBar().showMessage("Official BV check completed; no values changed.")
            return
        try:
            count = self.catalogue.import_official_bv_records(records)
        except (ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Official BV update failed", str(exc))
            return
        self.statusBar().showMessage(
            f"Official MUL 2.0 BV check complete: {count} variants verified; "
            f"{len(failures)} could not be checked."
        )
        if failures:
            QMessageBox.warning(
                self, "BV update partially completed",
                f"Updated {count} verified variants. The following were left unchanged:\n\n"
                + "\n".join(failures[:20]),
            )
        else:
            QMessageBox.information(
                self, "BV update complete",
                f"Verified and recorded official BV2 values for {count} catalogue variants.",
            )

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
        except RuntimeError:
            logger.exception("Could not display the startup failure dialog")
        return 1

    logger.info("Main window displayed successfully")
    exit_code = app.exec()
    logger.info("Application exited with code %s", exit_code)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run())
