# Mine Manager AI — Mine Dispatch V1.0 Technical Plan

Status: Approved. Decisions T1–T15 accepted on 2026-11-11 (section 11). Building on branch `feature/dispatch-v1`, cut from `10054e3` (Fuel Phase 4).
Date: 2026-11-10, updated 2026-11-11
History: the audit and plan were written on `docs/dispatch-v1-plan`, cut from `e278fe5` (Fuel Phase 3), in a separate worktree.
Product context: [DISPATCH_CONTEXT_V1.md](DISPATCH_CONTEXT_V1.md). Target Design v1: https://claude.ai/artifact/NVZjnLAEoQBGhUGsQNShAa

Contents:
1. Audit: what Dispatch can reuse
2. Schema
3. Shared equipment fields
4. API
5. Offline sync and conflicts (checker phone)
6. Alembic migration plan
7. Frontend routes and pages
8. Files Fuel and Dispatch both touch
9. Phased build order
10. Test plan
11. Decisions needed
12. Risks

---

## 1. Audit: what Dispatch can reuse

Audited at `e278fe5`, with Fuel Phases 1–3 committed. The Fuel Phase 4 files in the main checkout were read but not changed.

### 1.1 Equipment registry

`backend/app/models/equipment.py`, `routers/equipment.py`, `services/equipment_service.py`, `schemas/equipment.py`

- **What it has:**
  - One row per machine, unique `(company_id, mine_id, code)`.
  - `model`, `equipment_class` (haul_truck, excavator, loader, dozer, light_vehicle, other).
  - Fuel fields: `fuel_tank_l`, `usage_meter`, `baseline_lph`, `baseline_source`.
  - `telematics_ref`, `is_active`.
- **API:**
  - `GET /api/equipment` takes `active_only`, `equipment_class` and `search`.
  - `POST` and `PATCH` need the administrator role and are audited.
  - A baseline change needs a reason. That rule is Fuel-specific and lives in the shared service.
- **Reuse:** as the only equipment list. Dispatch reads trucks and loading units from it and does not create its own list.
- **Missing for Dispatch:**
  - **dispatch role.** The equipment class is not enough. The canvas has LG-01 (a loader) as *support*, not as a loading unit.
  - **nominal payload.**
  - **driver phone flag.**
  - See section 3.
- **No status field.** "In repair" (Засварт) in 08 Setup is worked out from open technical delays. It is not stored on the registry.

### 1.2 Module licensing

`backend/app/models/module_license.py`, `routers/modules.py`, `services/module_license_service.py`, `scripts/enable_module.py`

- **What it has:**
  - `mine_modules (company_id, mine_id, module_key, status active|suspended)`.
  - `require_module("fuel")` is a dependency that returns the tenant or a 403.
  - `GET /api/modules` returns `{core: true, fuel: bool}`.
  - The `enable_module` script.
- **Reuse:** all of it, with key `dispatch`.
- **Changes needed:**
  - Add `dispatch` to `LICENSABLE_MODULES` and `MODULE_LABELS`. The comment there already expects it.
  - **Gap: Core is implicit and always on.** A Dispatch-only site would still see every Core page and could call Core APIs. Fuel has the same gap. Selling Dispatch "without Core" needs a way to switch Core off per site (decision T1).

### 1.3 Auth and roles

`backend/app/auth/dependencies.py`

- **What it has:**
  - One role string per user (`users.role`).
  - `VALID_ROLES`: administrator, general manager, mine manager, superintendent, viewer, fuel attendant.
  - A generic `require_roles(...)` plus named dependencies per need (`require_fuel_recorder`, `require_fuel_supervisor`, ...).
- **Reuse:** the same pattern. Add Dispatch roles and named dependencies in a new DISPATCH section.
- **The role list is repeated in five places.** Every new role touches all of them:
  - `auth/dependencies.py` (`VALID_ROLES`)
  - `routers/users.py` (`ALLOWED_ROLES`)
  - `frontend/src/pages/UserManagement.jsx` (`ROLE_OPTIONS` and its key map)
  - `layout/Sidebar.jsx` (`LOCALIZED_ROLE_KEYS`)
  - `i18n/translations.js` (`userManagement.*` labels)
- **Known limit, inherited from Fuel:** a low role (attendant, checker) can still read Core endpoints that only need a login.
- **Token lifetime:**
  - `auth/jwt_handler.py` issues 60-minute access tokens with no refresh flow.
  - A checker on a 12-hour shift, sometimes offline, would be signed out about every hour (decision T9).

### 1.4 Frontend shell

`frontend/src/layout/Sidebar.jsx`, `ModuleSwitcher.jsx`, `hooks/useModules.js`, `App.jsx`

- **Sidebar:**
  - `isFuelArea = pathname.startsWith("/app/fuel")` picks `fuelNavItems` or the Core `navItems`.
  - Needs a module-area lookup (core, fuel, dispatch) instead of a two-way switch.
- **ModuleSwitcher:**
  - `MODULES` is a fixed two-item list, and the current module is found with `startsWith("/app/fuel") ? MODULES[1] : MODULES[0]`.
  - It is hidden when fewer than two modules are licensed.
  - Needs a list of modules with path prefixes.
- **Module labels and translations:**
  - The labels come from `fuel.module.*` in `fuelTranslations.js`. Dispatch can add its own label key (`dispatch.module.dispatch`) without editing Fuel's file.
  - All Fuel strings come in through two lines at the end of `translations.js` (`translations.EN.fuel = ...`).
- **useModules:**
  - It imports `getModules` from `api/fuelApi.js`, a Fuel file.
  - `DEFAULT_MODULES = {core: true, fuel: false}`.
  - Dispatch should add `api/modulesApi.js` and point `useModules` at it, leaving `fuelApi.js` alone.
- **App.jsx:**
  - Fuel pages are under `/app/fuel/*` inside `MainLayout`.
  - Fuel phone screens are under `/app/fuel/phone/*` as a full-screen layout outside the sidebar.
  - `AppHome` sends Fuel Attendants to the phone, and `Login.jsx` uses `homePathForRole` from `utils/fuelRoles.js`. Dispatch needs the same for load checkers through a shared `utils/roleHome.js`.
- **Not present yet:** any theme or dark-mode mechanism; IndexedDB, service worker or other offline storage (`localStorage` only holds the auth token); and a frontend unit-test runner (no vitest or jest; Fuel checks the frontend with build, lint and browser checks).

### 1.5 Fuel patterns: import, validation, correction history

`backend/app/services/fuel/`, `backend/app/models/fuel.py`

| Pattern | Where | Dispatch use |
| --- | --- | --- |
| Status + flags: `status` validated / needs_review / corrected / void, `flags` = JSON list of rule codes, `source`, `import_batch_id`, recorder id + name snapshot (no FK to users) | `FuelTransaction` | Same columns on trips and delays |
| Correction history: `FuelTransactionRevision(reason NOT NULL, before JSON, after JSON, changed_by, changed_at)`. The first correction keeps the original; void instead of delete; a voided record cannot be changed | `transaction_service.correct_transaction`, `_snapshot` | Same shape: `dispatch_trip_revisions`, `dispatch_delay_revisions` |
| Rules as pure functions with small dataclasses (`FillRules`, `FillInput`, `FillCheck` → blocked code or flags) | `validation.py` | `services/dispatch/rules.py`: the trip checks and every measurement formula, unit-tested without a database |
| Import engine: `read_table` (.xlsx/.csv, cp1251 fallback, 5 MB / 20k rows), `_norm_header` + `suggest_mapping` (Mongolian headers), `parse_number` / `parse_datetime`, `Resolver` with alias memory and fuzzy codes (`MT86-4` → `MT86-04`), batch draft → imported → undone | `import_service.py`, `FuelImportBatch`, `FuelImportAlias` | Same flow for plan and trip imports. The helpers are generic, but they sit in a Fuel module next to Fuel tables (decision T4) |
| Time helpers: `site_zone`, `as_utc` (naive client time = site time), `local_day_bounds`, `num`, `dec`, `user_name` | `common.py` | Needed as is (decision T4) |
| Site settings row per tenant, including `timezone` | `FuelSettings` | `dispatch_settings` (decision T5) |
| "Shift" = since the attendant's last close or midnight. There is no shift table | `shift_service.py` | Not reusable: Dispatch needs real shift instances, night shifts across midnight, and crews |
| Anomaly with status, owner and close reason | `FuelAnomaly` | Pattern for `dispatch_alerts` (raised, acknowledged, cleared) |
| Scheduled email via Microsoft Graph | Phase 4, uncommitted: `services/graph_mail_service.py` (shared), `scripts/fuel_notifications.py` | Morning report email and alert emails, after Phase 4 merges |
| API tests: `unittest` + `TestClient`, in-memory SQLite with `ATTACH ... AS public`, a `TABLES` tuple created from metadata, `get_current_user` overridden with `SimpleNamespace` users, `enable_module(db, 1, 1, "fuel")` | `backend/test_fuel_api.py` | Same harness for `test_dispatch_*.py` |

Core also has a `shift_patterns` table (`models/shift_pattern.py`, used by `app/config.py`). It is not reusable: it has `mine_id` but no `company_id`, naive timestamps and no tenant index, and Core owns it. Dispatch must work without Core, so it keeps its own patterns. The Dispatch setup can offer to copy them when they exist.

### 1.6 Alembic heads

- **The chain is linear today:**
  - `4660dbe88875` (baseline)
  - → `46815e7f86ec` → `afaaaeb915e4` → `9857fcb80f37` → `76502933f1a7` → `d53bfe4f70e7`
  - → `1dc4c2f2244f` → `7b9f4c2a1d6e` → `c4e91a7b2d30` → `e28c4d70a9bf` → `b7d2e4f6a8c1`
  - → `f3a91c7d5b20` (Fuel 1) → `b9e2d4c6a8f1` (Fuel 2) → **`c4f6a8b0d2e3` (Fuel 3, the head on this branch)**
