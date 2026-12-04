# Mine Manager AI 1.1.2 — hotfix release notes and runbook

Release 1.1.2 is a small hotfix on top of 1.1.1 (`996b78c`). It changes only the
website and app (frontend). It has no migrations, no API change and no new
settings.

## Fix

**No more blank page after a deploy**
- Before: every build gives the page files new names, and Vercel keeps only the
  newest build. A tab left open across a deploy still asked for the old names.
  Vercel answered with `index.html` instead of the file, the browser refused it
  ("Expected a JavaScript-or-Wasm module script … MIME type of text/html",
  then "Failed to fetch dynamically imported module"), and the page stayed blank
  until a manual reload. This was seen in production on 2026-12-04 right after
  1.1.1: a tab opened on `/login` before the deploy signed in, then failed to
  load the old Dashboard file. It could happen on any deploy.
- Now: the first time a page's file is missing, the page reloads once and opens
  with the new build. If the reloaded page fails as well, a small notice
  replaces the blank screen, with a reload button. The page never reloads in a
  loop: a load started by this reload never reloads by itself again.
- Every lazily loaded page uses this, including the Dashboard's KPI detail
  dialog. A test fails if a new page bypasses it.
- The Fuel offline worker (`/fuel-sw.js`) no longer stores an HTML answer as if
  it were a page file. Its cache names are unchanged, so phones keep the files
  they have already stored.

## What customers notice

- After a deploy, an open tab reloads once by itself when they open another page,
  instead of going blank. Someone signed in stays signed in.
- If it still cannot load, they see:
  - EN: "A new version is available. Mine Manager AI has been updated. Reload
    the page to continue." and a **Reload** button.
  - MN: "Шинэ хувилбар гарлаа. Mine Manager AI шинэчлэгдсэн. Үргэлжлүүлэхийн
    тулд хуудсыг шинэчилнэ үү." and a **Шинэчлэх** button. ("ачаалах" is not
    used: it means loading a truck.)
- With no signal, a screen not yet opened once with signal shows "This page
  could not open offline" (the Fuel phone wording) instead of a blank page, and
  does not reload.
- Website pages show the notice in the website's language; the app shows it in
  the person's language.
- The sidebar shows `v1.1.2`.

## Known limits

- The deploy that ships 1.1.2 can still blank tabs that are open on 1.1.1 one
  last time; a manual reload fixes them. Deploys after 1.1.2 are covered.
- A tab that has already reloaded once after a deploy shows the notice on the
  next deploy instead of reloading by itself. This is what rules out a loop.
- `vercel.json` is unchanged on purpose (decided 2026-12-04): a missing
  `/assets/*` file still gets `index.html`.
- The Mongolian wording of the notice is still to be checked at the mine.

## Database

No migrations. `alembic current` stays at `c4e6f8a0b2d3`.

## Server settings

| Setting | Value |
|---|---|
| `APP_VERSION` (Render) | `1.1.2` (optional, see step 1; Render still shows `1.1.0`) |

## Release order

0. Merge the release branch into `main` (`merge: release 1.1.2 …`).
1. Optional, only to keep the API's reported version and `website/v2-premium` in
   step with `main`:
   - Render: set `APP_VERSION` to `1.1.2` with **Save only**. Only save when
     the editor shows the loaded values.
   - `git push origin main:website/v2-premium`. Render redeploys the same API
     code, and its root then reports `1.1.2`.
   Skipping this changes nothing for customers.
2. `git push origin main`. Vercel builds the website and app.
3. Check production:
   - website home, product and contact open
   - sign-in works and the Dashboard opens
   - the sidebar shows `v1.1.2`
   - on an `/app/` page, `fuel-sw.js` is active with scope `/app/`
   - the console shows no errors
4. Tag `v1.1.2` on the release commit and push the tag.

## Rollback

- **Website and app:** redeploy the previous Vercel production deployment
  (`996b78c`).
- **API:** nothing to undo. If step 1 was done, the Render deploy of `996b78c`
  runs the same code.
- **Database:** nothing to undo.

## Checks run for this release

On the release branch:
- `npm test` passes (62), 8 of them new in `frontend/tests/chunkReload.test.mjs`:
  one reload, then the notice; ten loads with a file that stays missing reload
  only once; no reload without storage or signal; a check that no page bypasses
  the guard.
- `npm run test:dashboard` passes (9 of 9).
- ESLint reports 0 problems, and the build succeeds.
- Browser check on the built app behind a local server that answers missing
  files the way Vercel does: with the Contact page's file removed while the tab
  stayed open, clicking Contact reloaded once and then showed the Mongolian
  notice. The button reloaded once more and showed the notice again (three
  requests for the missing file in all). With the file back, the button opened
  the page.
- Not checked: signing in to `/app` (no backend in that check), and Firefox or
  Safari (their error wording is matched, but not tested in those browsers).
- No backend code changed; the backend tests were not rerun.
