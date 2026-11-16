import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

// Normalise line endings so the source parsing below also works on a
// Windows checkout (core.autocrlf=true gives CRLF files).
const read = (path) =>
  readFile(new URL(path, import.meta.url), "utf8").then((text) => text.replace(/\r\n/g, "\n"));

test("Fuel desktop pages live under the authenticated app layout", async () => {
  const app = await read("../src/App.jsx");
  for (const child of ["fuel", "fuel/transactions", "fuel/setup"]) {
    assert.match(app, new RegExp(`path=['"]${child.replaceAll("/", "\\/")}['"]`));
  }
});

test("Fuel phone screens are protected and render without the sidebar", async () => {
  const app = await read("../src/App.jsx");
  assert.match(
    app,
    /path="\/app\/fuel\/phone"\s*element={\s*<ProtectedRoute>\s*<FuelAccess>\s*<PhoneLayout\s*\/>\s*<\/FuelAccess>\s*<\/ProtectedRoute>/
  );
  for (const child of ["new", "today", "dip"]) {
    assert.match(app, new RegExp(`<Route path="${child}" element={<Phone`));
  }
});

test("Fuel Attendants land on phone entry instead of the Core dashboard", async () => {
  const [app, login, roles] = await Promise.all([
    read("../src/App.jsx"),
    read("../src/pages/Login.jsx"),
    read("../src/utils/fuelRoles.js"),
  ]);
  assert.match(app, /isFuelAttendant\(user\?\.role\)/);
  assert.match(login, /navigate\(homePathForRole\(response\.role\)/);
  assert.match(roles, /FUEL_PHONE_HOME = "\/app\/fuel\/phone\/new"/);
});

test("Fuel strings exist in English and Mongolian with the same keys", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  const keys = (object, prefix = "") =>
    Object.entries(object).flatMap(([key, value]) =>
      value && typeof value === "object" ? keys(value, `${prefix}${key}.`) : [`${prefix}${key}`]
    );
  const en = keys(fuelTranslations.EN).sort();
  const mn = keys(fuelTranslations.MN).sort();
  assert.deepEqual(mn, en);
  assert.equal(fuelTranslations.MN.module.fuel, "Түлшний удирдлага");
});

test("every fuel rule code returned by the backend has a message", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  for (const code of [
    "litres_not_positive",
    "over_tank_capacity",
    "meter_required",
    "occurred_in_future",
    "chart_missing",
    "dip_outside_chart",
  ]) {
    assert.ok(fuelTranslations.EN.errors[code], code);
    assert.ok(fuelTranslations.MN.errors[code], code);
  }
  for (const flag of ["possible_duplicate", "meter_backwards", "meter_not_moving", "meter_broken", "late_entry"]) {
    assert.ok(fuelTranslations.MN.flags[flag], flag);
  }
});

/* Phase 2: tanks, import, delivery and end of shift ------------------ */

test("Phase 2 desktop pages and phone screens are routed", async () => {
  const app = await read("../src/App.jsx");
  for (const child of ["fuel/tanks", "fuel/import"]) {
    assert.match(app, new RegExp(`path=['"]${child.replaceAll("/", "\\/")}['"]`));
  }
  assert.match(app, /<Route path="delivery" element={<PhoneDelivery \/>} \/>/);
  assert.match(app, /<Route path="shift" element={<PhoneShiftClose \/>} \/>/);
});

test("the Fuel sidebar and phone menu link the Phase 2 screens", async () => {
  const [sidebar, layout, today] = await Promise.all([
    read("../src/layout/Sidebar.jsx"),
    read("../src/pages/fuel/phone/PhoneLayout.jsx"),
    read("../src/pages/fuel/phone/PhoneToday.jsx"),
  ]);
  assert.match(sidebar, /path: "\/app\/fuel\/tanks"/);
  assert.match(sidebar, /path: "\/app\/fuel\/import"/);
  for (const path of ["new", "dip", "delivery", "today"]) {
    assert.match(layout, new RegExp(`to="/app/fuel/phone/${path}"`));
  }
  assert.match(today, /to="\/app\/fuel\/phone\/shift"/);
});

