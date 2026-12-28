"""Desktop application entry point."""

from __future__ import annotations

import sys

from PySide6.QtCore import QSettings
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QTabWidget


RULESET_PROFILES = {
    "core_2026": "2026 Core Rulebook",
    "total_warfare": "Total Warfare",
    "battlemech_manual": "BattleMech Manual",
    "agoac": "A Game of Armored Combat",
}
DEFAULT_RULESET_ID = "core_2026"


class MainWindow(QMainWindow):
    """Initial application shell with a persistent new-battle ruleset preference."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("BattleTech Companion", "BattleTech Companion")
        self.setWindowTitle("BattleTech Companion v4 — Development")
        self.resize(1100, 760)

        file_menu = self.menuBar().addMenu("&File")
        for label in ("&New Active Battle", "&Save Active Battle", "&Open Active Battle"):
            action = QAction(label, self)
            action.setEnabled(False)
            file_menu.addAction(action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        settings_menu = self.menuBar().addMenu("&Settings")
        ruleset_menu = settings_menu.addMenu("Default ruleset for new battles")
        self.ruleset_actions = QActionGroup(self)
        self.ruleset_actions.setExclusive(True)
        self.ruleset_actions.triggered.connect(self._save_default_ruleset)
        self.ruleset_action_by_id: dict[str, QAction] = {}

        selected = self.settings.value("battle/default_ruleset", DEFAULT_RULESET_ID)
        if selected not in RULESET_PROFILES:
            selected = DEFAULT_RULESET_ID
        for profile_id, label in RULESET_PROFILES.items():
            action = QAction(label, self, checkable=True)
            action.setData(profile_id)
            action.setChecked(profile_id == selected)
            self.ruleset_actions.addAction(action)
            ruleset_menu.addAction(action)
            self.ruleset_action_by_id[profile_id] = action

        database_menu = self.menuBar().addMenu("&Database")
        browse_action = QAction("&Browse Official Catalogue", self)
        browse_action.setEnabled(False)
        database_menu.addAction(browse_action)

        tabs = QTabWidget()
        for index in range(1, 5):
            page = QLabel(
                f"Mech slot {index}\n\nNo BattleMech selected.\n"
                "The official catalogue and verified record-sheet data will be connected here."
            )
            page.setAlignment(page.alignment() | 0x84)
            tabs.addTab(page, f"Mech {index}")
        self.setCentralWidget(tabs)
        self.statusBar().showMessage(
            f"New-battle default: {RULESET_PROFILES[selected]} | "
            "Classic BattleTech only | Physical dice | Development shell"
        )

    def _save_default_ruleset(self, action: QAction) -> None:
        profile_id = action.data()
        if profile_id not in RULESET_PROFILES:
            return
        self.settings.setValue("battle/default_ruleset", profile_id)
        self.settings.sync()
        self.statusBar().showMessage(
            f"Default ruleset for new battles: {RULESET_PROFILES[profile_id]}"
        )


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BattleTech Companion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
