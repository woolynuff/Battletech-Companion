"""Desktop application entry point."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from battletech_companion.battle import (
    SUPPORTED_RULESETS,
    load_battle,
    new_battle,
    save_battle,
    set_battle_mech,
)
from battletech_companion.storage.catalogue import Catalogue

RULESET_PROFILES = SUPPORTED_RULESETS
DEFAULT_RULESET_ID = "core_2026"
BATTLE_FILTER = "BattleTech Companion saves (*.btbattle *.json)"


class UnitPicker(QDialog):
    """Search and select one unit from the local official catalogue."""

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
            f"Tonnage: {unit.get('tonnage') or 'Unknown'} | BV: {unit.get('battle_value') or 'Unknown'}\n"
            f"Tech base: {unit.get('tech_base') or 'Unknown'} | "
            f"Record sheet: {unit['record_sheet_status']}\n"
            f"Source: {unit.get('source_title') or 'Not recorded'}"
        )

    def choose(self) -> None:
        current = self.results.currentItem()
        if current is None:
            return
        self.selected_unit = self.catalogue.get_unit(current.data(256))
        if self.selected_unit is not None:
            self.accept()


class MechSlot(QWidget):
    def __init__(self, slot: int, on_choose, on_clear, parent=None) -> None:
        super().__init__(parent)
        self.slot = slot
        self.on_choose = on_choose
        self.on_clear = on_clear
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
        layout.addStretch(1)

    def display_unit(self, unit: dict | None) -> None:
        if unit is None:
            self.identity.setText("Empty — choose a BattleMech from the catalogue.")
            return
        self.identity.setText(
            f"{unit['chassis']} {unit['variant']}\n"
            f"{unit.get('tonnage') or 'Unknown'} tons | "
            f"BV {unit.get('battle_value') or 'Unknown'} | "
            f"{unit.get('tech_base') or 'Tech base unknown'}\n"
            f"Record sheet status: {unit.get('record_sheet_status', 'unavailable')}\n"
            f"Catalogue ID: {unit['unit_id']}"
        )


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
        starter_path = Path(__file__).parent / "storage" / "starter_catalogue.json"
        try:
            self.catalogue.seed_if_empty(starter_path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            QMessageBox.critical(
                self, "Catalogue setup failed",
                f"The built-in starter catalogue could not be loaded.\\n\\n{exc}"
            )

        self.setWindowTitle("BattleTech Companion v4 — Development")
        self.resize(1100, 760)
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
        import_action = QAction("&Import Catalogue JSON…", self)
        import_action.triggered.connect(self.import_catalogue)
        database_menu.addAction(import_action)

        self.tabs = QTabWidget()
        self.slots: list[MechSlot] = []
        for index in range(1, 5):
            slot_widget = MechSlot(index, self.choose_mech, self.clear_mech)
            self.slots.append(slot_widget)
            self.tabs.addTab(slot_widget, f"Mech {index}")
        self.setCentralWidget(self.tabs)
        self._refresh_status()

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
            self._refresh_status(f"Selected {picker.selected_unit['chassis']} {picker.selected_unit['variant']} in slot {slot}.")

    def clear_mech(self, slot: int) -> None:
        if self.active_battle is None:
            return
        set_battle_mech(self.active_battle, slot, None)
        self._render_lance()
        self._refresh_status(f"Cleared lance slot {slot}.")

    def _render_lance(self) -> None:
        for index, widget in enumerate(self.slots):
            saved_unit = self.active_battle["mechs"][index] if self.active_battle else None
            widget.display_unit(saved_unit)

    def browse_catalogue(self) -> None:
        picker = UnitPicker(self.catalogue, self)
        picker.exec()

    def import_catalogue(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import Official Catalogue Metadata", str(Path.home()), "JSON files (*.json)"
        )
        if not filename:
            return
        try:
            payload = json.loads(Path(filename).read_text(encoding="utf-8"))
            if not isinstance(payload, list):
                raise TypeError("Catalogue import must be a JSON array of unit records.")
            count = self.catalogue.import_units(payload)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Catalogue import failed", str(exc))
            return
        QMessageBox.information(
            self, "Catalogue imported",
            f"Imported or updated {count} unit records. Existing battle saves were not changed."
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
            text = f"Active battle: {self.active_battle['name']} | Ruleset: {profile} | Lance: {count}/4"
        self.statusBar().showMessage(message or text)


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BattleTech Companion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