test("every Phase 2 rule code and flag has a message in both languages", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  for (const code of [
    "confirmation_required",
    "dip_before_required",
    "dip_before_old",
    "delivery_not_received",
    "transfer_same_tank",
    "closing_dip_required",
    "shift_empty",
    "unknown_flag",
    "file_too_large",
    "file_type",
    "import_not_draft",
    "column_missing",
  ]) {
    assert.ok(fuelTranslations.EN.errors[code], code);
    assert.ok(fuelTranslations.MN.errors[code], code);
  }
  for (const flag of ["delivery_short", "delivery_over", "meter_missing"]) {
    assert.ok(fuelTranslations.EN.flags[flag], flag);
    assert.ok(fuelTranslations.MN.flags[flag], flag);
  }
  assert.equal(fuelTranslations.MN.nav.tanks, "Сав ба тулгалт");
  assert.equal(fuelTranslations.MN.phone.delivery, "Хүлээн авалт");
  assert.equal(fuelTranslations.EN.imp.steps.length, 4);
  assert.equal(fuelTranslations.MN.tanks.checks.length, fuelTranslations.EN.tanks.checks.length);
});

test("Phase 1 strings survive the Phase 2 merge", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  assert.ok(fuelTranslations.EN.nav.transactions);
  assert.ok(fuelTranslations.MN.phone.newFill);
  assert.ok(fuelTranslations.EN.errors.over_tank_capacity);
});

/* Phase 3: overview, consumption, anomalies ------------------------- */

test("Phase 3 pages are routed and grouped in the Fuel sidebar", async () => {
  const [app, sidebar] = await Promise.all([read("../src/App.jsx"), read("../src/layout/Sidebar.jsx")]);
  for (const child of ["fuel/first-day", "fuel/overview", "fuel/consumption", "fuel/anomalies"]) {
    assert.match(app, new RegExp(`path=['"]${child.replaceAll("/", "\/")}['"]`));
  }
  assert.match(app, /path="fuel"\s*element={\s*<FuelHome \/>/);
  for (const section of ["fuel.nav.operate", "fuel.nav.analyze", "fuel.nav.dataSetup"]) {
    assert.match(sidebar, new RegExp(`sectionKey: "${section.replaceAll(".", "\.")}"`));
  }
  assert.match(sidebar, /path: "\/app\/fuel\/consumption"/);
  assert.match(sidebar, /path: "\/app\/fuel\/anomalies"/);
});

test("every explanation, step and close reason code has Mongolian and English text", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  const source = await read("../../backend/app/services/fuel/explanations.py");
  const block = (name) => source.split(`${name}:`)[1].split("\n}\n")[0];
  const causes = [...block("CAUSES").matchAll(/\(\s*"([a-z_]+)",\s*lambda/g)].map((m) => m[1]);
  const confirms = [...block("CAUSES").matchAll(/,\s*"([a-z_]+)",?\s*\),/g)].map((m) => m[1]);
  const steps = [...block("STEPS").matchAll(/"([a-z_0-9]+)"/g)].map((m) => m[1]); // includes the kind keys, skipped below
  const reasons = [...block("CLOSE_REASONS").matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
  const dismiss = [...source.matchAll(/DISMISS_REASONS = \[([^\]]+)\]/g)].flatMap((m) => [...m[1].matchAll(/"([a-z_]+)"/g)].map((x) => x[1]));
  assert.ok(causes.length >= 20 && confirms.length >= 15, `${causes.length} causes, ${confirms.length} confirms`);
  const kinds = ["stock_variance", "lph_above_baseline", "possible_duplicate", "meter_problem", "delivery_difference", "late_entry", "missing_dip"];
  for (const lang of ["EN", "MN"]) {
    const anom = fuelTranslations[lang].anom;
    for (const code of causes) assert.equal(anom.causes[code]?.length, 2, `${lang} cause ${code}`);
    for (const code of confirms) assert.ok(anom.confirm[code], `${lang} confirm ${code}`);
    for (const code of steps.filter((s) => !kinds.includes(s))) assert.ok(anom.steps[code], `${lang} step ${code}`);
    for (const code of [...reasons.filter((r) => !kinds.includes(r)), ...dismiss, "unexplained_watch", "condition_gone"]) {
      assert.ok(anom.reasons[code], `${lang} reason ${code}`);
    }
    for (const kind of kinds) assert.ok(anom.kinds[kind], `${lang} kind ${kind}`);
  }
  assert.equal(fuelTranslations.MN.nav.anomalies, "Хэвийн бус байдал ба AI");
});

