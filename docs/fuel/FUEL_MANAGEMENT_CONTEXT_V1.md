# Mine Manager AI — Fuel Management V1.0 Context

Status: Approved design; Phase 1 (foundation + recording) is being built on branch `feature/fuel-v1-phase1`.
Date: 2026-11-10
**Target Design:** https://claude.ai/artifact/UktqzsV8MGcskGUuCvGkCu, canvas version 17, Mongolian. The design was approved on 2026-11-10 and is the source of truth for screens, labels and flows. The canvas is private; share it from its Share menu.
UX test plan: https://claude.ai/artifact/PhMwB6kgMW18ZxwTncMsjX

This document is the product and UX context for the Fuel Management module. Read it before designing the schema, API or screens, and keep it up to date as decisions are made.

## 1. What the module does

Fuel Management records every litre that enters and leaves a mine's tanks, checks the books against measured stock, shows which equipment uses more fuel than it should, and turns verified losses into tracked actions with measured savings.

1. **Record:** fills, deliveries and tank transfers, entered on a phone or imported from Excel, each with equipment, hour meter, tank and person.
2. **Reconcile:** daily tank balance (opening + receipts − dispensed − transfers) against the measured dip reading. Differences outside tolerance open an investigation.
3. **Act:** anomalies get an owner, a due date and a before/after measurement, so savings are verified in litres and tögrög, not estimated.

Commercial position (proposed, not final): a standalone module at ₮650,000 per site per month plus ₮3,000,000 implementation. A mine must be able to use it **without Core Intelligence or Mine Dispatch**. The MVP needs no hardware.

## 2. Who uses it

| Role | Main jobs | Primary pages | Device |
| --- | --- | --- | --- |
| Fuel attendant | Record each fill: equipment, litres, hour meter, tank | M1 Mobile entry, M2 Today | Phone or tablet, often offline |
| Fuel / stores supervisor | Deliveries, dip readings, daily reconciliation, fix records | 02 Transactions, 03 Tanks, 07 Import | Desktop |
| Mine / operations manager | Watch fuel intensity, investigate anomalies, assign actions | 01 Overview, 04 Consumption, 05 Anomalies, 06 Actions | Desktop |
| Maintenance lead | Act on equipment-related anomalies | 05 Anomalies, 06 Actions | Desktop or tablet |
| Finance / cost controller | Fuel cost, supplier shortfalls, verified savings | 01 Overview, 03 Tanks (deliveries), 06 Actions | Desktop |
| General manager | One-screen status and savings | 01 Overview | Desktop or phone |
| Administrator | Equipment, tanks, prices, tolerances, permissions | 08 Setup | Desktop |

## 3. Data the module needs

| Dataset | Fields | Purpose |
| --- | --- | --- |
| Fuel deliveries | Date, supplier, tank, invoiced litres, received litres (dip before/after), price per litre, delivery reference | Supply and purchasing |
| Fuel dispensing (fills) | Date and time, equipment, litres, hour meter (or odometer), source tank, attendant, operator (optional), meter photo (optional) | Equipment consumption |
| Tank inventory | Tank, dip or gauge reading, time, measured by, calibration chart version; tank-to-tank transfers | Reconciliation |
| Equipment operations | Operating hours, idle hours (telematics only), tonnes hauled (production upload or Mine Dispatch) | Fuel efficiency |
| Master data | Equipment registry, unit fuel-tank capacity, tank capacities and calibration charts, fuel types, prices with effective dates, units, locations | Consistent records |

**Every record keeps:** its source (manual, Excel, API), import batch, status (validated, needs review, possible duplicate, corrected), the original values and the full correction history. Corrections never overwrite the original and always need a reason. Every record is scoped to company and mine.

## 4. Measurement rules (every page follows these)

- **Three measurements stay separate.** *Dispensed* is what left a tank into a machine. *Consumed* is what an engine burned, which needs telematics or tank-level data. *Inventory* is what is measured in a tank. Never derive one from another silently. The UI labels which one each number is.
- **Stock reconciliation.**
  - Expected closing = opening + receipts − dispensed − transfers out + transfers in
  - Variance = measured − expected
  - Variance % = variance ÷ expected closing stock (see open decision D1)
  - Outside tolerance (default ±0.5% per day) opens an investigation.
- **Fuel intensity.**
  - L/h = litres dispensed between two fills ÷ hour-meter hours between them (fill-to-fill)
  - L/t = litres ÷ tonnes hauled. Per truck only when Mine Dispatch trips exist; otherwise site level from production upload totals.
  - Light vehicles use L/100 km from the odometer.
