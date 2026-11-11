import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import AddIcon from "@mui/icons-material/Add";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import PublishIcon from "@mui/icons-material/Publish";
import PrintOutlinedIcon from "@mui/icons-material/PrintOutlined";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutlined";

import {
  checkPlan,
  createPlan,
  getShiftPlan,
  listDelayReasons,
  listDispatchEquipment,
  listMaterials,
  listPeople,
  listPoints,
  listRoutes,
  publishPlan,
  reopenPlan,
  savePlan,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canApproveDispatch } from "../../utils/dispatchRoles";
import { Check, Chip, CmdButton, CommandBar, DetailPanel, DispatchPage, Field, MessageBar } from "./components/ui";
import ShiftPicker from "./components/ShiftPicker";
import { shiftLabel, useShiftChoice } from "./components/shiftChoice";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { hm, timeInShift } from "./siteTime";

/*
 * 03 Shift plan (Target Design v1, stable board).
 * The supervisor assigns trucks and drivers to each loading unit for
 * the next shift, checks the warnings and publishes. Publishing creates
 * the truck assignments; "back to draft" starts a new version and the
 * published one stays in force until the new one is published.
 */

const LINE_KEYS = [
  "loader_equipment_id", "operator_name", "operator_user_id", "checker_user_id", "checker_name",
  "load_point_id", "material_id", "dump_point_id", "route_id", "planned_trips", "planned_loads_per_hour", "note",
];
const ITEM_KEYS = ["kind", "reason_id", "starts_at", "ends_at", "scope", "equipment_ids", "text"];

/* The PUT body for a plan as the API returned it. */
function bodyOf(plan) {
  return {
    loaders: plan.loaders.map((line) => ({
      ...Object.fromEntries(LINE_KEYS.map((key) => [key, line[key] ?? null])),
      trucks: line.trucks.map((t) => ({
        truck_equipment_id: t.truck_equipment_id,
        driver_name: t.driver_name || null,
        driver_user_id: t.driver_user_id || null,
        uncertain: Boolean(t.uncertain),
        uncertain_note: t.uncertain_note || null,
      })),
    })),
    items: plan.items.map((item) => Object.fromEntries(ITEM_KEYS.map((key) => [key, item[key] ?? null]))),
    note: plan.note || null,
  };
}

const num = (value) => (value === "" || value === null || value === undefined ? null : Number(value));

/* ---------- Edit one loading unit ---------- */

