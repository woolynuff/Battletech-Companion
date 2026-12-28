"""Desktop application entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QLabel, QMainWindow, QMessageBox, QTabWidget
)

from battletech_companion.battle import (
    SUPPORTED_RULESETS, load_battle, new_battle, save_battle,
)

RULESET_PROFILES = SUPPORTED_RULESETS
DEFAULT_RULESET_ID = "core_2026"
BATTLE_FILTER = "BattleTech Companion saves (*.btbattle *.json)"


class MainWindow(QMainWindow):
    """Desktop shell with per-battle ruleset snapshots and JSON save files."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("BattleTech Companion", "BattleTech Companion")
        self.active_battle: dict | None = None
        self.active_battle_path: Path | None = None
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
        browse_action.setEnabled(False)
        database_menu.addAction(browse_action)

        self.tabs = QTabWidget()
        for index in range(1, 5):
            page = QLabel(
                f"Mech slot {index}\n\nNo BattleMech selected.\n"
                "Official catalogue and verified record-sheet data will be connected here."
            )
            page.setAlignment(page.alignment() | 0x84)
            self.tabs.addTab(page, f"Mech {index}")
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
        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)
        self._refresh_status("New battle created.")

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
        self.save_action.setEnabled(True)
        self.save_as_action.setEnabled(True)
        self._refresh_status(f"Opened: {self.active_battle_path.name}")

    def _refresh_status(self, message: str | None = None) -> None:
        if self.active_battle is None:
            default_id = self._default_ruleset()
            text = f"No active battle | New-battle default: {RULESET_PROFILES[default_id]}"
        else:
            profile = self.active_battle["ruleset"]["name"]
            text = f"Active battle: {self.active_battle['name']} | Ruleset: {profile}"
        self.statusBar().showMessage(message or text)


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BattleTech Companion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
