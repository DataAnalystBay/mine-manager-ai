/*
 * Times on the Dispatch pages are always shown and typed in the mine's
 * time zone (Setup), whatever the viewer's computer is set to. The API
 * takes and returns UTC ISO strings.
 */

const FALLBACK_ZONE = "Asia/Ulaanbaatar";

function parts(date, timeZone) {
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: timeZone || FALLBACK_ZONE,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const out = {};
  for (const part of formatter.formatToParts(date)) {
    if (part.type !== "literal") out[part.type] = part.value;
  }
  return out;
}

/* Minutes the zone is ahead of UTC at a moment. */
function offsetMinutes(date, timeZone) {
  const p = parts(date, timeZone);
  const asUtc = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second);
  return Math.round((asUtc - Math.floor(date.getTime() / 1000) * 1000) / 60000);
}

/* "14:20" */
export function hm(iso, timeZone) {
  if (!iso) return "";
  const p = parts(new Date(iso), timeZone);
  return `${p.hour}:${p.minute}`;
}

/* "11.10 20:00" (month.day as on the canvas) */
export function mdhm(iso, timeZone) {
  if (!iso) return "";
  const p = parts(new Date(iso), timeZone);
  return `${p.month}.${p.day} ${p.hour}:${p.minute}`;
}

/* "2026-11-10" */
export function siteDate(iso, timeZone) {
  const p = parts(iso ? new Date(iso) : new Date(), timeZone);
  return `${p.year}-${p.month}-${p.day}`;
}

/* A UTC ISO string for a site-local date ("2026-11-10") and time ("14:20"). */
export function fromSite(dateText, timeText, timeZone) {
  const [y, m, d] = dateText.split("-").map(Number);
  const [hh, mm] = timeText.split(":").map(Number);
  const guess = Date.UTC(y, m - 1, d, hh, mm);
  const offset = offsetMinutes(new Date(guess), timeZone);
  return new Date(guess - offset * 60000).toISOString();
}

/*
 * A time typed for a shift ("02:15") as a UTC ISO string: on the
 * shift's start date, or the next day when that would be before the
 * shift starts (night shifts).
 */
export function timeInShift(timeText, shift, timeZone) {
  if (!timeText || !shift) return null;
  const startDate = siteDate(shift.starts_at, timeZone);
  let value = fromSite(startDate, timeText, timeZone);
  if (new Date(value) < new Date(shift.starts_at)) {
    const next = new Date(`${startDate}T00:00:00Z`);
    next.setUTCDate(next.getUTCDate() + 1);
    value = fromSite(next.toISOString().slice(0, 10), timeText, timeZone);
  }
  return value;
}

/* Now as "HH:MM" in the site zone, or the shift's end if it is over. */
export function nowInShift(shift, timeZone) {
  const now = new Date();
  if (shift && new Date(shift.ends_at) < now) return hm(shift.ends_at, timeZone);
  if (shift && new Date(shift.starts_at) > now) return hm(shift.starts_at, timeZone);
  return hm(now.toISOString(), timeZone);
}

/* Minutes between two ISO strings (end defaults to now). */
export function minutesBetween(startIso, endIso) {
  const end = endIso ? new Date(endIso) : new Date();
  return Math.max(0, (end - new Date(startIso)) / 60000);
}
