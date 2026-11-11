# Mine Dispatch: pilot server checklist (after D5)

For whoever runs the pilot server. Nothing here is done from the development branch: each step is a change on the pilot server or in the app's Setup, by someone with access to it. Do the steps in order and tick them off. Decision D5-4 in `DISPATCH_TECH_PLAN_V1.md`.

What the pilot runs: 03 Shift plan, 04 Trip log, 05 Delays, 07 Shift report, 01 Overview, 06 Productivity, and the read-only 02 Live board with truck moves from the side panel. The phone screens (M1–M5), drag and drop, the pit diagram and AI suggestions come in D6. Until then the dispatcher records loads by radio, or the checkers' sheets are imported from Excel.

## 1. Code and database

- [ ] Deploy the branch with D0–D5 (after Fuel Phase 5, whose migration comes first; Dispatch's first migration `e6b8d0f2a4c7` is re-pointed to Fuel's head when the branches merge).
- [ ] Take a database backup.
- [ ] `cd backend` then `python -m alembic upgrade head`. Check that `python -m alembic current` shows the Dispatch head (`d7f9b1c3e5a8` at D5, or the head after the merge).
- [ ] Run the backend tests on a copy, not on the pilot database (`python -m unittest discover -p "test_*.py"`).

## 2. Switch Dispatch on for the pilot mine

- [ ] `python -m app.scripts.enable_module --company "<company name>" --mine "<mine name>" --module dispatch --dry-run`, then again without `--dry-run`. This also creates the default Setup (shifts, crews, materials, delay reasons, alert rules).
- [ ] Sign in as an administrator. The module switcher shows **Mine Dispatch**.

## 3. Users and roles

Create the people in **Users** (one account each; no shared accounts):

| Person | Role | Sees first |
| --- | --- | --- |
| Dispatcher (each crew) | Dispatcher | 02 Live board |
| Shift supervisor | Superintendent | 01 Overview; plans 03, approves 07 |
| Mine manager, general manager | Mine Manager, General Manager | 01 Overview, 06, 07 and the morning email |
| Load checkers | Load Checker | phone screens from D6; for now nothing to do in the app |

- [ ] Every person who should get email has an email address on their account.

## 4. Setup (08 Setup, as administrator)

- [ ] **Equipment:** every haul truck with the Dispatch role *Haul* and its rated payload; every excavator with *Load*; loaders and dozers that only support with *Support*.
- [ ] **Points and routes:** load points (blocks), dump points (crusher, stockpiles, waste dumps) and the routes between them with the distance.
- [ ] **Materials and factors:** the materials and a **load factor** (tonnes per trip) per material and truck model. A trip without a factor has no tonnes, and the totals say so.
- [ ] **Shifts and crews:** shift times, crews, and the site time zone. **Report approvers** (who may approve 07; default Superintendent and above).
- [ ] **Delay reasons:** check the names and categories with the supervisors.
- [ ] **Alert rules:** thresholds, roles and channels. **Extra email addresses** for people without an account (for example a contractor's supervisor); they get email only when the rule's Email channel is on.
- [ ] The setup card on 01 Overview disappears when nothing is missing.

## 5. The plan sheet

- [ ] Ask the mine for one real shift plan sheet, one day of the trip log and one day of delays (tech plan, section 7.1).
- [ ] If their column names differ from the template, change only `backend/app/services/dispatch/import_columns.py` and redeploy.
- [ ] Import one plan through 03 → Import from Excel and check it against the sheet.

## 6. Email and the every-minute run

- [ ] Mail settings on the server: `MS_GRAPH_TENANT_ID`, `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`, `MS_GRAPH_SENDER`, and `APP_BASE_URL` for the links. Restart the backend.
- [ ] Schedule `python -m app.scripts.dispatch_notifications` **every minute** (cron or Task Scheduler with "Do not start a new instance"); see `DISPATCH_NOTIFICATIONS.md`, section 2.
- [ ] Check without sending: `python -m app.scripts.dispatch_notifications --dry-run` and `--preview-morning morning.html`.
- [ ] Switch the **morning email** on in Setup → Shifts → Settings, with its time (default 08:15) and roles.
- [ ] Send one test: 07 Shift report → Send by email, to a shift the approver can see. Check the send log (`GET /api/dispatch/email/log`) shows **sent**, not **skipped**.

## 7. Shadow shift

One full shift recorded in Dispatch alongside the mine's current paper or Excel method (tech plan, section 10.6).

- [ ] The supervisor plans and publishes the shift on 03 before it starts.
- [ ] The dispatcher keeps 02 Live board open and records every load and delay from the radio on 04 and 05; truck moves are made from the 02 side panel.
- [ ] At the end, the supervisor checks 07 against the paper totals (trips per excavator, tonnes by material, main delays), approves it, and the morning email arrives the next day.
- [ ] Write down each difference and its cause (a missed radio call, a wrong load factor, a truck on the wrong excavator). Fix the Setup data and run a second shadow shift if the totals differ by more than the mine accepts.

## 8. Before the mine usability test

- [ ] 01, 02, 06 and 07 checked on the mine's own screens (1366 px laptop, the control-room monitor) and on a phone at 375 px, light and dark, Mongolian and English.
- [ ] The answers to the open questions D1–D9 are collected (tech plan, section 11).
