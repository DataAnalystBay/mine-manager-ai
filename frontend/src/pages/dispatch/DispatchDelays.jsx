import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import AddIcon from "@mui/icons-material/Add";
import StopCircleOutlinedIcon from "@mui/icons-material/StopCircleOutlined";
import BuildOutlinedIcon from "@mui/icons-material/BuildOutlined";
import EditOutlinedIcon from "@mui/icons-material/EditOutlined";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";

import {
  ackMaintenance,
  correctDelay,
  createDelay,
  downloadDelaysExcel,
  endDelay,
  getDelayHistory,
  getTimeModel,
  listDelayReasons,
  listDelays,
  listDispatchEquipment,
  notifyMaintenance,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canApproveDispatch, canDispatch, isDispatcher } from "../../utils/dispatchRoles";
import { Check, Chip, CmdButton, CommandBar, DetailPanel, DispatchPage, Field, MessageBar, PivotTabs } from "./components/ui";
import ShiftPicker from "./components/ShiftPicker";
import { useShiftChoice } from "./components/shiftChoice";
import AlertList from "./components/AlertList";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { hm, nowInShift, timeInShift } from "./siteTime";

/*
 * 05 Delays (Target Design v1, stable board).
 * The truck time model, minutes by reason, and every delay of the
 * shift. Queue and waiting-for-truck are computed from the load log
 * and cannot be edited (decision T13). Corrections keep the original.
 */

const CATEGORIES = ["planned", "operating", "technical"];
const CATEGORY_TONE = { technical: "bad", operating: "warn", planned: "info" };

/* Rows recorded together ("all equipment") show as one line. */
function groupRows(items) {
  const groups = [];
  const byGroup = new Map();
  for (const item of items) {
    if (item.group_uuid && byGroup.has(item.group_uuid)) {
      byGroup.get(item.group_uuid).rows.push(item);
      continue;
    }
    const group = { key: item.group_uuid || `d${item.id}`, rows: [item] };
    if (item.group_uuid) byGroup.set(item.group_uuid, group);
    groups.push(group);
  }
  return groups;
}

function stateOf(row) {
  if (row.status === "void") return { key: "void", tone: "bad" };
  if (row.status === "needs_review") return { key: "review", tone: "warn" };
  if (row.status === "corrected") return { key: "corrected", tone: "info" };
  if (!row.ended_at) return { key: "running", tone: "warn" };
  return { key: "closed", tone: "ok" };
}

/* ---------- Record a delay ---------- */

