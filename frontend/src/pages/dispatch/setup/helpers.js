import { useEffect, useState } from "react";

/*
 * Load data for a setup tab. Reloads when `reloadKey` changes and
 * keeps the previous data while the new request is in flight.
 * `loader` must be a stable function (an API call defined at module
 * level).
 */
export function useLoad(loader, reloadKey) {
  const [state, setState] = useState({ data: null, error: null, loaded: false });

  useEffect(() => {
    let alive = true;
    loader()
      .then((data) => {
        if (alive) setState({ data, error: null, loaded: true });
      })
      .catch((error) => {
        if (alive) setState((previous) => ({ ...previous, error, loaded: true }));
      });
    return () => {
      alive = false;
    };
  }, [loader, reloadKey]);

  return state;
}

/* "" or null -> null, else a number (form inputs keep strings). */
export const toNumber = (value) =>
  value === "" || value === null || value === undefined ? null : Number(value);

/* A number for an <input>, "" when unknown. */
export const toInput = (value) => (value === null || value === undefined ? "" : String(value));

/* "HH:MM" from "HH:MM:SS". */
export const hhmm = (value) => (value ? String(value).slice(0, 5) : "");

/* Today's date (YYYY-MM-DD) in the site's time zone. */
export function siteToday(timeZone) {
  try {
    return new Intl.DateTimeFormat("en-CA", { timeZone: timeZone || undefined }).format(new Date());
  } catch {
    return new Intl.DateTimeFormat("en-CA").format(new Date());
  }
}

/*
 * Status of one load factor: void, future, inForce (the one used for
 * today's trips) or replaced (an older row for the same material and
 * truck type).
 */
export function factorStatus(factor, all, today) {
  if (factor.is_void) return "void";
  if (factor.valid_from > today) return "future";
  const current = all
    .filter(
      (other) =>
        !other.is_void &&
        other.material_id === factor.material_id &&
        other.truck_model === factor.truck_model &&
        other.valid_from <= today
    )
    .sort((a, b) => (a.valid_from === b.valid_from ? b.id - a.id : a.valid_from < b.valid_from ? 1 : -1))[0];
  return current?.id === factor.id ? "inForce" : "replaced";
}

export const EQUIPMENT_CLASSES = ["haul_truck", "excavator", "loader", "dozer", "light_vehicle", "other"];
export const DISPATCH_ROLES = ["haul", "load", "support"];
export const POINT_KINDS = ["load", "dump", "fuel", "workshop", "other"];
export const POINT_STATUSES = ["active", "preparing", "inactive"];
export const MATERIAL_KINDS = ["ore", "waste", "other"];
export const DELAY_CATEGORIES = ["technical", "operating", "planned"];
export const DELAY_RECORDERS = ["checker", "driver", "dispatcher", "supervisor", "any"];
export const ALERT_SEVERITIES = ["critical", "warning", "info", "watch"];
export const ALERT_PEOPLE = [
  "dispatcher",
  "superintendent",
  "mine manager",
  "general manager",
  "maintenance lead",
  "safety officer",
];
export const ALERT_CHANNELS = ["board", "sound", "email", "sms"];
// Roles that can approve the shift report (decision D8, kept in Setup).
export const REPORT_APPROVERS = ["superintendent", "mine manager", "general manager", "administrator"];
export const SEVERITY_TONE = { critical: "bad", warning: "warn", info: "info", watch: undefined };
