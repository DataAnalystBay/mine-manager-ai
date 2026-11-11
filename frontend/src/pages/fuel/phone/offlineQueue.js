/*
 * Offline fill queue (Target Design M1/M2).
 *
 * Fills saved without signal wait in browser storage, per user, and are
 * sent in order when the signal returns. Each fill carries an id made on
 * the phone (client_ref): if a send is repeated, the server returns the
 * fill it already has instead of saving a second one.
 *
 * Plain functions with an injectable storage, so they can be tested
 * without a browser.
 */

export const QUEUE_EVENT = "mma-fuel-queue-changed";
const QUEUE_PREFIX = "mma_fuel_queue_v1:";
const META_PREFIX = "mma_fuel_queue_meta_v1:";

function defaultStorage() {
  try {
    return globalThis.localStorage || null;
  } catch {
    return null;
  }
}

function readJson(storage, key, fallback) {
  try {
    const raw = storage?.getItem(key);
    if (!raw) return fallback;
    const value = JSON.parse(raw);
    return value ?? fallback;
  } catch {
    return fallback;
  }
}

function writeJson(storage, key, value) {
  try {
    storage?.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

function notify() {
  try {
    globalThis.dispatchEvent?.(new Event(QUEUE_EVENT));
  } catch {
    /* no window (tests) */
  }
}

export function newClientRef() {
  try {
    if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  } catch {
    /* insecure context: fall through */
  }
  const random = Math.random().toString(36).slice(2, 12).padEnd(10, "0");
  return `q-${Date.now().toString(36)}-${random}`;
}

export function readQueue(userId, storage = defaultStorage()) {
  const items = readJson(storage, QUEUE_PREFIX + userId, []);
  return Array.isArray(items) ? items : [];
}

function writeQueue(userId, items, storage) {
  const ok = writeJson(storage, QUEUE_PREFIX + userId, items);
  notify();
  return ok;
}

export function readMeta(userId, storage = defaultStorage()) {
  return readJson(storage, META_PREFIX + userId, {});
}

export function waitingCount(userId, storage = defaultStorage()) {
  return readQueue(userId, storage).length;
}

/** Add a fill to the queue. `body` is the createFill payload. */
export function enqueue(userId, body, { storage = defaultStorage(), now = new Date(), clientRef } = {}) {
  const item = {
    client_ref: clientRef || body.client_ref || newClientRef(),
    recorded_at: body.recorded_at || now.toISOString(),
    body,
    status: "waiting",
    reason: null,
    queued_at: now.toISOString(),
  };
  item.body = { ...body, client_ref: item.client_ref, recorded_at: item.recorded_at, occurred_at: body.occurred_at || item.recorded_at };
  const items = readQueue(userId, storage);
  const ok = writeQueue(userId, [...items, item], storage);
  return ok ? item : null;
}

export function removeItem(userId, clientRef, storage = defaultStorage()) {
  writeQueue(userId, readQueue(userId, storage).filter((item) => item.client_ref !== clientRef), storage);
}

/** Change a fill marked "check" (e.g. a corrected meter) and wait to send again. */
export function updateItem(userId, clientRef, changes, storage = defaultStorage()) {
  const items = readQueue(userId, storage).map((item) =>
    item.client_ref === clientRef
      ? { ...item, body: { ...item.body, ...changes }, status: "waiting", reason: null }
      : item
  );
  writeQueue(userId, items, storage);
}

function isNetworkError(error) {
  return !error?.response || error?.fuelCode === "network" || (error.response.status >= 500 && error.response.status !== 501);
}

/**
 * Send waiting fills in order. `send(body)` posts one fill.
 * A network or server error stops the run (the rest wait for next time);
 * a rule refusal marks that fill "check" with the reason and goes on.
 */
export async function flush(userId, send, { storage = defaultStorage(), now = () => new Date() } = {}) {
  const result = { sent: 0, check: 0, stopped: false };
  for (const item of readQueue(userId, storage)) {
    if (item.status !== "waiting") continue;
    try {
      await send(item.body);
      removeItem(userId, item.client_ref, storage);
      writeJson(storage, META_PREFIX + userId, { ...readMeta(userId, storage), lastSentAt: now().toISOString() });
      result.sent += 1;
    } catch (error) {
      if (isNetworkError(error)) {
        result.stopped = true;
        break;
      }
      const items = readQueue(userId, storage).map((entry) =>
        entry.client_ref === item.client_ref
          ? { ...entry, status: "check", reason: error?.fuelCode || error?.userMessage || "rejected" }
          : entry
      );
      writeQueue(userId, items, storage);
      result.check += 1;
    }
  }
  return result;
}

/**
 * The checks the phone can run without signal, from cached data:
 * tank capacity, meter backwards / not moving, missing meter, and a
 * possible duplicate of a fill still waiting in the queue.
 */
export function offlineCheck({ unit, litres, meter, meterBroken, lastFill, queued = [], duplicateMinutes = 10, now = new Date() }) {
  const amount = Number(litres);
  const reading = meter === "" || meter === null || meter === undefined ? null : Number(meter);
  const perKm = unit?.usage_meter === "km";
  const check = {
    blocked: false,
    block_code: null,
    flags: [],
    status: "validated",
    meter_since_last: null,
    rate_since_last: null,
    rate_unit: perKm ? "l_per_100km" : "l_per_h",
    previous: lastFill ? { occurred_at: lastFill.at, litres: lastFill.litres, meter: lastFill.meter } : null,
    offline: true,
  };
  if (!(amount > 0)) return { ...check, blocked: true, block_code: "litres_not_positive" };
  if (unit?.fuel_tank_l && amount > Number(unit.fuel_tank_l)) return { ...check, blocked: true, block_code: "over_tank_capacity" };
  if (reading === null && !meterBroken) return { ...check, blocked: true, block_code: "meter_required" };

  if (meterBroken) check.flags.push("meter_broken");
  if (reading !== null && lastFill?.meter !== null && lastFill?.meter !== undefined) {
    const delta = reading - Number(lastFill.meter);
    if (delta < 0) check.flags.push("meter_backwards");
    else if (delta === 0) check.flags.push("meter_not_moving");
    else {
      check.meter_since_last = Math.round(delta * 10) / 10;
      check.rate_since_last = Math.round((amount / delta) * (perKm ? 100 : 1) * 10) / 10;
    }
  }
  const windowMs = duplicateMinutes * 60 * 1000;
  const twin = queued.find(
    (item) =>
      item.body?.equipment_id === unit?.id &&
      Number(item.body?.litres) === amount &&
      Math.abs(new Date(item.recorded_at).getTime() - now.getTime()) <= windowMs
  );
  if (twin) check.flags.push("possible_duplicate");
  if (check.flags.length) check.status = "needs_review";
  return check;
}
