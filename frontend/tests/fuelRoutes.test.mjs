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
