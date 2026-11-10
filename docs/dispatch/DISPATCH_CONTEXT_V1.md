# Mine Manager AI — Mine Dispatch V1.0 Context

Status: Target Design v1 approved; read-only audit and development plan done, no code yet. Branch `docs/dispatch-v1-plan`.
Date: 2026-11-10
**Target Design:** https://claude.ai/artifact/NVZjnLAEoQBGhUGsQNShAa ("Уурхайн диспетчер UX"), Mongolian, approved on 2026-11-10 as Target Design v1. It is the source of truth for screens, labels and flows, within the limits below. The canvas is private; share it from its Share menu.
UX test plan (to run at the mine): https://claude.ai/artifact/3pGKkq791yLhD9CVENRa3W
Technical plan: [DISPATCH_TECH_PLAN_V1.md](DISPATCH_TECH_PLAN_V1.md)

This document is the product and UX context for the Mine Dispatch module. Read it before designing the schema, API or screens, and keep it up to date as decisions are made.

**What is stable and what is provisional (approval terms, 2026-11-10):**

| Stable: build now | Provisional: confirmed only after the mine usability test |
| --- | --- |
| The data model and the measurement rules (section 4) | Phones M1–M5, including M5 offline queue and sync conflict |
| The shared equipment fields: role, nominal payload, driver phone | 02 Live board interactions: pointer drag-and-drop with an impact preview, the AI suggestion, the alert panel |
| 03 Shift plan, 04 Trip log, 05 Delays, 07 Shift report | 09 Pit diagram and 10 GPS map (10 depends on D9) |
| 08 Setup, including alert rules | The Mongolian wording (a words check is part of the test) |
| The shell: shared sidebar, module switcher, light and dark themes | |

01 Overview and 06 Productivity are not in either list. The plan treats them as read-only pages whose numbers follow the stable rules, built after the stable boards (see the tech plan, decision T6).

## 1. What the module does

Mine Dispatch plans each shift, assigns trucks to excavators, records every load and delay from the field, and closes the shift with an approved report.

1. **Plan:** for each shift, set each excavator's block, material, dump point, trucks and drivers. Copy the previous shift and edit it.
2. **Assign:** the dispatcher sees every truck's state on the live board. When a truck breaks down or a queue builds, the dispatcher moves trucks between excavators. Alert rules warn early. AI suggests a move; the dispatcher decides.
3. **Record:** a load checker (бүртгэгч) next to each excavator records each load with one tap on a phone. Delays are started and ended with a reason. Loads are kept on the phone when there is no signal.
4. **Report and improve:** at the end of the shift the shift supervisor (ээлжийн мастер) approves the report, and a morning email goes out. Productivity pages show losses through cycle time, queues and match factor.

Commercial position (proposed, not final): a standalone module at ₮650,000 per site per month plus ₮8,500,000 implementation, with the fluorspar mine as the first reference customer. This conflicts with `docs/commercial/PRICING_FRAMEWORK_V1.md` (USD, annual, Dispatch listed only as custom integration work); confirm which is current. A mine must be able to use Dispatch **without Core Intelligence or Fuel Management**. The MVP needs no GPS or other hardware.

Sample customer (canvas data): Жоншны уурхай ХХК, Төв карьер (an open-pit fluorspar mine). 8 MT86 dump trucks (MT86-01…08), 3 SDLG excavators: EX-01 loads ore (жоншны хүдэр) to the crusher, EX-02 and EX-03 load waste (хөрс) to waste dumps. Support equipment: LG-01 loader, BD-01 dozer. Day shift 08:00–20:00, night shift 20:00–08:00, crews A and B. Nominal load: 42 t ore, 38 t waste per MT86 trip until a scale is connected.

## 2. Who uses it

