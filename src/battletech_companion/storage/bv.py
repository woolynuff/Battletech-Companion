"""Official Battle Value 2.0 retrieval from Catalyst's current MUL 2.0 site.

Only exact unit detail pages are read. The updater never scrapes the retired MUL,
infers variants, or treats Alpha Strike Point Values as Battle Value.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
import re
from typing import Any
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

MUL_HOST = "masterunitlist.battletech.com"
MUL_TITLE = "Catalyst Game Labs Master Unit List 2.0"


class _PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        value = data.strip()
        if value:
            self.parts.append(value)
            if self.in_title:
                self.title_parts.append(value)


def mul2_unit_url(metadata_reference: str) -> str:
    """Convert a legacy unit locator's slug to the current official MUL2 host."""
    parsed = urlparse(metadata_reference)
    slug = parsed.path.rstrip("/").split("/")[-1]
    if not slug or not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError(f"Cannot determine a safe MUL unit slug from {metadata_reference!r}.")
    return f"https://{MUL_HOST}/units/{slug}"


def parse_mul2_bv(html: str, expected_name: str) -> tuple[str, int]:
    """Read the page title and BV shown in the exact unit's Details section."""
    parser = _PageText()
    parser.feed(html)
    title = " ".join(parser.title_parts).strip()
    normalized_title = re.sub(r"\s*[·|—-]\s*BattleTech\s*$", "", title, flags=re.I).strip()
    if normalized_title.casefold() != expected_name.casefold():
        raise ValueError(
            f"MUL page identity mismatch: expected {expected_name!r}, got {title or 'no title'!r}."
        )
    text = " ".join(parser.parts)
    details_at = text.find("Details")
    if details_at < 0:
        raise ValueError(f"MUL page for {expected_name} has no Details section.")
    details = text[details_at:details_at + 1800]
    match = re.search(r"\bBV\s*([0-9][0-9,]*)\b", details)
    if match is None:
        raise ValueError(f"MUL page for {expected_name} has no published BV value.")
    return title, int(match.group(1).replace(",", ""))


def _fetch_one(unit: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    expected_name = f"{unit['chassis']} {unit['variant']}"
    try:
        reference = mul2_unit_url(unit.get("metadata_source_reference") or "")
        request = Request(
            reference,
            headers={
                "User-Agent": "BattleTech-Companion/4.0 (official BV2 update; personal tabletop tool)",
                "Accept": "text/html",
            },
        )
        with urlopen(request, timeout=8) as response:
            if response.status != 200:
                raise ValueError(f"HTTP status {response.status}")
            html = response.read(2_500_000).decode("utf-8", errors="replace")
        _title, value = parse_mul2_bv(html, expected_name)
        return ({
            "unit_id": unit["unit_id"],
            "battle_value": value,
            "source_title": MUL_TITLE,
            "source_reference": reference,
            "source_version": "MUL 2.0",
        }, None)
    except (OSError, URLError, ValueError, TimeoutError) as exc:
        return (None, f"{expected_name}: {exc}")


def fetch_official_bv_updates(
    units: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch exact current MUL2 BV2 values; failures never become guessed data."""
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records: list[dict[str, Any]] = []
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(_fetch_one, unit) for unit in units]
        for future in as_completed(futures):
            record, error = future.result()
            if record is not None:
                record["retrieved_at"] = retrieved_at
                records.append(record)
            elif error:
                failures.append(error)
    records.sort(key=lambda item: item["unit_id"])
    failures.sort()
    return records, failures
