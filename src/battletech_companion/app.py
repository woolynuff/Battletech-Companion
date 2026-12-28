"""Desktop application entry point."""

from __future__ import annotations

import sys

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QTabWidget


class MainWindow(QMainWindow):
    """Initial application shell; game systems are added in later milestones."""

    def __init__(self) -> None:
        super().__init__()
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
            "Classic BattleTech only | Physical dice | Development shell — calculations not yet enabled"
        )


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BattleTech Companion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