| Role (Mongolian) | Main jobs | Primary pages | Device |
| --- | --- | --- | --- |
| Dispatcher (Диспетчер) | Keeps the live board open all shift. Assigns trucks, enters delays and trips reported by radio, confirms dumps, fixes trips | 02 Live board, 04 Trip log, 05 Delays, 09 Pit diagram | Desktop, large screen |
| Load checker (Ачилтын бүртгэгч) | Stands next to an excavator and records each load; starts and ends delays; sends the shift summary | M1 Load, M2 Delay, M3 Shift summary, M5 Offline queue | Phone or tablet; gloves, cold, signal drops |
| Driver / operator (Жолооч, машинист) | Sees the current task, confirms a reassignment message, may start a delay. Optional, not required in the MVP | M4 Driver task | Phone or tablet in the cab |
| Shift supervisor (Ээлжийн мастер) | Writes and publishes the shift plan; checks and approves the shift report; hands over to the next shift | 03 Shift plan, 07 Shift report | Desktop |
| Mine manager, general manager (Уурхайн дарга, ерөнхий менежер) | Reads the overview, productivity and the morning report. Read-only on the live board | 01 Overview, 06 Productivity, 07 Shift report | Desktop, phone, email |
| Maintenance lead (Засварын ахлах) | Receives breakdown notices, accepts them and gives a ready time | 05 Delays (notice), email or SMS | Phone, email |
| Administrator (Админ) | Equipment, load and dump points, materials and load factors, routes, shifts and crews, delay reasons, alert rules, permissions | 08 Setup | Desktop |

Proposed mapping to system roles (tech plan decision T3): Dispatcher and Load Checker become new roles, the shift supervisor uses the existing Superintendent role, and Haul Driver is added only with the driver phone. Every user has one role, as today.

## 3. Data the module needs

| Dataset | Fields | Purpose |
| --- | --- | --- |
| Shifts and crews | Shift pattern (day, night, start, end), crew (A, B), supervisor, dispatcher, the shift instance (date, status) | Every record belongs to one shift |
| Shift plan | Per excavator: block and bench, material, dump point, route, operator, load checker, trucks and drivers, planned trips and tonnes; planned delays (handover, meals, blasting); handover notes; version, draft or published | The plan the board compares against |
| Assignments | Truck → excavator (and route, material, dump point), valid from and to, source (plan, dispatcher, approved AI suggestion), who and why | Who worked where, when; needed for cycle times and sync conflicts |
| Trips | Load time, dump time (or dispatcher confirmation), truck, excavator, driver, material, load point, dump point, route, nominal tonnes and the load factor used, weighed tonnes (later), source, status, flags | Production |
| Delays | Equipment, reason, category (technical, operating, planned), start, end, who recorded it, note, maintenance notice and acceptance, expected ready time | Time model and losses |
| Master data | Equipment registry with the Dispatch fields, load and dump points, routes with distance and cycle limits, materials with dated load factors per truck model, delay reasons, alert rules | Consistent records |
| Reports | Checker shift summaries, the shift report (frozen at approval), approvals, the morning email log | Sign-off and handover |

**Every record keeps:** its source (checker phone, driver phone, dispatcher by radio, Excel import, system, GPS later), the person who recorded it, its status (validated, needs review, corrected, void), the original values and the full correction history. Corrections never overwrite the original, always need a reason, and record who and when. Phone records also carry their device time and a client ID so a resent record is never counted twice. Every record is scoped to company and mine.

## 4. Measurement rules (every page follows these)

- **Nominal and weighed tonnes stay separate.**
  - Nominal tonnes = trips × the material's load factor for that truck model.
  - The load factor used is the one valid on the trip's date. Changing a factor never changes tonnes already recorded; the new value applies only from its effective date.
  - Weighed tonnes come from a truck scale or the crusher weigher (Phase 2).
  - Every number says which one it is, and the two are never added together or mixed in one figure.
- **When a trip counts.** A trip starts when its load is recorded. It ends when its dump is recorded or the dispatcher confirms it. Until then it shows as **Open** (Нээлттэй). Open trips count as trips; their tonnes count as nominal tonnes loaded.
- **Cycle time.**
  - Without GPS, cycle time is the time between two consecutive loads of the same truck in the same shift (load to load).
  - The split into queue, load, haul, dump and return is shown only when the driver phone or GPS supplies those events.
  - Routes have different distances, so averages are compared per route, never across routes.
- **Time model.**
  - Total time = worked + operating delays + planned delays + technical delays.
  - Availability = (total − technical) ÷ total.
  - Utilisation = worked ÷ (total − technical).
  - Canvas example: 8 trucks × 380 min = 3,040 truck-minutes, 190 technical, 2,231 worked. Availability = 2,850 ÷ 3,040 = 93.8%; utilisation = 2,231 ÷ 2,850 = 78.3%.
- **Match factor** = trucks × load time ÷ truck cycle time without queue, per excavator.
  - Below 1, the excavator waits for trucks. Above 1, trucks queue.
  - Canvas example: EX-02 has 4 trucks × 4.5 min load ÷ 12.0 min cycle = 1.50 (too many trucks).
