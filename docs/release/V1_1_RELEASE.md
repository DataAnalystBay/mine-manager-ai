# Mine Manager AI 1.1 — release notes and runbook

Release 1.1 ships three modules on top of Version 1.0.4:

- **Fuel Management V1** (phases 1–5): recording, tanks and dips, deliveries
  and transfers, anomalies, monthly plans, actions and savings, emails,
  offline phone fills, data feed and Wialon connector.
- **Mine Dispatch V1** (D0–D5): shift plans, live board, trips and delays
  from phones, Excel import, shift report and approval, alerts and emails,
  productivity.
- **Data Management** (Phase 1 and v2): sources with owners and due times,
  imports with checks, history and undo, data health, My work, the phone
  screen, first-day setup, and late-report emails.

It also includes role guards for the phone-only roles, one set of Mongolian
words across modules, and the pre-release fixes:

- No error on a site's first Data Management visit.
- No error when phones create the same Dispatch shift at once.
- The Users list survives an unusual stored email.
- MUI 9 layout props are applied again.
- ESLint reports 0 problems.

## What existing customers notice on day one

**Core**
- Core works as before.
- Fuel and Dispatch stay hidden: each is off at a site until it is switched on.

**Data Management**
- It appears for Superintendents and above at every site; it is not licensed per site.
- It sends nothing until a manager sets source owners.

**The Upload page**
- It now uses the Data Management engine.
- Every upload keeps history and can be undone.
- A file with errors is refused as a whole.

**Layout and language**
- Fixed layouts:
  - Settings shows two columns.
  - Headings regain their weight.
  - Rows in Users, System Health and the charts line up.
- A browser that never chose a language follows the company's language.

**User Management**
- New roles: Fuel Attendant, Dispatcher, Load Checker.

**Fuel's offline worker**
- It runs only inside the app (`/app/…`).
- Website visitors never install it.

## Database

There are 14 new migrations, in one straight line from `b7d2e4f6a8c1` (1.0.4) to `c4e6f8a0b2d3`.

They only create tables, or add optional or defaulted columns to the tables they create. So the database can be migrated while 1.0.4 is still running:

```bash
alembic current          # expect b7d2e4f6a8c1
alembic upgrade head
alembic current          # expect c4e6f8a0b2d3 (head)
```

Back up the database first.

## Server settings

Values belong in the hosting dashboard, never in the repository.

| Setting | Needed for |
|---|---|
| `APP_BASE_URL` | Links in Fuel, Dispatch and Data emails (public app address) |
| `MS_GRAPH_TENANT_ID`, `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`, `MS_GRAPH_SENDER` | Sending email. Without them, emails are logged as skipped |
| `FUEL_CONNECTOR_KEY` | Saving Wialon credentials (Fuel connectors only) |
| `APP_VERSION` | `1.1.0` |

## Switching a module on for a site

```bash
python -m app.scripts.enable_module --company "<company>" --mine "<mine>" --module fuel --dry-run
python -m app.scripts.enable_module --company "<company>" --mine "<mine>" --module fuel
```

Use `--module dispatch` for Mine Dispatch. Data Management needs no switch.

## Scheduled jobs (when a site uses the module)

| Command | Every | Docs |
|---|---|---|
| `python -m app.scripts.dispatch_notifications` | minute | `docs/dispatch/DISPATCH_NOTIFICATIONS.md` |
| `python -m app.scripts.data_notifications` | minute | `docs/data/DATA_NOTIFICATIONS.md` |
| `python -m app.scripts.fuel_notifications` | 15 minutes | `docs/fuel/FUEL_EMAIL_SCHEDULE.md` |
| `python -m app.scripts.fuel_connectors` | 15 minutes | `docs/fuel/FUEL_CONNECTORS.md` |

Run the three notification commands once with `--dry-run` first
(`fuel_connectors` has no dry run; check its log in Fuel Setup → Connectors instead).

None of them sends an email twice: each records what it sent in its own
email log. The two every-minute jobs also take a database lock, so a run
that overlaps the previous one does nothing.

## Rollback

- **Website and app:** redeploy the previous Vercel deployment.
- **API:** redeploy the previous Render deploy. Version 1.0.4 ignores the new tables.
- **Database:** nothing to undo, because the migrations only add. Restore the backup only if data is damaged.
- **Offline worker:** if it misbehaves, ship a `/fuel-sw.js` that unregisters itself.

## Checks run for this release

On the release commit:
- 442 backend tests pass.
- `npm test` passes (54).
- `npm run test:dashboard` passes (9 of 9).
- ESLint reports 0 problems, and the build succeeds.

Before the release, a browser sweep of Core, Fuel, Data Management, Dispatch, the public website and phone width found no console errors or failed requests.

The migrations were run up, down and up again on a copy with sample data.
