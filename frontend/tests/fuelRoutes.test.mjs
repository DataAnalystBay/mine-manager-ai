import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = (path) => readFile(new URL(path, import.meta.url), "utf8");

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
    /path="\/app\/fuel\/phone"\s*element={\s*<ProtectedRoute>\s*<PhoneLayout\s*\/>\s*<\/ProtectedRoute>/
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