- **Queue and "waiting for truck" are computed, not typed.** They are derived from the load log. Other delays are recorded by the phone or the dispatcher.
  - Excavator waiting time is measured from the gaps between loads.
  - Without driver-phone or GPS events, a truck's queue time is an estimate and is labelled "≈" (tech plan decision T8).
- **Compare to the plan so far.** Mid-shift, actuals are compared with the part of the plan that falls in the time already worked, not with the whole shift's plan. The end-of-shift forecast is labelled as a forecast.
- **AI suggests and never decides.**
  - AI never changes assignments or records.
  - Every suggestion explains its calculation and assumptions.
  - A message goes to a driver only after the dispatcher presses "Approve".
- **Missing is not zero.**
  - If a source isn't connected (scale, GPS, driver phone), the page says what is missing and how to add it, instead of showing 0.
  - Without GPS, trucks are shown by stage (at the excavator, ≈ on the road, at the dump), and positions are never invented.
- **Corrections keep the original.** A correction never overwrites the original value. It needs a reason, and who and when are kept. A wrong record is voided with a reason, never deleted.

## 5. Data sources by phase

| Phase | Sources |
| --- | --- |
| MVP (no hardware) | Dispatcher web; load checker phone (keeps records offline); driver phone (optional); Excel import of plans and past trips; nominal tonnes; radio calls entered by the dispatcher. The pit diagram shows trucks by stage |
| Phase 2 (connections) | GPS and telematics through partners (Mongol GPS, Wialon): position, speed and the cycle split, automatically. Live map, trips counted by geofence, shift replay. Truck scale and crusher weights. Underground mode (LHD, skip) |
| Enterprise | Full FMS integration, Microsoft Fabric lakehouse history, multi-mine roll-up, shift results to ERP |

## 6. Pages

| # | Page | Question it answers | Main user | Device | Phase | Design status |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | Dispatch overview (Диспетчерийн тойм) | Will this shift reach its plan, and what is holding it back? | Mine manager, GM | Desktop, phone | MVP | Not classified (see T6) |
| 02 | Live shift board (Ээлжийн шууд самбар) | Which truck is where, doing what, and where should it go? | Dispatcher | Desktop, large screen | MVP | Interactions provisional |
| 03 | Shift plan (Ээлжийн төлөвлөгөө) | Who works where, with what, next shift? | Shift supervisor, dispatcher | Desktop | MVP | Stable |
| 04 | Trip log (Рейсийн бүртгэл) | Is every trip recorded correctly, and what needs fixing? | Dispatcher, supervisor | Desktop | MVP | Stable |
| 05 | Delays (Зогсолт ба саатал) | Where is time lost, and which losses can we control? | Supervisor, maintenance lead | Desktop | MVP | Stable |
| 06 | Productivity and cycles (Бүтээмж ба эргэлт) | How productive is each truck and excavator, and is the match right? | Mine manager, engineer | Desktop | MVP | Not classified (see T6) |
| 07 | Shift report (Ээлжийн тайлан) | What did the shift do, and what goes to the next shift? | Supervisor, mine manager | Desktop, email | MVP | Stable |
| 08 | Dispatch setup (Диспетчерийн тохиргоо) | Are equipment, points, materials, routes, shifts and reasons set up? | Administrator | Desktop | MVP | Stable |
| 09 | Pit diagram (Карьерын схем) | Which truck is at which stage, and which route is held up? | Dispatcher, supervisor | Desktop, large screen | MVP (no GPS) | Provisional |
| 10 | Live GPS map (Шууд газрын зураг) | Where exactly is each truck, how fast, and what happened in the shift? | Dispatcher, supervisor, safety | Desktop, large screen | Phase 2 (GPS) | Provisional |
| M1–M3 | Checker phone: load, delay, shift summary | Can a load be recorded in 3 seconds? | Load checker | Phone, tablet | MVP (offline) | Provisional |
| M5 | Offline load and sending | Can the checker trust that no count is lost without signal? | Load checker | Phone, tablet | MVP | Provisional |
| M4 | Driver task | Where do I load, and where do I dump? | Driver | Phone in the cab | MVP (optional) | Provisional |

### Navigation and shell

