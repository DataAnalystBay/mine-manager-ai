import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Drawer } from "@mui/material";

import {
  getAction,
  getAnomaly,
  listActions,
  listEquipment,
  measureAction,
  updateAction,
  verifyAction,
} from "../../api/fuelApi";
import ActionDialog from "./ActionDialog";
import { anomalyTitle, money, signedPct } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 06 — Actions & savings.
 * Assigned → In progress → Measuring result → Verified. A saving counts
 * only after a manager signs it off; expected savings stay estimates.
 */

const COLUMNS = ["assigned", "in_progress", "measuring", "verified"];
const STATUS_PILL = { assigned: "is-gray", in_progress: "is-blue", measuring: "is-orange", verified: "is-green" };

function savingLine(a, t, n, day) {
  if (a.status === "verified") {
    if (a.verified_litres) return t("act.verifiedAmount", { litres: n(a.verified_litres, 0), amount: money(a.verified_cost, t, n) });
    return a.savings_type === "none" ? t("act.noSaving") : t("act.verifiedCost", { amount: money(a.verified_cost, t, n) });
  }
  if (a.status === "measuring") {
    if (a.savings_type === "fuel_rate") {
      const m = a.measurement || {};
      if (m.ready) return t("act.measuringReady");
      return `${t("act.measuring", { n: m.after_days ?? 0, min: m.min_days ?? 7 })}${a.done_on ? ` · ${t("act.since", { date: day(a.done_on) })}` : ""}`;
    }
    return t("act.awaitingSignOff");
  }
  if (a.savings_type === "none") return t("act.noSaving");
  if (a.expected_cost === null || a.expected_cost === undefined) return null;
  return a.expected_period === "one_off"
    ? t("act.expectedOnce", { amount: money(a.expected_cost, t, n) })
    : t("act.expectedMonth", { amount: money(a.expected_cost, t, n) });
}

function dueLine(a, t, day, today) {
  if (a.status === "verified") return a.verified_at ? t("act.verifiedOn", { date: day(a.verified_at.slice(0, 10)) }) : null;
  if (!a.due_date) return null;
  if (a.overdue) return t("act.overdue", { date: day(a.due_date) });
  if (a.due_date === today) return t("act.dueToday");
  return t("act.due", { date: day(a.due_date) });
}