test("Phase 3 rule codes returned by the backend have messages", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  for (const code of [
    "close_reason_invalid",
    "close_note_required",
    "close_evidence_required",
    "evidence_invalid",
    "visibility_forbidden",
    "anomaly_closed",
    "baseline_reason_required",
    "range_too_long",
  ]) {
    assert.ok(fuelTranslations.EN.errors[code], code);
    assert.ok(fuelTranslations.MN.errors[code], code);
  }
});

/* Phase 4: actions, savings, monthly report, email ------------------ */

test("Phase 4 pages are routed and linked in the sidebar", async () => {
  const [app, sidebar, setup] = await Promise.all([
    read("../src/App.jsx"),
    read("../src/layout/Sidebar.jsx"),
    read("../src/pages/fuel/FuelSetup.jsx"),
  ]);
  for (const child of ["fuel/actions", "fuel/report"]) {
    assert.match(app, new RegExp(`path=['"]${child.replaceAll("/", "\/")}['"]`));
  }
  assert.match(sidebar, /path: "\/app\/fuel\/actions"/);
  assert.match(sidebar, /path: "\/app\/fuel\/report"/);
  assert.match(setup, /"email"/);
});

test("every Phase 4 rule code from the backend has Mongolian and English text", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  const sources = await Promise.all([
    read("../../backend/app/services/fuel/action_service.py"),
    read("../../backend/app/routers/fuel_reports.py"),
  ]);
  const codes = new Set(sources.flatMap((text) => [...text.matchAll(/_error\("([a-z_]+)"|"code": "([a-z_]+)"/g)].map((m) => m[1] || m[2])));
  assert.ok(codes.size >= 10, [...codes].join(","));
  for (const lang of ["EN", "MN"]) {
    for (const code of codes) assert.ok(fuelTranslations[lang].errors[code], `${lang} ${code}`);
    for (const status of ["assigned", "in_progress", "measuring", "verified"]) assert.ok(fuelTranslations[lang].act.columns[status]);
    for (const type of ["fuel_rate", "one_off", "none"]) assert.ok(fuelTranslations[lang].act.types[type]);
    assert.equal(fuelTranslations[lang].act.how.lines.length, 5);
  }
  assert.equal(fuelTranslations.MN.act.columns.measuring, "Үр дүнг хэмжиж буй");
});

/* Phase 5: offline fill queue --------------------------------------- */

function memoryStorage() {
  const data = new Map();
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => data.set(key, String(value)),
    removeItem: (key) => data.delete(key),
  };
}

test("offline fills are sent in order, once, and a refused one is kept to fix", async () => {
  const q = await import("../src/pages/fuel/phone/offlineQueue.js");
  const storage = memoryStorage();
  const now = new Date("2026-11-11T02:00:00Z");
  const a = q.enqueue(7, { equipment_id: 1, tank_id: 1, litres: 300, hour_meter: 1000 }, { storage, now });
  const b = q.enqueue(7, { equipment_id: 2, tank_id: 1, litres: 999, hour_meter: 50 }, { storage, now });
  const c = q.enqueue(7, { equipment_id: 3, tank_id: 1, litres: 200, hour_meter: 70 }, { storage, now });
  assert.equal(q.waitingCount(7, storage), 3);
  assert.equal(a.body.recorded_at, now.toISOString());
  assert.equal(a.body.occurred_at, now.toISOString());
  assert.notEqual(a.client_ref, b.client_ref);

  // The signal drops after the first send: the rest keep waiting.
  const sent = [];
  let calls = 0;
  const flaky = async (body) => {
    calls += 1;
    if (calls === 2) throw Object.assign(new Error("offline"), { fuelCode: "network" });
    sent.push(body.client_ref);
  };
  const first = await q.flush(7, flaky, { storage });
  assert.deepEqual([first.sent, first.stopped], [1, true]);
  assert.deepEqual(q.readQueue(7, storage).map((item) => item.client_ref), [b.client_ref, c.client_ref]);

  // Back online: the server refuses one (over tank capacity), sends the other.
  const server = async (body) => {
    if (body.litres > 450) throw Object.assign(new Error("blocked"), { response: { status: 422 }, fuelCode: "over_tank_capacity" });
    sent.push(body.client_ref);
  };
  const second = await q.flush(7, server, { storage });
  assert.deepEqual([second.sent, second.check], [1, 1]);
  const left = q.readQueue(7, storage);
  assert.equal(left.length, 1);
  assert.deepEqual([left[0].client_ref, left[0].status, left[0].reason], [b.client_ref, "check", "over_tank_capacity"]);
  assert.deepEqual(sent, [a.client_ref, c.client_ref]);

  // Fixed on the phone: waits again with the same id, so the server keeps it once.
  q.updateItem(7, b.client_ref, { litres: 400 }, storage);
  assert.equal(q.readQueue(7, storage)[0].status, "waiting");
  await q.flush(7, server, { storage });
  assert.equal(q.waitingCount(7, storage), 0);
  assert.deepEqual(sent, [a.client_ref, c.client_ref, b.client_ref]);
  assert.ok(q.readMeta(7, storage).lastSentAt);
  assert.equal(q.waitingCount(8, storage), 0); // per user
});