- The sidebar is the same component as Core and Fuel (`frontend/src/layout/Sidebar.jsx`: background `#1B1917`, orange accent `#F97316`, Inter, heavy weights). The module switcher under the company logo lists only licensed modules.
- When Mine Dispatch is selected, the sidebar shows four groups:
  - Operations (ҮЙЛ АЖИЛЛАГАА): 01 Overview, 02 Live board, 09 Pit diagram, 03 Shift plan
  - Records (БҮРТГЭЛ): 04 Trip log, 05 Delays
  - Analysis and reports (ШИНЖИЛГЭЭ, ТАЙЛАН): 06 Productivity, 07 Shift report
  - Setup (ТОХИРГОО): 08 Setup
- Live board and Delays show a count badge (active alerts, open delays).
- The sidebar footer has the user, a light / dark switch (Цайвар / Бараан), EN / МОН and sign out.
- **Dispatch pages use Microsoft Fluent 2 patterns:**
  - Segoe UI (Inter as fallback), semibold headings, 14 px body text.
  - A command bar in which each action has an icon and a name, with the main action on the left.
  - Pivot tabs and dense data grids that sort, select and filter.
  - A right-hand detail panel with Save / Cancel at the bottom.
  - Message bars, 4–8 px corners, thin borders, soft shadows and focus rings.
- **The Fluent style is for Dispatch pages only.** Fuel and Core pages do not change.
- **Light and dark themes:** every Dispatch page and phone screen has both. The pit diagram and GPS map stay light in dark mode.
- Breadcrumb "Company › Site › Module", a date and shift box, the "Sample data" badge, and an AI briefing, as in Core and Fuel.
- **Equipment states** each have a name, an icon and a colour, so colour is never the only signal: loading, hauling loaded, dumping, returning empty, in queue, delay, breakdown, waiting for truck.

### 01 Dispatch overview
- Navy header band: tonnes so far vs plan so far (nominal), trips, end-of-shift forecast (labelled), and the top issue in one line with "Resolve on the live board".
- KPI cards, each with its source: trips, ore tonnes, waste tonnes, availability, utilisation, average cycle (load to load).
- Per excavator: trips vs plan so far, match factor, queue or waiting time.
- "Where time is lost": delays by category and the top three losses; controllable loss (queue + waiting) in minutes.
- AI shift briefing with one suggested step, and the footer "suggestion only, no assignment changed".
- Open delays; the last 7 shifts' plan attainment; a data trust card (trips from checker phones, added by radio, open trips; weighed tonnes "not connected").

### 02 Live shift board (interactions provisional)
- Header: live clock, shift, time left. Command bar: record delay, send message, add trip (radio). View switch: Board / Pit diagram / Map (Phase 2).
- KPI strip: trips so far vs plan, nominal tonnes vs plan, working trucks, active alerts, average cycle, shift forecast.
- One lane per excavator: material, operator, route, trips and % of plan so far, match factor and truck count, each truck card with state, driver, time in state, trips and last load. A lane with no trucks says so.
- "Not working" area: trucks in breakdown or delay that cannot be assigned. States are marked "≈ estimated" without GPS.
- Support equipment line (LG-01, BD-01).
- Event feed (loads, delays, assignments, with source) and an alert panel driven by the alert rules, with "Acknowledge".
- Reassignment:
  - Drag a truck card to another excavator. Pointer events, so mouse and touch both work.
  - Keyboard and manual path: select the card, then move it from the right-hand panel.
  - Before the move, a dialog shows the impact: shift forecast, match factor before and after, ore change, a warning if the move hurts the plan, and the message the driver will get.
  - "Move and send message" or Cancel. Undo is offered right after.
- AI suggested assignment: a truck, from where to where, why, and the impact (+12 trips, +456 t). "Check and approve" or "Reject" (the reason feeds the next suggestion). Footer: AI only suggests; nothing changes until approved.

### 03 Shift plan (stable)
- Shift selector, supervisor, publish deadline (e.g. 19:00). Commands: publish plan, copy from previous shift, import from Excel, add loading point, print.
- Warnings before publishing, e.g. a truck in repair with an uncertain ready time, or a change compared with the last shift.
- Status: draft (saved at …) or published (at …, sent to N checkers and M drivers); "Back to draft".
- Totals: ore tonnes and trips, waste tonnes and trips, total; trucks assigned (8 / 8, 1 uncertain); drivers (11 / 11, crew B).
- Assignment grid per excavator: block and bench, material → dump point and distance, trucks, change vs last shift, planned trips, tonnes, match factor, check. Select a row to edit it in the right panel: block, material, dump point, trucks (add or remove), planned trips with the calculation shown, note.
- The planned trips calculation is shown, e.g. "excavator capacity 13.3 loads/h × 8.6 working h = 115", or "limited by crusher, 180 t/h".
- Trucks and drivers list for the crew. Planned delays and notes: handover, meal rotation, blasting, and handover items from the last shift.

