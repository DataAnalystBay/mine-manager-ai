import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import AddIcon from "@mui/icons-material/Add";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import TaskAltIcon from "@mui/icons-material/TaskAlt";
import BlockIcon from "@mui/icons-material/Block";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";
import SearchIcon from "@mui/icons-material/Search";

import {
  correctTrip,
  createTrip,
  downloadTripsExcel,
  dumpTrip,
  getTripHistory,
  listAssignments,
  listDispatchEquipment,
  listMaterials,
  listPoints,
  listTrips,
  markTripReviewed,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canApproveDispatch, canDispatch } from "../../utils/dispatchRoles";
import { Check, Chip, CmdButton, CommandBar, DetailPanel, DispatchPage, Field, MessageBar, PivotTabs } from "./components/ui";
import ShiftPicker from "./components/ShiftPicker";
import { useShiftChoice } from "./components/shiftChoice";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { hm, mdhm, nowInShift, timeInShift } from "./siteTime";

/*
 * 04 Trip log (Target Design v1, stable board).
 * Every load in the shift with its source and state. The dispatcher
 * adds radio trips, confirms dumps, corrects and voids with a reason;
 * a correction never overwrites the original (history on the right).
 * Tonnes are always nominal (trips × load factor).
 */

const TABS = ["all", "open", "review", "corrected", "void"];
const SOURCES = ["checker_phone", "dispatcher_radio", "excel", "driver_phone"];
const PAGE_SIZE = 50;

// D5-1: a trip with no dump time closes when the same truck loads again.
// It can still get a dump time.
const byNextLoad = (trip) => trip.closed_by === "next_load" && !trip.dumped_at;
const canDump = (trip) => trip.status !== "void" && (trip.lifecycle === "open" || byNextLoad(trip));

function tripState(trip) {
  if (trip.status === "void") return { key: "void", tone: "bad" };
  if (trip.status === "needs_review") return { key: "review", tone: "warn" };
  if (trip.status === "corrected") return { key: "corrected", tone: "info" };
  if (trip.lifecycle === "open") return { key: "open", tone: "info" };
  return { key: "closed", tone: "ok" };
}

function useTrips(filters, reloadKey) {
  const [state, setState] = useState({ data: null, error: null, loaded: false });
  const key = JSON.stringify(filters);
  useEffect(() => {
    if (!filters.shift_id) return undefined;
    let alive = true;
    listTrips(JSON.parse(key))
      .then((data) => alive && setState({ data, error: null, loaded: true }))
      .catch((error) => alive && setState((previous) => ({ ...previous, error, loaded: true })));
    return () => {
      alive = false;
    };
  }, [key, reloadKey, filters.shift_id]);
  return state;
}

/* ---------- Add or change a trip ---------- */

