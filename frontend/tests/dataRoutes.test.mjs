import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const read = (path) => readFile(new URL(path, import.meta.url), "utf8");

function keys(tree, prefix = "") {
  return Object.entries(tree).flatMap(([key, value]) =>
    value && typeof value === "object" && !Array.isArray(value) ? keys(value, `${prefix}${key}.`) : [`${prefix}${key}`]
  );
}

test("Data Management pages are routed and in the sidebar", async () => {
  const [routes, app, nav, sidebar, areas, switcher] = await Promise.all([
    read("../src/pages/data/routes.jsx"),
    read("../src/App.jsx"),
    read("../src/layout/dataNav.js"),
    read("../src/layout/Sidebar.jsx"),
    read("../src/layout/moduleAreas.js"),
    read("../src/layout/ModuleSwitcher.jsx"),
  ]);
  assert.match(app, /dataAppRoutes\(\)/);
  assert.match(app, /dataPhoneRoutes\(\)/); // the phone screen sits outside the main layout
  assert.match(routes, /path="\/app\/data\/phone"/);
  assert.match(routes, /path="data" element={<DataHome \/>}/); // by role: My work or Data health
  assert.match(routes, /path="data\/first-day" element={<DataFirstDay \/>}/);
  const paths = [...nav.matchAll(/path: "\/app\/([^"]+)"/g)].map((m) => m[1]);
  assert.equal(paths.length, 8);
  for (const path of paths) {
    assert.match(routes, new RegExp(`path="${path.replaceAll("/", "\\/")}"`), path);
  }
  assert.match(sidebar, /area === "data"/);
  assert.match(sidebar, /"\/app\/data\/imports"/); // Core's "Upload reports" opens Imports
  assert.match(areas, /key: "data".*byRole: true/);
  assert.match(areas, /if \(area\.byRole\) return canUseData\(role\)/);
  assert.match(switcher, /availableAreas\(modules, isAdministrator, user\?\.role\)/);
});

test("Data Management text has the same keys in Mongolian and English", async () => {
  const { dataTranslations } = await import("../src/i18n/dataTranslations.js");
  const en = keys(dataTranslations.EN).sort();
  const mn = keys(dataTranslations.MN).sort();
  assert.deepEqual(mn, en);
  assert.equal(dataTranslations.MN.imports.steps.length, 4);
  const translations = await read("../src/i18n/translations.js");
  assert.match(translations, /translations\.MN\.data = dataTranslations\.MN/);
});

test("every code the Data Management backend returns has text in both languages", async () => {
  const { dataTranslations } = await import("../src/i18n/dataTranslations.js");
  const [checks, files, batch, health, router, datasets, setup] = await Promise.all([
    read("../../backend/app/services/data/checks.py"),
    read("../../backend/app/services/data/files.py"),
    read("../../backend/app/services/data/batch_service.py"),
    read("../../backend/app/services/data/health_service.py"),
    read("../../backend/app/routers/data.py"),
    read("../../backend/app/services/data/datasets.py"),
    read("../../backend/app/services/data/setup_service.py"),
  ]);
  const rules = new Set([...checks.matchAll(/Finding\("([a-z_]+)"/g)].map((m) => m[1]));
  const errors = new Set(
    [batch, health, router, files, setup].flatMap((text) => [...text.matchAll(/(?:error|file_error)\("([a-z_]+)"/g)].map((m) => m[1]))
  );
  const sources = [...health.matchAll(/^ {4}"((?:core|fuel|dispatch)\.[a-z_]+)": \(/gm)].map((m) => m[1]);
  const kpis = [...health.matchAll(/\{"key": "([a-z_]+)", "module"/g)].map((m) => m[1]);
  const datasetKeys = [...datasets.matchAll(/^ {4}"(core\.[a-z]+)": Dataset\(/gm)].map((m) => m[1]);
  const fields = [...datasets.matchAll(/Column\("([a-z_]+)"/g)].map((m) => m[1]);
  assert.ok(rules.size >= 12, [...rules].join(","));
  assert.ok(errors.size >= 15, [...errors].join(","));
  assert.equal(sources.length, 12);
  assert.ok(kpis.length >= 18);
  assert.equal(datasetKeys.length, 4);
  for (const lang of ["EN", "MN"]) {
    const text = dataTranslations[lang];
    for (const code of rules) assert.ok(text.rules[code], `${lang} rule ${code}`);
    for (const code of errors) assert.ok(text.errors[code], `${lang} error ${code}`);
    for (const key of sources) assert.ok(text.sources.names[key], `${lang} source ${key}`);
    for (const key of kpis) assert.equal(text.kpis.names[key]?.length, 2, `${lang} kpi ${key}`);
    for (const key of datasetKeys) assert.ok(text.datasets[key], `${lang} dataset ${key}`);
    for (const key of ["report_date", ...fields]) assert.ok(text.fields[key], `${lang} field ${key}`);
  }
});