function DelayForm({ shift, zone, equipment, reasons, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [picked, setPicked] = useState([]);
  const [form, setForm] = useState({ reason: "", start: nowInShift(shift, zone), end: "", note: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const reason = reasons.find((r) => String(r.id) === form.reason);
  const allPicked = picked.length === equipment.length && equipment.length > 0;

  const toggle = (id, on) => setPicked((previous) => (on ? [...previous, id] : previous.filter((x) => x !== id)));

  const save = async () => {
    if (!picked.length) {
      setError(d("delays.pickEquipment"));
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await createDelay({
        equipment_ids: picked,
        reason_id: Number(form.reason),
        started_at: timeInShift(form.start, shift, zone),
        ended_at: form.end ? timeInShift(form.end, shift, zone) : null,
        note: form.note.trim() || null,
      });
      onSaved(d("delays.recorded"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("delays.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("delays.add")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      <fieldset className="dp-fieldset">
        <legend className="dp-field__label">{d("delays.equipment")}</legend>
        <Check label={d("delays.allEquipment", { n: equipment.length })} checked={allPicked}
          onChange={(on) => setPicked(on ? equipment.map((e) => e.id) : [])} />
        <div className="dp-checks">
          {equipment.map((e) => (
            <Check key={e.id} label={e.code} checked={picked.includes(e.id)} onChange={(on) => toggle(e.id, on)} />
          ))}
        </div>
      </fieldset>
      <Field label={d("delays.reason")}>
        {(props) => (
          <select {...props} className="dp-select" required value={form.reason} onChange={(event) => set("reason")(event.target.value)}>
            <option value="">{d("common.choose")}</option>
            {CATEGORIES.map((category) => (
              <optgroup key={category} label={d(`delays.categories.${category}`)}>
                {reasons.filter((r) => r.category === category).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </optgroup>
            ))}
          </select>
        )}
      </Field>
      <div className="dp-row">
        <Field label={d("delays.start")}>
          {(props) => <input {...props} className="dp-input" type="time" required value={form.start} onChange={(event) => set("start")(event.target.value)} />}
        </Field>
        <Field label={d("delays.end")} hint={d("delays.endHint")}>
          {(props) => <input {...props} className="dp-input" type="time" value={form.end} onChange={(event) => set("end")(event.target.value)} />}
        </Field>
      </div>
      <Field label={reason?.note_required ? d("delays.noteRequired") : d("delays.note")}>
        {(props) => (
          <textarea {...props} className="dp-textarea" required={Boolean(reason?.note_required)} maxLength={2000} value={form.note}
            onChange={(event) => set("note")(event.target.value)} />
        )}
      </Field>
      {reason?.notify_maintenance ? <MessageBar>{d("delays.notifyHint")}</MessageBar> : null}
    </DetailPanel>
  );
}

/* ---------- Correct or void ---------- */

function CorrectForm({ group, shift, zone, reasons, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const first = group.rows[0];
  const [form, setForm] = useState({
    reason_id: String(first.reason_id),
    start: hm(first.started_at, zone),
    end: first.ended_at ? hm(first.ended_at, zone) : "",
    note: first.note || "",
    why: "",
    void: false,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      for (const row of group.rows) {
        const body = { reason: form.why };
        if (form.void) {
          body.void = true;
        } else {
          if (form.reason_id !== String(row.reason_id)) body.reason_id = Number(form.reason_id);
          if (form.start !== hm(row.started_at, zone)) body.started_at = timeInShift(form.start, shift, zone);
          if (form.end !== (row.ended_at ? hm(row.ended_at, zone) : "")) body.ended_at = form.end ? timeInShift(form.end, shift, zone) : null;
          if ((form.note.trim() || null) !== (row.note || null)) body.note = form.note.trim() || null;
        }
        await correctDelay(row.id, body);
      }
      onSaved(form.void ? d("delays.voided") : d("delays.corrected"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("delays.correctTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={form.void ? d("delays.void") : d("delays.saveCorrection")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      <p className="dp-muted">{group.rows.map((r) => r.equipment).join(", ")}</p>
      <Check label={d("delays.voidThis")} checked={form.void} onChange={set("void")} />
      {!form.void ? (
        <>
          <Field label={d("delays.reason")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.reason_id} onChange={(event) => set("reason_id")(event.target.value)}>
                {reasons.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            )}
          </Field>
          <div className="dp-row">
            <Field label={d("delays.start")}>
              {(props) => <input {...props} className="dp-input" type="time" required value={form.start} onChange={(event) => set("start")(event.target.value)} />}
            </Field>
            <Field label={d("delays.end")}>
              {(props) => <input {...props} className="dp-input" type="time" value={form.end} onChange={(event) => set("end")(event.target.value)} />}
            </Field>
          </div>
          <Field label={d("delays.note")}>
            {(props) => <textarea {...props} className="dp-textarea" maxLength={2000} value={form.note} onChange={(event) => set("note")(event.target.value)} />}
          </Field>
        </>
      ) : null}
      <Field label={d("trips.reason")} hint={d("trips.reasonHint")}>
        {(props) => (
          <textarea {...props} className="dp-textarea" required minLength={3} maxLength={1000} value={form.why}
            onChange={(event) => set("why")(event.target.value)} />
        )}
      </Field>
    </DetailPanel>
  );
}

function EndForm({ group, shift, zone, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [time, setTime] = useState(nowInShift(shift, zone));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      for (const row of group.rows.filter((r) => !r.ended_at)) {
        await endDelay(row.id, timeInShift(time, shift, zone));
      }
      onSaved(d("delays.ended"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };
  return (
    <DetailPanel title={d("delays.endTitle")} onSave={save} onCancel={onCancel} saving={saving} error={error}
      saveLabel={d("delays.endAction")} cancelLabel={d("common.cancel")} closeLabel={d("common.close")}>
      <p className="dp-muted">{group.rows.map((r) => r.equipment).join(", ")} · {group.rows[0].reason}</p>
      <Field label={d("delays.end")}>
        {(props) => <input {...props} className="dp-input" type="time" required value={time} onChange={(event) => setTime(event.target.value)} />}
      </Field>
    </DetailPanel>
  );
}

function AckForm({ row, zone, shift, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({ by: "", ready: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await ackMaintenance(row.id, {
        by_name: form.by,
        expected_ready_at: form.ready ? timeInShift(form.ready, shift, zone) : null,
      });
      onSaved(d("delays.acked"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };
  return (
    <DetailPanel title={d("delays.ackTitle", { equipment: row.equipment })} onSave={save} onCancel={onCancel} saving={saving}
      error={error} saveLabel={d("common.save")} cancelLabel={d("common.cancel")} closeLabel={d("common.close")}>
      <Field label={d("delays.ackBy")}>
        {(props) => <input {...props} className="dp-input" required maxLength={255} value={form.by} onChange={(event) => setForm({ ...form, by: event.target.value })} />}
      </Field>
      <Field label={d("delays.readyAt")}>
        {(props) => <input {...props} className="dp-input" type="time" value={form.ready} onChange={(event) => setForm({ ...form, ready: event.target.value })} />}
      </Field>
    </DetailPanel>
  );
}

/* ---------- Detail ---------- */

function DelayDetail({ group, zone, canEdit, onAction, reloadKey }) {
  const { d, number } = useDispatchText();
  const first = group.rows[0];
  const [history, setHistory] = useState([]);
  useEffect(() => {
    let alive = true;
    getDelayHistory(first.id).then((rows) => alive && setHistory(rows)).catch(() => alive && setHistory([]));
    return () => {
      alive = false;
    };
  }, [first.id, reloadKey]);
  const state = stateOf(first);
  const running = group.rows.some((r) => !r.ended_at && r.status !== "void");
  const technical = first.category === "technical";

  return (
    <aside className="dp-panel" aria-label={d("delays.detailTitle")}>
      <div className="dp-panel__head">
        <div>
          <h2 className="dp-panel__title">{first.reason}</h2>
          <div className="dp-muted">{group.rows.map((r) => r.equipment).join(", ")}</div>
        </div>
        <Chip tone={state.tone}>{d(`delays.states.${state.key}`)}</Chip>
      </div>
      <div className="dp-panel__body">
        <dl className="dp-kv">
          <dt>{d("delays.category")}</dt>
          <dd>{d(`delays.categories.${first.category}`)}</dd>
          <dt>{d("delays.time")}</dt>
          <dd>{hm(first.started_at, zone)} – {first.ended_at ? hm(first.ended_at, zone) : d("delays.ongoing")}{first.minutes !== undefined ? ` · ${number(first.minutes)} ${d("common.minutes")}` : ""}</dd>
          <dt>{d("delays.recordedBy")}</dt>
          <dd>{first.recorded_by_name || d("common.none")} · {d(`trips.sources.${first.source}`)}</dd>
          {first.note ? (<><dt>{d("delays.note")}</dt><dd>{first.note}</dd></>) : null}
          {technical ? (
            <>
              <dt>{d("delays.maintenance")}</dt>
              <dd>
                {first.maintenance_ack_at
                  ? d("delays.ackText", { name: first.maintenance_ack_by_name, time: hm(first.maintenance_ack_at, zone), ready: first.expected_ready_at ? hm(first.expected_ready_at, zone) : d("common.none") })
                  : first.maintenance_notified_at
                    ? d("delays.notifiedAt", { time: hm(first.maintenance_notified_at, zone) })
                    : d("delays.notNotified")}
              </dd>
            </>
          ) : null}
        </dl>
        {(first.flags || []).includes("overlap") ? <MessageBar tone="warning">{d("delays.overlap")}</MessageBar> : null}
        {history.length ? (
          <>
            <h3 className="dp-h3">{d("trips.historyTitle")}</h3>
            <ol className="dp-history">
              {history.map((revision) => (
                <li key={revision.id}>
                  <span className="dp-history__time">{hm(revision.changed_at, zone)}</span>
                  <span><strong>{revision.changed_by_name}</strong>: {revision.reason}</span>
                </li>
              ))}
            </ol>
          </>
        ) : null}
        <div className="dp-card__note">{d("trips.correctionRule")}</div>
      </div>
      {canEdit && first.status !== "void" ? (
        <div className="dp-panel__foot">
          {running ? <button type="button" className="dp-btn dp-btn--primary" onClick={() => onAction("end")}>{d("delays.endAction")}</button> : null}
          {technical && !first.maintenance_notified_at ? (
            <button type="button" className="dp-btn dp-btn--outline" onClick={() => onAction("notify")}>{d("delays.notify")}</button>
          ) : null}
          {technical && first.maintenance_notified_at && !first.maintenance_ack_at ? (
            <button type="button" className="dp-btn dp-btn--outline" onClick={() => onAction("ack")}>{d("delays.ack")}</button>
          ) : null}
          <button type="button" className="dp-btn dp-btn--outline" onClick={() => onAction("correct")}>{d("delays.correct")}</button>
        </div>
      ) : null}
    </aside>
  );
}

/* ---------- Summary cards ---------- */

function TimeModelCard({ model }) {
  const { d, number } = useDispatchText();
  if (!model) return null;
  const total = model.total || 0;
  const perTruck = model.trucks ? total / model.trucks : 0;
  const parts = ["worked", "operating", "planned", "technical"].map((key) => ({ key, value: model[key] || 0 }));
  const pct = (value) => (total ? (value / total) * 100 : 0);
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("delays.timeModel")}</h2>
        <span className="dp-muted">{d("delays.timeModelSum", { trucks: model.trucks, min: number(perTruck), total: number(total) })}</span>
      </div>
      <div className="dp-card__body">
        {!total ? <div className="dp-empty">{d("delays.noTimeYet")}</div> : (
          <div className="dp-timemodel">
            <div>
              <div className="dp-stack" role="img" aria-label={parts.map((p) => `${d(`delays.model.${p.key}`)} ${number(p.value)}`).join(", ")}>
                {parts.map((p) => (
                  <span key={p.key} className={`dp-stack__part dp-stack__part--${p.key}`} style={{ width: `${pct(p.value)}%` }} />
                ))}
              </div>
              <ul className="dp-legend">
                {parts.map((p) => (
                  <li key={p.key}>
                    <span className={`dp-legend__dot dp-stack__part--${p.key}`} aria-hidden="true" />
                    {d(`delays.model.${p.key}`)} <strong>{number(p.value)}</strong> {d("common.minutes")}
                    {p.key === "worked" ? ` · ${number(pct(p.value), 1)}%` : ""}
                  </li>
                ))}
              </ul>
            </div>
            <div className="dp-ratio">
              <span className="dp-muted">{d("delays.availability")}</span>
              <strong>{model.availability === null ? d("common.none") : `${number(model.availability * 100, 1)}%`}</strong>
              <span className="dp-muted">{d("delays.availabilityRule")}</span>
            </div>
            <div className="dp-ratio">
              <span className="dp-muted">{d("delays.utilisation")}</span>
              <strong>{model.utilisation === null ? d("common.none") : `${number(model.utilisation * 100, 1)}%`}</strong>
              <span className="dp-muted">{d("delays.utilisationRule")}</span>
            </div>
          </div>
        )}
        {model.queue_estimated ? <div className="dp-card__note">{d("delays.queueEstimated", { min: number(model.queue_estimated) })}</div> : null}
      </div>
    </section>
  );
}

function ReasonBars({ rows }) {
  const { d, number } = useDispatchText();
  const total = rows.reduce((sum, row) => sum + row.minutes, 0);
  const max = Math.max(...rows.map((row) => row.minutes), 1);
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("delays.byReason")}</h2>
        <span className="dp-muted">{d("delays.byReasonSum", { min: number(total) })}</span>
      </div>
      {!rows.length ? <div className="dp-empty">{d("delays.none")}</div> : (
        <ul className="dp-bars">
          {rows.map((row) => (
            <li key={row.reason_code}>
              <span className="dp-bars__label">{row.reason || row.reason_code}{row.computed ? ` · ${d("delays.auto")}` : ""}</span>
              <span className="dp-bars__track"><span className={`dp-bars__bar dp-bars__bar--${row.category}`} style={{ width: `${(row.minutes / max) * 100}%` }} /></span>
              <span className="dp-bars__value">{number(row.minutes)}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="dp-card__note">
        {CATEGORIES.map((category) => (
          <span key={category} className="dp-legend__item"><span className={`dp-legend__dot dp-bars__bar--${category}`} aria-hidden="true" />{d(`delays.categories.${category}`)}</span>
        ))}
      </div>
    </section>
  );
}

function ControllableCard({ computed }) {
  const { d, number } = useDispatchText();
  const queue = computed.filter((r) => r.reason_code === "queue").reduce((sum, r) => sum + r.minutes, 0);
  const waiting = computed.filter((r) => r.reason_code === "waiting_for_truck").reduce((sum, r) => sum + r.minutes, 0);
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("delays.controllable")}</h2>
        <strong>{number(queue + waiting)} {d("common.minutes")}</strong>
      </div>
      <div className="dp-card__body">
        <p>{queue + waiting ? d("delays.controllableText", { queue: number(queue), waiting: number(waiting) }) : d("delays.controllableNone")}</p>
        <p className="dp-muted">{d("delays.controllableNote")}</p>
      </div>
    </section>
  );
}

function MaintenanceCard({ rows, zone }) {
  const { d } = useDispatchText();
  const notified = rows.filter((r) => r.category === "technical" && r.maintenance_notified_at && r.status !== "void");
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("delays.maintenanceTitle")}</h2></div>
      {!notified.length ? <div className="dp-empty">{d("delays.maintenanceNone")}</div> : (
        <ul className="dp-sources">
          {notified.map((r) => (
            <li key={r.id}>
              <div>
                <strong>{r.equipment} · {r.reason}</strong>
                {r.note ? <div className="dp-muted">{r.note}</div> : null}
                <div className="dp-muted">
                  {r.maintenance_ack_at
                    ? d("delays.ackText", { name: r.maintenance_ack_by_name, time: hm(r.maintenance_ack_at, zone), ready: r.expected_ready_at ? hm(r.expected_ready_at, zone) : d("common.none") })
                    : d("delays.notifiedAt", { time: hm(r.maintenance_notified_at, zone) })}
                </div>
              </div>
              <Chip tone={r.maintenance_ack_at ? "ok" : "warn"}>{r.maintenance_ack_at ? d("delays.acknowledged") : d("delays.waitingAck")}</Chip>
            </li>
          ))}
        </ul>
      )}
      <div className="dp-card__note">{d("delays.maintenanceNote")}</div>
    </section>
  );
}

/* ---------- Page ---------- */

function DispatchDelays() {
  const { d, errorText, number } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("current");
  const { shift, zone, params, setParams } = choice;
  const [reloadKey, setReloadKey] = useState(0);
  const [panel, setPanel] = useState(null);
  const [selectedKey, setSelectedKey] = useState(null);
  const [notice, setNotice] = useState(null);

  const canEdit = canDispatch(user?.role);
  const canImport = canApproveDispatch(user?.role);
  const tab = ["all", ...CATEGORIES].includes(params.get("tab")) ? params.get("tab") : "all";

  const loadDelays = useCallback(() => (shift ? listDelays({ shift_id: shift.id }) : Promise.resolve(null)), [shift]);
  const loadModel = useCallback(() => (shift ? getTimeModel(shift.id) : Promise.resolve(null)), [shift]);
  const delays = useLoad(loadDelays, reloadKey);
  const model = useLoad(loadModel, reloadKey);
  const equipment = useLoad(listDispatchEquipment, 0);
  const reasonsAll = useLoad(listDelayReasons, 0);

  const recordable = useMemo(() => {
    const role = user?.role;
    return (reasonsAll.data || []).filter((r) => {
      if (!r.is_active || r.is_computed) return false;
      if (canApproveDispatch(role)) return true;
      const who = r.recorded_by || [];
      return who.includes("any") || (isDispatcher(role) && who.includes("dispatcher"));
    });
  }, [reasonsAll.data, user?.role]);
  const units = useMemo(
    () => (equipment.data || []).filter((e) => e.is_active && ["haul", "load", "support"].includes(e.dispatch_role)),
    [equipment.data]
  );

  const items = delays.data?.items || [];
  const computed = delays.data?.computed || [];
  const groups = groupRows(items);
  const visible = groups.filter((g) => tab === "all" || g.rows[0].category === tab);
  const showComputed = tab === "all" || tab === "operating";
  const counts = Object.fromEntries(CATEGORIES.map((c) => [c, groups.filter((g) => g.rows[0].category === c).length + (c === "operating" ? computed.length : 0)]));
  counts.all = groups.length + computed.length;
  const selected = groups.find((g) => g.key === selectedKey) || null;
  const first = selected?.rows[0];

  const done = (message) => {
    setPanel(null);
    setNotice({ tone: "success", text: message });
    setReloadKey((key) => key + 1);
  };

  const act = async (key) => {
    setNotice(null);
    if (key === "notify") {
      try {
        for (const row of selected.rows) await notifyMaintenance(row.id);
        done(d("delays.notified"));
      } catch (failure) {
        setNotice({ tone: "error", text: errorText(failure) });
      }
      return;
    }
    setPanel({ type: key });
  };

  const doExport = async () => {
    try {
      await downloadDelaysExcel({ shift_id: shift.id, lang: d("common.lang") }, `delays_${shift.shift_date}_${shift.pattern_code}.xlsx`);
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    }
  };

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("delays.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  let side;
  if (panel?.type === "add") {
    side = <DelayForm shift={shift} zone={zone} equipment={units} reasons={recordable} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "correct") {
    side = <CorrectForm key={selected.key} group={selected} shift={shift} zone={zone} reasons={recordable.length ? recordable : reasonsAll.data || []} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "end") {
    side = <EndForm group={selected} shift={shift} zone={zone} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected && panel?.type === "ack") {
    side = <AckForm row={first} shift={shift} zone={zone} onCancel={() => setPanel(null)} onSaved={done} />;
  } else if (selected) {
    side = <DelayDetail group={selected} zone={zone} canEdit={canEdit} onAction={act} reloadKey={reloadKey} />;
  } else {
    side = (
      <>
        <AlertList shiftId={shift?.id} zone={zone} canAck={canEdit} reloadKey={reloadKey} />
        <ControllableCard computed={computed} />
        <MaintenanceCard rows={items} zone={zone} />
      </>
    );
  }

  const running = selected?.rows.some((r) => !r.ended_at && r.status !== "void");

  return (
    <DispatchPage title={d("delays.title")}>
      <CommandBar label={d("delays.commands")} meta={<ShiftPicker choice={choice} />}>
        {canEdit ? (
          <CmdButton primary icon={AddIcon} disabled={!shift} onClick={() => { setNotice(null); setSelectedKey(null); setPanel({ type: "add" }); }}>
            {d("delays.add")}
          </CmdButton>
        ) : null}
        {canEdit ? (
          <>
            <CmdButton icon={StopCircleOutlinedIcon} disabled={!running} onClick={() => act("end")}>{d("delays.endAction")}</CmdButton>
            <CmdButton icon={BuildOutlinedIcon} disabled={!first || first.category !== "technical" || Boolean(first.maintenance_notified_at) || first.status === "void"} onClick={() => act("notify")}>
              {d("delays.notify")}
            </CmdButton>
            <CmdButton icon={EditOutlinedIcon} disabled={!first || first.status === "void"} onClick={() => act("correct")}>{d("delays.correct")}</CmdButton>
          </>
        ) : null}
        {canImport ? (
          <Link className="dp-btn" to="/app/dispatch/import?dataset=delays">
            <UploadFileOutlinedIcon fontSize="inherit" aria-hidden="true" />
            {d("trips.import")}
          </Link>
        ) : null}
        <CmdButton icon={FileDownloadOutlinedIcon} disabled={!shift} onClick={doExport}>{d("trips.export")}</CmdButton>
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {delays.error ? <MessageBar tone="error">{errorText(delays.error)}</MessageBar> : null}
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}

      <div className="dp-grid2">
        <TimeModelCard model={model.data} />
        <ReasonBars rows={delays.data?.by_reason || []} />
      </div>

      <div className="dp-split">
        <div className="dp-split__main">
          <PivotTabs
            label={d("delays.tabsLabel")}
            tabs={["all", ...CATEGORIES].map((key) => ({ key, label: `${key === "all" ? d("common.all") : d(`delays.categories.${key}`)} ${counts[key]}` }))}
            value={tab}
            onChange={(key) => {
              const next = new URLSearchParams(params);
              if (key === "all") next.delete("tab");
              else next.set("tab", key);
              setParams(next, { replace: true });
            }}
          />
          <section className="dp-card" role="tabpanel" id={`dp-tabpanel-${tab}`} aria-labelledby={`dp-tab-${tab}`}>
            {delays.loaded && !visible.length && !(showComputed && computed.length) ? <div className="dp-empty">{d("delays.none")}</div> : null}
            {visible.length || (showComputed && computed.length) ? (
              <div className="dp-table-wrap">
                <table className="dp-table" style={{ minWidth: 600 }}>
                  <caption className="dp-sr-only">{d("delays.title")}</caption>
                  <thead>
                    <tr>
                      <th scope="col" aria-sort="descending">{d("delays.start")} ↓</th>
                      <th scope="col">{d("delays.end")}</th>
                      <th scope="col" className="num">{d("common.minutes")}</th>
                      <th scope="col">{d("delays.equipment")}</th>
                      <th scope="col">{d("delays.reason")}</th>
                      <th scope="col">{d("delays.category")}</th>
                      <th scope="col">{d("delays.recordedBy")}</th>
                      <th scope="col">{d("trips.state")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((group) => {
                      const row = group.rows[0];
                      const state = stateOf(row);
                      const label = group.rows.length > 1
                        ? (group.rows.length === units.length ? d("delays.allEquipment", { n: group.rows.length }) : `${group.rows.map((r) => r.equipment).join(", ")}`)
                        : row.equipment;
                      return (
                        <tr key={group.key} className={`is-selectable${row.status === "void" ? " is-void" : ""}`}
                          aria-selected={group.key === selectedKey} onClick={() => { setSelectedKey(group.key); setPanel(null); }}>
                          <td>
                            <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); setSelectedKey(group.key); setPanel(null); }}>
                              {hm(row.started_at, zone)}
                            </button>
                          </td>
                          <td>{row.ended_at ? hm(row.ended_at, zone) : <Chip tone="warn">{d("delays.ongoing")}</Chip>}</td>
                          <td className="num">{row.minutes === undefined ? d("common.none") : number(row.minutes)}</td>
                          <td>{label}</td>
                          <td>
                            {row.reason}
                            {row.note ? <div className="dp-muted">{row.note}</div> : null}
                          </td>
                          <td><Chip tone={CATEGORY_TONE[row.category]}>{d(`delays.categories.${row.category}`)}</Chip></td>
                          <td>
                            {row.recorded_by_name || d("common.none")}
                            <div className="dp-muted">{d(`trips.sources.${row.source}`)}</div>
                          </td>
                          <td><Chip tone={state.tone}>{d(`delays.states.${state.key}`)}</Chip></td>
                        </tr>
                      );
                    })}
                    {showComputed
                      ? computed.map((row) => (
                          <tr key={`c-${row.reason_code}-${row.equipment_id}`} className="is-computed">
                            <td colSpan={2}>{d("delays.autoCalc")}</td>
                            <td className="num">{row.estimated ? "≈ " : ""}{number(row.minutes)}</td>
                            <td>{row.equipment}</td>
                            <td>{row.reason}</td>
                            <td><Chip tone="warn">{d("delays.categories.operating")}</Chip></td>
                            <td>{d("delays.system")}</td>
                            <td><Chip>{d("delays.auto")}</Chip></td>
                          </tr>
                        ))
                      : null}
                  </tbody>
                </table>
              </div>
            ) : null}
            <div className="dp-card__note">{d("delays.computedNote")}</div>
          </section>
        </div>
        <div className="dp-split__side">{side}</div>
      </div>
    </DispatchPage>
  );
}

export default DispatchDelays;