### 04 Trip log (stable)
- Commands: search, add trip, edit, confirm dump, void, Excel import, export.
- Tabs with counts: all trips, open, needs review, corrected. Filters: shift, excavator, material, source (checker phone, dispatcher radio, Excel import).
- Banner: "Tonnes = nominal (trips × load factor)".
- Grid: no., load time, dump time, truck and driver, excavator, material → point, tonnes, cycle, source, status.
- Detail panel: all fields, source in full, a plain-language note for review items, and the history (original value, who changed what, when, why). "Corrections never overwrite the original; a reason is required."
- Review reasons in the canvas:
  - a possible duplicate (3 minutes after another load, below the minimum load time of 4.5 min)
  - a cycle below the route's minimum (9.2 min where the minimum is 18)
  - a trip added by radio while the checker phone was offline, to be checked against the phone's record when it arrives
  - a material corrected from waste to ore

### 05 Delays (stable)
- Period: current shift so far, yesterday, last 7 days. Commands: record delay, end, notify maintenance, fix reason, export.
- Truck time model bar: worked, operating, planned and technical minutes, with availability and utilisation and their formulas.
- Delays by reason (all equipment, in equipment-minutes), coloured by category.
- Grid: start, end, minutes, equipment, reason and note, category, recorded by, status (open, closed).
- Note: queue and waiting time are computed from the load log; the rest are recorded by phone or dispatcher.
- Controllable loss card, e.g. "EX-02 queue 164 truck-minutes ≈ 11 trips (418 t waste) while EX-03 waited 88 minutes", with the live board's suggestion (suggestion only, no record changed).
- Maintenance notice card: breakdown, accepted by whom and when, expected ready time. Without a Maintenance module the notice goes by email or SMS; with it, a work order opens automatically (later).

