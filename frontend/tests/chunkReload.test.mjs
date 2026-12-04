import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import test from "node:test";

import {
  CHUNK_RELOAD_KEY,
  createChunkReloadGuard,
  guardChunkImport,
  isChunkLoadError,
} from "../src/utils/chunkReload.js";

// What Chrome said on 2026-12-04 when the old Dashboard file was gone.
const CHROME_ERROR = new TypeError(
  "Failed to fetch dynamically imported module: https://minemanager.ai/assets/Dashboard-BG7ot62u.js"
);

function memoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key) => (values.has(key) ? values.get(key) : null),
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
    has: (key) => values.has(key),
  };
}

// One page load: a new guard reading the same sessionStorage.
function pageLoad(storage, options = {}) {
  const load = { reloads: 0 };
  load.guard = createChunkReloadGuard({
    storage,
    reload: () => {
      load.reloads += 1;
    },
    ...options,
  });
  return load;
}

const settlesWithin = (promise, ms) =>
  Promise.race([
    promise.then(() => true, () => true),
    new Promise((resolve) => setTimeout(() => resolve(false), ms)),
  ]);

test("missing-file errors from each browser are recognised, other errors are not", () => {
  for (const message of [
    CHROME_ERROR.message,
    "error loading dynamically imported module: https://minemanager.ai/assets/Fleet-1.js",
    "Importing a module script failed.",
    "Failed to load module script: Expected a JavaScript-or-Wasm module script but the server responded with a MIME type of \"text/html\".",
    "Unable to preload CSS for /assets/Dashboard-2.css",
  ]) {
    assert.equal(isChunkLoadError(new Error(message)), true, message);
  }

  assert.equal(isChunkLoadError(new TypeError("Cannot read properties of undefined")), false);
  assert.equal(isChunkLoadError(new Error("Request failed with status code 500")), false);
  assert.equal(isChunkLoadError(undefined), false);
});

test("the first failure reloads once and marks the reload", () => {
  const storage = memoryStorage();
  const load = pageLoad(storage);

  assert.equal(load.guard.startedByReload, false);
  assert.equal(load.guard.handle(CHROME_ERROR), "reload");
  assert.equal(load.reloads, 1);
  assert.equal(storage.has(CHUNK_RELOAD_KEY), true);

  // Several pages failing in the same load still reload only once.
  assert.equal(load.guard.handle(CHROME_ERROR), "reload");
  assert.equal(load.reloads, 1);
});

test("the load started by the reload shows the notice instead of reloading again", () => {
  const storage = memoryStorage();
  pageLoad(storage).guard.handle(CHROME_ERROR);

  const afterReload = pageLoad(storage);
  assert.equal(afterReload.guard.startedByReload, true);
  // The mark is cleared as soon as the app starts.
  assert.equal(storage.has(CHUNK_RELOAD_KEY), false);

  assert.equal(afterReload.guard.handle(CHROME_ERROR), "notice");
  assert.equal(afterReload.reloads, 0);
});

test("a file that stays missing never reloads in a loop", () => {
  const storage = memoryStorage();
  const outcomes = [];
  let automaticReloads = 0;

  for (let i = 0; i < 10; i += 1) {
    const load = pageLoad(storage);
    const outcome = load.guard.handle(CHROME_ERROR);
    outcomes.push(outcome);
    automaticReloads += load.reloads;

    // The person presses the notice's button; that reload counts as ours,
    // so the next load goes straight to the notice.
    if (outcome === "notice") load.guard.reloadFromNotice();
  }

  assert.equal(automaticReloads, 1);
  assert.deepEqual(outcomes, ["reload", ...Array(9).fill("notice")]);
});

test("a load that worked lets a later deploy reload once again", () => {
  const storage = memoryStorage();
  pageLoad(storage).guard.handle(CHROME_ERROR);

  // The reload brought the new version; the person reloads by hand later.
  pageLoad(storage);
  const later = pageLoad(storage);

  assert.equal(later.guard.startedByReload, false);
  assert.equal(later.guard.handle(CHROME_ERROR), "reload");
  assert.equal(later.reloads, 1);
});

test("without working storage or without signal it never reloads by itself", () => {
  const broken = {
    getItem() {
      throw new Error("SecurityError");
    },
    setItem() {
      throw new Error("SecurityError");
    },
    removeItem() {
      throw new Error("SecurityError");
    },
  };
  const noStorage = pageLoad(broken);
  assert.equal(noStorage.guard.handle(CHROME_ERROR), "notice");
  assert.equal(noStorage.reloads, 0);

  const missingStorage = pageLoad(null);
  assert.equal(missingStorage.guard.handle(CHROME_ERROR), "notice");
  assert.equal(missingStorage.reloads, 0);
  // The button still reloads.
  missingStorage.guard.reloadFromNotice();
  assert.equal(missingStorage.reloads, 1);

  const storage = memoryStorage();
  const offline = pageLoad(storage, { isOnline: () => false });
  assert.equal(offline.guard.handle(CHROME_ERROR), "notice");
  assert.equal(offline.reloads, 0);
  assert.equal(storage.has(CHUNK_RELOAD_KEY), false);
});

test("guarded imports pass pages through, wait for the reload, or give the notice", async () => {
  const Notice = () => null;
  const Page = () => null;

  const storage = memoryStorage();
  const first = pageLoad(storage);
  const guarded = (load, guard) => guardChunkImport(load, { guard, Notice })();

  assert.equal((await guarded(async () => ({ default: Page }), first.guard)).default, Page);

  const other = new Error("Page crashed while loading");
  await assert.rejects(guarded(() => Promise.reject(other), first.guard), other);
  assert.equal(first.reloads, 0);

  // First failure: reloads and never settles, so the loader stays up.
  const pending = guarded(() => Promise.reject(CHROME_ERROR), first.guard);
  assert.equal(await settlesWithin(pending, 20), false);
  assert.equal(first.reloads, 1);

  // After the reload: the page is replaced by the notice.
  const second = pageLoad(storage);
  const result = await guarded(() => Promise.reject(CHROME_ERROR), second.guard);
  assert.equal(result.default, Notice);
  assert.equal(second.reloads, 0);
});

async function sourceFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = await Promise.all(
    entries.map((entry) => {
      const path = new URL(entry.name + (entry.isDirectory() ? "/" : ""), directory);
      if (entry.isDirectory()) return sourceFiles(path);
      return /\.(js|jsx)$/.test(entry.name) ? [path] : [];
    })
  );
  return files.flat();
}

test("every lazily loaded page goes through lazyPage", async () => {
  const src = new URL("../src/", import.meta.url);
  const offenders = [];

  for (const file of await sourceFiles(src)) {
    if (file.pathname.endsWith("/utils/lazyPage.js")) continue;
    const source = await readFile(file, "utf8");
    if (/\blazy\s*\(/.test(source)) offenders.push(file.pathname);
  }

  assert.deepEqual(offenders, []);
});