test("the phone's own checks catch the common mistakes without signal", async () => {
  const { offlineCheck } = await import("../src/pages/fuel/phone/offlineQueue.js");
  const unit = { id: 1, fuel_tank_l: 450, usage_meter: "hours" };
  const last = { at: "2026-11-10T22:00:00Z", litres: 320, meter: 1000 };
  assert.equal(offlineCheck({ unit, litres: 500, meter: 1010, lastFill: last }).block_code, "over_tank_capacity");
  assert.equal(offlineCheck({ unit, litres: 300, meter: "", lastFill: last }).block_code, "meter_required");
  assert.deepEqual(offlineCheck({ unit, litres: 300, meter: 990, lastFill: last }).flags, ["meter_backwards"]);
  assert.deepEqual(offlineCheck({ unit, litres: 300, meter: 1000, lastFill: last }).flags, ["meter_not_moving"]);
  const ok = offlineCheck({ unit, litres: 320, meter: 1010, lastFill: last });
  assert.deepEqual([ok.status, ok.rate_since_last, ok.meter_since_last], ["validated", 32, 10]);
  const now = new Date("2026-11-11T02:00:00Z");
  const queued = [{ body: { equipment_id: 1, litres: 320 }, recorded_at: "2026-11-11T01:55:00Z" }];
  assert.deepEqual(offlineCheck({ unit, litres: 320, meter: 1010, lastFill: last, queued, now }).flags, ["possible_duplicate"]);
});

/* Phase 5: planning and connectors ---------------------------------- */