function TripForm({ trip, shift, zone, lookups, assignments, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const editing = Boolean(trip);
  const [form, setForm] = useState(() => ({
    truck: trip ? String(trip.truck_equipment_id) : "",
    loader: trip ? String(trip.loader_equipment_id) : "",
    material: trip ? String(trip.material_id) : "",
    dump: trip?.dump_point_id ? String(trip.dump_point_id) : "",
    loaded: trip ? hm(trip.loaded_at, zone) : nowInShift(shift, zone),
    dumped: trip?.dumped_at ? hm(trip.dumped_at, zone) : "",
    driver: trip?.driver_name || "",
    note: trip?.note || "",
    reason: "",
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const pickTruck = (value) => {
    const assigned = assignments.find((a) => String(a.truck_equipment_id) === value && a.loader_equipment_id);
    setForm((previous) => ({
      ...previous,
      truck: value,
      loader: !editing && assigned ? String(assigned.loader_equipment_id) : previous.loader,
    }));
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    const loadedAt = timeInShift(form.loaded, shift, zone);
    try {
      if (!editing) {
        await createTrip({
          truck_equipment_id: Number(form.truck),
          loader_equipment_id: Number(form.loader),
          loaded_at: loadedAt,
          material_id: form.material ? Number(form.material) : null,
          dump_point_id: form.dump ? Number(form.dump) : null,
          driver_name: form.driver.trim() || null,
          note: form.note.trim() || null,
        });
      } else {
        const body = { reason: form.reason };
        if (Number(form.truck) !== trip.truck_equipment_id) body.truck_equipment_id = Number(form.truck);
        if (Number(form.loader) !== trip.loader_equipment_id) body.loader_equipment_id = Number(form.loader);
        if (Number(form.material) !== trip.material_id) body.material_id = Number(form.material);
        if ((form.dump ? Number(form.dump) : null) !== trip.dump_point_id) body.dump_point_id = form.dump ? Number(form.dump) : null;
        if (form.loaded !== hm(trip.loaded_at, zone)) body.loaded_at = loadedAt;
        const dumped = form.dumped ? timeInShift(form.dumped, shift, zone) : null;
        if (form.dumped !== (trip.dumped_at ? hm(trip.dumped_at, zone) : "")) body.dumped_at = dumped;
        if ((form.driver.trim() || null) !== (trip.driver_name || null)) body.driver_name = form.driver.trim() || null;
        if ((form.note.trim() || null) !== (trip.note || null)) body.note = form.note.trim() || null;
        await correctTrip(trip.id, body);
      }
      onSaved(editing ? d("trips.corrected") : d("trips.added"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={editing ? d("trips.editTitle", { no: trip.seq }) : d("trips.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={editing ? d("trips.saveCorrection") : d("trips.add")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!editing ? <MessageBar>{d("trips.radioHint")}</MessageBar> : null}
      <div className="dp-row">
        <Field label={d("trips.truck")}>
          {(props) => (
            <select {...props} className="dp-select" required value={form.truck} onChange={(event) => pickTruck(event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.trucks.map((e) => <option key={e.id} value={e.id}>{e.code}</option>)}
            </select>
          )}
        </Field>
        <Field label={d("trips.loader")}>
          {(props) => (
            <select {...props} className="dp-select" required value={form.loader} onChange={(event) => set("loader")(event.target.value)}>
              <option value="">{d("common.choose")}</option>
              {lookups.loaders.map((e) => <option key={e.id} value={e.id}>{e.code}</option>)}
            </select>
          )}
        </Field>
      </div>
      <div className="dp-row">
        <Field label={d("trips.loadedAt")} hint={d("trips.timeHint")}>
          {(props) => (
            <input {...props} className="dp-input" type="time" required value={form.loaded}
              onChange={(event) => set("loaded")(event.target.value)} />
          )}
        </Field>
        {editing ? (
          <Field label={d("trips.dumpedAt")}>
            {(props) => (
              <input {...props} className="dp-input" type="time" value={form.dumped}
                onChange={(event) => set("dumped")(event.target.value)} />
            )}
          </Field>
        ) : null}
      </div>
      <div className="dp-row">
        <Field label={d("trips.material")} hint={editing ? null : d("trips.materialHint")}>
          {(props) => (
            <select {...props} className="dp-select" required={editing} value={form.material} onChange={(event) => set("material")(event.target.value)}>
              <option value="">{editing ? d("common.choose") : d("trips.fromPlan")}</option>
              {lookups.materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          )}
        </Field>
        <Field label={d("trips.dumpPoint")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.dump} onChange={(event) => set("dump")(event.target.value)}>
              <option value="">{editing ? d("common.none") : d("trips.fromPlan")}</option>
              {lookups.dumpPoints.map((p) => <option key={p.id} value={p.id}>{p.name || p.code}</option>)}
            </select>
          )}
        </Field>
      </div>
      <Field label={d("trips.driver")}>
        {(props) => (
          <input {...props} className="dp-input" maxLength={255} value={form.driver} onChange={(event) => set("driver")(event.target.value)} />
        )}
      </Field>
      <Field label={d("trips.note")}>
        {(props) => (
          <textarea {...props} className="dp-textarea" maxLength={2000} value={form.note} onChange={(event) => set("note")(event.target.value)} />
        )}
      </Field>
      {editing ? (
        <Field label={d("trips.reason")} hint={d("trips.reasonHint")}>
          {(props) => (
            <textarea {...props} className="dp-textarea" required minLength={3} maxLength={1000} value={form.reason}
              onChange={(event) => set("reason")(event.target.value)} />
          )}
        </Field>
      ) : null}
    </DetailPanel>
  );
}

/* ---------- Void, confirm dump, mark reviewed ---------- */

function ReasonAction({ title, label, hint, required = true, onCancel, onSubmit, children, danger }) {
  const { d, errorText } = useDispatchText();
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await onSubmit(text.trim());
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={title}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={label}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {children}
      <Field label={required ? d("trips.reason") : d("trips.noteOptional")} hint={hint}>
        {(props) => (
          <textarea {...props} className="dp-textarea" required={required} minLength={required ? 3 : undefined} maxLength={1000}
            value={text} onChange={(event) => setText(event.target.value)} />
        )}
      </Field>
      {danger ? <MessageBar tone="warning">{danger}</MessageBar> : null}
    </DetailPanel>
  );
}

function DumpForm({ trip, shift, zone, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [time, setTime] = useState(nowInShift(shift, zone));
  const [unknown, setUnknown] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await dumpTrip(trip.id, unknown ? { confirm: true } : { dumped_at: timeInShift(time, shift, zone) });
      onSaved(d("trips.dumpConfirmed"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("trips.dumpTitle", { no: trip.seq })}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("trips.confirmDump")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      <p className="dp-muted">{d("trips.dumpText", { truck: trip.truck, time: hm(trip.loaded_at, zone) })}</p>
      <Field label={d("trips.dumpedAt")}>
        {(props) => (
          <input {...props} className="dp-input" type="time" required={!unknown} disabled={unknown} value={time}
            onChange={(event) => setTime(event.target.value)} />
        )}
      </Field>
      <Check label={d("trips.dumpTimeUnknown")} checked={unknown} onChange={setUnknown} />
    </DetailPanel>
  );
}

/* ---------- Detail and history ---------- */

function describeChange(revision, names, zone, d) {
  const before = revision.before || {};
  const after = revision.after || {};
  const parts = [];
  const label = {
    truck_equipment_id: (v) => names.equipment[v],
    loader_equipment_id: (v) => names.equipment[v],
    material_id: (v) => names.materials[v],
    dump_point_id: (v) => names.points[v],
    loaded_at: (v) => (v ? hm(v, zone) : ""),
    dumped_at: (v) => (v ? hm(v, zone) : ""),
    driver_name: (v) => v,
  };
  for (const key of Object.keys(label)) {
    if (before[key] !== after[key]) {
      parts.push(`${d(`trips.fields.${key}`)} ${label[key](before[key]) || d("common.none")} → ${label[key](after[key]) || d("common.none")}`);
    }
  }
  if (before.status !== after.status && after.status === "void") parts.push(d("trips.history.voided"));
  if (before.status === "needs_review" && after.status === "validated") parts.push(d("trips.history.reviewed"));
  return parts.join(" · ");
}

function TripDetail({ trip, zone, names, canEdit, onAction, reloadKey }) {
  const { d, number } = useDispatchText();
  const [history, setHistory] = useState([]);
  useEffect(() => {
    let alive = true;
    getTripHistory(trip.id).then((rows) => alive && setHistory(rows)).catch(() => alive && setHistory([]));
    return () => {
      alive = false;
    };
  }, [trip.id, reloadKey]);

  const state = tripState(trip);
  const flags = trip.flags || [];
  const primary =
    trip.status === "void"
      ? null
      : trip.status === "needs_review"
        ? { key: "review", label: d("trips.markReviewed") }
        : canDump(trip)
          ? { key: "dump", label: d("trips.confirmDump") }
          : null;

  return (
    <aside className="dp-panel" aria-label={d("trips.detailTitle", { no: trip.seq })}>
      <div className="dp-panel__head">
        <div>
          <h2 className="dp-panel__title">{d("trips.detailTitle", { no: trip.seq })}</h2>
          <div className="dp-muted">{trip.truck} · {hm(trip.loaded_at, zone)}</div>
        </div>
        <Chip tone={state.tone}>{d(`trips.states.${state.key}`)}</Chip>
      </div>
      <div className="dp-panel__body">
        <dl className="dp-kv">
          <dt>{d("trips.loader")}</dt>
          <dd>{trip.loader}</dd>
          <dt>{d("trips.material")}</dt>
          <dd>{trip.material}{trip.dump_point ? ` → ${trip.dump_point}` : ""}</dd>
          <dt>{d("trips.driver")}</dt>
          <dd>{trip.driver_name || d("common.none")}</dd>
          <dt>{d("trips.tonnes")}</dt>
          <dd>{trip.nominal_t === null ? d("trips.noFactor") : `${number(trip.nominal_t, 1)} ${d("common.t")} · ${d("trips.nominal")}`}</dd>
          <dt>{d("trips.times")}</dt>
          <dd>{mdhm(trip.loaded_at, zone)}{trip.dumped_at ? ` → ${hm(trip.dumped_at, zone)}` : ""}{trip.cycle_min !== null ? ` · ${d("trips.cycleValue", { min: number(trip.cycle_min, 1) })}` : ""}</dd>
          <dt>{d("trips.source")}</dt>
          <dd>{d(`trips.sources.${trip.source}`)}{trip.recorded_by_name ? ` · ${trip.recorded_by_name}` : ""}</dd>
        </dl>
        {flags.length ? (
          <MessageBar tone={trip.status === "needs_review" ? "warning" : "info"}>
            {flags.map((flag) => <div key={flag}>{d(`trips.flags.${flag}`)}</div>)}
          </MessageBar>
        ) : null}
        {trip.note ? <p className="dp-note">{trip.note}</p> : null}
        <h3 className="dp-h3">{d("trips.historyTitle")}</h3>
        <ol className="dp-history">
          <li>
            <span className="dp-history__time">{hm(trip.received_at || trip.loaded_at, zone)}</span>
            <span>{d("trips.history.recorded", { name: trip.recorded_by_name || d("common.none"), source: d(`trips.sources.${trip.source}`) })}</span>
          </li>
          {history.map((revision) => (
            <li key={revision.id}>
              <span className="dp-history__time">{hm(revision.changed_at, zone)}</span>
              <span>
                <strong>{revision.changed_by_name || d("common.none")}</strong>
                {": "}
                {describeChange(revision, names, zone, d) || d("trips.history.changed")}
                <span className="dp-muted"> · {revision.reason}</span>
              </span>
            </li>
          ))}
        </ol>
        <div className="dp-card__note">{d("trips.correctionRule")}</div>
      </div>
      {canEdit && trip.status !== "void" ? (
        <div className="dp-panel__foot">
          {primary ? (
            <button type="button" className="dp-btn dp-btn--primary" onClick={() => onAction(primary.key)}>
              {primary.label}
            </button>
          ) : null}
          <button type="button" className="dp-btn dp-btn--outline" onClick={() => onAction("edit")}>
            {d("common.edit")}
          </button>
          <button type="button" className="dp-btn dp-btn--outline" onClick={() => onAction("void")}>
            {d("trips.void")}
          </button>
        </div>
      ) : null}
    </aside>
  );
}

/* ---------- Page ---------- */

function DispatchTrips() {
  const { d, errorText, number } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("current");
  const { shift, zone, params, setParams } = choice;
  const [reloadKey, setReloadKey] = useState(0);
  const [panel, setPanel] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [notice, setNotice] = useState(null);
  const [search, setSearch] = useState(params.get("q") || "");

  const canEdit = canDispatch(user?.role);
  const canImport = canApproveDispatch(user?.role);
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "all";
  const page = Math.max(Number(params.get("page")) || 1, 1);
  const filters = {
    shift_id: shift?.id,
    tab,
    page,
    page_size: PAGE_SIZE,
    loader_id: params.get("loader") || undefined,
    material_id: params.get("material") || undefined,
    source: params.get("source") || undefined,
    q: params.get("q") || undefined,
  };
  const trips = useTrips(filters, reloadKey);
  const equipment = useLoad(listDispatchEquipment, 0);
  const materials = useLoad(listMaterials, 0);
  const points = useLoad(listPoints, 0);
  const loadAssignments = useCallback(() => (shift ? listAssignments(shift.id) : Promise.resolve([])), [shift]);
  const assignments = useLoad(loadAssignments, reloadKey);

  const lookups = useMemo(() => {
    const units = equipment.data || [];
    return {
      trucks: units.filter((e) => e.dispatch_role === "haul" && e.is_active),
      loaders: units.filter((e) => e.dispatch_role === "load" && e.is_active),
      materials: (materials.data || []).filter((m) => m.is_active),
      dumpPoints: (points.data || []).filter((p) => p.kind === "dump"),
    };
  }, [equipment.data, materials.data, points.data]);
  const names = useMemo(() => ({
    equipment: Object.fromEntries((equipment.data || []).map((e) => [e.id, e.code])),
    materials: Object.fromEntries((materials.data || []).map((m) => [m.id, m.name])),
    points: Object.fromEntries((points.data || []).map((p) => [p.id, p.name || p.code])),
  }), [equipment.data, materials.data, points.data]);

  const setFilter = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
    setSelectedId(null);
    setPanel(null);
    setNotice(null);
  };

  const done = (message) => {
    setPanel(null);
    setNotice({ tone: "success", text: message });
    setReloadKey((key) => key + 1);
  };

  const items = trips.data?.items || [];
  const selected = items.find((t) => t.id === selectedId) || null;
  const counts = trips.data?.counts || {};
  const total = trips.data?.total || 0;

  const doExport = async () => {
    try {
      const exportParams = {
        shift_id: filters.shift_id,
        tab: filters.tab,
        loader_id: filters.loader_id,
        material_id: filters.material_id,
        source: filters.source,
        q: filters.q,
        lang: d("common.lang"),
      };
      await downloadTripsExcel(exportParams, `trips_${shift?.shift_date || ""}_${shift?.pattern_code || ""}.xlsx`);
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    }
  };

  const act = (key) => {
    setNotice(null);
    setPanel({ type: key });
  };

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("trips.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  let side;
  if (panel?.type === "add") {
    side = <TripForm shift={shift} zone={zone} lookups={lookups} assignments={assignments.data || []} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "edit") {
    side = <TripForm key={selected.id} trip={selected} shift={shift} zone={zone} lookups={lookups} assignments={[]} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "dump") {
    side = <DumpForm trip={selected} shift={shift} zone={zone} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "void") {
    side = (
      <ReasonAction
        title={d("trips.voidTitle", { no: selected.seq })}
        label={d("trips.void")}
        hint={d("trips.voidHint")}
        onCancel={() => setPanel(null)}
        onSubmit={async (reason) => {
          await correctTrip(selected.id, { reason, void: true });
          done(d("trips.voided"));
        }}
      />
    );
  } else if (selected && panel?.type === "review") {
    side = (
      <ReasonAction
        title={d("trips.reviewTitle", { no: selected.seq })}
        label={d("trips.markReviewed")}
        required={false}
        onCancel={() => setPanel(null)}
        onSubmit={async (note) => {
          await markTripReviewed(selected.id, note);
          done(d("trips.reviewed"));
        }}
      >
        <MessageBar tone="warning">
          {(selected.flags || []).map((flag) => <div key={flag}>{d(`trips.flags.${flag}`)}</div>)}
        </MessageBar>
      </ReasonAction>
    );
  } else if (selected) {
    side = <TripDetail trip={selected} zone={zone} names={names} canEdit={canEdit} onAction={act} reloadKey={reloadKey} />;
  } else {
    // Nothing selected: the table takes the full width.
    side = null;
  }

  const firstRow = total ? (page - 1) * PAGE_SIZE + 1 : 0;
  const lastRow = Math.min(page * PAGE_SIZE, total);
  const tonnes = trips.data?.nominal_t;
  const tonnesText =
    tonnes === null || tonnes === undefined
      ? d("trips.noFactorTotal", { n: trips.data?.trips_without_factor || 0 })
      : `${number(tonnes)} ${d("common.t")}`;

  return (
    <DispatchPage title={d("trips.title")}>
      <CommandBar label={d("trips.commands")} meta={selected ? d("trips.selected", { no: selected.seq }) : null}>
        <form
          className="dp-search"
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            setFilter("q", search.trim());
          }}
        >
          <SearchIcon fontSize="inherit" aria-hidden="true" />
          <input
            className="dp-search__input"
            type="search"
            placeholder={d("trips.search")}
            aria-label={d("trips.search")}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </form>
        {canEdit ? (
          <CmdButton primary icon={AddIcon} disabled={!shift} onClick={() => { setNotice(null); setSelectedId(null); setPanel({ type: "add" }); }}>
            {d("trips.add")}
          </CmdButton>
        ) : null}
        {canEdit ? (
          <>
            <CmdButton icon={EditOutlinedIcon} disabled={!selected || selected.status === "void"} onClick={() => act("edit")}>
              {d("common.edit")}
            </CmdButton>
            <CmdButton icon={TaskAltIcon} disabled={!selected || !canDump(selected)} onClick={() => act("dump")}>
              {d("trips.confirmDump")}
            </CmdButton>
            <CmdButton icon={BlockIcon} disabled={!selected || selected.status === "void"} onClick={() => act("void")}>
              {d("trips.void")}
            </CmdButton>
          </>
        ) : null}
        {canImport ? (
          <Link className="dp-btn" to="/app/dispatch/import?dataset=trips">
            <UploadFileOutlinedIcon fontSize="inherit" aria-hidden="true" />
            {d("trips.import")}
          </Link>
        ) : null}
        <CmdButton icon={FileDownloadOutlinedIcon} disabled={!shift} onClick={doExport}>
          {d("trips.export")}
        </CmdButton>
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {trips.error ? <MessageBar tone="error">{errorText(trips.error)}</MessageBar> : null}
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}

      <PivotTabs
        label={d("trips.tabs.label")}
        tabs={TABS.map((key) => ({ key, label: `${d(`trips.tabs.${key}`)} ${counts[key] ?? ""}`.trim() }))}
        value={tab}
        onChange={(key) => setFilter("tab", key === "all" ? "" : key)}
      />

      <div className="dp-filters">
        <ShiftPicker choice={choice} />
        <label className="dp-inline-field">
          <span>{d("trips.loader")}</span>
          <select className="dp-select dp-select--inline" value={params.get("loader") || ""} onChange={(event) => setFilter("loader", event.target.value)}>
            <option value="">{d("common.all")}</option>
            {lookups.loaders.map((e) => <option key={e.id} value={e.id}>{e.code}</option>)}
          </select>
        </label>
        <label className="dp-inline-field">
          <span>{d("trips.material")}</span>
          <select className="dp-select dp-select--inline" value={params.get("material") || ""} onChange={(event) => setFilter("material", event.target.value)}>
            <option value="">{d("common.all")}</option>
            {lookups.materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        </label>
        <label className="dp-inline-field">
          <span>{d("trips.source")}</span>
          <select className="dp-select dp-select--inline" value={params.get("source") || ""} onChange={(event) => setFilter("source", event.target.value)}>
            <option value="">{d("common.all")}</option>
            {SOURCES.map((key) => <option key={key} value={key}>{d(`trips.sources.${key}`)}</option>)}
          </select>
        </label>
        <span className="dp-filters__note">{d("trips.tonnesRule")}</span>
      </div>

      <div className="dp-split">
        <div className="dp-split__main" role="tabpanel" id={`dp-tabpanel-${tab}`} aria-labelledby={`dp-tab-${tab}`}>
          <section className="dp-card">
            {trips.loaded && !items.length ? <div className="dp-empty">{params.get("q") ? d("trips.noMatch") : d("trips.empty")}</div> : null}
            {items.length ? (
              <div className="dp-table-wrap">
                <table className="dp-table" style={{ minWidth: 760 }}>
                  <caption className="dp-sr-only">{d("trips.title")}</caption>
                  <thead>
                    <tr>
                      <th scope="col" className="num">№</th>
                      <th scope="col" aria-sort="descending">{d("trips.loadedAt")} ↓</th>
                      <th scope="col">{d("trips.dumpedAt")}</th>
                      <th scope="col">{d("trips.truck")}</th>
                      <th scope="col">{d("trips.loader")}</th>
                      <th scope="col">{d("trips.materialPoint")}</th>
                      <th scope="col" className="num">{d("trips.tonnes")}</th>
                      <th scope="col" className="num">{d("trips.cycle")}</th>
                      <th scope="col">{d("trips.source")}</th>
                      <th scope="col">{d("trips.state")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((trip) => {
                      const state = tripState(trip);
                      return (
                        <tr
                          key={trip.id}
                          className={`is-selectable${trip.status === "void" ? " is-void" : ""}`}
                          aria-selected={trip.id === selectedId}
                          onClick={() => { setSelectedId(trip.id); setPanel(null); }}
                        >
                          <td className="num">
                            <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); setSelectedId(trip.id); setPanel(null); }}>
                              {trip.seq}
                            </button>
                          </td>
                          <td>{hm(trip.loaded_at, zone)}</td>
                          <td>{trip.dumped_at ? hm(trip.dumped_at, zone) : byNextLoad(trip) ? d("trips.closedByNextLoad") : trip.lifecycle === "closed" ? d("trips.confirmed") : d("common.none")}</td>
                          <td>
                            <strong>{trip.truck}</strong>
                            {trip.driver_name ? <div className="dp-muted">{trip.driver_name}</div> : null}
                          </td>
                          <td>{trip.loader}</td>
                          <td>{trip.material}{trip.dump_point ? ` → ${trip.dump_point}` : ""}</td>
                          <td className="num">{trip.nominal_t === null ? <span title={d("trips.noFactor")}>{d("common.none")}</span> : number(trip.nominal_t, 1)}</td>
                          <td className="num">{trip.cycle_min === null ? d("common.none") : number(trip.cycle_min, 1)}</td>
                          <td>{d(`trips.sources.${trip.source}`)}</td>
                          <td><Chip tone={state.tone}>{d(`trips.states.${state.key}`)}</Chip></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : null}
            <div className="dp-pager">
              <span>{d("trips.range", { from: firstRow, to: lastRow, total })}</span>
              <span>· {d("trips.tonnesTotal")}: <strong>{tonnesText}</strong></span>
              {!selected && items.length ? <span className="dp-muted">· {d("trips.selectHint")}</span> : null}
              <span className="dp-commandbar__spacer" />
              <CmdButton variant="outline" disabled={page <= 1} onClick={() => setFilter("page", String(page - 1))}>
                {d("common.previous")}
              </CmdButton>
              <CmdButton variant="outline" disabled={lastRow >= total} onClick={() => setFilter("page", String(page + 1))}>
                {d("common.next")}
              </CmdButton>
            </div>
          </section>
        </div>
        {side ? <div className="dp-split__side">{side}</div> : null}
      </div>
    </DispatchPage>
  );
}

export default DispatchTrips;
