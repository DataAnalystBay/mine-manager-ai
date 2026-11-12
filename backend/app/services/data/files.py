"""
Reading customer files, shared by every importer (Data Management,
Fuel, Dispatch).

* read_table: an .xlsx or .csv file -> header row + text rows.
* suggest_mapping: our fields -> the customer's columns, by header name.
* parse_number / parse_time / parse_datetime: the formats mines use
  ("1 234,5", Excel serial dates, DD.MM.YYYY ...).
* Resolver: names in the file ("MT86-4") -> our record IDs, remembering
  matches people confirmed.

Errors are HTTPException(detail={"code", "message"}) so each screen can
show its own translated message for the code.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional

import pandas as pd
from fastapi import HTTPException

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000

# field -> (required, header names in Mongolian / English)
FieldSpec = dict[str, tuple[bool, tuple[str, ...]]]


def file_error(code: str, message: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


# ------------------------------------------------------------
# Reading files and matching columns
# ------------------------------------------------------------

def norm_header(value: str) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[_:;/\\.]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def read_table(filename: str, raw: bytes) -> tuple[list[str], list[list[str]]]:
    if len(raw) > MAX_BYTES:
        raise file_error("file_too_large", "The file is larger than 5 MB", 413)
    name = (filename or "").lower()

    try:
        if name.endswith(".xlsx"):
            frame = pd.read_excel(io.BytesIO(raw), dtype=str, keep_default_na=False, engine="openpyxl")
        elif name.endswith(".csv") or name.endswith(".txt"):
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1251")
            try:
                delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
            except csv.Error:
                delimiter = ","
            frame = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, sep=delimiter)
        else:
            raise file_error("file_type", "Upload an .xlsx or .csv file (save .xls files as .xlsx first)")
    except HTTPException:
        raise
    except Exception as exc:  # unreadable or damaged file
        raise file_error("file_unreadable", "The file could not be read") from exc

    frame = frame.dropna(how="all")
    columns = [str(c).strip() for c in frame.columns]
    rows = [[str(v).strip() for v in record] for record in frame.itertuples(index=False, name=None)]
    rows = [r for r in rows if any(cell for cell in r)]
    if not rows:
        raise file_error("file_empty", "The file has no rows")
    if len(rows) > MAX_ROWS:
        raise file_error("file_too_many_rows", f"The file has more than {MAX_ROWS:,} rows")
    return columns, rows


def suggest_mapping(fields: FieldSpec, columns: list[str]) -> dict[str, Optional[int]]:
    """field -> column index. Exact header names first, then partial ones."""

    normalised = [norm_header(c) for c in columns]
    mapping: dict[str, Optional[int]] = {key: None for key in fields}
    used: set[int] = set()

    for key, (_required, names) in fields.items():
        for index, header in enumerate(normalised):
            if index not in used and header in names:
                mapping[key] = index
                used.add(index)
                break

    for key, (_required, names) in fields.items():
        if mapping[key] is not None:
            continue
        for name in sorted(names, key=len, reverse=True):
            if len(name) < 3:
                continue
            hit = next((i for i, h in enumerate(normalised) if i not in used and name in h), None)
            if hit is not None:
                mapping[key] = hit
                used.add(hit)
                break
    return mapping


# ------------------------------------------------------------
# Parsing values
# ------------------------------------------------------------

def parse_number(value: str) -> Optional[Decimal]:
    text = str(value or "").strip().replace(" ", "").replace(" ", "")
    if text == "" or text == "-":
        return None
    if "," in text and "." in text:
        text = text.replace(",", "")
    elif text.count(",") == 1:
        text = text.replace(",", ".")
    elif text.count(",") > 1:
        text = text.replace(",", "")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError("bad_number")


_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?")


def parse_time(value: str) -> Optional[time]:
    text = str(value or "").strip()
    if not text:
        return None
    match = _TIME_RE.match(text)
    if match:
        return time(int(match.group(1)) % 24, int(match.group(2)), int(match.group(3) or 0))
    try:
        fraction = float(text)  # Excel time as a fraction of a day
    except ValueError:
        raise ValueError("bad_time")
    if 0 <= fraction < 1:
        seconds = round(fraction * 86400)
        return time(seconds // 3600 % 24, seconds % 3600 // 60, seconds % 60)
    raise ValueError("bad_time")


def parse_datetime(value: str, date_format: str) -> datetime:
    text = str(value or "").strip()
    if not text:
        raise ValueError("missing_date")

    # Excel date cells come back as ISO text; Excel serial numbers as digits.
    iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?", text)
    if iso:
        y, m, d = int(iso.group(1)), int(iso.group(2)), int(iso.group(3))
        hh, mm, ss = int(iso.group(4) or 0), int(iso.group(5) or 0), int(iso.group(6) or 0)
        return datetime(y, m, d, hh, mm, ss)

    try:
        serial = float(text)
        if 20000 < serial < 80000:
            return datetime(1899, 12, 30) + timedelta(days=serial)
    except ValueError:
        pass

    parts = re.split(r"\s+", text, maxsplit=1)
    day_text, time_text = parts[0], (parts[1] if len(parts) > 1 else "")
    pieces = re.split(r"[./-]", day_text)
    if len(pieces) != 3:
        raise ValueError("bad_date")
    try:
        numbers = [int(p) for p in pieces]
    except ValueError:
        raise ValueError("bad_date")

    if date_format == "YYYY-MM-DD":
        y, m, d = numbers
    elif date_format == "MM/DD/YYYY":
        m, d, y = numbers
    else:
        d, m, y = numbers
    if y < 100:
        y += 2000
    try:
        result = datetime(y, m, d)
    except ValueError:
        raise ValueError("bad_date")
    if time_text:
        moment = parse_time(time_text)
        result = datetime.combine(result.date(), moment)
    return result


# ------------------------------------------------------------
# Matching names in the file to our IDs
# ------------------------------------------------------------

def canonical(value: str) -> str:
    """'MT86-04', 'mt86 4' and 'MT 86-4' all become 'MT|86|4'."""
    groups = re.findall(r"[^\W\d_]+|\d+", str(value or "").upper())
    return "|".join(str(int(g)) if g.isdigit() else g for g in groups)


def norm_value(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().upper())


@dataclass
class Resolver:
    kind: str
    by_code: dict[str, int]
    by_canonical: dict[str, int]
    aliases: dict[str, int]
    labels: dict[int, str]
    unknown: dict[str, dict] = field(default_factory=dict)

    def resolve(self, raw: str) -> Optional[int]:
        key = norm_value(raw)
        if not key:
            return None
        if key in self.aliases:
            return self.aliases[key]
        if key in self.by_code:
            return self.by_code[key]
        entry = self.unknown.setdefault(key, {"value": raw.strip(), "rows": 0, "suggestion": None})
        entry["rows"] += 1
        suggestion = self.by_canonical.get(canonical(raw))
        if suggestion is not None:
            entry["suggestion"] = {"id": suggestion, "code": self.labels[suggestion]}
        return None


# Older names, kept for the Fuel and Dispatch importers.
_norm_header = norm_header
_canonical = canonical
_norm_value = norm_value
