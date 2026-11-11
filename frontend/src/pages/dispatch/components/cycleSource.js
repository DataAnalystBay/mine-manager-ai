/*
 * T8: a route's reference cycle and where it came from (the 14-shift
 * median, this shift's median, or the route's set minimum, not measured).
 * Shown wherever the cycle is used: match factor, live lanes, move impact.
 */

const known = (minutes) => minutes !== null && minutes !== undefined;

/* "Cycle 18 min · route minimum, not measured" */
export function cycleText(d, number, minutes, source) {
  if (!known(minutes)) return null;
  return d("cycle.used", { min: number(minutes, 1), source: d(`cycle.sources.${source || "route_min"}`) });
}

/* "18 min (route minimum, not measured)" */
export function cycleShort(d, number, minutes, source) {
  if (!known(minutes)) return null;
  return d("cycle.short", { min: number(minutes, 1), source: d(`cycle.sources.${source || "route_min"}`) });
}
