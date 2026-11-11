/*
 * What the phone keeps for working without signal: machines, tanks,
 * settings and each machine's last fill. Refreshed whenever online.
 * Every read and write is guarded; without storage the phone simply
 * works online only.
 */

const PREFIX = "mma_fuel_cache_v1:";

/** Whose queue and cache these are. The email, because it is there from the
 *  moment of login and without signal; the user id only arrives from the
 *  server after a page load, and fills must not change owner when it does. */
export function phoneUserKey(user) {
  return String(user?.email || user?.id || "anon").trim().toLowerCase();
}

export function readCache(userId) {
  try {
    const raw = globalThis.localStorage?.getItem(PREFIX + userId);
    const value = raw ? JSON.parse(raw) : null;
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

export function writeCache(userId, patch) {
  try {
    const next = { ...(readCache(userId) || {}), ...patch, savedAt: new Date().toISOString() };
    globalThis.localStorage?.setItem(PREFIX + userId, JSON.stringify(next));
    return next;
  } catch {
    return null;
  }
}

/** Latest fill with a meter reading per machine (list newest first),
 *  the same "previous fill" the server compares a new reading with. */
export function lastFillsFrom(items) {
  const out = {};
  for (const row of items || []) {
    if (!row.equipment_id || out[row.equipment_id] || row.status === "void") continue;
    const meter = row.meter_broken ? null : row.hour_meter ?? row.odometer ?? null;
    if (meter === null) continue;
    out[row.equipment_id] = { at: row.occurred_at, litres: row.litres, meter };
  }
  return out;
}

/** Remember a fill just saved (online or queued) as the machine's last. */
export function rememberFill(userId, body) {
  const cache = readCache(userId);
  if (!cache) return;
  const meter = body.meter_broken ? null : body.hour_meter ?? body.odometer ?? null;
  if (meter === null) return;
  writeCache(userId, {
    lastFills: {
      ...(cache.lastFills || {}),
      [body.equipment_id]: { at: body.occurred_at || body.recorded_at || new Date().toISOString(), litres: body.litres, meter },
    },
  });
}