function Measurement({ a, t, n, day }) {
  const m = a.measurement || {};
  if (a.savings_type !== "fuel_rate") return null;
  const verified = a.status === "verified";
  const litres = verified ? a.verified_litres : m.litres;
  const cost = verified ? a.verified_cost : m.cost;
  const vs = (rate) => (rate !== null && rate !== undefined && m.baseline ? signedPct(((rate - m.baseline) / m.baseline) * 100, n, 0) + "%" : null);
  const box = { padding: "10px 12px", borderRadius: 12, background: "#f8fafc", border: "1px solid #eef2f7", display: "flex", flexDirection: "column", gap: 2 };
  return (
    <div className="fuel-card" style={{ gap: 10 }}>
      <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("act.check.title")}</div>
      {verified ? <div className="fuel-note" style={{ margin: 0 }}>{t("act.check.signedBy", { name: a.verified_by_name || "—", date: day(a.verified_at?.slice(0, 10)) })}</div> : null}
      {m.measured_on && (m.before_rate === null || m.before_rate === undefined) ? <div className="fuel-alert is-orange"><span>{t("act.check.noBefore")}</span></div> : null}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 8 }}>
        <div style={box}>
          <span className="fuel-card-label">{t("act.check.before")}</span>
          <strong style={{ fontSize: 18 }}>{m.before_rate !== null && m.before_rate !== undefined ? `${n(m.before_rate, 1)} ${t("units.lph")}` : "—"}</strong>
          {vs(m.before_rate) ? <span style={{ fontSize: 12, color: "#475569" }}>{t("act.check.vsBaseline", { pct: vs(m.before_rate) })}</span> : null}
        </div>
        <div style={box}>
          <span className="fuel-card-label">{t("act.check.after", { n: m.after_days ?? 0 })}</span>
          <strong style={{ fontSize: 18 }}>{m.after_rate !== null && m.after_rate !== undefined ? `${n(m.after_rate, 1)} ${t("units.lph")}` : "—"}</strong>
          {vs(m.after_rate) ? <span style={{ fontSize: 12, color: "#475569" }}>{t("act.check.vsBaseline", { pct: vs(m.after_rate) })}</span> : null}
        </div>
        <div style={box}>
          <span className="fuel-card-label">{t("act.check.afterHours")}</span>
          <strong style={{ fontSize: 18 }}>{m.after_hours !== null && m.after_hours !== undefined ? `${n(m.after_hours, 0)} ${t("units.h")}` : "—"}</strong>
          <span style={{ fontSize: 12, color: "#475569" }}>{t("act.check.fromMeter")}</span>
        </div>
      </div>
      {!a.done_on ? <div className="fuel-note" style={{ margin: 0 }}>{t("act.check.noAfter")}</div> : null}
      {m.ready || verified ? (
        <div className="fuel-alert is-green" style={{ flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
          <span className="fuel-card-label" style={{ color: "#166534" }}>{verified ? t("act.check.saving") : t("act.check.pending")}</span>
          <strong style={{ fontSize: 22 }}>{n(litres, 0)} {t("units.l")}</strong>
          {cost !== null && cost !== undefined && m.price ? <span>{t("act.check.savingLine", { amount: money(cost, t, n), price: n(m.price, 0) })}</span> : null}
          {m.before_rate && m.after_rate && m.after_hours ? (
            <span style={{ fontSize: 13 }}>
              {t("act.check.formula", { b: n(m.before_rate, 1), a: n(m.after_rate, 1), h: n(m.after_hours, 1), l: n(litres, 0) })}{" "}
              {m.monthly_cost_estimate ? t("act.check.monthly", { amount: money(m.monthly_cost_estimate, t, n) }) : ""}
            </span>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

function Panel({ id, canEdit, canVerify, owners, equipment, onChanged, onClose }) {
  const { t, n, day, dateTime, localInput, errorText } = useFuelText();
  const today = localInput().slice(0, 10);
  const [state, setState] = useState({ id: null, data: null, error: null });
  const [doneOn, setDoneOn] = useState(today);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    let active = true;
    getAction(id)
      .then((data) => active && setState({ id, data, error: null }))
      .catch((error) => active && setState({ id, data: null, error }));
    return () => {
      active = false;
    };
  }, [id]);

  const a = state.id === id ? state.data : null;

  const run = async (call, okText) => {
    setBusy(true);
    setMessage(null);
    try {
      const data = await call();
      setState({ id, data, error: null });
      if (okText) setMessage({ kind: "ok", text: okText });
      onChanged();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  if (state.error) return <div className="fuel-page"><div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div></div>;
  if (!a) return <div style={{ padding: 20 }}><p role="status" className="fuel-note">{t("common.loading")}</p></div>;

  const open = ["assigned", "in_progress"].includes(a.status);
  const caseLabel = a.anomaly ? anomalyTitle(a.anomaly, t, n, day) : null;

  return (
    <div className="fuel-stack" style={{ padding: 20, gap: 14, fontFamily: "Inter, system-ui, sans-serif", color: "#0f172a" }}>
      <div className="fuel-header">
        <div className="fuel-stack" style={{ gap: 6 }}>
          <span className={`fuel-pill ${STATUS_PILL[a.status] || "is-gray"}`} style={{ alignSelf: "flex-start" }}>{t(`act.columns.${a.status}`) || a.status}</span>
          <h2 className="fuel-section-title" style={{ margin: 0, fontSize: 18 }}>{a.title}</h2>
        </div>
        <button type="button" className="fuel-btn is-small" onClick={onClose}>{t("common.close")}</button>
      </div>
      {a.description ? <p style={{ margin: 0, fontSize: 14, whiteSpace: "pre-wrap" }}>{a.description}</p> : null}
      <div className="fuel-note" style={{ margin: 0 }}>
        {caseLabel ? <>{t("act.source", { case: caseLabel })} · <Link to={`/app/fuel/anomalies?id=${a.anomaly_id}`}>{t("act.panel.openCase")}</Link></> : t("act.noSource")}
      </div>
      <div className="fuel-header__row" style={{ gap: 8 }}>
        {a.owner_name ? <span className="fuel-pill is-gray">{[a.owner_name, a.owner_team].filter(Boolean).join(" · ")}</span> : null}
        {a.subject_code ? <span className="fuel-pill is-gray">{a.subject_code}</span> : null}
        <span className="fuel-pill is-gray">{t(`act.types.${a.savings_type}`)}</span>
        {dueLine(a, t, day, today) ? <span className={`fuel-pill ${a.overdue ? "is-red" : "is-gray"}`}>{dueLine(a, t, day, today)}</span> : null}
      </div>
      {savingLine(a, t, n, day) ? <div style={{ fontSize: 14, fontWeight: 800 }}>{savingLine(a, t, n, day)}</div> : null}

      <Measurement a={a} t={t} n={n} day={day} />

      {message ? <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}><span>{message.text}</span></div> : null}

      {canEdit && open ? (
        <div className="fuel-card" style={{ gap: 10 }}>
          <div className="fuel-header__row" style={{ gap: 8 }}>
            {a.status === "assigned" ? (
              <button type="button" className="fuel-btn" disabled={busy} onClick={() => run(() => updateAction(a.id, { status: "in_progress" }))}>{t("act.panel.start")}</button>
            ) : null}
            <button type="button" className="fuel-btn" disabled={busy} onClick={() => setEditing(true)}>{t("act.panel.edit")}</button>
            <button
              type="button"
              className="fuel-btn"
              disabled={busy}
              onClick={() => window.confirm(t("act.panel.cancelConfirm")) && run(() => updateAction(a.id, { status: "cancelled" }))}
            >
              {t("act.panel.cancel")}
            </button>
          </div>
          <div className="fuel-header__row" style={{ alignItems: "flex-end", gap: 8 }}>
            <label className="fuel-field" style={{ maxWidth: 180 }}>{t("act.panel.doneOn")}
              <input className="fuel-input" type="date" value={doneOn} min={a.started_on || undefined} max={today} onChange={(e) => setDoneOn(e.target.value)} />
            </label>
            <button type="button" className="fuel-btn is-primary" disabled={busy || !doneOn} onClick={() => run(() => updateAction(a.id, { done_on: doneOn }))}>
              {t("act.panel.markDone")}
            </button>
          </div>
        </div>
      ) : null}

      {a.status === "measuring" ? (
        <div className="fuel-card" style={{ gap: 10 }}>
          <div className="fuel-header__row" style={{ gap: 8 }}>
            {canEdit ? <button type="button" className="fuel-btn" disabled={busy} onClick={() => run(() => updateAction(a.id, { done_on: null }))}>{t("act.panel.reopen")}</button> : null}
            {canEdit && a.savings_type === "fuel_rate" ? (
              <button type="button" className="fuel-btn" disabled={busy} onClick={() => run(() => measureAction(a.id))}>{t("act.panel.refresh")}</button>
            ) : null}
          </div>
          {canVerify ? (
            <div className="fuel-stack" style={{ gap: 8 }}>
              <strong style={{ fontSize: 14 }}>{t("act.panel.verifyTitle")}</strong>
              {a.savings_type === "one_off" ? (
                <label className="fuel-field" style={{ maxWidth: 240 }}>{t("act.panel.amount")}
                  <input className="fuel-input" type="number" min="0" step="1000" value={amount} onChange={(e) => setAmount(e.target.value)} />
                </label>
              ) : null}
              <label className="fuel-field">{t("act.panel.note")}
                <textarea className="fuel-textarea" value={note} maxLength={4000} onChange={(e) => setNote(e.target.value)} />
              </label>
              <div>
                <button
                  type="button"
                  className="fuel-btn is-primary"
                  disabled={busy || (a.savings_type === "fuel_rate" && !a.measurement?.ready) || (a.savings_type === "one_off" && amount === "")}
                  onClick={() => run(() => verifyAction(a.id, { note: note || null, amount: amount === "" ? null : Number(amount) }), t("act.panel.verified"))}
                >
                  {t("act.panel.verify")}
                </button>
              </div>
            </div>
          ) : <div className="fuel-note" style={{ margin: 0 }}>{t("act.panel.managerOnly")}</div>}
        </div>
      ) : null}

      {a.note ? <div className="fuel-note" style={{ margin: 0, whiteSpace: "pre-wrap" }}>{a.note}</div> : null}

      {a.history?.length ? (
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 800, fontSize: 13 }}>{t("act.panel.historyTitle")}</summary>
          <ul className="fuel-history" style={{ marginTop: 8 }}>
            {a.history.map((entry, index) => (
              <li key={`${entry.event}-${index}`}>
                <strong>{t(`act.panel.history.${entry.event}`)}</strong>
                <span className="fuel-row-sub">{dateTime(entry.at)}{entry.by ? ` · ${entry.by}` : ""}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <ActionDialog
        open={editing}
        initial={a}
        owners={owners}
        equipment={equipment}
        onClose={() => setEditing(false)}
        onSaved={(row) => {
          setEditing(false);
          setState({ id, data: row, error: null });
          onChanged();
        }}
      />
    </div>
  );
}

function FuelActions() {
  const { t, raw, n, day, localInput, errorText, isMongolian } = useFuelText();
  const [params, setParams] = useSearchParams();
  const today = localInput().slice(0, 10);
  const [state, setState] = useState({ data: null, error: null });
  const [equipment, setEquipment] = useState([]);
  const [reload, setReload] = useState(0);
  const [creating, setCreating] = useState(null);

  useEffect(() => {
    let active = true;
    listActions()
      .then((data) => active && setState({ data, error: null }))
      .catch((error) => active && setState({ data: null, error }));
    return () => {
      active = false;
    };
  }, [reload]);

  useEffect(() => {
    listEquipment({ active_only: true }).then(setEquipment).catch(() => setEquipment([]));
  }, []);

  // "Create action" on a case opens this page with ?anomaly=<id>&title=<first step>.
  const anomalyParam = Number(params.get("anomaly")) || null;
  useEffect(() => {
    if (!anomalyParam) return undefined;
    let active = true;
    getAnomaly(anomalyParam)
      .then((a) => active && setCreating({ id: a.id, label: anomalyTitle(a, t, n, day), suggestedTitle: params.get("title") || "" }))
      .catch(() => active && setCreating(null));
    return () => {
      active = false;
    };
  }, [anomalyParam, params, t, n, day]);

  const selected = Number(params.get("id")) || null;
  const setParam = useCallback((key, value) => {
    const next = new URLSearchParams(params);
    if (value === null) next.delete(key);
    else next.set(key, String(value));
    if (key === "anomaly" && value === null) next.delete("title");
    setParams(next, { replace: true });
  }, [params, setParams]);

  const data = state.data;
  const byColumn = useMemo(() => {
    const out = Object.fromEntries(COLUMNS.map((c) => [c, []]));
    (data?.items || []).forEach((a) => out[a.status]?.push(a));
    return out;
  }, [data]);

  const s = data?.summary;
  const monthLabel = isMongolian ? `${Number(today.slice(5, 7))}-р сар` : new Date(`${today}T00:00:00`).toLocaleString("en", { month: "long" });

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("act.title")}</h1>
          <p className="fuel-subtitle">{t("act.subtitle")}</p>
        </div>
        {data?.can_edit ? (
          <div className="fuel-header__actions">
            <button type="button" className="fuel-btn is-primary" onClick={() => setCreating({})}>{t("act.newAction")}</button>
          </div>
        ) : null}
      </header>

      {state.error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div> : null}
      {!data && !state.error ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}

      {s ? (
        <section className="fuel-kpis">
          <div className="fuel-card" style={{ gap: 6 }}>
            <span className="fuel-card-label">{t("act.kpi.open")}</span>
            <span className="fuel-big-number">{n(s.open, 0)}</span>
            <span className="fuel-note" style={{ margin: 0 }}>{t("act.kpi.fromCases", { n: s.from_cases })}</span>
          </div>
          <div className={`fuel-card${s.overdue ? " is-warning" : ""}`} style={{ gap: 6 }}>
            <span className="fuel-card-label">{t("act.kpi.overdue")}</span>
            <span className="fuel-big-number" style={{ color: s.overdue ? "#b91c1c" : undefined }}>{n(s.overdue, 0)}</span>
            <span className="fuel-note" style={{ margin: 0 }}>
              {s.first_overdue ? t("act.kpi.overdueLine", { title: s.first_overdue.title, date: day(s.first_overdue.due_date) }) : t("act.kpi.noneOverdue")}
            </span>
          </div>
          <div className="fuel-card" style={{ gap: 6 }}>
            <span className="fuel-card-label">{t("act.kpi.verified", { month: monthLabel })}</span>
            <span className="fuel-big-number" style={{ color: "#166534" }}>{money(s.verified_cost, t, n)}</span>
            <span className="fuel-note" style={{ margin: 0 }}>{t("act.kpi.verifiedLine", { litres: n(s.verified_litres, 0), n: s.verified_count })}</span>
          </div>
          <div className="fuel-card is-dashed" style={{ gap: 6 }}>
            <span className="fuel-card-label">{t("act.kpi.expected")}</span>
            <span style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
              <span className="fuel-big-number">~{money(s.expected_month, t, n)}</span>
              <span style={{ fontWeight: 800, color: "#475569" }}>{t("act.kpi.perMonth")}</span>
            </span>
            <span className="fuel-note" style={{ margin: 0 }}>
              {t("act.kpi.estimate")}{s.expected_one_off ? ` · ${t("act.kpi.oneOff", { amount: money(s.expected_one_off, t, n) })}` : ""}
            </span>
          </div>
        </section>
      ) : null}

      {data ? (
        <section className="fuel-board">
          {COLUMNS.map((column) => (
            <div key={column} className="fuel-board__column">
              <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: 14 }}>{t(`act.columns.${column}`)}</strong>
                <span className={`fuel-pill ${STATUS_PILL[column]}`}>{byColumn[column].length}</span>
              </div>
              {byColumn[column].length === 0 ? <div className="fuel-note" style={{ margin: 0 }}>{t("act.empty")}</div> : null}
              {byColumn[column].map((a) => (
                <button key={a.id} type="button" className="fuel-anomaly" aria-current={a.id === selected} onClick={() => setParam("id", a.id)}>
                  <span className="fuel-anomaly__title">{a.title}</span>
                  {a.subject_code ? <span className="fuel-anomaly__line">{a.subject_code}</span> : null}
                  {a.owner_name ? <span className="fuel-anomaly__line">{[a.owner_name, a.owner_team].filter(Boolean).join(" · ")}</span> : null}
                  {dueLine(a, t, day, today) ? (
                    <span className="fuel-anomaly__line" style={{ color: a.overdue ? "#b91c1c" : undefined, fontWeight: a.overdue ? 800 : undefined }}>{dueLine(a, t, day, today)}</span>
                  ) : null}
                  {savingLine(a, t, n, day) ? <span className="fuel-anomaly__line" style={{ fontWeight: 700, color: a.status === "verified" ? "#166534" : "#334155" }}>{savingLine(a, t, n, day)}</span> : null}
                </button>
              ))}
            </div>
          ))}
        </section>
      ) : null}

      <section className="fuel-card is-dashed" style={{ gap: 6 }}>
        <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("act.how.title")}</h2>
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.7, color: "#334155" }}>
          {(raw("act.how.lines") || []).map((line) => <li key={line}>{line}</li>)}
        </ul>
        <p className="fuel-note" style={{ margin: 0 }}>{t("act.how.core")}</p>
      </section>

      <Drawer anchor="right" open={Boolean(selected)} onClose={() => setParam("id", null)} slotProps={{ paper: { sx: { width: { xs: "100%", sm: 480 } } } }}>
        {selected ? (
          <Panel
            key={selected}
            id={selected}
            canEdit={Boolean(data?.can_edit)}
            canVerify={Boolean(data?.can_verify)}
            owners={data?.owners || []}
            equipment={equipment}
            onChanged={() => setReload((r) => r + 1)}
            onClose={() => setParam("id", null)}
          />
        ) : null}
      </Drawer>

      <ActionDialog
        open={Boolean(creating)}
        anomaly={creating?.id ? creating : null}
        owners={data?.owners || []}
        equipment={equipment}
        onClose={() => {
          setCreating(null);
          if (anomalyParam) setParam("anomaly", null);
        }}
        onSaved={(row) => {
          setCreating(null);
          const next = new URLSearchParams(params);
          next.delete("anomaly");
          next.delete("title");
          next.set("id", String(row.id));
          setParams(next, { replace: true });
          setReload((r) => r + 1);
        }}
      />
    </div>
  );
}

export default FuelActions;