function LineForm({ line, plan, lookups, people, lineCheck, onCancel, onSave, onRemove }) {
  const { d, number } = useDispatchText();
  const [form, setForm] = useState(() => ({
    loader: line ? String(line.loader_equipment_id) : "",
    operator: line?.operator_name || "",
    checker: line?.checker_name || "",
    load: line?.load_point_id ? String(line.load_point_id) : "",
    material: line?.material_id ? String(line.material_id) : "",
    dump: line?.dump_point_id ? String(line.dump_point_id) : "",
    route: line?.route_id ? String(line.route_id) : "",
    trips: line?.planned_trips ?? "",
    rate: line?.planned_loads_per_hour ?? "",
    note: line?.note || "",
    trucks: (line?.trucks || []).map((t) => ({ ...t, truck_equipment_id: String(t.truck_equipment_id) })),
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const usedLoaders = new Set(plan.loaders.filter((l) => l !== line).map((l) => l.loader_equipment_id));
  const usedTrucks = new Set(plan.loaders.filter((l) => l !== line).flatMap((l) => l.trucks.map((t) => t.truck_equipment_id)));
  const routes = lookups.routes.filter((r) => String(r.from_point_id) === form.load && String(r.to_point_id) === form.dump);

  const pickPoint = (key, value) => {
    setForm((previous) => {
      const next = { ...previous, [key]: value };
      const fitting = lookups.routes.filter((r) => String(r.from_point_id) === next.load && String(r.to_point_id) === next.dump);
      next.route = fitting.length === 1 ? String(fitting[0].id) : fitting.some((r) => String(r.id) === previous.route) ? previous.route : "";
      return next;
    });
  };

  const setTruck = (index, key, value) =>
    setForm((previous) => ({
      ...previous,
      trucks: previous.trucks.map((t, i) => (i === index ? { ...t, [key]: value } : t)),
    }));

  const save = async () => {
    setSaving(true);
    setError(null);
    const checker = people.find((p) => p.name === form.checker.trim());
    const next = {
      loader_equipment_id: Number(form.loader),
      operator_name: form.operator.trim() || null,
      operator_user_id: line?.operator_user_id || null,
      checker_user_id: checker ? checker.id : null,
      checker_name: form.checker.trim() || null,
      load_point_id: num(form.load),
      material_id: num(form.material),
      dump_point_id: num(form.dump),
      route_id: num(form.route),
      planned_trips: num(form.trips),
      planned_loads_per_hour: num(form.rate),
      note: form.note.trim() || null,
      trucks: form.trucks
        .filter((t) => t.truck_equipment_id)
        .map((t) => ({
          truck_equipment_id: Number(t.truck_equipment_id),
          driver_name: (t.driver_name || "").trim() || null,
          driver_user_id: t.driver_user_id || null,
          uncertain: Boolean(t.uncertain),
          uncertain_note: t.uncertain ? (t.uncertain_note || "").trim() || null : null,
        })),
    };
    const failure = await onSave(next);
    if (failure) {
      setError(failure);
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={line ? d("plan.editLine", { loader: lookups.names[line.loader_equipment_id] }) : d("plan.addLine")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
      extra={line ? (
        <button type="button" className="dp-btn dp-btn--danger" onClick={onRemove}>
          <DeleteOutlineIcon fontSize="inherit" aria-hidden="true" />
          {d("plan.removeLine")}
        </button>
      ) : null}
    >
      <div className="dp-row">
        <Field label={d("plan.loader")}>
          {(props) => (
            <select {...props} className="dp-select" required value={form.loader} onChange={(event) => set("loader")(event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.loaders.filter((e) => !usedLoaders.has(e.id)).map((e) => <option key={e.id} value={e.id}>{e.code}</option>)}
            </select>
          )}
        </Field>
        <Field label={d("plan.operator")}>
          {(props) => <input {...props} className="dp-input" maxLength={255} value={form.operator} onChange={(event) => set("operator")(event.target.value)} />}
        </Field>
      </div>
      <Field label={d("plan.checker")} hint={d("plan.checkerHint")}>
        {(props) => (
          <>
            <input {...props} className="dp-input" maxLength={255} list="dp-checkers" value={form.checker} onChange={(event) => set("checker")(event.target.value)} />
            <datalist id="dp-checkers">
              {people.map((p) => <option key={p.id} value={p.name} />)}
            </datalist>
          </>
        )}
      </Field>
      <div className="dp-row">
        <Field label={d("plan.block")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.load} onChange={(event) => pickPoint("load", event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.loadPoints.map((p) => <option key={p.id} value={p.id}>{p.name || p.code}</option>)}
            </select>
          )}
        </Field>
        <Field label={d("plan.material")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.material} onChange={(event) => set("material")(event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          )}
        </Field>
      </div>
      <div className="dp-row">
        <Field label={d("plan.dumpPoint")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.dump} onChange={(event) => pickPoint("dump", event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.dumpPoints.map((p) => <option key={p.id} value={p.id}>{p.name || p.code}</option>)}
            </select>
          )}
        </Field>
        <Field label={d("plan.route")} hint={!routes.length && form.load && form.dump ? d("plan.noRoute") : null}>
          {(props) => (
            <select {...props} className="dp-select" value={form.route} onChange={(event) => set("route")(event.target.value)} disabled={!routes.length}>
              <option value="">{d("common.none")}</option>
              {routes.map((r) => <option key={r.id} value={r.id}>{r.code}{r.distance_km ? ` · ${number(r.distance_km, 1)} ${d("common.km")}` : ""}</option>)}
            </select>
          )}
        </Field>
      </div>

      <fieldset className="dp-fieldset">
        <legend className="dp-field__label">{d("plan.trucks")}</legend>
        {form.trucks.map((truck, index) => (
          <div key={index} className="dp-truck-row">
            <select className="dp-select" aria-label={d("plan.truck")} value={truck.truck_equipment_id}
              onChange={(event) => setTruck(index, "truck_equipment_id", event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.trucks
                .filter((e) => !usedTrucks.has(e.id) && !form.trucks.some((t, i) => i !== index && t.truck_equipment_id === String(e.id)))
                .map((e) => <option key={e.id} value={e.id}>{e.code}</option>)}
            </select>
            <input className="dp-input" aria-label={d("plan.driver")} placeholder={d("plan.driver")} maxLength={255}
              value={truck.driver_name || ""} onChange={(event) => setTruck(index, "driver_name", event.target.value)} />
            <button type="button" className="dp-icon-btn" aria-label={d("plan.removeTruck")}
              onClick={() => setForm((previous) => ({ ...previous, trucks: previous.trucks.filter((_, i) => i !== index) }))}>
              <DeleteOutlineIcon fontSize="small" aria-hidden="true" />
            </button>
            <Check label={d("plan.uncertain")} checked={truck.uncertain} onChange={(on) => setTruck(index, "uncertain", on)} />
            {truck.uncertain ? (
              <input className="dp-input dp-truck-row__note" aria-label={d("plan.uncertainNote")} placeholder={d("plan.uncertainNote")} maxLength={255}
                value={truck.uncertain_note || ""} onChange={(event) => setTruck(index, "uncertain_note", event.target.value)} />
            ) : null}
          </div>
        ))}
        <CmdButton variant="outline" icon={AddIcon}
          onClick={() => setForm((previous) => ({ ...previous, trucks: [...previous.trucks, { truck_equipment_id: "", driver_name: "", uncertain: false }] }))}>
          {d("plan.addTruck")}
        </CmdButton>
        {lineCheck?.match_factor !== undefined && lineCheck?.match_factor !== null ? (
          <p className="dp-field__hint">
            {d("plan.matchHint", { mf: number(lineCheck.match_factor, 2) })}
            {lineCheck.match_factor_without_uncertain !== null ? ` ${d("plan.matchWithout", { mf: number(lineCheck.match_factor_without_uncertain, 2) })}` : ""}
          </p>
        ) : null}
      </fieldset>

      <div className="dp-row">
        <Field label={d("plan.plannedTrips")} hint={lineCheck?.capacity_trips ? d("plan.capacityHint", { n: lineCheck.capacity_trips }) : null}>
          {(props) => <input {...props} className="dp-input" type="number" min="0" max="5000" step="1" value={form.trips} onChange={(event) => set("trips")(event.target.value)} />}
        </Field>
        <Field label={d("plan.loadsPerHour")}>
          {(props) => <input {...props} className="dp-input" type="number" min="0.1" max="200" step="0.1" value={form.rate} onChange={(event) => set("rate")(event.target.value)} />}
        </Field>
      </div>
      <Field label={d("plan.note")}>
        {(props) => <textarea {...props} className="dp-textarea" maxLength={2000} value={form.note} onChange={(event) => set("note")(event.target.value)} />}
      </Field>
    </DetailPanel>
  );
}

/* ---------- Planned delays and notes ---------- */

function ItemForm({ shift, zone, reasons, units, onCancel, onSave }) {
  const { d } = useDispatchText();
  const [form, setForm] = useState({ kind: "planned_delay", reason: "", start: hm(shift.starts_at, zone), end: "", scope: "all", picked: [], text: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const timed = form.kind !== "note";

  const save = async () => {
    setSaving(true);
    setError(null);
    const failure = await onSave({
      kind: form.kind,
      reason_id: form.reason ? Number(form.reason) : null,
      starts_at: timed && form.start ? timeInShift(form.start, shift, zone) : null,
      ends_at: timed && form.end ? timeInShift(form.end, shift, zone) : null,
      scope: form.scope,
      equipment_ids: form.scope === "list" ? form.picked : null,
      text: form.text.trim() || null,
    });
    if (failure) {
      setError(failure);
      setSaving(false);
    }
  };

  return (
    <DetailPanel title={d("plan.addItem")} onSave={save} onCancel={onCancel} saving={saving} error={error}
      saveLabel={d("common.save")} cancelLabel={d("common.cancel")} closeLabel={d("common.close")}>
      <Field label={d("plan.itemKind")}>
        {(props) => (
          <select {...props} className="dp-select" value={form.kind} onChange={(event) => set("kind")(event.target.value)}>
            {["planned_delay", "blast", "note"].map((key) => <option key={key} value={key}>{d(`plan.kinds.${key}`)}</option>)}
          </select>
        )}
      </Field>
      {timed ? (
        <>
          <Field label={d("delays.reason")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.reason} onChange={(event) => set("reason")(event.target.value)}>
                <option value="">{d("common.none")}</option>
                {reasons.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            )}
          </Field>
          <div className="dp-row">
            <Field label={d("delays.start")}>
              {(props) => <input {...props} className="dp-input" type="time" required value={form.start} onChange={(event) => set("start")(event.target.value)} />}
            </Field>
            <Field label={d("delays.end")}>
              {(props) => <input {...props} className="dp-input" type="time" required value={form.end} onChange={(event) => set("end")(event.target.value)} />}
            </Field>
          </div>
          <Field label={d("plan.scope")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.scope} onChange={(event) => set("scope")(event.target.value)}>
                <option value="all">{d("plan.scopeAll")}</option>
                <option value="list">{d("plan.scopeList")}</option>
              </select>
            )}
          </Field>
          {form.scope === "list" ? (
            <div className="dp-checks">
              {units.map((e) => (
                <Check key={e.id} label={e.code} checked={form.picked.includes(e.id)}
                  onChange={(on) => set("picked")(on ? [...form.picked, e.id] : form.picked.filter((x) => x !== e.id))} />
              ))}
            </div>
          ) : null}
        </>
      ) : null}
      <Field label={d("plan.itemText")}>
        {(props) => <textarea {...props} className="dp-textarea" maxLength={2000} required={!timed} value={form.text} onChange={(event) => set("text")(event.target.value)} />}
      </Field>
    </DetailPanel>
  );
}

/* ---------- Page ---------- */

function DispatchPlan() {
  const { d, errorText, number } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("next");
  const { shift, shifts, zone } = choice;
  const [reloadKey, setReloadKey] = useState(0);
  const [panel, setPanel] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [check, setCheck] = useState(null);

  const canEdit = canApproveDispatch(user?.role);
  const loadPlan = useCallback(() => (shift ? getShiftPlan(shift.id) : Promise.resolve(null)), [shift]);
  const plan = useLoad(loadPlan, reloadKey);
  const equipment = useLoad(listDispatchEquipment, 0);
  const materials = useLoad(listMaterials, 0);
  const points = useLoad(listPoints, 0);
  const routes = useLoad(listRoutes, 0);
  const reasons = useLoad(listDelayReasons, 0);
  const loadPeople = useCallback(() => listPeople("load checker").catch(() => []), []);
  const people = useLoad(loadPeople, 0);

  const current = plan.data && shift && plan.data.shift_id === shift.id ? plan.data : null;
  const isDraft = current?.status === "draft";
  const editable = canEdit && isDraft;

  useEffect(() => {
    if (!current) return undefined;
    let alive = true;
    checkPlan(current.id).then((result) => alive && setCheck({ planId: current.id, ...result })).catch(() => {});
    return () => {
      alive = false;
    };
  }, [current]);
  const checks = check && current && check.planId === current.id ? check : current?.checks || null;

  const lookups = useMemo(() => {
    const units = equipment.data || [];
    const allPoints = points.data || [];
    return {
      names: Object.fromEntries(units.map((e) => [e.id, e.code])),
      units,
      trucks: units.filter((e) => e.dispatch_role === "haul" && e.is_active),
      loaders: units.filter((e) => e.dispatch_role === "load" && e.is_active),
      materials: (materials.data || []).filter((m) => m.is_active),
      materialById: Object.fromEntries((materials.data || []).map((m) => [m.id, m])),
      loadPoints: allPoints.filter((p) => p.kind === "load"),
      dumpPoints: allPoints.filter((p) => p.kind === "dump"),
      pointById: Object.fromEntries(allPoints.map((p) => [p.id, p])),
      routes: (routes.data || []).filter((r) => r.is_active),
      routeById: Object.fromEntries((routes.data || []).map((r) => [r.id, r])),
      reasonById: Object.fromEntries((reasons.data || []).map((r) => [r.id, r])),
      plannedReasons: (reasons.data || []).filter((r) => r.is_active && !r.is_computed && r.category === "planned"),
    };
  }, [equipment.data, materials.data, points.data, routes.data, reasons.data]);

  const reload = (message, tone = "success") => {
    setPanel(null);
    if (message) setNotice({ tone, text: message });
    setReloadKey((key) => key + 1);
  };

  const run = async (action, message) => {
    setBusy(true);
    setNotice(null);
    try {
      const result = await action();
      reload(typeof message === "function" ? message(result) : message);
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    } finally {
      setBusy(false);
    }
  };

  // Save the whole draft with one change applied; returns an error text or null.
  const saveBody = async (change) => {
    const body = bodyOf(current);
    change(body);
    try {
      await savePlan(current.id, body);
      reload(d("plan.saved"));
      return null;
    } catch (failure) {
      return errorText(failure);
    }
  };

  const previousShift = shift ? shifts[shifts.findIndex((s) => s.id === shift.id) - 1] : null;

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("plan.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  const warnings = (checks?.warnings || []).filter((w) => w.severity !== "info");
  const info = (checks?.warnings || []).filter((w) => w.severity === "info");
  const lineChecks = Object.fromEntries((checks?.lines || []).map((l) => [l.loader_equipment_id, l]));
  const statusLabel = !current
    ? d("plan.noPlan")
    : current.status === "draft"
      ? d("plan.draftSaved", { v: current.version, time: hm(current.saved_at, zone) })
      : d("plan.publishedAt", { v: current.version, time: hm(current.published_at, zone) });

  let side = null;
  if (panel?.type === "line" && current) {
    const line = panel.index === null ? null : current.loaders[panel.index];
    side = (
      <LineForm
        key={panel.index ?? "new"}
        line={line}
        plan={current}
        lookups={lookups}
        people={people.data || []}
        lineCheck={line ? lineChecks[line.loader_equipment_id] : null}
        onCancel={() => setPanel(null)}
        onSave={(next) => saveBody((body) => {
          if (panel.index === null) body.loaders.push(next);
          else body.loaders[panel.index] = next;
        })}
        onRemove={() => saveBody((body) => body.loaders.splice(panel.index, 1))}
      />
    );
  } else if (panel?.type === "item" && current) {
    side = (
      <ItemForm shift={shift} zone={zone} reasons={lookups.plannedReasons} units={lookups.units.filter((e) => e.is_active && e.dispatch_role)}
        onCancel={() => setPanel(null)} onSave={(item) => saveBody((body) => body.items.push(item))} />
    );
  }

  const trucksRows = (current?.loaders || []).flatMap((line) =>
    line.trucks.map((t) => ({ ...t, loader: line.loader_equipment_id, material: line.material_id }))
  );

  return (
    <DispatchPage title={d("plan.title")} subtitle={shift ? shiftLabel(shift, zone, d) : null}>
      <CommandBar label={d("plan.commands")} meta={<ShiftPicker choice={choice} />}>
        {canEdit && current && isDraft ? (
          <CmdButton primary icon={PublishIcon} disabled={busy || !current.loaders.length}
            onClick={() => run(() => publishPlan(current.id), (result) => d("plan.publishedNotice", { n: result.assignments_created }))}>
            {d("plan.publish")}
          </CmdButton>
        ) : null}
        {canEdit && !current && shift ? (
          <CmdButton primary icon={AddIcon} disabled={busy} onClick={() => run(() => createPlan(shift.id), d("plan.created"))}>
            {d("plan.new")}
          </CmdButton>
        ) : null}
        {canEdit && !current && previousShift ? (
          <CmdButton icon={ContentCopyIcon} disabled={busy}
            onClick={() => run(() => createPlan(shift.id, { copy_from_shift_id: previousShift.id }), d("plan.copied", { shift: shiftLabel(previousShift, zone, d, { markNow: false }) }))}>
            {d("plan.copyPrevious")}
          </CmdButton>
        ) : null}
        {canEdit && shift ? (
          <Link className="dp-btn" to={`/app/dispatch/import?dataset=plan&shift=${shift.id}`}>
            <UploadFileOutlinedIcon fontSize="inherit" aria-hidden="true" />
            {d("plan.import")}
          </Link>
        ) : null}
        {editable ? (
          <CmdButton icon={AddIcon} onClick={() => { setNotice(null); setPanel({ type: "line", index: null }); }}>
            {d("plan.addLine")}
          </CmdButton>
        ) : null}
        <CmdButton icon={PrintOutlinedIcon} disabled={!current} onClick={() => window.print()}>
          {d("plan.print")}
        </CmdButton>
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {plan.error ? <MessageBar tone="error">{errorText(plan.error)}</MessageBar> : null}
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}

      <div className="dp-statusline">
        <Chip tone={!current ? undefined : isDraft ? "warn" : "ok"}>{statusLabel}</Chip>
        {shift?.supervisor_name ? <span className="dp-muted">{d("plan.supervisor", { name: shift.supervisor_name })}</span> : null}
      </div>

      {isDraft && warnings.length ? (
        <MessageBar tone="warning">
          <strong>{d("plan.warningsTitle", { n: warnings.length })}</strong>
          <ol className="dp-list">
            {warnings.map((w, index) => (
              <li key={index}>{d(`plan.warnings.${w.code}`, { equipment: w.equipment, note: w.note || "", limit: w.limit_t || w.limit_trips || "", model: w.truck_model || "" })}</li>
            ))}
          </ol>
        </MessageBar>
      ) : null}
      {current?.status === "published" ? (
        <MessageBar
          tone="success"
          action={canEdit ? (
            <CmdButton variant="outline" disabled={busy} onClick={() => run(() => reopenPlan(current.id), d("plan.reopened"))}>
              {d("plan.reopen")}
            </CmdButton>
          ) : null}
        >
          {d("plan.publishedText", { time: hm(current.published_at, zone), name: current.published_by_name || "" })}
        </MessageBar>
      ) : null}

      {!current && plan.loaded ? (
        <section className="dp-card"><div className="dp-empty">{canEdit ? d("plan.emptyEditor") : d("plan.emptyReader")}</div></section>
      ) : null}

      {current ? (
        <>
          <div className="dp-kpis">
            {(checks?.by_material || []).map((m) => (
              <div key={m.material_id} className="dp-kpi">
                <span className="dp-kpi__label">{lookups.materialById[m.material_id]?.name || "?"}</span>
                <strong className="dp-kpi__value">{m.nominal_t === null ? d("common.none") : `${number(m.nominal_t)} ${d("common.t")}`}</strong>
                <span className="dp-muted">{d("plan.tripsCount", { n: number(m.trips) })}</span>
              </div>
            ))}
            <div className="dp-kpi">
              <span className="dp-kpi__label">{d("plan.total")}</span>
              <strong className="dp-kpi__value">{checks?.total_nominal_t === null || checks?.total_nominal_t === undefined ? d("common.none") : `${number(checks.total_nominal_t)} ${d("common.t")}`}</strong>
              <span className="dp-muted">{checks?.total_nominal_t === null ? d("plan.totalMissing") : d("plan.nominal")}</span>
            </div>
            <div className="dp-kpi">
              <span className="dp-kpi__label">{d("plan.trucksAssigned")}</span>
              <strong className="dp-kpi__value">{checks ? `${checks.trucks_planned} / ${checks.trucks_active}` : d("common.none")}</strong>
              <span className="dp-muted">{checks?.trucks_uncertain ? d("plan.uncertainCount", { n: checks.trucks_uncertain }) : " "}</span>
            </div>
            <div className="dp-kpi">
              <span className="dp-kpi__label">{d("plan.people")}</span>
              <strong className="dp-kpi__value">{checks ? `${checks.people_named} / ${checks.people_needed}` : d("common.none")}</strong>
              <span className="dp-muted">{shift?.crew_name || " "}</span>
            </div>
          </div>

          <div className="dp-split">
            <div className="dp-split__main">
              <section className="dp-card">
                <div className="dp-card__head">
                  <h2 className="dp-h2">{d("plan.linesTitle")}</h2>
                  {editable ? <span className="dp-muted">{d("plan.linesHint")}</span> : null}
                </div>
                {!current.loaders.length ? <div className="dp-empty">{d("plan.noLines")}</div> : (
                  <div className="dp-table-wrap">
                    <table className="dp-table" style={{ minWidth: 700 }}>
                      <caption className="dp-sr-only">{d("plan.linesTitle")}</caption>
                      <thead>
                        <tr>
                          <th scope="col">{d("plan.loader")}</th>
                          <th scope="col">{d("plan.block")}</th>
                          <th scope="col">{d("plan.materialDump")}</th>
                          <th scope="col">{d("plan.trucks")}</th>
                          <th scope="col" className="num">{d("plan.trips")}</th>
                          <th scope="col" className="num">{d("plan.tonnes")}</th>
                          <th scope="col" className="num">{d("plan.match")}</th>
                          <th scope="col">{d("plan.check")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {current.loaders.map((line, index) => {
                          const code = lookups.names[line.loader_equipment_id];
                          const lineCheck = lineChecks[line.loader_equipment_id] || {};
                          const lineWarnings = warnings.filter((w) => w.equipment === code || line.trucks.some((t) => lookups.names[t.truck_equipment_id] === w.equipment));
                          const route = lookups.routeById[line.route_id];
                          const open = () => {
                            if (!editable) return;
                            setNotice(null);
                            setPanel({ type: "line", index });
                          };
                          return (
                            <tr key={line.id || index} className={editable ? "is-selectable" : undefined}
                              aria-selected={panel?.type === "line" && panel.index === index} onClick={open}>
                              <td>
                                {editable ? (
                                  <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); open(); }}>{code}</button>
                                ) : <strong>{code}</strong>}
                                {line.operator_name ? <div className="dp-muted">{line.operator_name}</div> : null}
                                {line.checker_name ? <div className="dp-muted">{d("plan.checkerShort", { name: line.checker_name })}</div> : null}
                              </td>
                              <td>{lookups.pointById[line.load_point_id]?.name || d("common.none")}</td>
                              <td>
                                {lookups.materialById[line.material_id]?.name || d("common.none")}
                                {" → "}
                                {lookups.pointById[line.dump_point_id]?.name || d("common.none")}
                                {route?.distance_km ? <div className="dp-muted">{route.code} · {number(route.distance_km, 1)} {d("common.km")}</div> : null}
                              </td>
                              <td>
                                <div className="dp-chips">
                                  {line.trucks.map((t) => (
                                    <Chip key={t.truck_equipment_id} tone={t.uncertain ? "warn" : undefined}>
                                      {lookups.names[t.truck_equipment_id]}{t.uncertain ? " ?" : ""}
                                    </Chip>
                                  ))}
                                </div>
                              </td>
                              <td className="num">{line.planned_trips ?? d("common.none")}</td>
                              <td className="num">{lineCheck.nominal_t === null || lineCheck.nominal_t === undefined ? d("common.none") : number(lineCheck.nominal_t)}</td>
                              <td className="num">{lineCheck.match_factor === null || lineCheck.match_factor === undefined ? d("common.none") : `≈ ${number(lineCheck.match_factor, 2)}`}</td>
                              <td>
                                {lineWarnings.length ? (
                                  <Chip tone="warn">{d("plan.warningCount", { n: lineWarnings.length })}</Chip>
                                ) : <Chip tone="ok">{d("plan.ready")}</Chip>}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                      <tfoot>
                        <tr>
                          <th scope="row" colSpan={4}>{d("plan.total")}</th>
                          <td className="num"><strong>{number(checks?.total_trips)}</strong></td>
                          <td className="num"><strong>{checks?.total_nominal_t === null || checks?.total_nominal_t === undefined ? d("common.none") : number(checks.total_nominal_t)}</strong></td>
                          <td colSpan={2} />
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                )}
                <div className="dp-card__note">{d("plan.matchNote")}</div>
              </section>

              <div className="dp-grid2">
                <section className="dp-card">
                  <div className="dp-card__head">
                    <h2 className="dp-h2">{d("plan.trucksDrivers")}</h2>
                    {shift?.crew_name ? <span className="dp-muted">{shift.crew_name}</span> : null}
                  </div>
                  {!trucksRows.length ? <div className="dp-empty">{d("plan.noTrucks")}</div> : (
                    <ul className="dp-sources">
                      {trucksRows.map((t) => (
                        <li key={t.truck_equipment_id}>
                          <span><strong>{lookups.names[t.truck_equipment_id]}</strong> · {t.driver_name || d("plan.noDriver")}</span>
                          <span className="dp-muted">
                            {lookups.names[t.loader]} · {lookups.materialById[t.material]?.name || d("common.none")}
                            {t.uncertain ? ` · ${t.uncertain_note || d("plan.uncertain")}` : ""}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {info.length ? <div className="dp-card__note">{info.map((w) => d(`plan.warnings.${w.code}`, { equipment: w.equipment })).join(" ")}</div> : null}
                </section>

                <section className="dp-card">
                  <div className="dp-card__head">
                    <h2 className="dp-h2">{d("plan.itemsTitle")}</h2>
                    {editable ? <CmdButton variant="outline" icon={AddIcon} onClick={() => setPanel({ type: "item" })}>{d("plan.addItem")}</CmdButton> : null}
                  </div>
                  {!current.items.length ? <div className="dp-empty">{d("plan.noItems")}</div> : (
                    <ul className="dp-sources">
                      {current.items.map((item, index) => (
                        <li key={item.id || index}>
                          <div>
                            <strong>
                              {item.starts_at ? `${hm(item.starts_at, zone)}–${hm(item.ends_at, zone)}` : d(`plan.kinds.${item.kind}`)}
                            </strong>
                            <div>
                              {[lookups.reasonById[item.reason_id]?.name, item.scope === "all" ? d("plan.scopeAll") : (item.equipment_ids || []).map((id) => lookups.names[id]).join(", ")]
                                .filter(Boolean).join(" · ")}
                            </div>
                            {item.text ? <div className="dp-muted">{item.text}</div> : null}
                          </div>
                          {editable ? (
                            <button type="button" className="dp-icon-btn" aria-label={d("plan.removeItem")}
                              onClick={async () => {
                                const failure = await saveBody((body) => body.items.splice(index, 1));
                                if (failure) setNotice({ tone: "error", text: failure });
                              }}>
                              <DeleteOutlineIcon fontSize="small" aria-hidden="true" />
                            </button>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            </div>
            {side ? <div className="dp-split__side">{side}</div> : null}
          </div>
        </>
      ) : null}
    </DispatchPage>
  );
}

export default DispatchPlan;