### 06 Productivity and cycles
- Period and comparison (last 14 shifts' average, or plan).
- KPIs: tonnes per working hour (fleet), average cycle, queue per trip, excavator waiting time, trips with a cycle split.
- Cycle split per route (queue, load, loaded haul, dump, empty return), only from driver-phone or GPS events. A route with no events says so and uses load to load.
- Truck table per route: trips, tonnes, working hours, t/h, cycle, vs route average. Never compare trucks on different routes directly.
- Excavator table: material, loads, tonnes, load time, waiting, match factor and a verdict (too many trucks, too few, limited by crusher).
- AI observations (e.g. a truck's cycle slowing before a breakdown), marked suggestion only.
- Fuel L/t card: "Fuel module not enabled" or, when licensed, per-truck L/t.

### 07 Shift report (stable)
- Shift selector. Commands: approve, return for correction, PDF, Excel, send by email.
- Status message: approved at … by …; the morning email goes at 08:15 to the mine manager and GM. Editing an approved report needs a reason.
- Totals (nominal): total tonnes vs plan, ore, waste, availability and utilisation.
- By loading point: excavator, material → point, trips done / planned, tonnes, attainment, average cycle.
- Main delays (equipment-minutes, category).
- Handover to the next shift: notes from the supervisor, checkers and drivers.
- Supervisor's check: checker phones sent (3 / 3), trips added by the dispatcher, corrected trips, open trips (must be 0), "I have checked the numbers and notes", "Approve report", and who the report waits for.
- Morning email preview.

### 08 Dispatch setup (stable)
- Tabs: Equipment, Points and routes, Materials and factors, Shifts and crews, Delay reasons, Alert rules (and data sources and licence at the bottom). Commands: add (per tab), import from Excel, download template. "Last changed: date, by whom".
- **Equipment** comes from the shared registry. A message says that changes here show in Fuel and the other modules too, and that Dispatch adds only its own fields. Columns: code, type, model, dispatch role (haul, load, support), driver phone (yes / no; "checker phone" for loading units), status, modules.
- **Points:** load points (block · bench, material, active or in preparation) and dump points (crusher: ore only, 180 t/h; ore stockpile; waste dumps, with a fill note). Routes: from → to, road, distance, cycle limits (e.g. 18–45 min), used to flag wrong records in 04.
- **Materials and factors:** material, truck model, load factor, effective from, source (e.g. "trial weighing, 20 trips"). Changing a factor does not change earlier trips.
- **Shifts:** day 08:00–20:00 and night 20:00–08:00 (12 h each); crews A and B rotating every 14 days; report approval by the shift supervisor within 30 minutes of shift end; planned delays (handover 20 min, meal 30 min in rotation); morning email at 08:15 to the mine manager and GM.
- **Delay reasons:** name, category, who may record it, and whether maintenance is notified (see section 9).
- **Alert rules:** rule, condition, severity, recipients, channels, active (see section 9). An alert shows in the live board's alert panel and notifies the chosen people, at most once every 15 minutes per issue.
- **Data sources:** checker phones (offline capable), driver phones (6 / 8 trucks), Excel import, GPS and telematics (Phase 2, not connected), crusher weigher (Phase 2, not connected), Fuel module (per-truck L/t, shown only when licensed). Licence: "Mine Dispatch · active · works without Core Intelligence".

### 09 Pit diagram (provisional, no GPS)
- Not to scale. Trucks are placed on a stage worked out from the last record: at the excavator, ≈ on the loaded road (shown mid-road, because the exact place is unknown), at the dump, ≈ on the empty road, in queue, delay, breakdown. Points: crusher, waste dumps, ore stockpile, fuel point, workshop. Roads with distance.
- Route status table: at loading, in queue, ≈ on road, at dump, average cycle, status (normal, too many trucks, no trucks).
- Detail panel: what we know and how we know it ("where did this come from").

### 10 Live GPS map (provisional, Phase 2)
- Needs a GPS tracker in each truck, through a partner (Mongol GPS, Wialon), positions every 10 seconds.
- Layers, speed zones (e.g. ramp 35 km/h, exit 30 km/h), blast exclusion zones, tracker status (7 / 8 online), auto-recorded trips (107 / 109; 2 by hand because of a weak signal), speed violations.
- Geofence events become trips: leaving the loading zone starts a trip, entering the dump zone ends it; the checker's tap stays as a backup.
- Signal lost: the last position is shown grey with its time, never guessed. Shift replay.

### M1–M5 phones (provisional)
- **M1 Load:**
  - Excavator, block and checker in the header, plus the send status ("Sent 14:20").
  - Material switch (waste 38 t / ore 42 t) and the planned dump point.
  - One big button per truck currently assigned to this excavator. One tap is one load. Each button shows the trip count and last load time.
  - "Find another truck".
  - A confirmation with "Undo", which works for 2 minutes. After that the dispatcher corrects.
- **M2 Delay:** equipment chips, reasons as big buttons with their category, "Start delay", a running delay with "End". A breakdown notifies the dispatcher and the maintenance lead and suggests a photo. Today's delays at this point.
- **M3 Shift summary:** loads vs plan, nominal tonnes (loads × factor), loads per truck (including trucks moved mid-shift), corrections and delays, a handover note, "I confirm the counts are right", "Send shift summary".
- **M4 Driver task:**
  - A dispatcher message ("After this dump, go to EX-03") with "Got it" and "Call".
  - The current task (load at, dump at, route).
  - Optional "Loaded" and "Dumped" taps for the cycle split, and "Start delay".
  - Today's tonnes, cycle and last load.
- **M5 Offline:**
  - Offline badge with the number waiting; records are saved on the phone and survive a restart.
  - After a long gap (e.g. 34 min) the phone asks the checker to read the count to the dispatcher by radio.
  - A send queue with "Send now".
  - After sending, the server checks for duplicates and differences. A record that needs a check is shown with its choices. The canvas example: MT86-08 was moved to EX-03 at 14:22 while the phone was offline, and the phone then recorded a load on EX-02 at 14:36. The checker picks "Yes, it loaded here", "It was another truck" or "Wrong tap, cancel". The original is kept and the dispatcher's review list gets a note.
- Large targets (≥ 44 px, most ≥ 56 px), Mongolian by default.

## 7. Core workflow

| Step | What happens | Page |
| --- | --- | --- |
| Plan | The supervisor copies the last shift, adjusts excavators, trucks and drivers, checks warnings, and publishes before the deadline | 03 |
| Start | Checkers and drivers see the published plan on their phones; the board uses it from shift start | M1, M4, 02 |
| Record | Checkers tap each load and record delays; the dispatcher adds radio calls and confirms dumps | M1, M2, 02, 04 |
| Watch | Alert rules flag idle excavators, queues, open trips, long breakdowns and silent phones | 02 |
| Reassign | The dispatcher moves trucks, after seeing the impact; AI may suggest a move; the driver gets a message | 02, M4 |
| Fix | The dispatcher reviews flagged trips and delays and corrects them with a reason | 04, 05 |
| Close | Checkers send their shift summary and handover notes | M3 |
| Approve | The supervisor checks the report and approves it, or returns it for fixes | 07 |
| Inform | The morning email goes to the mine manager and GM | 07 |

## 8. Fit with the current codebase

The tech plan has the full audit. In short:

**Reuse as is:**

- **Login, roles and tenant scoping:** `backend/app/auth/dependencies.py` and `resolve_authenticated_tenant` in `backend/app/services/tenant_service.py`. Every query is scoped by `company_id` and `mine_id`.
- **Module licensing:** `mine_modules` and `require_module(...)` (`backend/app/services/module_license_service.py`), plus `python -m app.scripts.enable_module`.
- **Shared equipment registry:** `backend/app/models/equipment.py` and `/api/equipment`. Dispatch adds three optional fields and does not create its own list.
- **Audit log:** `log_audit` in `backend/app/services/audit_log_service.py`.
- **Fuel's record patterns:**
  - status, rule flags and a revision table with before / after and a reason (`FuelTransaction`, `FuelTransactionRevision`)
  - rules as pure functions (`services/fuel/validation.py`)
  - the import engine (column matching with Mongolian headers, equipment name matching with memory, batches that can be undone)
- **Email:** the Microsoft Graph sender added in Fuel Phase 4 (`backend/app/services/graph_mail_service.py`), once it is merged.
- **Shell:** the sidebar, module switcher, `useModules`, the Fuel phone layout pattern (full screen outside the sidebar layout), EN / MN translations.

**Needs changes before Dispatch can use it:**

- `LICENSABLE_MODULES` only lists `fuel`. The module switcher and the sidebar only know Core and Fuel.
- **Core is always on.** A Dispatch-only site would still see the Core pages (decision T1).
- No Dispatch roles yet; the role list is repeated in five places.
- The site time zone lives in `fuel_settings`; Fuel has no shift table; and the Core `shift_patterns` table has no `company_id`.
- Access tokens last 60 minutes with no refresh, which does not fit a 12-hour offline-capable checker shift (decision T9).
- There is no offline storage, service worker or frontend test runner yet.

## 9. Default rules and tolerances

| Rule | Default |
| --- | --- |
| Checker undo window | 2 minutes after the tap; then the dispatcher corrects |
| Possible duplicate load | Same truck at the same excavator sooner than the minimum load interval (4.5 min in the canvas) |
| Cycle limits | Per route (e.g. Block 12 → crusher 18–45 min); outside → needs review |
| Report approval | Shift supervisor, within 30 minutes of shift end |
| Morning email | 08:15, mine manager and GM |
| Alert repeat | At most once every 15 minutes per issue |

**Delay reasons (12, canvas D7 assumption):**

| Reason | Category | Recorded by | Notify maintenance |
| --- | --- | --- | --- |
| Breakdown (Эвдрэл) | Technical | Checker, driver, dispatcher | Yes, at once |
| Planned maintenance (Төлөвлөгөөт засвар) | Technical | Dispatcher | — |
| Refuelling (Түлш авах) | Operating | Driver, checker | — |
| In queue (Дараалалд) | Operating | Automatic, from the load log | — |
| Waiting for truck (Машин хүлээсэн) | Operating | Automatic, from the load log | — |
| Road or area repair (Зам, талбай засвар) | Operating | Checker, dispatcher | — |
| Weather (Цаг агаар) | Operating | Dispatcher | — |
| Poor visibility (Харагдац муу) | Operating | Dispatcher | — |
| Other, with a note (Бусад) | Operating | Anyone | — |
| Meal break (Хоол, завсарлага) | Planned | Checker | — |
| Shift handover (Ээлж хүлээлцэх) | Planned | Dispatcher | — |
| Blasting (Тэсэлгээ) | Planned | Dispatcher | — |

**Alert rules (canvas defaults):**

| Rule | Condition | Severity | To | Channel |
| --- | --- | --- | --- | --- |
| Excavator without trucks | > 5 min | Critical | Dispatcher, supervisor | Board, sound |
| Too many trucks | Match factor > 1.2 for 10 min | Warning | Dispatcher | Board |
| Long queue | ≥ 3 trucks at one excavator | Warning | Dispatcher | Board |
| Open trip | > 40 min without a dump | Warning | Dispatcher | Board |
| Breakdown not accepted | Maintenance has not replied within 10 min | Critical | Maintenance lead, supervisor | Board, SMS |
| Long breakdown | > 2 h | Info | Mine manager | Email |
| Long refuelling | > 20 min | Watch | Dispatcher | Board |
| Checker phone silent | No data for > 15 min | Warning | Dispatcher | Board, "ask for the count by radio" |
| Low shift forecast | < 92% of plan | Warning | Supervisor, mine manager | Board, email |
| Speeding | Road limit + 5 km/h | Warning | Supervisor, safety officer | Board · Phase 2, GPS |

All of these can be edited in Setup, and every change is logged.

## 10. Design principles

- Same shell as Core and Fuel: dark sidebar, module switcher, navy summary band. Fluent 2 patterns inside Dispatch pages only.
- Light and dark themes on every Dispatch page and phone screen.
- Evidence before conclusions: every alert and suggestion opens to the records and the calculation behind it.
- Every number says its source and method (nominal or weighed, load to load or split, estimated stage).
- Field-first entry: one tap per load, big targets, works with gloves and without signal, Mongolian by default.
- The dispatcher decides; AI and rules only suggest and warn.
- Links to Fuel, Core or Maintenance appear only when those modules are licensed.

## 11. Out of scope for V1

- GPS hardware supply or installation; the GPS map is Phase 2
- A full fleet management system (FMS), autonomous dispatch, or AI that assigns trucks by itself
- Underground mode (LHD, skip hoisting) until D1 is answered
- Payroll, bonuses or disciplinary use of driver data
- Microsoft Fabric lakehouse
- A Maintenance work-order module (breakdowns notify by email or SMS)

## 12. Open questions for the mine (D1–D9)

All are still unanswered. The canvas assumption is what the design and the plan use until the mine answers.

| # | Question | Canvas assumption | What depends on it |
| --- | --- | --- | --- |
| D1 | Open pit, underground, or both? | Open pit; underground mode in Phase 2 | Point and route types, units (LHD, skip), the pit diagram |
| D2 | Who records loads: a checker, the driver, or the dispatcher by radio? | A checker at each excavator; the driver phone is optional | Roles, which phones to build first, trip sources |
| D3 | How reliable is mobile signal in the pit? | It drops; the phone keeps records offline and sends when signal returns | How early the offline queue is needed; the silent-phone alert |
| D4 | Shift times and crew structure? | Day 08:00–20:00, night 20:00–08:00; crews A and B | Shift patterns, plan deadline, report time |
| D5 | MT86 nominal load for ore and waste? Is there a scale? | Ore 42 t, waste 38 t (sample); crusher weigher in Phase 2 | Load factors; weighed tonnes |
| D6 | Who makes the shift plan today, and with what? | The supervisor, in Excel; the import template is based on it | Plan import template |
| D7 | What delay reason codes does the mine use now? | 12 reasons in 3 categories (section 9) | Seeded reasons and categories |
| D8 | Who approves the shift report, and who receives it? | The shift supervisor approves; the mine manager and GM get an email at 08:15 | Approval role, recipients |
| D9 | Do the MT86 trucks already have GPS trackers (Mongol GPS, Wialon)? Can we read their data? | No. If yes, the live map (10) moves into the MVP and trips are counted by geofence | Whether 10 and geofence trips come into the MVP |

## 13. Build phases (summary)

The tech plan has the details. The order is: shared groundwork, then the data model and setup, then records (plan, trips, delays, sync on the server), then the stable desktop pages, then the report, alerts and email, then the derived analytics. The provisional screens (phones M1–M5, live-board interactions, maps) come last, after the mine usability test.

| Phase | Delivers |
| --- | --- |
| D0 | Shared groundwork: Dispatch licence key, module switcher for three modules, Dispatch roles, single-migration-head test |
| D1 | Data model and 08 Setup, Dispatch shell and themes |
| D2 | Shifts, plans, assignments, trips, delays and the offline sync API (backend) |
| D3 | 03 Shift plan, 04 Trip log, 05 Delays, Excel import |
| D4 | 07 Shift report and approval, morning email, alert rules engine, checker shift close (API) |
| D5 | 01 Overview and 06 Productivity (read-only) |
| D6 | After the mine test: phones M1–M5 with the offline queue, 02 live-board interactions with AI suggestions, 09 pit diagram, wording pass |
| D7 | Phase 2: GPS map 10 and geofence trips, scale weights, underground mode |
