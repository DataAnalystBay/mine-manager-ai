/*
 * Titles and one-line evidence for fuel anomalies (boards 01, 05).
 * The backend sends a kind plus numbers; the words come from the
 * Mongolian / English strings so no person is ever named in a title.
 */

export function money(value, t, n) {
  if (value === null || value === undefined) return "—";
  if (Math.abs(value) >= 1_000_000) return t("money.millions", { v: n(value / 1_000_000, 1) });
  return t("money.tugrik", { v: n(value, 0) });
}

export function signedPct(value, n, digits = 2) {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${n(Math.abs(value), digits)}`;
}

export function anomalyTitle(a, t, n, day) {
  const p = a.params || {};
  switch (a.kind) {
    case "stock_variance":
      return t(p.variance < 0 ? "anom.titles.stock_short" : "anom.titles.stock_over", {
        tank: p.tank,
        litres: n(Math.abs(p.variance), 0),
      });
    case "lph_above_baseline":
      return t("anom.titles.lph", { code: p.code, pct: n(p.pct, 0), since: day(p.since) });
    case "possible_duplicate":
      return t("anom.titles.duplicate", { code: p.code });
    case "meter_problem":
      return t(`anom.titles.${p.flag || "meter_not_moving"}`, { code: p.code });
    case "delivery_difference":
      return t(p.difference < 0 ? "anom.titles.delivery_short" : "anom.titles.delivery_over", {
        pct: n(Math.abs(p.difference_pct), 1),
        supplier: p.supplier || p.tank || "—",
      });
    case "late_entry":
      return t("anom.titles.late", { date: day(p.date), count: p.count });
    case "missing_dip":
      return t("anom.titles.missing_dip", { tank: p.tank, days: p.days });
    default:
      return a.kind;
  }
}

export function anomalyLine(a, t, n, day) {
  const p = a.params || {};
  switch (a.kind) {
    case "stock_variance":
      return t("anom.lines.stock", { date: day(p.date), pct: signedPct(p.variance_pct, n), tol: n(p.tolerance, 2) });
    case "lph_above_baseline":
      if (a.est_litres === null || a.est_litres === undefined) return null;
      return a.est_cost
        ? t("anom.lines.lph", { litres: n(a.est_litres, 0), cost: money(a.est_cost, t, n) })
        : t("anom.lines.lphNoCost", { litres: n(a.est_litres, 0) });
    case "possible_duplicate":
      return t("anom.lines.duplicate", { date: day(p.date), litres: n(p.litres, 0), minutes: p.minutes });
    case "meter_problem":
      return p.reading !== null && p.reading !== undefined
        ? t("anom.lines.meterReading", { fills: p.fills, since: day(p.since), reading: n(p.reading, 1) })
        : t("anom.lines.meter", { fills: p.fills, since: day(p.since) });
    case "delivery_difference":
      return t(p.difference < 0 ? "anom.lines.delivery" : "anom.lines.deliveryOver", {
        date: day(p.date),
        litres: n(Math.abs(p.difference), 0),
        invoiced: n(p.invoiced, 0),
      });
    case "missing_dip":
      return t("anom.lines.missing_dip", { since: day(p.since) });
    default:
      return null;
  }
}

export const SEVERITY_PILL = { high: "is-red", medium: "is-orange", low: "is-blue" };

export const KIND_GROUP = {
  stock_variance: "stock",
  lph_above_baseline: "lph",
  possible_duplicate: "data",
  meter_problem: "data",
  late_entry: "data",
  missing_dip: "data",
  delivery_difference: "delivery",
};
