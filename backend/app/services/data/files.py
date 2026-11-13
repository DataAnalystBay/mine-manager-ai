"""
Reading customer files, shared by every importer (Data Management,
Fuel, Dispatch).

* read_table: an .xlsx or .csv file -> header row + text rows.
* read_sheet: the same for Data Management, which also chooses the sheet
  and the header row (and says when a person should confirm them).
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


HEADER_SCAN_ROWS = 10      # the header row is looked for in the first rows
TOP_COLUMNS = 12           # cells shown per row when choosing the header row
_DATE_LIKE = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})")


@dataclass
class Table:
    """A file as read for Data Management: the chosen sheet and header row."""

    columns: list[str]
    rows: list[list[str]]
    sheets: list[dict] = field(default_factory=list)     # Excel: [{name, rows, dated}]; CSV: []
    sheet: Optional[str] = None
    header_row: int = 1                                  # 1-based row in the sheet
    ask_sheet: bool = False                              # several sheets and nobody chose one
    ask_header: bool = False                             # header not on the first row and nobody chose it
    top: list[list[str]] = field(default_factory=list)   # the first rows as read, to choose the header row


def _cell(value) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return str(value).strip()


def _grids(filename: str, raw: bytes) -> dict[str, list[list[str]]]:
    """Every sheet of the file as rows of text cells, blank rows kept (so row numbers match)."""

    if len(raw) > MAX_BYTES:
        raise file_error("file_too_large", "The file is larger than 5 MB", 413)
    name = (filename or "").lower()
    try:
        if name.endswith(".xlsx"):
            frames = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None, dtype=str,
                                   keep_default_na=False, engine="openpyxl")
            return {str(sheet): [[_cell(v) for v in record] for record in frame.itertuples(index=False, name=None)]
                    for sheet, frame in frames.items()}
        if name.endswith(".csv") or name.endswith(".txt"):
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1251")
            try:
                delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
            except csv.Error:
                delimiter = ","
            return {"": [[_cell(v) for v in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]}
        raise file_error("file_type", "Upload an .xlsx or .csv file (save .xls files as .xlsx first)")
    except HTTPException:
        raise
    except Exception as exc:  # unreadable or damaged file
        raise file_error("file_unreadable", "The file could not be read") from exc


def _filled(row: list[str]) -> bool:
    return any(cell for cell in row)


def _header_score(fields: FieldSpec, row: list[str]) -> int:
    return sum(1 for index in suggest_mapping(fields, row).values() if index is not None)


def _best_header(fields: FieldSpec, grid: list[list[str]]) -> tuple[int, int]:
    """(row index, fields named) of the row in the first rows that names the most fields."""

    best = (-1, -1)
    for index, row in enumerate(grid[:HEADER_SCAN_ROWS]):
        if _filled(row):
            score = _header_score(fields, row)
            if score > best[1]:
                best = (index, score)
    return best


def _dated(grid: list[list[str]]) -> bool:
    """Some column holds dates (at least 3 of the first 40 rows)."""

    sample = grid[:40]
    width = max((len(r) for r in sample), default=0)
    return any(sum(1 for r in sample if c < len(r) and _DATE_LIKE.match(r[c])) >= 3 for c in range(width))


def read_sheet(filename: str, raw: bytes, *, sheet: Optional[str] = None, header_row: Optional[int] = None,
               fields: Optional[FieldSpec] = None) -> Table:
    """
    Read an .xlsx or .csv file for Data Management. With several sheets and
    none chosen, the sheet that names the most of `fields` (then one with
    dates, then the longest) is suggested; with no header on the first row,
    the row in the first 10 that names the most fields is suggested.
    """

    grids = _grids(filename, raw)
    names = list(grids)
    excel = names != [""]
    if sheet is not None:
        if sheet not in grids:
            raise file_error("sheet_missing", "This sheet is not in the file")
        chosen = sheet
    elif len(names) > 1:
        def rank(n: str):
            grid = grids[n]
            if not any(_filled(r) for r in grid):
                return (-1, 0, 0)
            score = _best_header(fields, grid)[1] if fields else 0
            return (score, 1 if _dated(grid) else 0, sum(1 for r in grid if _filled(r)))

        chosen = max(names, key=rank)
    else:
        chosen = names[0]

    grid = grids[chosen]
    filled = [i for i, r in enumerate(grid) if _filled(r)]
    if not filled:
        raise file_error("file_empty", "The file has no rows")
    ask_header = False
    if header_row is not None:
        if not 1 <= header_row <= min(HEADER_SCAN_ROWS, len(grid)) or not _filled(grid[header_row - 1]):
            raise file_error("header_row_invalid", "Choose one of the first 10 rows")
        index = header_row - 1
    else:
        index = filled[0]
        if fields:
            best, score = _best_header(fields, grid)
            if best != index and score >= 2 and score > _header_score(fields, grid[index]):
                index, ask_header = best, True

    header = grid[index]
    body = [r for r in grid[index + 1:] if _filled(r)]
    width = max([len(header)] + [len(r) for r in body])
    while width and not (width - 1 < len(header) and header[width - 1]) and not any(width - 1 < len(r) and r[width - 1] for r in body):
        width -= 1
    columns = [(header[i] if i < len(header) else "") or f"Unnamed: {i}" for i in range(width)]
    rows = [[r[i] if i < len(r) else "" for i in range(width)] for r in body]
    if not rows:
        raise file_error("file_empty", "The file has no rows")
    if len(rows) > MAX_ROWS:
        raise file_error("file_too_many_rows", f"The file has more than {MAX_ROWS:,} rows")
    return Table(
        columns=columns,
        rows=rows,
        sheets=[{"name": n, "rows": sum(1 for r in grids[n] if _filled(r)), "dated": _dated(grids[n])} for n in names] if excel else [],
        sheet=chosen if excel else None,
        header_row=index + 1,
        ask_sheet=excel and len(names) > 1 and sheet is None,
        ask_header=ask_header,
        top=[[cell[:40] for cell in r[:TOP_COLUMNS]] for r in grid[:HEADER_SCAN_ROWS]],
    )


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
