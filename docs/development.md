# Development

## Requirements

- Python 3.11 or newer
- PySide6 6.6 or newer, below 7

## Run locally

Windows PowerShell:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    battletech-companion

Linux:

    python3.11 -m venv .venv
    source .venv/bin/activate
    python -m pip install -e ".[dev]"
    battletech-companion

## Tests

    python -m pytest
    python -m ruff check src tests

The first milestone is only the desktop shell and persistence schema. GATOR, PSR, damage, and critical calculations remain disabled until their Classic BattleTech rules and required record-sheet data have been verified.