- **Fuel Phase 4** (uncommitted) adds `d5a7c9e1f3b4` with `down_revision = "c4f6a8b0d2e3"`. It adds the fuel_settings email columns and two tables.
- A Dispatch migration that also sat on `c4f6a8b0d2e3` would make two heads. Section 6 says how to avoid that.

---

## 2. Schema

**Conventions (same as Fuel):**
- Every table has `company_id` → `company_settings.id` and `mine_id` → `mine_settings.id`, both `ON DELETE RESTRICT`, and an index `ix_<table>_tenant`.
- Timestamps are `timestamptz` in UTC. Site-local time is used only to show times and to find shift boundaries.
- People are stored as a user id plus a name snapshot, with no foreign key to `users`.
- Enum-like values are short strings, not PostgreSQL enums, so adding a value needs no migration.
- Tonnes and minutes use `Numeric`. Rule codes go in JSON lists.
- Nothing is hard-deleted. Records are voided, master data is deactivated (`is_active`).
- All Dispatch tables are prefixed `dispatch_`. The ORM models live in `backend/app/models/dispatch.py`.

### 2.1 Settings and master data (migration DM1)

**`dispatch_settings`**: one row per tenant.
- `timezone` (default `Asia/Ulaanbaatar`)
- `checker_undo_minutes` (2)
- `min_load_interval_min` (3.0; possible-duplicate check, can be overridden per load point)
- `radio_match_window_min` (5; see section 5)
- `report_approval_minutes` (30)
- `morning_email_enabled` (false), `morning_email_time` ("08:15"), `morning_email_roles` (JSON)
- `alert_repeat_minutes` (15)
- `crew_rotation_days` (14), `crew_rotation_anchor` (date)
- `report_language` ("mn")

**`dispatch_shift_patterns`**: e.g. day and night.
- `code`, `name`, `name_en`
- `start_time`, `end_time` (local `time`; end ≤ start means the shift crosses midnight)
- `sort`, `is_active`
- Unique `(tenant, code)`.

**`dispatch_crews`**
- `code` (A, B), `name`, `is_active`. Unique `(tenant, code)`.

**`dispatch_materials`**
- `code`, `name`, `name_en`
- `kind` (ore, waste, other)
- `is_active`. Unique `(tenant, code)`.

**`dispatch_load_factors`**: nominal tonnes per trip, dated.
- `material_id`
- `truck_model` (matches `equipment.model`, e.g. "MT86")
- `tonnes`
- `valid_from` (local date)
- `source` (text, e.g. "trial weighing, 20 trips"), `sample_trips`
- `created_by_user_id`, `created_by_name`
- `is_void`, `void_reason`, `voided_by_name`, `voided_at`
- One **active** row per `(tenant, material_id, truck_model, valid_from)`, enforced in the service rather than by a unique key, so a voided row can be entered again (changed in D1).
- **Rule:** the factor for a trip is the row with the latest `valid_from` ≤ the trip's local load date. A new value is a new row. Rows are never edited; a wrong row is voided with a reason, which is logged.

**`dispatch_points`**: load and dump points, plus service points for the diagram.
- `kind` (load, dump, fuel, workshop, other)
- `code`, `name`, `bench` (e.g. "+1280")
- `allowed_material_ids` (JSON, null = any)
- `capacity_tph` (crusher 180)
- `status` (active, preparing, inactive)
- `status_note` (e.g. "east side 85% full")
- `min_load_interval_min` (overrides the setting; null = use the setting)
- `diagram_x`, `diagram_y` (schematic position for 09, null until drawn)
- `lat`, `lon` (Phase 2)
- Unique `(tenant, code)`.

**`dispatch_routes`**
- `code` (e.g. "Зам №1"), `name`
- `from_point_id`, `to_point_id`
- `distance_km`
- `cycle_min_minutes`, `cycle_max_minutes` (review limits)
- `is_active`
- Unique `(tenant, from_point_id, to_point_id, code)`.

**`dispatch_delay_reasons`**
- `code`, `name`, `name_en`
- `category` (technical, operating, planned)
- `recorded_by` (JSON list of roles; `["system"]` for computed reasons)
- `is_computed` (queue, waiting for truck)
- `notify_maintenance`, `note_required` (Other)
- `sort`, `is_active`
- Unique `(tenant, code)`.

**`dispatch_alert_rules`**
- `rule_key` (one of the rule types in code: `loader_no_trucks`, `too_many_trucks`, `long_queue`, `open_trip`, `breakdown_not_accepted`, `long_breakdown`, `long_refuel`, `checker_silent`, `low_forecast`, `speeding`)
- `params` (JSON thresholds, e.g. `{"minutes": 5}`)
- `severity` (critical, warning, info, watch)
- `recipient_roles` (JSON), `channels` (JSON: board, sound, email, sms)
- `requires` (null, or "gps")
- `is_active`
- Unique `(tenant, rule_key)`.
- Setup edits thresholds, recipients, channels and on/off. The rule logic is code.

**Defaults.** Defaults are created per tenant by `services/dispatch/defaults.py`, idempotently, the first time Setup opens or when the module is enabled. Migrations do not seed them. They are:
- the 12 delay reasons and 10 alert rules from the canvas
- day and night patterns
- crews A and B
- the ore and waste materials

Load factors are entered by the admin, because missing is not zero.

### 2.2 Shifts, plans and assignments (migration DM2)

**`dispatch_shifts`**: one row per shift instance.
- `pattern_id`, `crew_id`
- `shift_date` (local date of the start)
- `starts_at`, `ends_at` (UTC)
- `status` (planned, active, closed, approved)
- `supervisor_user_id` + name, `dispatcher_user_id` + name
- Unique `(tenant, pattern_id, shift_date)`.
- Created on demand when a plan is started or the shift begins.

**`dispatch_shift_plans`**: versions of a shift's plan.
- `shift_id`, `version`
- `status` (draft, published, superseded)
- `copied_from_plan_id`
- `saved_at`, `published_at`, `published_by` + name
- `checks` (JSON warnings at publish time)
- `note`
- Unique `(shift_id, version)`.
- "Back to draft" starts a new draft version. The published version stays readable.

**`dispatch_plan_loaders`**: one line per loading unit in a plan.
- `plan_id`
- `loader_equipment_id`
- `operator_name` / `operator_user_id`
- `checker_user_id` + name
- `load_point_id`, `material_id`, `dump_point_id`, `route_id`
- `planned_trips`
- `planned_loads_per_hour` (copied from the last plan; it feeds the capacity check)
- `note`

**`dispatch_plan_trucks`**
- `plan_loader_id`
- `truck_equipment_id`
- `driver_name` / `driver_user_id`
- `uncertain` (bool, e.g. back from repair at 16:30) + `uncertain_note`
- Unique `(plan_loader_id, truck_equipment_id)`.
- A truck appears at most once per plan version; the service enforces this.

**`dispatch_plan_items`**: planned delays and notes.
- `plan_id`
- `kind` (planned_delay, blast, note)
- `reason_id`
- `starts_at`, `ends_at`
- `scope` (all, list) + `equipment_ids` (JSON)
- `text`

**`dispatch_assignments`**: where each truck actually is during the shift. Rows are effective-dated.
- `shift_id`, `truck_equipment_id`
- `loader_equipment_id` (null = unassigned or not working)
- `route_id`, `material_id`, `dump_point_id`
- `valid_from`, `valid_to` (null = current)
- `source` (plan, dispatcher, suggestion)
- `suggestion_id`
- `reason`
- `created_by` + name
- Index `(shift_id, truck_equipment_id, valid_from)`.
- **Rule:** never updated in place. A move closes the current row (`valid_to`) and inserts a new one. This history drives cycle grouping, "moved at 14:22" on the phones, and offline conflict checks.

### 2.3 Trips and delays (migration DM2)

**`dispatch_trips`**
- **Where and who:**
  - `shift_id`
  - `truck_equipment_id`, `loader_equipment_id`
  - `load_point_id`, `material_id`, `dump_point_id`, `route_id`
  - `driver_name` / `driver_user_id`
  - `assignment_id` (the assignment valid at load time; null if none)
- **Times:**
  - `loaded_at` (UTC)
  - `dumped_at` (null = not dumped yet)
  - `closed_by` (dump, dispatcher_confirm, gps; null = open)
  - `lifecycle` (open, closed)
- **Tonnes:**
  - `nominal_t`
  - `load_factor_id` (the factor used; null + flag `no_load_factor` when none was set, never 0)
  - `weighed_t`, `weighed_source`, `weighed_at` (Phase 2; always null in the MVP)
- **Source and the device record:**
  - `source` (checker_phone, driver_phone, dispatcher_radio, excel, gps, api)
  - `recorded_by_user_id` + name
  - `device_id`, `client_uuid`
  - `device_loaded_at` (raw phone clock), `received_at`
  - `import_batch_id`
- **Quality:**
  - `status` (validated, needs_review, corrected, void)
  - `flags` (JSON)
  - `note`
- **Derived, never typed:** `prev_trip_id`, `cycle_min` (load to load). The service recomputes them on insert, correct and void.
- **Indexes and keys:**
  - `(tenant, shift_id)`
  - `(truck_equipment_id, loaded_at)`
  - `(loader_equipment_id, loaded_at)`
  - unique `(company_id, mine_id, client_uuid)` where `client_uuid` is not null
- **Open vs status:** "open" is the lifecycle, not the status. A trip can be open and validated, or closed and needing review. The UI shows the four canvas labels: Open, Closed, Corrected, Review.

**`dispatch_trip_events`**: the optional detail behind a trip, for the cycle split.
- `trip_id` (nullable until it is matched)
- `truck_equipment_id`
- `kind` (arrive_loader, load_start, loaded, depart_loader, arrive_dump, dumped)
- `at`
- `source` (driver_phone, gps)
- `client_uuid`
- Filled by the driver phone in D6 and by GPS in D7. Without events, there is no split.