- **Verified savings.** (Baseline intensity − post-action intensity) × actual hours × fuel price on the day. Before = the 14 days before the action. After = at least 7 days of fills. Counted only after a mine manager signs it off. Expected savings stay labelled as estimates.
- **Investigate, never accuse.** A variance starts an investigation with neutral wording. The product never labels a person or record as theft. AI suggests explanations and the checks that would confirm them, but it never edits records or stock.
- **Missing is not zero.** If a source isn't connected (telematics, tonnes, dip reading), the card says what's missing and how to add it instead of showing 0 or hiding the card.

## 5. Data sources by phase

| Phase | Sources |
| --- | --- |
| MVP | Manual entry on web and phone; Excel / CSV import with templates and column mapping; dip readings entered by the supervisor |
| Phase 2 | Offline phone entry with later sync; fuel dispenser / controller transactions; equipment telematics (hours, idle, fuel burned); Planning & Forecast page |
| Enterprise | Automatic tank gauges and sensors; ERP purchase and invoice data; Microsoft Fabric lakehouse history |

## 6. Pages

| # | Page | Question it answers | Main user | Phase |
| --- | --- | --- | --- | --- |
| 01 | Fuel Overview | How much fuel did we use and spend, and is anything wrong? | GM, managers | MVP |
| 02 | Fuel Transactions | Is every fill, delivery and transfer recorded correctly? | Supervisor | MVP |
| 03 | Tanks & Reconciliation | Does measured stock match the books? | Supervisor, finance | MVP |
| 04 | Fuel Consumption | Which equipment uses more fuel than it should? | Operations manager | MVP |
| 05 | Anomalies & AI Insights | What looks wrong, why might it be, and what should we check? | Managers, maintenance | MVP |
| 06 | Actions & Savings | Who is fixing it, and how much did we actually save? | Managers, finance | MVP |
| 07 | Import & Data Quality | Can we trust the data, and what needs fixing? | Supervisor, admin | MVP |
| 08 | Fuel Setup | Are equipment, tanks, prices and rules set up? | Administrator | MVP |
| 09 | Planning & Forecast | How much fuel will we need, and when should we reorder? | Managers, procurement | Phase 2 |
| M1–M2 | Mobile entry & Today | Can an attendant record a fill in under 20 seconds? | Fuel attendant | MVP (offline sync Phase 2) |

### Navigation

The sidebar keeps the current Core look (`frontend/src/layout/Sidebar.jsx`: background `#1B1917`, accent `#F97316`, active `#382316` with an orange left border). It adds a **module switcher** under the company logo that lists only the modules the mine has licensed. When Fuel Management is selected, the sidebar shows the Fuel pages in three groups: Operate (01–03), Analyze & act (04–06), Data & setup (07–09).

