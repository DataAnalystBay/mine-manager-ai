"""
Tank calibration charts: dipstick cm -> litres.

A chart is a list of [cm, litres] points sorted by cm. Readings
between points are interpolated linearly. Readings outside the
chart are refused instead of guessed.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation


class CalibrationError(ValueError):
    """Raised for an invalid chart or a reading outside it."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _to_decimal(value: str) -> Decimal:
    text = str(value).strip().replace(" ", "")
    # Accept a decimal comma only when there is no other comma use.
    if text.count(",") == 1 and "." not in text:
        text = text.replace(",", ".")
    return Decimal(text)


def validate_points(points: list) -> list[list[float]]:
    cleaned: list[tuple[Decimal, Decimal]] = []

    for item in points:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise CalibrationError(
                "chart_bad_row",
                "Each chart row must have two values: cm and litres",
            )
        try:
            cm = _to_decimal(item[0])
            litres = _to_decimal(item[1])
        except (InvalidOperation, ValueError) as exc:
            raise CalibrationError(
                "chart_bad_number",
                f"Chart row {item!r} is not a pair of numbers",
            ) from exc
        if cm < 0 or litres < 0:
            raise CalibrationError(
                "chart_negative",
                "Chart values cannot be negative",
            )
        cleaned.append((cm, litres))

    if len(cleaned) < 2:
        raise CalibrationError(
            "chart_too_short",
            "A calibration chart needs at least two rows",
        )

    cleaned.sort(key=lambda row: row[0])

    for (cm_a, l_a), (cm_b, l_b) in zip(cleaned, cleaned[1:]):
        if cm_b == cm_a:
            raise CalibrationError(
                "chart_duplicate_cm",
                f"The chart has two rows for {cm_a} cm",
            )
        if l_b < l_a:
            raise CalibrationError(
                "chart_not_increasing",
                "Litres must not go down as the dip in cm goes up",
            )

    return [[float(cm), float(litres)] for cm, litres in cleaned]


def parse_chart_csv(text: str) -> list[list[float]]:
    """
    Read a two-column chart (cm, litres). A header row, `;` or tab
    separators and a decimal comma are accepted.
    """

    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    rows: list[list[str]] = []
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        cells = [cell for cell in row if cell.strip() != ""]
        if not cells:
            continue
        rows.append(cells[:2])

    if rows:
        try:
            _to_decimal(rows[0][0])
        except (InvalidOperation, ValueError, IndexError):
            rows = rows[1:]  # header row

    return validate_points(rows)


def dip_to_litres(points: list, dip_cm) -> float:
    cm = Decimal(str(dip_cm))
    chart = [(Decimal(str(a)), Decimal(str(b))) for a, b in points]

    if not chart:
        raise CalibrationError("chart_missing", "The tank has no calibration chart")

    low_cm, high_cm = chart[0][0], chart[-1][0]
    if cm < low_cm or cm > high_cm:
        raise CalibrationError(
            "dip_outside_chart",
            f"{cm} cm is outside the chart ({low_cm}-{high_cm} cm)",
        )

    for (cm_a, l_a), (cm_b, l_b) in zip(chart, chart[1:]):
        if cm_a <= cm <= cm_b:
            share = (cm - cm_a) / (cm_b - cm_a)
            return float((l_a + share * (l_b - l_a)).quantize(Decimal("0.1")))

    return float(chart[-1][1])