**`dispatch_trip_revisions`**
- `trip_id`
- `reason` (NOT NULL)
- `before`, `after` (JSON)
- `changed_by` + name, `changed_at`
- `channel` (web, phone_undo, sync_resolution, import_undo)
- Same as `FuelTransactionRevision`, plus the channel.

**`dispatch_delays`**: one row per piece of equipment.
- `shift_id`, `equipment_id`
- `group_uuid` (shared by the rows made from one "all equipment" entry, so the UI can show one line, e.g. "All equipment (11) · handover")
- `reason_id`, `category` (snapshot)
- `started_at`, `ended_at` (null = running)
- `source` (checker_phone, driver_phone, dispatcher_radio, excel, plan)
- `recorded_by` + name
- `device_id`, `client_uuid`
- `status` (validated, needs_review, corrected, void), `flags`, `note`
- Maintenance notice:
  - `maintenance_notified_at`
  - `maintenance_ack_at`, `maintenance_ack_by_name`
  - `expected_ready_at`
- Indexes: `(tenant, shift_id)`, `(equipment_id, started_at)`, unique client_uuid as for trips.

**Computed delays (queue, waiting for truck) are not stored.** They are calculated from trips when read, so a trip correction flows through by itself. They show in lists with the "Automatic" label and cannot be edited (decision T13).

**`dispatch_delay_revisions`**: same shape as the trip revisions.

### 2.4 Phones, sync, reports and alerts (DM2 for the sync tables, DM3 for the rest)

**`dispatch_devices`**
- `device_id` (UUID made on the phone)
- `user_id` + name
- `label`, `app_version`
- `last_seen_at`, `last_sync_at`, `pending_reported`
- Unique `(tenant, device_id)`.
- Feeds the "checker phone silent > 15 min" rule and the data sources card.

**`dispatch_sync_ops`**: the idempotency log.
- `client_uuid`, `device_id`, `user_id`
- `seq`, `op_type`
- `device_time`, `received_at`
- `result` (accepted, duplicate, conflict, rejected) and `response` (JSON)
- Unique `(company_id, mine_id, client_uuid)`.
- Each op is applied once; a resend returns the stored response.

**`dispatch_sync_conflicts`**
- `op_client_uuid`, `record_type`, `record_id`
- `kind` (assignment_mismatch, possible_duplicate, after_approval, target_changed)
- `detail` (JSON)
- `status` (open, resolved)
- `resolution` (keep, other_truck, cancel)
- `resolved_by` + name, `resolved_at`

**`dispatch_shift_closes`**: the checker's M3 summary.
- `shift_id`, `loader_equipment_id`
- `checker_user_id` + name
- `submitted_at`
- `counts` (JSON per truck), `confirmed`
- `client_uuid`

**`dispatch_handover_notes`**
- `shift_id`
- `author` + name + `author_role` (supervisor, checker, driver)
- `equipment_id` (optional), `text`
- `created_at`
- `client_uuid`

**`dispatch_shift_reports`**: one row per shift.
- `shift_id` (unique)
- `status` (draft, approved, returned)
- `snapshot` (JSON totals frozen at approval)
- `approved_by` + name, `approved_at`
- `returned_reason`
- `changed_after_approval` (bool) + `changes` (JSON list of later trip and delay revision ids)
- `emailed_at`, `email_log` (JSON)
- **Rule:** after approval, trip and delay corrections still need a reason. They also set `changed_after_approval`. The approved snapshot stays as it was, and the report shows both.

**`dispatch_alerts`**: alert events.
- `rule_key`, `shift_id`
- `subject_type` + `subject_id` (equipment, route, device)
- `dedupe_key` (rule + subject + shift)
- `severity`, `payload` (JSON numbers)
- `raised_at`, `last_seen_at`, `cleared_at`
- `acknowledged_at`, `acknowledged_by` + name
- `last_notified_at` (for the 15-minute repeat limit)
- `status` (active, acknowledged, cleared)

**`dispatch_import_batches`**, **`dispatch_import_aliases`**: same shape as Fuel's.
- Datasets: plan, trips, delays.
- Alias kinds: equipment, point, material, reason, person.

### 2.5 Provisional tables (migration DM4, built in D6)

**`dispatch_messages`**
- `shift_id`, `truck_equipment_id`
- `assignment_id`
- `kind` (reassign, info)
- `text`
- `channel` (driver_phone, radio_logged)
- `sent_by` + name, `sent_at`
- `delivered_at`, `acknowledged_at`

**`dispatch_suggestions`**
- `shift_id`
- `kind` (reassign)
- `payload` (truck, from, to, impact numbers)
- `explanation`
- `model_version`
- `status` (open, approved, rejected, expired)
- `decided_by` + name, `decided_at`
- `reject_reason`
- **AI never writes assignments.** Approval goes through the normal dispatcher move, with `source = suggestion`.

Phase 2 (D7) adds GPS positions, geofences and weigh tickets. Weigh tickets fill `weighed_t`; they never touch `nominal_t`.

---

## 3. Shared equipment fields (coordinated with Fuel)

Add three nullable or defaulted columns to the shared `equipment` table. There is no second registry and no side table (decision T2).

| Column | Type | Meaning | Who uses it |
| --- | --- | --- | --- |
| `dispatch_role` | `String(20)`, null | `haul` (truck), `load` (excavator or loader that loads trucks), `support` (dozer, support loader, water truck). Null = not used by Dispatch | Dispatch plan, board, setup |
| `nominal_payload_t` | `Numeric(8,1)`, null | Rated payload. Used to check load factors (a factor above the payload is refused) and for plan capacity. **Not** used as a tonnage fallback | Dispatch; later Equipment and Fuel L/t |
| `has_driver_phone` | `Boolean`, not null, default false | The driver uses the M4 driver phone. Shown as "Driver phone: yes / no" for trucks and "Checker phone" for loading units | Dispatch |

**How to coordinate with Fuel:**
- The columns go in the first Dispatch migration, DM0 `e6b8d0f2a4c7` (built in D0), on top of Fuel's head `d5a7c9e1f3b4` (section 6).
- `schemas/equipment.py`:
  - `EquipmentBase`, `EquipmentUpdate` and `EquipmentResponse` gain the three fields, all optional.
  - Fuel's Setup page and Fuel's tests send none of them, so they are not affected.
  - Validation: `dispatch_role` must be one of `haul`, `load`, `support`; payload must be > 0 and ≤ 500.
- Changing these fields through `PATCH /api/equipment/{id}` stays administrator-only and is audited, like the Fuel fields.
- 08 Setup → Equipment uses the shared endpoints. Its "Modules" column is worked out from which module fields are set and which modules are licensed.
- **Review:** the Fuel owner reviews the D0/D1 change to `models/equipment.py` and `schemas/equipment.py`.
- After the change, every Fuel test (`backend/test_fuel_*.py`) must still pass. Those tests create the `equipment` table from the metadata, so the new defaulted columns are created too.
- Fuel's baseline-reason rule stays in `equipment_service.update_equipment`. Dispatch adds no rules there.

---

## 4. API

All routes are under `/api/dispatch`, and every route depends on `require_module("dispatch")`.

**Named role dependencies**, added in a new DISPATCH section of `auth/dependencies.py`:

| Dependency | Allowed roles |
| --- | --- |
| `require_dispatch_reader` | Every role except Fuel Attendant and Load Checker |
| `require_dispatch_recorder` | Load Checker, Dispatcher, Superintendent and above |
| `require_dispatcher` | Dispatcher, Superintendent and above |
| `require_dispatch_approver` | Superintendent and above |
| `require_administrator` | Administrator (existing) |

The routers live in a package, `backend/app/routers/dispatch/`, which exports `routers = [...]` so `main.py` changes by only two lines (section 8).