### 01 Fuel Overview
- Navy header card (same as Core's Mine Health card): fuel spend month to date, litres and price, % vs plan; the stock check status with a link to reconciliation; daily litres vs plan chart.
- KPI cards: fuel dispensed vs plan, fleet L/h vs baseline, haul L/t vs baseline, unexplained stock variance, open anomalies, verified savings. Each card says its source.
- Fuel by equipment class; units above baseline; AI fuel briefing with one suggested first step and a "suggestions only, no records changed" footer.
- Open anomalies, actions summary (open, overdue, verified), and a data trust card (quality score, items to review, manual vs Excel share, last import).

### 02 Fuel Transactions
- Tabs: Fills, Deliveries, Tank transfers, Needs review. Filters: search, dates, equipment class, tank, source, status.
- Table: time, equipment, litres, hour meter, hours since last fill, L/h, tank, attendant, source label, status label with a reason line (e.g. "Same hour meter as last fill").
- "New fill" side panel: equipment, litres, hour meter (shows last reading), time, tank, attendant (pre-filled), operator (optional), meter photo (optional). A live check shows hours since last fill and L/h against the class's expected range before saving. "Save" and "Save and add another".
- Record history: every correction with old → new value, who, when and reason. The original is kept.

### 03 Tanks & Reconciliation
- Site stock (measured), days of cover, next delivery, today's tank checks.
- One card per tank: level gauge, capacity, last dip, book stock, variance and status.
- Daily reconciliation for a selected tank and day, shown as the equation (opening + receipts − dispensed − transfers = expected) next to measured and variance vs tolerance.
- A neutral checklist before concluding: re-dip, compare the delivery dip before and after, check the bowser log and pump totalizer, temperature difference, leaks and calibration chart. Buttons: "Open investigation" and "Mark as explained…" (reason required).
- 7-day variance trend with the tolerance band, history table, and deliveries with invoiced vs received litres.

### 04 Fuel Consumption
- Equipment class chips; L/h, L/t and L/day toggle; period.
- A "How this is measured" banner: fill-to-fill, dispensed not burned.
- KPI cards: fleet L/h, haul L/t, fuel cost per tonne. The idle-fuel card is shown as "Not measured yet, needs telematics".
- Bar chart of units vs class baseline with a ±10% band (orange above +15%). Day vs night shift. "Where the numbers come from".
- Equipment table: hours, litres, L/h, baseline, vs baseline, tonnes, L/t, flag. A unit whose hour meter isn't moving shows "—" with the reason, not a number.

### 05 Anomalies & AI Insights
- List of open anomalies (severity, type, one-line evidence), plus recently closed items.
- Detail view: title, severity, status, detection rule, estimated extra fuel and cost.
- **What the data shows:** chart against baseline and alert line, key facts, and a link to the underlying records.
- **Possible explanations:** ranked (more likely / possible / less likely), each with "what would confirm it".
- **Suggested investigation:** numbered steps.
- Actions: "Create action", "Mark as explained…", "Dismiss with reason…". Footer: AI explanations are suggestions; they don't change records or decide who is responsible.
- Anomaly types in V1:
  - stock variance above tolerance
  - fuel per hour above baseline for N days
  - possible duplicate fill
  - hour meter going backwards or not moving
  - fill larger than the unit's fuel tank
  - delivery received below invoice
  - late entry
  - missing dip

### 06 Actions & Savings
- KPIs: open, overdue, verified savings this month, expected savings from open actions (labelled as an estimate).
- Board columns: Assigned → In progress → Measuring result → Verified. Each card shows its source anomaly, owner, due date and expected saving.
- Savings verification: before and after intensity, hours after, verified litres and ₮, the formula used, and who signed it off.
- When Core Intelligence is licensed, fuel actions also appear in Executive Actions.

### 07 Import & Data Quality
- Steps: Upload → Match columns → Check rows → Import.
- Column matching works with Mongolian headers (e.g. Огноо, Техник, Литр, Мото цаг, Сав, Түлшчин). The user can choose "Don't import" for a column. Date format and volume unit can be set.
- Equipment ID matching for unknown names, with suggestions (e.g. "MT86-4" → MT86-04). Matches are remembered.
- Row check summary: ready, will import as "Needs review", blocked. Duplicates are skipped by default.
- Quality scores per dataset and a checks table (missing values, duplicates, hour meter problems, fill larger than tank, late entry, missing dip), each linking to the records.
- Import history with rows imported, to review and skipped. A whole import can be undone, and the undo is logged.

### 08 Fuel Setup
- Tabs: Equipment, Tanks, Fuel prices, Rules & tolerances, Data sources, Permissions.
- Equipment fuel profiles come from the shared Equipment Registry: model, class, unit fuel-tank size, baseline, usage meter (hour meter or odometer), telematics link.
- How baselines are set: the class median of the last 30 days of validated fills. An admin can override it with a reason, and the change is logged.
- Tanks with calibration chart status; fuel price with effective dates; data sources with connection status (Dispatch and Core shown only when licensed); a permissions matrix.

### 09 Planning & Forecast (Phase 2)
- Month plan vs forecast, site stock, next order.
- Cumulative chart: actual, forecast range, plan.
- Reorder suggestion based on daily use, safety stock level and supplier lead time, with a "Create purchase request" button.
- What-if figures (haul distance, fuel price, a unit back to baseline) and a 4-week demand table by class.

### M1 Mobile fuel entry and M2 Today
- Large inputs (≥ 44 px targets); search or QR scan for the unit; recent-unit chips; litres and hour meter as the two big fields; tank as a 3-way choice; the same live check as the desktop form; optional pump meter photo; one "Save fill" button.
- Shows offline status and how many fills are waiting to send. Fills are saved on the phone first (offline sync is Phase 2).
- Today: count and litres for the day, a "Send now" banner, and each fill's state (waiting, sent, check). An item that needs a fix explains what to re-check in plain words.
- Site staff see Mongolian by default.

## 7. Core workflow

| Step | What happens | Page |
| --- | --- | --- |
| Detect | Rules flag stock variance, intensity above baseline, duplicates, stuck hour meters | 03, 04, 07 |
| Explain | AI shows the evidence and lists possible causes with the check that would confirm each | 05 |
| Decide | A manager marks it explained, dismisses it with a reason, or creates an action | 05 |
| Assign | Owner, due date, expected saving | 06 |
| Verify | Before/after intensity measured; a manager signs off the saving | 06 |

## 8. Fit with the current codebase

**Reuse:**

- **Login and roles:** `backend/app/auth`, `backend/app/models/user.py`. Every query is scoped by `company_id` and `mine_id`, like the existing `*_daily` tables.
- **Audit log:** `backend/app/models/audit_log.py`.
- **Excel upload flow:** `backend/app/routers/upload.py`, `frontend/src/pages/UploadReports.jsx`. These are the starting point for the import engine.
- **Executive Actions:** `backend/app/models/executive_action.py`, `frontend/src/pages/ExecutiveActions.jsx`.
- **EN / MN translations:** `frontend/src/i18n/translations.js`.
- **Look and layout:** the sidebar, page header and card styles in `frontend/src/pages/Dashboard.css` (page `#f4f7fb`, cards white with `#e8edf4` border and 18 px radius, navy header gradient `#10234f → #123c92 → #1645c8`, Inter).
- **Existing fuel KPI:** `fuel_efficiency` (L/t) is already defined in `backend/app/operation_profiles/coal_surface_profile.py`.

**New shared pieces needed (not Fuel-only):**

- **Equipment Registry:** one row per machine. Today `public.fleet_daily` holds one fleet-wide row per mine per day (availability, utilization only). Dispatch and Maintenance should reuse the registry.
- **Module licensing:** lets a mine have Fuel without Core, drives the sidebar module switcher, and hides links to unlicensed modules.
- **Import engine:** column mapping, ID matching memory, duplicate checks, error reports, undo per batch.
- **Phone entry screens:** offline sync in Phase 2.

## 9. Default rules and tolerances

| Rule | Default |
| --- | --- |
| Stock variance tolerance | ±0.5% of expected stock per tank per day |
| Fuel per hour alert | More than 15% above baseline for 3+ days |
| Duplicate window | Same unit and litres within 10 minutes |
| Late entry | Entered more than 24 h after the fill |
| Savings window | 14 days before; at least 7 days after |
| Baseline | Class median of the last 30 days of validated fills |

All are editable in Setup and every change is logged.

## 10. Design principles

- Same visual language as Core: dark sidebar, navy header card, white KPI cards.
- Evidence before conclusions: every alert opens to the records behind it.
- Every number says its source and method (dispensed, measured, telematics).
- Fast entry: big targets, few fields, last values pre-filled.
- Mongolian by default for site staff, English one tap away.
- Links to Dispatch or Core appear only when those modules are licensed.

## 11. Out of scope for V1

- IoT hardware supply or installation
- AI that changes stock or records by itself
- Predictive maintenance models
- Microsoft Fabric lakehouse
- Disciplinary or payroll workflows

## 12. Decisions

| # | Decision | Status |
| --- | --- | --- |
| D1 | Variance basis: % of expected stock, as designed | Default; confirm before Phase 2 reconciliation |
| D2 | Attendants: each has their own login with the **Fuel Attendant** role, on their own phone or a shared tablet logged in per shift | Decided 2026-11-10 |
| D3 | Offline: online first; the offline queue comes in Phase 5 | Decided 2026-11-10 |
| D4 | New-site baseline: manufacturer figure, or 14 days of fills (imported in Phase 2 or collected day by day) | Default |
| D5 | Language: Mongolian by default, English one tap away | Decided 2026-11-10 (Target Design is Mongolian) |
| D6 | Fuel price: one site price per fuel type, each with its own effective date | Default |

## 13. Build phases

| Phase | Delivers (Target Design boards) |
| --- | --- |
| 1 | Equipment Registry, Fuel licensing (`mine_modules`), Fuel Attendant role, 08 Setup, 02 Transactions, 10 First day (Fuel home), phone M1 New fill + M2 checks, M3 Today, M4 Dip |
| 2 | 03 Tanks & reconciliation, M5 Delivery, M6 End of shift, 07 Import & data quality |
| 3 | 04 Consumption, 01 Overview, 05 Anomalies & AI, 11 Close an investigation |
| 4 | 06 Actions & savings, 12 Monthly PDF and morning email |
| 5 | 09 Planning, offline queue, Wialon / telematics, dispenser and tank-gauge connectors |

**Phase 1 in the code:**

- **Backend:**
  - migration `f3a91c7d5b20_create_fuel_foundation`
  - `app/models/{module_license,equipment,fuel}.py`
  - `app/services/fuel/` (`validation.py` holds the fill rules)
  - `app/routers/{modules,equipment,fuel}.py`
  - tests in `backend/test_fuel_foundation.py` (rules and services) and `backend/test_fuel_api.py` (routes end to end)
- **Frontend:**
  - `src/pages/fuel/`, including `phone/` for M1–M4
  - `src/i18n/fuelTranslations.js`
  - the module switcher in `src/layout/ModuleSwitcher.jsx`
- **Switching Fuel on for a site:** `python -m app.scripts.enable_module --company "<company_settings name>" --mine "<mine_settings name>" --module fuel`.

**Known Phase 1 limits:**

- Attendants can still read core endpoints that need only a login, the same as viewers. The frontend sends attendants straight to phone entry.
- Times are shown in the default site zone (Ulaanbaatar).
