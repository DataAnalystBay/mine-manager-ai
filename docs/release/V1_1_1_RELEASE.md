# Mine Manager AI 1.1.1 — hotfix release notes and runbook

Release 1.1.1 is a small hotfix on top of 1.1.0 (`84a46ca`). It changes the Core
dashboard API and the executive KPI PDF. It has no migrations and no new settings.

## Fixes

**KPI detail reads only the signed-in site (security)**
- Before: the KPI detail endpoint (`/api/dashboard/kpi-detail`, opened from a KPI
  card) looked up daily rows by mine name only. Two companies whose mines share
  a name would see each other's KPI detail.
- Now: every one of its 16 queries filters by company and mine id. The mine name
  is display text only, and the "Oyu Tolgoi Surface" default is gone.

**The risk register loads again**
- Before: `/api/dashboard/risk-register` failed with an error (HTTP 500) on any
  open-pit or coal site whose ore was below 95% of plan. SX-EW sites were not
  affected.
- Now: it returns the production risk with the right title for the site.

**The executive KPI PDF uses the site's KPI detail**
- Before: the PDF's call to KPI detail was broken from the start (Sprint 10.14),
  so it never used it.
- Now: it calls KPI detail for the signed-in site. Root causes list that KPI's
  drivers, such as "Ore Plan Attainment", "Ore Actual" and "Ore Plan". The
  insight's business implication is the KPI's first standard recommendation.
- The safety PDF keeps its safety-score target of 100%. KPI detail's safety entry
  counts incidents (target 0), so the PDF takes only its drivers and
  recommendations.

## What customers notice

- The risk register opens on open-pit and coal sites that are below plan.
- KPI PDFs show the KPI's own drivers and recommendations. When KPI detail has no
  data for the site, the PDF falls back to the previous content: insights and
  priority actions.
- The sidebar shows `v1.1.1`. Through 1.1.0 it still showed `v1.0.4`.

## Database

No migrations. `alembic current` stays at `c4e6f8a0b2d3`. The Render pre-deploy
`alembic upgrade head` has nothing to apply.

## Server settings

| Setting | Value |
|---|---|
| `APP_VERSION` (Render) | `1.1.1` |

## Release order

1. Render: set `APP_VERSION` to `1.1.1` with **Save only**.
2. `git push origin main:website/v2-premium`. Render deploys the API.
3. Check the API:
   - its root reports `1.1.1`
   - as a General Manager, the risk register and a KPI detail open
4. `git push origin main`. Vercel builds the website and app.
5. Tag `v1.1.1` on the release commit and push the tag.

## Rollback

- **API:** redeploy the 1.1.0 Render deploy (`84a46ca`).
- **Website and app:** redeploy the previous Vercel production deployment (`84a46ca`).
- **Database:** nothing to undo.

## Checks run for this release

On the release commit:
- 452 backend tests pass (6 skipped), 10 of them new in
  `backend/test_dashboard_tenant_isolation.py`. Run on the code before the fix,
  those tests fail on cross-company KPI detail and on the risk register.
- `npm test` passes (54).
- `npm run test:dashboard` passes (9 of 9).
- ESLint reports 0 problems, and the build succeeds.