| Area | Endpoints | Who | Phase |
| --- | --- | --- | --- |
| Module | `GET /api/modules` now also returns `dispatch` | any | D0 |
| Setup | `GET/PUT /settings` · `GET/POST/PATCH /shift-patterns`, `/crews`, `/materials`, `/points`, `/routes`, `/delay-reasons` · `GET/POST /load-factors`, `POST /load-factors/{id}/void` (reason) · `GET/PATCH /alert-rules/{key}` · `POST /setup/defaults` · `GET /equipment` (registry rows with Dispatch fields + derived status) · `GET /data-sources` | reader (GET), admin (writes) | D1 |
| Shifts | `GET /shifts?date=` · `GET /shifts/current` · `POST /shifts` · `GET /shifts/{id}` | reader / dispatcher | D2 |
| Plans | `GET /shifts/{id}/plan` (latest version) · `POST /shifts/{id}/plan` (`copy_from_shift_id` optional) · `PUT /plans/{id}` (draft only) · `POST /plans/{id}/check` · `POST /plans/{id}/publish` · `POST /plans/{id}/reopen` | approver (writes) | D2 |
| Assignments | `GET /shifts/{id}/assignments` (current) · `GET /shifts/{id}/assignments/history` · `POST /shifts/{id}/assignments` (truck → loader, reason) · `POST /shifts/{id}/assignments/preview` (read-only impact: forecast, match factor before/after, ore change) | dispatcher | D2 |
| Trips | `GET /trips` (shift, loader, material, source, status, lifecycle, search, page; tab counts) · `GET /trips/{id}` · `POST /trips` (dispatcher radio / manual) · `POST /trips/{id}/dump` · `POST /trips/{id}/correct` (fields or `void`, reason required) · `POST /trips/{id}/mark-reviewed` (needs_review → validated, logged as a revision) · `GET /trips/{id}/history` · `GET /trips/export.xlsx` | reader / dispatcher | D2 (API), D3 (page) |
| Delays | `GET /delays` (includes computed ones) · `POST /delays` (one or more equipment, reason, start, optional end) · `POST /delays/{id}/end` · `POST /delays/{id}/correct` · `GET /delays/{id}/history` · `POST /delays/{id}/notify-maintenance` · `POST /delays/{id}/maintenance-ack` (by, expected ready) · `GET /shifts/{id}/time-model` | recorder / dispatcher | D2 |
| Phone (checker) | `GET /phone/context` (my loader in the current shift, its current trucks, materials, counts, settings, server time) · `POST /sync` (section 5) · `GET /phone/conflicts` · `GET /phone/shift-summary` | recorder | D2 (API), D6 (screens) |
| Reports (built) | `GET /shifts/{id}/report` (live figures, plus the frozen snapshot once approved, the changes after approval and who may approve) · `POST /shifts/{id}/report/approve` (`confirmed` required; the shift must have ended; refused while trips need review) · `POST /shifts/{id}/report/return` (reason) · `GET /shifts/{id}/report.pdf` · `GET /shifts/{id}/report.xlsx` · `POST /shifts/{id}/report/email` (`dry_run` builds the message and recipient count only; otherwise sends with the PDF) · `GET/POST /shifts/{id}/handover-notes` · `GET /shifts/{id}/closes` · `GET /phone/shift-summary` · `GET /email/morning/preview` · `GET /email/log` | reader; approve and return by the roles in Setup (`dispatch_settings.report_approver_roles`, D8); email by approver; notes by recorder | D4 |
| Alerts (built) | `GET /alerts?shift_id=&status=open|active|acknowledged|cleared|all` (re-checks the rules first) · `POST /alerts/{id}/ack` | reader / dispatcher | D4 |
| Analytics (built) | `GET /overview?shift_id=` (current shift when omitted: totals with plan so far and forecast, per material, availability, utilisation, cycle, per excavator with match factor and verdict, delays by category and the top three, controllable loss, open delays, open alerts, hourly, the last 7 shifts, data trust) · `GET /productivity?shift_id=` or `?from=&to=` (default the last 7 days, at most 62; trucks with route, t/h and "vs route average", excavators with a time-weighted match factor and verdict, routes, fleet; `baseline` = the 14 shifts before the period, null when they have no trips) · `GET /shifts/{id}/events?after=` (event feed: loads, dumps, delay start and end, moves, notes, alerts; the cursor is the time each record was **saved**, compared inclusively, so a late radio entry or phone sync still arrives; the page drops repeats by `id`) | reader | D5 |
| Imports (built) | `POST /imports` (multipart: dataset plan, trips or delays; `shift_id` for a plan; `date_format`; `date_basis` calendar or shift) · `GET /imports/{id}` · `PUT /imports/{id}/mapping` (mapping + options; re-checks) · `POST /imports/{id}/check` · `POST /imports/{id}/aliases` (remember name matches; re-checks) · `POST /imports/{id}/commit` · `POST /imports/{id}/undo` · `GET /imports` · `GET /imports/template/{dataset}` | approver | D3 |
| D3 page helpers (built) | `GET /shifts/nearby?before=&after=` (the shift running now and the ones around it, created on first use, with `is_current`) · `GET /people?role=load checker` (active users for the checker picker) · `GET /trips?q=` (truck or excavator code, `#seq`, driver, note) with `nominal_t` and `trips_without_factor` totals · `GET /trips/export.xlsx` (same filters; the first nine columns are the import template's, so an export can be fixed in Excel and imported again) · `GET /delays?shift_id=` now adds each delay's `minutes` in the shift so far and `by_reason` · `GET /delays/export.xlsx?shift_id=` · `POST /plans/{id}/check` now adds per-line `nominal_t`, `match_factor` (≈, from the route's shortest cycle), `capacity_trips`, `by_material`, truck and people counts | reader | D3 |
| Live board (built, read-only lanes) | `GET /shifts/{id}/live?after=` (lanes, estimated truck stages, trucks not working with their delay reason, support equipment, KPIs, plan so far, forecast, active alerts, events since the cursor). Polled every 15 s while the browser tab is visible, no websockets in V1. Moves use the D2 assignment endpoints | reader (moves: dispatcher) | D5 (read-only) / D6 |
| Driver phone | `GET /driver/task` · `POST /driver/messages/{id}/ack` · `POST /sync` (events `loaded`, `dumped`, delays) | Haul Driver | D6 |
| AI suggestions | `GET /suggestions?shift_id=` · `POST /suggestions/{id}/approve` (makes the assignment + message) · `POST /suggestions/{id}/reject` (reason) | dispatcher | D6 |
| Pit diagram | `GET /shifts/{id}/pit` (stage per truck, derived; route status) | reader | D6 |

**Error shape** (as in Fuel): `{"detail": {"code": "...", "message": "..."}}`.
- Codes are stable so the UI can translate them, e.g. `reason_required`, `plan_not_draft`, `truck_already_assigned`, `shift_approved_reason_required`, `no_load_factor`.

**Every write that changes master data, a plan, an assignment or a report also writes `log_audit`.** An audit failure never undoes the saved record, as in `routers/equipment.py`.

---

## 5. Offline sync and conflicts (checker phone)

The server part is stable data-model work and is built in **D2**, tested through the API. The phone outbox and the screens are provisional and are built in **D6**.

### 5.1 On the phone

- **Two IndexedDB stores, in a new shared module `frontend/src/offline/` that Fuel's later offline queue can reuse:**
  - `context`: the last `GET /phone/context` (shift, loader, trucks assigned at that moment, materials, settings, server time).
  - `outbox`: one record per operation.
- **Each op holds:**
  - `client_uuid` (UUID v4), `device_id`, `seq` (rises per device), `user_id`
  - `type`
  - `device_time` (when the checker tapped)
  - `base` (the `assignment_id` and `shift_id` the phone believed at the time)
  - `payload`
  - `state` (pending, sending, accepted, duplicate, conflict, rejected)
- **Op types in V1:**
  - `load.create`: loader, truck, material, dump point
  - `load.undo`: target `client_uuid`
  - `delay.start`: equipment, reason, note
  - `delay.end`: target `client_uuid` or delay id
  - `shift.close`: counts, confirmed, handover note
  - `conflict.resolve`: conflict id, choice, truck
- **Records survive closing the app and restarting the phone.** The phone asks `navigator.storage.persist()`. A small service worker caches the app shell so the phone screens open without signal.
- **The undo window (2 min) is enforced on the phone:**
  - If the load has not been sent yet, the op is removed.
  - If it has been sent, a `load.undo` op is queued.
  - After 2 minutes, the button is gone and the dispatcher corrects the trip.
- **Sending:**
  - Sending starts on the `online` event, every 15 s while ops are pending (backing off to 2 min), and on "Send now".
  - Up to 200 ops per request, in `seq` order.
  - The badge shows "N not sent". After 15 minutes without a successful send, the M5 banner asks the checker to read the count to the dispatcher by radio.
- **Sign-in while offline:** an expired session never clears the outbox. The checker signs in again, and only the same user (or a supervisor) can send that device's ops (decision T9).

### 5.2 On the server: `POST /api/dispatch/sync`

**Request:**

```
{ "device_id", "device_now", "app_version", "ops": [ { "client_uuid", "seq", "type", "device_time", "base": {...}, "payload": {...} } ] }
```

**Response:**

```
{ "server_now", "results": [ { "client_uuid", "result": "accepted|duplicate|conflict|rejected", "record": {"type", "id"}, "conflict_id", "code", "message" } ], "context": {...} }
```

1. **Idempotency.** Each op is looked up in `dispatch_sync_ops` by `(tenant, client_uuid)`. If it is there, the stored response is returned with `result = duplicate`. Otherwise the op is applied in its own savepoint and its response is stored. A resent batch can never double-count a load.
2. **Order.** Ops are applied in `seq` order per device. Gaps are allowed; a missing op is simply sent later.
3. **Clock.**
   - The server works out `offset = server_now − device_now`.
   - If |offset| ≤ 2 min, `device_time` is used as is.
   - Otherwise every time in the batch is shifted by the offset, the trip gets the flag `clock_adjusted`, and the raw phone time stays in `device_loaded_at`.
   - The trip time is always the tap time, never the time the server received it.
4. **Device heartbeat.** Every request updates `dispatch_devices.last_seen_at` and `pending_reported`.
5. **Validation.**
   - Only impossible data is **rejected**: an unknown loader or truck id at this tenant, a time more than 5 min in the future after the clock fix, or a malformed op.
   - Everything else is **accepted**. When something is wrong, the record gets `needs_review` and a flag, because a count must never be lost.

### 5.3 Conflicts: the server never resolves them silently

| Case | Detection | What happens | Who resolves |
| --- | --- | --- | --- |
| **Truck moved while the phone was offline** (canvas M5: MT86-08 moved to EX-03 at 14:22; the phone recorded it on EX-02 at 14:36) | The assignment valid at `device_time` puts the truck on another loader, and `base.assignment_id` is older | The trip is saved as recorded, with `needs_review` and the flag `assignment_mismatch`, and a conflict item is created | Checker on M5: **"Yes, it loaded here"** (keep; the dispatcher gets "truck came back"), **"It was another truck"** (correct the truck, reason recorded, original kept), **"Wrong tap, cancel"** (void with reason). The dispatcher sees it in 04 → Review until it is resolved |
| **Dispatcher added the same trip by radio** while the phone was offline | Same truck and loader, a radio trip within ±`radio_match_window_min` (5) of `device_time`, not yet linked | Exactly one candidate: no new trip; the phone record is linked to the radio trip (`client_uuid`, `device_loaded_at` stored, a revision with channel `sync_resolution`, the time kept as entered). Several candidates: a new trip with `needs_review` + `possible_duplicate` | Automatic if there is one match; otherwise the dispatcher (decision T10) |
| **Undo of a trip the dispatcher already changed** | The target trip is `corrected` or `void` by someone else | The undo is not applied; the result is `conflict`, kind `target_changed`, with the current values | Checker sees "already changed by the dispatcher"; nothing else to do |
| **Loads arrive after the shift report was approved** | The shift status is `approved` | Accepted into that shift with `needs_review` + `after_approval`; the report gets `changed_after_approval`; the supervisor is told | Supervisor reviews in 07 |
| **Truck not in any plan, inactive, or in a technical delay** | Lookup | Accepted with a flag (`not_in_plan`, `equipment_in_delay`) and `needs_review` | Dispatcher in 04 |
| **Possible duplicate tap** | Same truck at the same loader within `min_load_interval_min` | Accepted with `possible_duplicate` | Dispatcher in 04 |
| **Overlapping delays for one machine** | A delay starts while another is open for the same equipment | The new delay is saved; the older one is flagged `overlap` | Dispatcher in 05 |

Every resolution writes a revision with the reason and who resolved it. The original values are never lost.

---

## 6. Alembic migration plan

**Rule 1: no Dispatch migration is written until Fuel Phase 4's migration `d5a7c9e1f3b4` is committed.**
- The first Dispatch migration sits on top of it: `down_revision = "d5a7c9e1f3b4"`.
- In practice, D0 starts only after Fuel Phase 4 is committed. D0 itself has no migration. The Dispatch feature branch is rebased onto that commit (or onto `main` after Phase 4 merges) before D1 creates DM1.

**Rule 2: whichever module merges second re-points its first new migration.** For Fuel Phase 5 the order is decided (D3-1, section 11): Fuel Phase 5 merges first, and Dispatch's `e6b8d0f2a4c7` moves its `down_revision` onto Fuel Phase 5's head at merge time.
- **Done (2026-11-11, merge into `main`):** `e6b8d0f2a4c7` now has `down_revision = "e6b8d0f2a4c5"` (Fuel Phase 5). The chain on `main` is `d5a7c9e1f3b4` (Fuel 4) → `e6b8d0f2a4c5` (Fuel 5) → `e6b8d0f2a4c7` (DM0) → … → `d7f9b1c3e5a8` (DM3c, D5), with one head. From now on, Fuel's next migration goes on top of `d7f9b1c3e5a8`.
- If Fuel adds another migration (a Phase 4 fix, Phase 5) before a Dispatch phase merges, the Dispatch branch rebases and changes its oldest unmerged migration's `down_revision` to Fuel's new head.
- The same applies the other way round. Fuel's later migrations go on top of Dispatch's head once Dispatch has merged.
- Use no `alembic merge` revisions; keep the history linear, as it is today.

**Rule 3: a test enforces one head.**
- D0 adds `backend/test_alembic_heads.py`. It loads `ScriptDirectory` from `backend/alembic.ini` and asserts:
  - `len(get_heads()) == 1`
  - every revision has at most one `down_revision`
  - every revision id is unique
- It runs with the rest of the backend tests, so two heads fail fast on either branch after a rebase.

**Rule 4: each migration can be undone and is tried on PostgreSQL.**
- On a scratch database: `upgrade head` → `downgrade -1` → `upgrade head`.
- Also check `app/scripts/v1_0_schema_contract.py` still passes, as Fuel's migrations were checked.

**Planned migrations:**
- Revision ids are chosen when each file is created, as hand-picked 12-character hex ids like the existing ones.
- File names follow `<id>_dispatch_<name>.py`.

| Migration | Phase | Contents |
| --- | --- | --- |
| DM0 `e6b8d0f2a4c7_dispatch_equipment_fields` (built) | D0 | The 3 `equipment` columns and the `ck_equipment_dispatch_role` check, on top of Fuel Phase 4's `d5a7c9e1f3b4` |
| DM1 `f7c9e1a3b5d8_dispatch_foundation` (built) | D1 | `dispatch_settings`, `dispatch_shift_patterns`, `dispatch_crews`, `dispatch_materials`, `dispatch_load_factors`, `dispatch_points`, `dispatch_routes`, `dispatch_delay_reasons`, `dispatch_alert_rules` |
| DM2 `a8d0f2b4c6e9_dispatch_records` (built) | D2 | `dispatch_shifts`, `dispatch_shift_plans`, `dispatch_plan_loaders`, `dispatch_plan_trucks`, `dispatch_plan_items`, `dispatch_assignments`, `dispatch_trips`, `dispatch_trip_events`, `dispatch_trip_revisions`, `dispatch_delays`, `dispatch_delay_revisions`, `dispatch_devices`, `dispatch_sync_ops`, `dispatch_sync_conflicts` |
| DM3a `b3d5f7a9c1e4_dispatch_imports` (built) | D3 | `dispatch_import_batches` (with a `records` JSON column: the trip ids, delay ids, or the plan and the draft lines it replaced, for undo), `dispatch_import_aliases`. On `a8d0f2b4c6e9`. No change to D2 tables |
| DM3b `c5e7a9b1d3f6_dispatch_reports_alerts` (built) | D4 | `dispatch_shift_closes`, `dispatch_handover_notes`, `dispatch_shift_reports`, `dispatch_alerts`, `dispatch_email_log`, and the nullable column `dispatch_settings.report_approver_roles` (D8 kept in Setup). On DM3a `b3d5f7a9c1e4` |
| DM3c `d7f9b1c3e5a8_dispatch_alert_emails` (built) | D5 | The nullable JSON column `dispatch_alert_rules.recipient_emails` (extra addresses per rule, decision D5-2). On DM3b `c5e7a9b1d3f6` |
| DM4 `dispatch_live` | D6 | `dispatch_messages`, `dispatch_suggestions` |
| DM5+ | D7 | GPS positions, geofences, weigh tickets |

---

## 7. Frontend routes and pages

**Desktop routes** are inside `MainLayout` (with the sidebar). **Phone routes** are full screen, like Fuel's phone routes. The routes are defined in `frontend/src/pages/dispatch/routes.jsx`, so `App.jsx` only adds a few lines (section 8).

| Route | Page component | Canvas board | Phase | Design status |
| --- | --- | --- | --- | --- |
| `/app/dispatch` (`?shift=`) | `DispatchOverview` (built; managers and supervisors; the setup card shows while setup is incomplete), a redirect to `/app/dispatch/live` (dispatchers), or the phone note (load checkers) | 01 | D5 | Not classified |
| `/app/dispatch/live` (`?shift=`) | `DispatchLive` (built: read-only lanes, trucks not working, support, alerts, event feed; move from the side panel with the impact preview and undo) | 02 | D5 read-only lanes / D6 interactions | Interactions provisional |
| `/app/dispatch/pit` | `DispatchPit` | 09 | D6 | Provisional |
| `/app/dispatch/map` | `DispatchMap`, hidden until GPS is connected | 10 | D7 | Provisional |
| `/app/dispatch/plan` (`?shift=`) | `DispatchPlan` (built) | 03 | D3 | Stable |
| `/app/dispatch/trips` (`?shift=&tab=&loader=&material=&source=&q=&page=`) | `DispatchTrips` (built) | 04 | D3 | Stable |
| `/app/dispatch/delays` (`?shift=&tab=`) | `DispatchDelays` (built) | 05 | D3 | Stable |
| `/app/dispatch/productivity` (`?period=shift|week|month&shift=`) | `DispatchProductivity` (built: trucks grouped by route, excavators, routes; fleet KPIs against the 14 shifts before) | 06 | D5 | Not classified |
| `/app/dispatch/report` (`?shift=`; opens on the last ended shift) | `DispatchReport` (built; alert list also on 05) | 07 | D4 | Stable |
| `/app/dispatch/setup` (`?tab=`) | `DispatchSetup` with tabs equipment, points, materials, shifts, reasons, alerts, sources | 08 | D1 | Stable |
| `/app/dispatch/import` (`?dataset=&shift=`) | `DispatchImport` (built), the same 4 steps as Fuel 07 | (no board; Excel buttons on 03, 04, 05; Setup's own Excel import is not built) | D3 | Follows Fuel 07 |
| `/app/dispatch/phone` → `load` | `PhoneLoad` | M1 | D6 | Provisional |
| `/app/dispatch/phone/delay` | `PhoneDelay` | M2 | D6 | Provisional |
| `/app/dispatch/phone/shift` | `PhoneShiftSummary` | M3 | D6 | Provisional |
| `/app/dispatch/phone/queue` | `PhoneQueue` (send queue, conflict choices) | M5 | D6 | Provisional |
| `/app/dispatch/driver` | `DriverTask` | M4 | D6 (optional) | Provisional |

### 7.1 Excel columns to ask the mine about (open question D6)

Built from the canvas boards until the mine sends its real sheet. Every name below lives in `backend/app/services/dispatch/import_columns.py`; the import also accepts the English names, and a column the page does not recognise can be matched by hand. **Ask the mine for one real shift plan sheet, one day of the trip log and one day of delays before the test**, and change only that file.

| Dataset | Columns (bold = required) | Rules |
| --- | --- | --- |
| Shift plan (03), one row per truck | **Экскаватор**, Машинист, Бүртгэгч, Блок, Материал, Буулгах цэг, Рейс, Ачилт/цаг, **Машин**, Жолооч, Эргэлзээтэй, Тэмдэглэл | A blank excavator cell continues the excavator above (merged cells). A truck cell may list several trucks ("MT86-01, MT86-02") with their drivers in the same order. "Эргэлзээтэй" = тийм / yes / 1 / x; the note on that row becomes the truck's reason. The route is picked when Setup has exactly one route from the block to the dump point. The file fills the chosen shift's draft (a published plan gets a new draft version); planned delays on the draft are kept; nothing is published |
| Trips (04), one row per load | Огноо, **Ачилт**, Буулгалт, **Машин**, Жолооч, **Экскаватор**, Материал, Буулгах цэг, Тэмдэглэл | The load cell may hold a full date and time instead of a separate date. "Shift date" mode puts night-shift times after midnight on the next day. A material left blank comes from the plan line. Tonnes in the file are never read: nominal tonnes come from the load factor (blank, never 0, when none is set). A row within 1 minute of a recorded trip of the same truck is skipped as a duplicate. Each trip goes through the radio-entry checks (review flags) |
| Delays (05), one row per machine | Огноо, **Эхэлсэн**, Дууссан, **Техник**, **Шалтгаан**, Тэмдэглэл | Reason by code or name; the computed reasons (queue, waiting for truck) cannot be imported. An end before the start rolls past midnight only for spans up to 12 hours. A row within 1 minute of the same machine and reason is skipped |

**New frontend files:**
- **Pages:** `src/pages/dispatch/` for the pages above, plus:
  - `components/`: CommandBar, PivotTabs, DataGrid, DetailPanel, MessageBar, StatusBadge (state = icon + label + colour), SourceLabel, TonnesLabel (always says nominal or weighed), KpiCard, ShiftPicker
  - `useDispatchText.js`
  - `routes.jsx`
  - `phone/`
- **Theme:** `src/pages/dispatch/theme/`:
  - `dispatch.css` holds Fluent tokens as CSS variables on `.dispatch-root`, overridden under `.dispatch-root[data-theme="dark"]`. The maps sit in `.light-scope`.
  - `DispatchThemeProvider.jsx` (a scoped MUI theme so MUI parts follow light and dark).
  - `useDispatchTheme.js`. The choice is stored per viewer in `localStorage`, wrapped in try/catch.
- **Shared, not Fuel-owned:**
  - `src/api/dispatchApi.js`
  - `src/api/modulesApi.js` (shared `getModules`)
  - `src/utils/dispatchRoles.js`
  - `src/utils/roleHome.js` (home path for every phone role: Fuel Attendant → Fuel phone, Load Checker → Dispatch phone, Haul Driver → driver task)
  - `src/offline/` (outbox, sync client, `useOnline`)
  - `public/dispatch-sw.js` (service worker, D6)
- **Translations:** `src/i18n/dispatchTranslations.js`, plus per-phase files merged the way Fuel does it. Mongolian comes from the canvas; English is written alongside. **No text in components**, so the wording pass after the mine test changes one file.
- **Navigation:** `src/layout/dispatchNav.js`, the four sidebar groups from the context doc, section 6.

---

## 8. Files Fuel and Dispatch both touch

**Merge order: Fuel Phase 4 merges first, then each Dispatch phase rebases on it.** Every shared-file edit in a Dispatch phase goes in its own commit ("shared: …"), so the Fuel owner can review it and it can be re-applied easily. The edits are placed to leave untouched lines between them and Fuel's own changes, so git merges them without conflicts.

| File | Fuel Phase 4 change (from the main checkout) | Dispatch change | How to stay conflict-free |
| --- | --- | --- | --- |
| `backend/app/main.py` | Adds `fuel_actions`, `fuel_reports` to the `from app.routers import (...)` tuple and two `include_router` lines after `fuel_anomalies` | One import line `from app.routers.dispatch import routers as dispatch_routers`, placed right after `from app.routers import reports` (line 12, away from the tuple); one block `for router in dispatch_routers: app.include_router(router)` just above the "Root Endpoint" divider, keeping a blank line between it and Fuel's last `include_router` | Dispatch never edits the shared tuple or Fuel's block; new Dispatch routers are added in `routers/dispatch/__init__.py`, not in `main.py` |
| `backend/app/models/__init__.py` | Adds `FuelAction`, `FuelEmailLog` to the fuel import and to `__all__` | A separate `from app.models.dispatch import (...)` block after the fuel block, and `__all__ += [...]` after the list | No edits inside Fuel's import or inside the `__all__` list |
| `backend/app/auth/dependencies.py` | Not touched | New roles in `VALID_ROLES`; a new `# DISPATCH` section at the end | Append only |
| `backend/app/services/module_license_service.py` | Not touched | `LICENSABLE_MODULES += dispatch`, label; Core switch-off (T1) | Dispatch-only change; Fuel owner reviews |
| `backend/app/models/equipment.py`, `schemas/equipment.py` | Not touched | 3 optional fields (section 3) | Fuel owner reviews; all Fuel tests must pass |
| `backend/app/routers/users.py` | Not touched | `ALLOWED_ROLES` + 2 roles | Small, separate commit |
| `frontend/src/App.jsx` | Not touched in the main checkout yet; Phase 4's 06 Actions page may add a route | One import of `dispatchAppRoutes`, `dispatchPhoneRoutes` from `pages/dispatch/routes.jsx`; one line inside `/app` after the Fuel block, one line after Fuel's phone block; `AppHome` uses `roleHome.js` | Dispatch routes live in their own file; no edits to Fuel's route lines |
| `frontend/src/layout/Sidebar.jsx` | Not touched yet; Phase 4 may add a Fuel nav item to `fuelNavItems` | Replace the `isFuelArea ? fuelNavItems : navItems` expression with an area lookup that imports `dispatchNavItems` from `dispatchNav.js`; add `loadChecker`, `dispatcher` to `LOCALIZED_ROLE_KEYS`; theme switch in the footer, shown in the Dispatch area only (T12) | `fuelNavItems` is not edited or moved, so a Fuel nav change merges cleanly |
| `frontend/src/layout/ModuleSwitcher.jsx`, `hooks/useModules.js` | Not touched | Module list with path prefixes; `DEFAULT_MODULES.dispatch = false`; `getModules` from `modulesApi.js` | Dispatch-only change; `fuelApi.getModules` is left in place |
| `frontend/src/i18n/translations.js` | Not touched (Phase 4 strings go into `fuelTranslationsPhase4.js` through `fuelTranslations.js`) | `import { dispatchTranslations }` at the top; `translations.EN.dispatch = …` and `translations.MN.dispatch = …` as the last lines; role labels in `userManagement` | Append after Fuel's two lines without editing them |
| `frontend/src/pages/UserManagement.jsx` | Not touched | 2 roles in `ROLE_OPTIONS` and the key map | Small, separate commit |
| `frontend/src/pages/Login.jsx` | Not touched | Import `homePathForRole` from `utils/roleHome.js` | `utils/fuelRoles.js` keeps its exports and is not edited |
| `fuelTranslations*.js`, `api/fuelApi.js`, `utils/fuelRoles.js`, all `services/fuel/*`, `models/fuel.py` | Phase 4 edits several | **Not edited by Dispatch** | Shared helpers are moved out only by the separate PR in decision T4, after Phase 4 merges |

---

## 9. Phased build order

The backend and data model come first. The provisional screens come last, because they wait for the mine usability test (UX test plan, 25 tasks, 7 participants, 2 days). D0–D5 can go ahead before the test. D6 starts only after the test, with no critical or major issue left open and the user's sign-off on the changed canvas.

| Phase | Delivers | Depends on | Done when |
| --- | --- | --- | --- |
| **D0 Shared groundwork** (built 2026-11-11; small PR, reviewed by the Fuel owner) | `dispatch` licence key + label; `GET /api/modules` with `dispatch`; `modulesApi.js`, `useModules` and `ModuleSwitcher` for N modules; Sidebar area lookup (empty Dispatch nav behind the licence); Dispatcher and Load Checker roles in all five places; `roleHome.js`; `test_alembic_heads.py`; Core switch-off if T1 is approved; shared helper extraction if T4 is approved | Fuel Phase 4 committed | Fuel, Core and Dispatch-licensed test sites show the right modules; all existing tests pass |
| **D1 Data model and setup API** (built 2026-11-11) | DM1 `f7c9e1a3b5d8`; `models/dispatch.py` (master data); `services/dispatch/` (setup, idempotent defaults, pure measurement rules); setup API under `/api/dispatch` (`routers/dispatch/`); the enable script creates the defaults when Dispatch is switched on | D0 | Every setup rule tested through the API; migration matches the models |
| **D1b Setup page and shell** (built 2026-11-11) | **08 Setup** page with all tabs and the data sources card; Dispatch shell (nav groups, Fluent CSS, light/dark theme); `seed_dispatch_demo.py` with the fluorspar sample | D1 | Admin can set up the sample mine end to end in both themes and both languages |
| **D2 Records backend** (built 2026-11-11; `GET /trips/export.xlsx` moved to D3 with its page; `shift.close` sync op answers "not available" until D4) | DM2; shifts, plan versions (draft, check, publish, reopen, copy), assignments with history and the impact preview calculation; trips (create, dump, correct, void, mark reviewed, history; nominal tonnes from dated factors; checks); delays (start, end, correct, maintenance notice, time model; computed queue and waiting); `/phone/context`, `/sync` with idempotency, clock fix and conflicts | D1 | API tests for every rule in section 10 pass; a scripted offline replay creates no duplicates |
| **D3 Stable desktop pages** (built 2026-11-11; templates from the canvas 03/04/05 columns until the mine's sheet arrives, decision D3-2; `GET /trips/export.xlsx` and a delays export built here) | **03 Shift plan**, **04 Trip log**, **05 Delays**; dispatcher radio entry (add trip, start or end delay) from 04 and 05; Excel import (plan, trips, delays) with templates from the mine's sheet (D6); DM3a import tables | D2 | A supervisor can plan, publish, and a dispatcher can run a whole shift from radio calls, with review and corrections |
| **D4 Report, alerts, email** (built 2026-11-11; scheduling and missed or overlapping runs in `docs/dispatch/DISPATCH_NOTIFICATIONS.md`; built on Fuel Phase 4's mail service as it is on this branch, decision D4-2) | **07 Shift report** with approval, return, PDF, Excel and the frozen snapshot; checker shift close (API); handover notes; alert rules engine (evaluated on writes, by the live endpoint, and by `scripts/dispatch_notifications.py` every minute) with ack and the 15-min repeat limit; the alert list on 05/07; morning email through `graph_mail_service.py`; DM3 report and alert tables | D3; Fuel Phase 4 merged (mail service) | A shift closes, is approved, and the 08:15 email arrives; each MVP rule raises and clears |
| **D5 Derived analytics** (built 2026-11-11; decisions D5-1 to D5-4; pilot server steps in `docs/dispatch/DISPATCH_PILOT_CHECKLIST.md`) | **01 Overview**, **06 Productivity** (read-only); read-only lanes on **02** with the move done from the side panel (T7); the event feed; a trip closes when the same truck loads again (D5-1); extra alert email addresses (D5-2, DM3c) | D4 | Numbers match the section 4 rules on the sample data (`test_dispatch_analytics.py`) |
| — | **Mine usability test** (UX test plan) + answers to D1–D9 | D1–D5 deployed to a test site | No critical or major issue open; canvas updated and signed off |
| **D6 Provisional screens** | Phones **M1–M3**, **M5** (outbox, service worker, conflict choices), **M4** driver phone (if D2 says so); **02** pointer drag-and-drop, impact dialog, alert panel, **AI suggestion** (approve / reject; DM4); **09 Pit diagram**; Mongolian wording pass | Mine test | Offline drill passes on a real Android phone; the 25 test tasks pass |
| **D7 Phase 2** | **10 GPS map**, geofence trips, tracker health, replay; truck scale and crusher weights (`weighed_t`); underground mode if D1 says so | Partner data access (D9) | Separate plan |

If D9 comes back "yes, the trucks have trackers", the GPS map and geofence trips move forward. They then need a separate plan for the partner API before D6.

---

## 10. Test plan

### 10.1 Backend unit tests (`backend/test_dispatch_rules.py`, pure functions, no database)

**Nominal tonnes:**
- The factor is chosen by the trip's local date. Two factors with different `valid_from` dates give different tonnes on each side of the date.
- A new factor does not change stored trips.
- With no factor, `nominal_t` is None with the flag `no_load_factor`, not 0.
- `weighed_t` stays None until a weigh source exists.
- A factor above the truck's `nominal_payload_t` is refused.

**Trip lifecycle:** a load opens a trip. A dump or a dispatcher confirmation closes it. An open trip counts as a trip.

**Cycle (load to load):**
- Cycles are per truck within one shift. The first load of the shift has none.
- A cycle that spans a recorded delay of that truck is excluded from averages (T14).
- Averages are per route.

**Time model:**
- The canvas numbers: 3,040 / 190 / 2,231 → availability 93.8%, utilisation 78.3%.
- A night shift across midnight.
- A delay that crosses the shift boundary is clipped to the shift.

**Match factor:**
- EX-02: 4 × 4.5 ÷ 12.0 = 1.50.
- No trucks → 0.00 with "no trucks".
- No load-time data → None, "not measured".

**Plan so far and forecast:**
- Plan so far is prorated by working time elapsed, with planned delays left out.
- The forecast is labelled as a forecast.

**Computed delays:**
- Excavator waiting = gaps between loads at that excavator beyond the load time.
- Truck queue = the T8 estimate, labelled "≈". It is replaced by the measured value when driver-phone events exist.
- Changing a trip changes the computed delays.

**Trip checks:**
- possible duplicate inside `min_load_interval_min`
- cycle below the route minimum, or above the maximum
- not in plan, equipment in delay

### 10.2 API contract tests (`backend/test_dispatch_api.py`, `test_dispatch_reports.py`; Fuel's SQLite + TestClient harness)

**Licensing:**
- 403 when `dispatch` is not enabled.
- Works on a site with Dispatch only, and on one with Dispatch and Fuel.
- `GET /api/modules` shows `dispatch`.

**Tenant isolation:** company 2 never sees, changes or syncs company 1's shifts, trips, devices or conflicts.

**Roles:**
- A checker can record and sync, but cannot correct, publish or approve.
- A dispatcher can correct trips and move trucks.
- A superintendent can publish plans and approve reports.
- A viewer can read only.
- A fuel attendant gets 403 on Dispatch.
- An administrator can change setup.

**Corrections:**
- Every change needs a reason.
- The revision keeps `before` and `after`.
- Void never deletes, and a voided trip cannot be changed.
- Mark-reviewed is logged.

**Plans:**
- Draft → publish → reopen makes a new version, and the old one stays readable.
- Copy from the previous shift.
- A truck twice in one plan is refused.
- The check warnings include a truck in repair and over-capacity.

**Assignments:**
- A move closes the old row and opens a new one.
- History is complete.
- The preview changes nothing.

**Reports:**
- Approval freezes the snapshot.
- A later correction needs a reason and sets `changed_after_approval`.
- A return needs a reason.
- PDF and Excel download.
- The email is sent once, with the mail service mocked.

**Alert rules:**
- Each MVP rule raises at its threshold and clears when the condition ends.
- Ack works.
- A repeat inside 15 min does not notify again.
- A disabled rule never raises.
- The GPS rule stays off without GPS.

**Equipment fields:**
- PATCH with the three fields works and is audited.
- Fuel's setup calls are unchanged.
- **All `test_fuel_*.py` still pass.**

### 10.3 Sync tests (`backend/test_dispatch_sync.py`)

- The same batch sent twice → one trip; the second response says `duplicate` with the same ids.
- Out-of-order `seq`, and missing `seq` filled in later.
- Clock offset of 0, of 90 s and of 10 min (adjusted, flagged, raw time kept).
- **Truck moved while offline:**
  - The trip is saved with `needs_review` and a conflict is created.
  - Each of the three resolutions is checked, and each keeps the original and writes a revision.
- **Radio-entry match:** one candidate → linked, no new trip; two candidates → `possible_duplicate`.
- **Undo:**
  - Undo inside the window voids the trip with a revision.
  - Undo of a trip the dispatcher already corrected → `target_changed`.
- A load for an approved shift → `after_approval` flag, and the report is marked.
- A rejected op (unknown truck id) does not block the rest of the batch.
- A user from another tenant cannot send a device's ops; the same user after signing in again can.

### 10.4 Migrations

- `test_alembic_heads.py`: one head, linear chain.
- Manual on PostgreSQL before each merge: upgrade → downgrade → upgrade, plus `v1_0_schema_contract` and the demo seed.
- After DM1: the Fuel suite and the Core suites (`test_config_rbac.py`, `test_v1_0_database_bootstrap.py`, ...) pass.

### 10.5 Frontend

There is no unit-test runner yet. Proposal: add `vitest` in D2 for `src/offline/` (outbox order, undo window, retry) and for the format helpers only (T15).

For every page:
- `npm run build` and `npm run lint` are clean.
- Browser checks against the canvas board:
  - at 1366 px and 375 px
  - light and dark
  - MN and EN
  - keyboard only (the move from the side panel has to work without dragging)
  - focus rings
  - targets of at least 44 px on phones
  - "missing is not zero" states
- Module switcher with 1, 2 and 3 licensed modules.

### 10.6 At the mine

1. **Before D6:** run the UX test plan (25 tasks, Mongolian task cards, words check). Log issues. Answer D1–D9.
2. **Shadow shift** (after D3 or D4): one full shift recorded in Dispatch alongside the mine's current paper or Excel method.
   - Trip counts per truck must match.
   - Nominal tonnes must match the mine's factor arithmetic.
   - Every difference is explained in 04.
3. **Offline drill** (D6), on a real Android phone, with gloves, outdoors:
   - Airplane mode for 30 minutes, 20 loads, one undo.
   - The dispatcher moves a truck during the gap.
   - Reconnect: no loss, no double count, and the conflict is resolved on M5.
   - Phone restart while offline.
   - Token expiry while offline.
4. **Pilot acceptance:** the supervisor approves 5 consecutive shift reports with 0 open trips. The morning email arrives at 08:15.

### 10.7 Performance

- `GET /shifts/{id}/live` < 300 ms for 8 trucks and 3 loaders with 30 days of trips.
- `/sync` with 200 ops < 2 s.
- *Measured 2026-11-12* (private PostgreSQL 17, 60 shifts, 16,709 trips, 304 delays; 8 trucks on 3 excavators; in-process, 20 runs): live median 105 ms, p95 195 ms (77 queries); event feed 16 ms; move preview 44 ms; overview about 190–270 ms. 06 Productivity reads a period in a fixed set of grouped queries (`_Period` in `analytics_service.py`): one shift 0.24 s, a week 0.36 s, a month 0.74 s, 62 days 0.81 s (before: 1.1 s, 3.0 s, 8.9 s and 9.1 s, at about 35 queries per shift). `/sync` was not timed.
- Indexes in section 2 cover the shift and time lookups.

---

## 11. Decisions

**Accepted on 2026-11-11.** The user approved all of T1–T15 as recommended ("Accept all"). The third column is now the agreed decision.

| # | Decision | Accepted decision (2026-11-11) |
| --- | --- | --- |
| T1 | **Core switch-off.** Core is implicit for every site, so a Dispatch-only (or Fuel-only) customer still sees Core pages and APIs | In D0, a `mine_modules` row `core` with status `suspended` turns Core off. Without a row, Core stays on, so existing customers are unaffected. Add a router-level `require_module("core")` on the Core routers, and hide Core in the sidebar and switcher. Fuel benefits too |
| T2 | **Where the Dispatch equipment fields live** | Three nullable or defaulted columns on the shared `equipment` table (section 3); no side table |
| T3 | **Roles** | New **Dispatcher** and **Load Checker** roles. The shift supervisor (мастер) uses **Superintendent**. **Haul Driver** is added in D6 only if the driver phone is used. One role per user, so a person who is both a fuel attendant and a checker needs two logins |
| T4 | **Shared helpers** now in Fuel modules: the import engine helpers and the time helpers | After Fuel Phase 4 merges, a small PR moves `read_table`, `parse_*`, `Resolver`/`_canonical` and the time helpers into `app/services/imports/common.py` and `app/services/common/time.py`. Fuel re-imports them with no behaviour change, and its tests pass. Until then Dispatch imports them from `app.services.fuel.*` without editing those files |
| T5 | **Site time zone** is in `fuel_settings` | `dispatch_settings.timezone` for now; move both to `mine_settings` later in one shared change |
| T6 | **01 Overview and 06 Productivity** are not classified on the canvas | Build them in D5 as read-only pages after the stable boards. Their numbers follow the stable rules; their layout may change after the test |
| T7 | **A dispatcher screen before the mine test?** | Yes: in D5, read-only lanes on 02 with the move done from the side panel (the canvas's keyboard path), without drag-and-drop or AI. The pilot can then run a shadow shift before D6 |
| T8 | **How queue time is computed from the load log** (the approved rule says queue and waiting are computed from loads, but without GPS a truck's arrival time is unknown) | Excavator waiting = gaps between loads at that excavator beyond its load time (measured). Truck queue = max(0, load-to-load cycle − the route's reference cycle), counted only while the excavator had no idle gap. The reference cycle is the route's median over cycles without a gap, from the last 14 shifts, or the route's minimum until there is enough history. Queue is labelled "≈ estimated from loads" unless driver-phone or GPS events measure it. *As built (`services/dispatch/cycle_reference.py`, computed per request, never stored): clean cycles are load-to-load cycles on the route that are not voided, have no delay inside (T14) and are not flagged outside the route's cycle limits; plan lines carry no truck model, so matching is by route. Order: (1) the median over the 14 shifts up to and including the one looked at, once they hold at least 10 clean cycles ("14-shift median"); (2) else this shift's median, once it holds at least 5 ("this shift's median"); (3) else the route's set minimum ("route minimum, not measured"), the fastest likely cycle, so results are a best case. One query per shift. Used by the plan check, queue estimate, overview and productivity match factor, live-board stages, alert rules and the move preview; the overview, live lanes and move preview name the source.* |
| T9 | **Session length for phones** (60-minute tokens, no refresh) | A refresh token, or a longer token (one shift) for the Load Checker and Haul Driver roles only. The outbox always survives signing in again. Needs a security review |
| T10 | **Radio trip vs phone record** | Link automatically when exactly one radio trip matches within 5 min; otherwise mark for review |
| T11 | **SMS alerts** (breakdown not accepted). The code has no SMS provider | MVP: board and email only, and the SMS channel is shown as "not connected". Choose a Mongolian SMS gateway later |
| T12 | **Light/dark switch placement** | In the sidebar footer, shown only in the Dispatch area. It changes Dispatch pages only, so Fuel and Core keep their look |
| T13 | **Computed delays stored or calculated** | Calculated when read, never stored |
| T14 | **Cycles that span a recorded delay** | Excluded from averages and shown with the delay |
| T15 | **Frontend test runner** | Add `vitest` for the offline outbox only (D2 or D6) |

**D3 decisions, accepted on 2026-11-11** ("Yes, continue D3"):

| # | Decision | Accepted decision (2026-11-11) |
| --- | --- | --- |
| D3-1 | **Migration merge order with Fuel Phase 5.** Fuel Phase 5 (`e6b8d0f2a4c5_fuel_phase5.py`, uncommitted in the main checkout) and Dispatch D0 (`e6b8d0f2a4c7`) both sit on `d5a7c9e1f3b4`; merging both makes two heads | **Fuel Phase 5 merges first.** At merge time Dispatch's `e6b8d0f2a4c7` changes its `down_revision` from `d5a7c9e1f3b4` to Fuel Phase 5's head (section 6, rule 2). Nothing is re-pointed before Fuel Phase 5 is committed. `backend/test_alembic_heads.py` stays the guard. Note that the two ids differ only in their last digit |
| D3-2 | **Plan import template** | Built now from the canvas 03 columns. All column names live in one file, `backend/app/services/dispatch/import_columns.py`, so the mine's real sheet is a small change there. The expected columns are listed in section 7.1, to ask the mine for a sample before the test |
| D3-3 | **T4 import helpers** | Imported from `app.services.fuel.import_service` for now, with no edits to Fuel files. The move to a shared module is its own change after Fuel Phase 5 lands |

**D4 decisions, accepted on 2026-11-11** ("Yes, continue D4"):

| # | Decision | Accepted decision (2026-11-11) |
| --- | --- | --- |
| D4-1 | **Who approves the report and who gets the 08:15 email** (open question D8) | Built to the Setup defaults: approvers are Superintendent and above, the morning email goes to the mine manager and general manager at 08:15 (off until switched on). Both are settings (`report_approver_roles`, `morning_email_roles`, `morning_email_time`), so the mine's answer is a Setup change, not a code change |
| D4-2 | **Mail service** | Dispatch uses Fuel Phase 4's `services/graph_mail_service.py` as it is on this branch, with no edits to Fuel's mail files. Dispatch adds its own recipients, texts and send log (`services/dispatch/notification_service.py`). Note for the Fuel owner: nothing was missing from the service; Dispatch only relies on `send_graph_mail(to, subject, html, attachments)` and `MailNotConfigured` keeping their current shape |
| D4-3 | **Alert checks** | `scripts/dispatch_notifications.py` every minute, scheduled like Fuel's script (cron or Task Scheduler). A PostgreSQL advisory lock stops overlapping runs; durations come from record times, so a missed run only delays a raise or clear; the send log stops double emails. See `docs/dispatch/DISPATCH_NOTIFICATIONS.md` |
| D5-1 | **When does a trip without a dump close?** | When the same truck loads again (`closed_by = "next_load"`). The trip can still get a dump time, and it opens again if that later load is voided. The trip log shows "Next load" instead of a dump time. Cycles stay load to load |
| D5-2 | **Alert email to people without an account** | Each rule can have up to 10 extra addresses (`recipient_emails`, DM3c), checked and lowercased by the API, added to the role recipients. They get email only when the rule's Email channel is on; the send log covers them like everyone else |
| D5-3 | **Live board before D6** (T7) | Read-only lanes with estimated stages marked ≈ (no GPS); a truck with no load for two route cycles shows "No load for 2 cycles" instead of a guess. The move is select card → choose excavator → impact → move, with undo. The impact shows only the **change** in shift and ore tonnes, because the D2 preview's rate model differs from the overview's "at the current rate" forecast. A truck in a delay or breakdown is not moved until the delay ends. Drag and drop, driver messages and AI suggestions stay in D6 |
| D5-4 | **Pilot server setup** | Written as a checklist for whoever runs the pilot server (`docs/dispatch/DISPATCH_PILOT_CHECKLIST.md`): mail settings, the every-minute scheduler, the morning email, users and roles, Setup data, the plan sheet, report approvers, alert emails and a shadow shift. Nothing on a server is changed from this branch |

---

## 12. Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Two alembic heads (Dispatch and Fuel Phase 4 both on `c4f6a8b0d2e3`) | Deploy fails | Section 6 rules 1–3; the head test |
| Conflicts in the shared files (`main.py`, `models/__init__.py`, `App.jsx`, `Sidebar.jsx`, translations) | Merge pain, lost Fuel lines | Fuel merges first; Dispatch adds lines away from Fuel's lines in separate "shared:" commits (section 8) |
| D1–D9 answers change the model (underground, GPS already fitted, no checkers) | Rework | Points and routes are generic; trip sources include GPS; D1–D2 and D9 are asked before D3 if possible |
| Phones not yet tried on a real Android phone, with gloves and cold | M1/M5 fail in the field | Phones come only in D6, after the test; offline drill on a real phone; 56 px targets |
| Offline storage is cleared by the phone or browser | Loads lost | `storage.persist()`, service worker, the radio count prompt after 15 min, and the "checker phone silent" alert |
| Short sessions while offline (T9) | Checker locked out mid-shift | Decide T9 before D6; the outbox survives signing in again |
| Core always on (T1) | A Dispatch-only sale shows Core | Decide T1 in D0 |
| Import helpers living in a Fuel module (T4) | Fuel changes break Dispatch imports | The extraction PR after Fuel Phase 5 (decision D3-3). Until then `services/dispatch/import_service.py` imports `read_table`, `parse_*`, `Resolver`, and the private `_norm_header`, `_canonical` and `_norm_value` from `app.services.fuel.import_service`. A rename there breaks Dispatch at import time, and `test_dispatch_imports.py` catches it |
| Fuel Phase 5 and Dispatch both on `d5a7c9e1f3b4` | Two heads after both merge | Decision D3-1: Fuel Phase 5 merges first and Dispatch's `e6b8d0f2a4c7` is re-pointed at merge time; the head test fails until it is |
| Alert re-check on every write (D4) | Slower writes as data grows | One shift's records per check; failures are logged and never undo the write. Move to the scheduler only, or cache the plan check, if writes slow down at the mine |
| Trips stay "open" without driver phones or GPS | The open-trip rule and the report's open count would be noisy | Both use the truck's last trip only (no dump and no later load), not every open trip. Whether to close a trip automatically on the truck's next load is a question before D5 |
| Pricing documents conflict (₮ monthly vs USD annual) | Wrong commercial terms | Confirm which is current before the pilot contract |
| Live board polling every 15 s with several screens | Load on the server | Event cursor (`after=`), small payloads; websockets only if needed |
| The V1.0 bootstrap script fails on an empty database: `schema/v1_0_c4e91a7b2d30.sql` already contains the columns of `e28c4d70a9bf`, so the upgrade after the stamp stops there (found 2026-11-11, predates Dispatch) | A fresh install cannot reach head without a manual `alembic stamp e28c4d70a9bf` | Separate fix, outside Dispatch: stamp the artifact at the revision it really matches |