test("Phase 5 pages are routed and linked", async () => {
  const [app, sidebar, setup] = await Promise.all([
    read("../src/App.jsx"),
    read("../src/layout/Sidebar.jsx"),
    read("../src/pages/fuel/FuelSetup.jsx"),
  ]);
  assert.match(app, /path=['"]fuel\/planning['"]/);
  assert.match(sidebar, /path: "\/app\/fuel\/planning"/);
  assert.match(setup, /"connectors"/);
  assert.match(setup, /<ConnectorsTab/);
  assert.doesNotMatch(setup, /setup\.dataSources/); // the placeholder list is gone
});

test("every Phase 5 rule code from the backend has Mongolian and English text", async () => {
  const { fuelTranslations } = await import("../src/i18n/fuelTranslations.js");
  const [connector, feed] = await Promise.all([
    read("../../backend/app/services/fuel/connector_service.py"),
    read("../../backend/app/services/fuel/feed_service.py"),
  ]);
  const errors = [...connector.matchAll(/_error\("([a-z_]+)"/g)].map((m) => m[1]);
  const reasons = [...feed.matchAll(/ItemError\("([a-z_]+)"\)/g)].map((m) => m[1]);
  assert.ok(new Set(errors).size >= 6, errors.join(","));
  assert.ok(new Set(reasons).size >= 8, reasons.join(","));
  for (const lang of ["EN", "MN"]) {
    const text = fuelTranslations[lang];
    for (const code of errors) assert.ok(text.errors[code], `${lang} ${code}`);
    for (const code of reasons) assert.ok(text.con.events.reasons[code], `${lang} ${code}`);
    for (const status of ["new", "ok", "error"]) assert.ok(text.con.wialon.statuses[status]);
    assert.ok(text.flags.telematics_mismatch);
    assert.ok(text.anom.titles.telematics_mismatch);
    assert.equal(text.qualityP5.telematics.length, 2);
  }
});

test("the feed key is shown once and the token never comes back", async () => {
  const [router, connector] = await Promise.all([
    read("../../backend/app/routers/fuel_feed.py"),
    read("../../backend/app/services/fuel/connector_service.py"),
  ]);
  assert.match(router, /"key": raw/);
  const serialize = connector.slice(connector.indexOf("def serialize("), connector.indexOf("# Wialon calls"));
  assert.doesNotMatch(serialize, /"token_encrypted"|_decrypt/);
});

test("the phone compares a new reading with the last fill that had a meter", async () => {
  const { lastFillsFrom } = await import("../src/pages/fuel/phone/fuelCache.js");
  const last = lastFillsFrom([
    { equipment_id: 1, occurred_at: "2026-11-11T04:00:00Z", litres: 120, hour_meter: null, meter_broken: false, status: "needs_review" },
    { equipment_id: 1, occurred_at: "2026-11-10T04:00:00Z", litres: 300, hour_meter: 1000, meter_broken: false, status: "validated" },
    { equipment_id: 1, occurred_at: "2026-11-09T04:00:00Z", litres: 290, hour_meter: 990, meter_broken: false, status: "validated" },
    { equipment_id: 2, occurred_at: "2026-11-10T04:00:00Z", litres: 200, hour_meter: 700, meter_broken: true, status: "needs_review" },
  ]);
  assert.deepEqual(last, { 1: { at: "2026-11-10T04:00:00Z", litres: 300, meter: 1000 } });
});

test("a phone's queue keeps its owner from login through a restart without signal", async () => {
  const { phoneUserKey } = await import("../src/pages/fuel/phone/fuelCache.js");
  const atLogin = { email: "Ganaa@Example.test", role: "Fuel Attendant" }; // no id yet
  const afterReload = { ...atLogin, id: 7 };
  assert.equal(phoneUserKey(atLogin), phoneUserKey(afterReload));
  const auth = await read("../src/context/AuthContext.jsx");
  assert.match(auth, /if \(error\?\.response\)/); // only a refusal ends the session
  for (const file of ["PhoneLayout", "PhoneNewFill", "PhoneToday"]) {
    assert.match(await read(`../src/pages/fuel/phone/${file}.jsx`), /phoneUserKey\(user\)/);
  }
});

test("Load Checkers are kept out of Fuel, Fuel Attendants out of Dispatch", async () => {
  const { availableAreas } = await import("../src/layout/moduleAreas.js");
  const { canUseFuel } = await import("../src/utils/fuelRoles.js");
  const all = { core: true, fuel: true, dispatch: true };
  const keys = (role) => availableAreas(all, role === "Administrator", role).map((area) => area.key);
  assert.deepEqual(keys("Load Checker"), ["core", "dispatch"]);
  assert.deepEqual(keys("Fuel Attendant"), ["core", "fuel"]);
  assert.deepEqual(keys("Dispatcher"), ["core", "fuel", "dispatch"]);
  assert.deepEqual(keys("Administrator"), ["core", "fuel", "dispatch", "data"]); // Data Management by role
  assert.equal(canUseFuel("load_checker"), false);
  assert.equal(canUseFuel("Viewer"), true);

  // Every Fuel page and the Fuel phone screens sit behind FuelAccess.
  const app = await read("../src/App.jsx");
  const start = app.indexOf("<FuelAccess>\n                    <Outlet />");
  const end = app.indexOf("</Route>", app.indexOf('path="fuel/import"'));
  assert.ok(start > 0 && end > start, "Fuel desktop routes wrapped in FuelAccess");
  const desktop = app.slice(start, end);
  for (const path of ["fuel", "fuel/overview", "fuel/consumption", "fuel/anomalies", "fuel/actions", "fuel/report", "fuel/planning", "fuel/transactions", "fuel/setup", "fuel/tanks", "fuel/import"]) {
    assert.ok(desktop.includes(`path="${path}"`), `${path} inside FuelAccess`);
  }
  assert.match(app, /<FuelAccess>\s*<PhoneLayout \/>\s*<\/FuelAccess>/);
});

test("the offline worker is only for the app, never the public website", async () => {
  const main = await read("../src/main.jsx");
  assert.match(main, /const APP_SCOPE = "\/app\/";/);
  assert.match(main, /window\.location\.pathname\.startsWith\(APP_SCOPE\)/);
  assert.match(main, /register\("\/fuel-sw\.js", \{ scope: APP_SCOPE \}\)/);
  assert.doesNotMatch(main, /register\("\/fuel-sw\.js"\)/);
});
