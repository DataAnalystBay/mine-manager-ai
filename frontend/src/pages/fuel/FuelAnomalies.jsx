import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { getAnomaly, investigateAnomaly, listAnomalies } from "../../api/fuelApi";
import { fmt } from "../../i18n/fuelTranslations";
import AnomalyCloseDialog from "./AnomalyCloseDialog";
import { KIND_GROUP, SEVERITY_PILL, anomalyLine, anomalyTitle, money, signedPct } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 05 — Anomalies & AI insights.
 * Evidence before conclusions: every case opens to the numbers and the
 * records behind it. Explanations are rule-based suggestions; nothing
 * here edits a record or names who is responsible.
 */

const GROUPS = ["all", "stock", "lph", "data", "delivery"];
const STATUS_PILL = { open: "is-orange", investigating: "is-blue", closed: "is-gray" };
const LIKELY_PILL = { more_likely: "is-orange", possible: "is-gray", less_likely: "is-gray" };

function Fact({ label, value, text }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2, padding: "10px 12px", borderRadius: 12, background: "#f8fafc", border: "1px solid #eef2f7" }}>
      <span className="fuel-card-label">{label}</span>
      <strong style={{ fontSize: 16 }}>{value}</strong>
      {text ? <span style={{ fontSize: 12, color: "#475569" }}>{text}</span> : null}
    </div>
  );
}

function Evidence({ a, t, n, day }) {
  const ev = a.evidence || {};
  const p = a.params || {};
  const facts = { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 10 };

  if (a.kind === "lph_above_baseline") {
    const rows = (ev.series || []).map((d) => ({ ...d, label: day(d.date) }));
    return (
      <>
        <div style={{ width: "100%", height: 200 }}>
          <ResponsiveContainer>
            <LineChart data={rows} margin={{ top: 14, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#eef2f7" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 11 }} width={40} domain={["auto", "auto"]} />
              <Tooltip formatter={(value) => [`${n(value, 1)} ${t("units.lph")}`]} />
              <ReferenceLine y={ev.baseline} stroke="#2563eb" strokeDasharray="4 4" label={{ value: t("anom.baselineMark", { b: n(ev.baseline, 1) }), position: "insideBottomRight", fontSize: 11, fill: "#1e40af" }} />
              <ReferenceLine y={ev.alert_line} stroke="#ea580c" strokeDasharray="4 4" label={{ value: t("anom.alertMark", { a: n(ev.alert_line, 1), p: n(p.alert_pct, 0) }), position: "insideTopRight", fontSize: 11, fill: "#9a3412" }} />
              {ev.since ? <ReferenceLine x={day(ev.since)} stroke="#94a3b8" label={{ value: t("anom.changeStarted", { since: day(ev.since) }), position: "insideTopLeft", fontSize: 11, fill: "#475569" }} /> : null}
              <Line type="monotone" dataKey="rate" stroke="#0f172a" strokeWidth={2} dot={{ r: 3 }} connectNulls isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div style={facts}>
          <Fact label={t("anom.facts.avgRate", { rate: n(ev.avg_rate, 1) })} value={`${signedPct(p.pct, n, 0)}%`} text={t("anom.facts.avgRateText", { since: day(ev.since), b: n(ev.baseline, 1) })} />
          <Fact label={t("anom.facts.fills", { n: ev.fills })} value={ev.fills} text={t("anom.facts.fillsText", { tanks: ev.tanks, attendants: ev.attendants })} />
          <Fact label={t("anom.facts.meter")} value={`${n(ev.hours_per_day, 1)} ${t("units.h")}`} text={ev.hours_irregular ? t("anom.facts.meterIrregular") : t("anom.facts.meterText", { h: n(ev.hours_per_day, 0) })} />
          <Fact label={t("anom.facts.route")} value="—" text={t("anom.facts.routeText")} />
        </div>
      </>
    );
  }

  if (a.kind === "stock_variance") {
    const tol = ev.tolerance_pct || 0.5;
    const rows = (ev.series || []).map((d) => ({ ...d, label: day(d.date) }));
    return (
      <>
        <div className="fuel-table-wrap" style={{ border: 0 }}>
          <table className="fuel-table" style={{ minWidth: 560 }}>
            <thead>
              <tr>
                <th className="is-num">{t("tanks.cols.opening")}</th>
                <th className="is-num">{t("tanks.cols.receipts")}</th>
                <th className="is-num">{t("tanks.cols.dispensed")}</th>
                <th className="is-num">{t("tanks.cols.transfersOut")}</th>
                <th className="is-num">{t("tanks.cols.transfersIn")}</th>
                <th className="is-num">{t("tanks.cols.expected")}</th>
                <th className="is-num">{t("tanks.cols.measured")}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="is-num">{n(ev.opening, 0)}</td>
                <td className="is-num">+{n(ev.receipts, 0)}</td>
                <td className="is-num">−{n(ev.fills, 0)}</td>
                <td className="is-num">−{n(ev.transfers_out, 0)}</td>
                <td className="is-num">+{n(ev.transfers_in, 0)}</td>
                <td className="is-num"><strong>{n(ev.expected, 0)}</strong></td>
                <td className="is-num"><strong>{n(ev.measured, 0)}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
        {rows.length > 1 ? (
          <div style={{ width: "100%", height: 160 }}>
            <ResponsiveContainer>
              <BarChart data={rows} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#eef2f7" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} width={40} />
                <ReferenceArea y1={-tol} y2={tol} fill="#dbeafe" fillOpacity={0.7} />
                <Tooltip formatter={(value) => [`${signedPct(value, n)}%`]} />
                <Bar dataKey="variance_pct" fill="#2563eb" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : null}
        <div style={facts}>
          <Fact label={t("anom.facts.variance")} value={`${signedPct(ev.variance, n, 0)} ${t("units.l")}`} text={`${signedPct(ev.variance_pct, n)}% · ±${n(tol, 2)}%`} />
          <Fact label={t("anom.facts.week")} value={ev.outside_days_7} text={t("anom.facts.weekText", { n: ev.outside_days_7, litres: signedPct(ev.variance_7d, n, 0) })} />
        </div>
      </>
    );
  }

  if (a.kind === "possible_duplicate") {
    return (
      <div style={facts}>
        <Fact label={t("tx.cols.litres")} value={`2 × ${n(ev.litres, 0)} ${t("units.l")}`} />
        <Fact label={t("anom.facts.minutes")} value={t("anom.facts.minutesText", { n: ev.minutes_apart })} />
        <Fact label={t("anom.facts.sameMeter")} value={ev.meter !== null && ev.meter !== undefined ? n(ev.meter, 1) : "—"} text={ev.same_meter ? t("anom.facts.sameMeterYes") : t("anom.facts.sameMeterNo")} />
      </div>
    );
  }

  if (a.kind === "meter_problem") {
    return (
      <div style={facts}>
        <Fact label={t(`flags.${p.flag}`)} value={p.fills} text={t("anom.lines.meter", { fills: p.fills, since: day(p.since) })} />
        <Fact label={t("anom.facts.readings")} value={(ev.readings || []).slice(-4).map((r) => n(r, 1)).join(" · ") || "—"} />
        {ev.telematics_hours !== null && ev.telematics_hours !== undefined ? (
          <Fact
            label={t("anom.facts.telematics")}
            value={`${n(ev.telematics_hours, 0)} ${t("units.h")}`}
            text={ev.meter_hours !== undefined ? t("anom.facts.telematicsText", { meter: n(ev.meter_hours, 0), pct: `${ev.diff_pct > 0 ? "+" : ""}${n(ev.diff_pct, 0)}` }) : null}
          />
        ) : null}
      </div>
    );
  }

  if (a.kind === "delivery_difference") {
    return (
      <div style={facts}>
        <Fact label={t("anom.facts.invoiced")} value={`${n(ev.invoiced, 0)} ${t("units.l")}`} text={ev.reference || null} />
        <Fact label={t("anom.facts.received")} value={`${n(ev.received, 0)} ${t("units.l")}`} />
        <Fact label={t("anom.facts.variance")} value={`${signedPct(ev.difference, n, 0)} ${t("units.l")}`} text={`${signedPct(ev.difference_pct, n)}% · ±${n(ev.tolerance_pct, 2)}%`} />
        <Fact label={t("anom.facts.temperature")} value={ev.temperature !== null && ev.temperature !== undefined ? `${n(ev.temperature, 1)} °C` : t("anom.facts.notRecorded")} />
      </div>
    );
  }

  if (a.kind === "late_entry") {
    return (
      <div style={facts}>
        <Fact label={t("anom.facts.count")} value={ev.count} text={ev.max_hours_late ? t("anom.lines.late", { hours: n(ev.max_hours_late, 0) }) : null} />
      </div>
    );
  }

  if (a.kind === "missing_dip") {
    return (
      <div style={facts}>
        <Fact label={t("anom.facts.days")} value={ev.days} text={t("anom.lines.missing_dip", { since: day(ev.since) })} />
        <Fact label={t("anom.facts.movements")} value={ev.movements} />
      </div>
    );
  }
  return null;
}

function Records({ records, t, n, dateTime }) {
  return (
    <div className="fuel-table-wrap">
      <table className="fuel-table" style={{ minWidth: 640 }}>
        <tbody>
          {records.map((r) => (
            <tr key={`${r.type}:${r.id}`}>
              <td style={{ whiteSpace: "nowrap" }}>{dateTime(r.at)}</td>
              <td>{r.type === "dip" ? t("phone.dip") : t(`txTypes.${r.txn_type}`)}</td>
              <td><strong>{r.code || r.supplier || r.tank_code}</strong>{r.dest_tank_code ? ` → ${r.dest_tank_code}` : ""}</td>
              <td className="is-num">{n(r.litres, 0)} {t("units.l")}</td>
              <td className="is-num">{r.type === "dip" ? (r.dip_cm !== null ? `${n(r.dip_cm, 1)} ${t("units.cm")}` : "—") : r.meter !== null ? n(r.meter, 1) : "—"}</td>
              <td>{r.type === "dip" ? r.measured_by_name || "—" : r.attendant_name || "—"}</td>
              <td>{r.status ? t(`status.${r.status}`) : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Detail({ a, t, raw, n, day, dateTime, onChanged, canRestrict, initialClose }) {
  const navigate = useNavigate();
  const [showRecords, setShowRecords] = useState(false);
  const [closing, setClosing] = useState(a.status === "closed" ? null : initialClose);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const p = a.params || {};
  const ev = a.evidence || {};
  const stepParams = { tank: p.tank || a.subject_code, code: p.code || a.subject_code, fills: ev.fills ?? "" };

  const ruleText = {
    lph_alert: t("anom.rules.lph_alert", { pct: n(p.alert_pct, 0), days: p.alert_days }),
    stock_tolerance: t("anom.rules.stock_tolerance", { tol: n(p.tolerance, 2) }),
  }[a.rule] || t(`anom.rules.${a.rule}`);

  const investigate = async () => {
    setBusy(true);
    setError(null);
    try {
      onChanged(await investigateAnomaly(a.id));
    } catch (err) {
      setError(err?.userMessage || "");
    } finally {
      setBusy(false);
    }
  };

  const closed = a.status === "closed";

  return (
    <div className="fuel-card" style={{ gap: 14, minWidth: 0 }}>
      <div className="fuel-header__row" style={{ gap: 8 }}>
        <span className={`fuel-pill ${SEVERITY_PILL[a.severity]}`}>{t(`anom.severity.${a.severity}`)}</span>
        <span className={`fuel-pill ${STATUS_PILL[a.status]}`}>{t(`anom.statuses.${a.status}`)}</span>
        {a.visibility === "restricted" ? <span className="fuel-pill is-gray">{t("anom.restricted")}</span> : null}
      </div>
      <h2 className="fuel-section-title" style={{ margin: 0, fontSize: 20 }}>{anomalyTitle(a, t, n, day)}</h2>
      <div className="fuel-note" style={{ margin: 0 }}>{t("anom.detected", { at: dateTime(a.detected_at), rule: ruleText })}</div>

      {a.est_litres ? (
        <div className="fuel-alert is-orange" style={{ flexDirection: "column", alignItems: "flex-start", gap: 2 }}>
          <span className="fuel-card-label" style={{ color: "#9a3412" }}>{t("anom.estimate")}</span>
          <strong style={{ fontSize: 22 }}>{t("anom.estimateLitres", { litres: n(a.est_litres, 0) })}</strong>
          <span>{a.est_cost ? t("anom.estimateCost", { cost: money(a.est_cost, t, n) }) : ""} {t("anom.estimateNote")}</span>
        </div>
      ) : null}

      <section className="fuel-stack" style={{ gap: 10 }}>
        <h3 className="fuel-section-title" style={{ margin: 0, fontSize: 15 }}>{t("anom.dataTitle")}</h3>
        <Evidence a={a} t={t} n={n} day={day} />
        {a.records.length ? (
          <button type="button" className="fuel-btn is-small" onClick={() => setShowRecords(!showRecords)} aria-expanded={showRecords} style={{ alignSelf: "flex-start" }}>
            {t("anom.viewRecords", { n: a.records.length })}
          </button>
        ) : a.kind === "missing_dip" ? (
          <Link to="/app/fuel/tanks" style={{ fontWeight: 800, fontSize: 13 }}>{t("anom.openTanks")}</Link>
        ) : null}
        {showRecords ? <Records records={a.records} t={t} n={n} dateTime={dateTime} /> : null}
      </section>

      <section className="fuel-stack" style={{ gap: 8 }}>
        <h3 className="fuel-section-title" style={{ margin: 0, fontSize: 15 }}>{t("anom.causesTitle")}</h3>
        {a.explanation.causes.map((cause) => {
          const [title, text] = raw(`anom.causes.${cause.code}`) || [cause.code, ""];
          return (
            <div key={cause.code} className="fuel-cause">
              <div className="fuel-header__row" style={{ justifyContent: "space-between", gap: 8 }}>
                <strong style={{ fontSize: 14 }}>{fmt(title, stepParams)}</strong>
                <span className={`fuel-pill ${LIKELY_PILL[cause.likelihood]}`}>{t(`anom.likelihood.${cause.likelihood}`)}</span>
              </div>
              {text ? <span style={{ fontSize: 13, color: "#334155" }}>{fmt(text, stepParams)}</span> : null}
              <span style={{ fontSize: 12, color: "#475569" }}><strong>{t("anom.confirmLabel")}</strong> {t(`anom.confirm.${cause.confirm}`)}</span>
            </div>
          );
        })}
      </section>

      <section className="fuel-stack" style={{ gap: 6 }}>
        <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("anom.stepsTitle")}</div>
        <ol style={{ margin: 0, paddingLeft: 20, fontSize: 14, lineHeight: 1.7 }}>
          {a.explanation.steps.map((step) => <li key={step}>{t(`anom.steps.${step}`, stepParams)}</li>)}
        </ol>
      </section>

      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}

      {closed ? (
        <div className="fuel-alert is-green" style={{ flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
          <strong>
            {a.close_kind === "resolved"
              ? t("anom.resolvedBy", { at: dateTime(a.closed_at) })
              : t("anom.closedBy", { name: a.closed_by_name || "—", at: dateTime(a.closed_at) })}
          </strong>
          {a.close_reason ? <span>{t(`anom.reasons.${a.close_reason}`)}</span> : null}
          {a.close_note ? <span style={{ whiteSpace: "pre-wrap" }}>{a.close_note}</span> : null}
          {a.evidence_refs?.length ? <span className="fuel-note" style={{ margin: 0 }}>{t("anom.close.evidence")}: {a.evidence_refs.length}</span> : null}
        </div>
      ) : (
        <div className="fuel-header__row" style={{ gap: 8, flexWrap: "wrap" }}>
          {a.status === "open" ? (
            <button type="button" className="fuel-btn" onClick={investigate} disabled={busy}>{t("anom.startInvestigation")}</button>
          ) : null}
          <button
            type="button"
            className="fuel-btn"
            title={t("anomP4.createTitle")}
            onClick={() => {
              const first = a.explanation.steps[0];
              const title = first ? t(`anom.steps.${first}`, stepParams) : anomalyTitle(a, t, n, day);
              navigate(`/app/fuel/actions?anomaly=${a.id}&title=${encodeURIComponent(title)}`);
            }}
          >
            {t("anom.createAction")}
          </button>
          <button type="button" className="fuel-btn is-primary" onClick={() => setClosing("explained")}>{t("anom.closeExplained")}</button>
          <button type="button" className="fuel-btn" onClick={() => setClosing("dismissed")}>{t("anom.dismiss")}</button>
        </div>
      )}

      {a.actions?.length ? (
        <section className="fuel-stack" style={{ gap: 6 }}>
          <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("anomP4.actionsTitle")}</div>
          {a.actions.map((action) => (
            <Link key={action.id} to={`/app/fuel/actions?id=${action.id}`} className="fuel-anomaly" style={{ textDecoration: "none" }}>
              <span className="fuel-anomaly__title">{action.title}</span>
              <span className="fuel-anomaly__line">
                {t(`act.columns.${action.status}`)}
                {action.owner_name ? ` · ${action.owner_name}` : ""}
                {action.due_date ? ` · ${day(action.due_date)}` : ""}
              </span>
            </Link>
          ))}
        </section>
      ) : null}

      {a.history?.length ? (
        <details>
          <summary style={{ cursor: "pointer", fontWeight: 800, fontSize: 13 }}>{t("anom.historyTitle")}</summary>
          <ul className="fuel-history" style={{ marginTop: 8 }}>
            {a.history.map((entry, index) => (
              <li key={`${entry.event}-${index}`}>
                <strong>{t(`anom.history.${entry.event}`)}</strong>
                <span className="fuel-row-sub">{dateTime(entry.at)}{entry.by ? ` · ${entry.by}` : ""}{entry.reason ? ` · ${t(`anom.reasons.${entry.reason}`)}` : ""}</span>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <p className="fuel-note" style={{ margin: 0 }}>{t("anom.footer")}</p>

      <AnomalyCloseDialog
        anomaly={closing ? a : null}
        kind={closing}
        canRestrict={canRestrict}
        onCancel={() => setClosing(null)}
        onClosed={(updated) => {
          setClosing(null);
          onChanged(updated);
        }}
      />
    </div>
  );
}

function FuelAnomalies() {
  const { t, raw, n, day, dateTime, errorText } = useFuelText();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState("active");
  const [group, setGroup] = useState("all");
  const [list, setList] = useState({ data: null, error: null });
  const [detail, setDetail] = useState({ id: null, data: null, error: null });
  const [reload, setReload] = useState(0);

  const selectedParam = Number(params.get("id")) || null;

  useEffect(() => {
    let active = true;
    listAnomalies()
      .then((data) => active && setList({ data, error: null }))
      .catch((error) => active && setList({ data: null, error }));
    return () => {
      active = false;
    };
  }, [reload]);

  const items = useMemo(() => list.data?.items || [], [list.data]);
  const visible = items.filter((a) => (group === "all" || KIND_GROUP[a.kind] === group));
  const activeItems = visible.filter((a) => (status === "active" ? a.status !== "closed" : a.status === status));
  const recentlyClosed = visible.filter((a) => a.status === "closed").slice(0, 5);
  const counts = list.data?.counts;

  const selectedId = selectedParam ?? activeItems[0]?.id ?? null;

  useEffect(() => {
    if (!selectedId) return undefined;
    let active = true;
    getAnomaly(selectedId)
      .then((data) => active && setDetail({ id: selectedId, data, error: null }))
      .catch((error) => active && setDetail({ id: selectedId, data: null, error }));
    return () => {
      active = false;
    };
  }, [selectedId, reload]);

  const select = useCallback((id) => {
    const next = new URLSearchParams(params);
    next.set("id", String(id));
    next.delete("close");
    setParams(next, { replace: true });
  }, [params, setParams]);

  const current = detail.id === selectedId ? detail : { data: null, error: null };

  const card = (a) => (
    <button key={a.id} type="button" className="fuel-anomaly" aria-current={a.id === selectedId} onClick={() => select(a.id)}>
      <span className="fuel-header__row" style={{ gap: 8, justifyContent: "space-between" }}>
        <span className="fuel-anomaly__kind">{t(`anom.kinds.${a.kind}`)}</span>
        {a.status === "closed"
          ? <span className="fuel-pill is-gray">{a.close_reason ? t(`anom.reasons.${a.close_reason}`) : t("anom.statuses.closed")}</span>
          : <span className={`fuel-pill ${SEVERITY_PILL[a.severity]}`}>{t(`anom.severity.${a.severity}`)}</span>}
      </span>
      <span className="fuel-anomaly__title">{anomalyTitle(a, t, n, day)}</span>
      {anomalyLine(a, t, n, day) ? <span className="fuel-anomaly__line">{anomalyLine(a, t, n, day)}</span> : null}
    </button>
  );

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("anom.title")}</h1>
          <p className="fuel-subtitle">{t("anom.subtitle")}</p>
        </div>
      </header>

      <section className="fuel-card" style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "flex-end", gap: 16 }}>
        <div className="fuel-stack" style={{ gap: 6 }}>
          <span className="fuel-card-label">{t("anom.status")}</span>
          <div className="fuel-chips">
            {["active", "investigating", "closed"].map((s) => (
              <button key={s} type="button" className="fuel-chip" aria-pressed={status === s} onClick={() => setStatus(s)}>
                {s === "active" ? t("anom.openCount", { n: counts?.total ?? 0 }) : t(`anom.statuses.${s}`)}
              </button>
            ))}
          </div>
        </div>
        <label className="fuel-field" style={{ maxWidth: 240 }}>{t("anom.type")}
          <select className="fuel-select" value={group} onChange={(e) => setGroup(e.target.value)}>
            {GROUPS.map((g) => <option key={g} value={g}>{t(`anom.groups.${g}`)}</option>)}
          </select>
        </label>
      </section>

      {list.error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(list.error)}</span></div> : null}
      {!list.data && !list.error ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}

      {list.data ? (
        <section className="fuel-split is-list">
          <div className="fuel-stack" style={{ gap: 10 }}>
            {counts ? <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("anom.summary", { n: counts.total, h: counts.high })}</div> : null}
            {activeItems.length === 0 ? <div className="fuel-empty">{status === "closed" ? t("anom.noneClosed") : t("anom.none")}</div> : activeItems.map(card)}
            {status !== "closed" && recentlyClosed.length ? (
              <>
                <div className="fuel-card-label" style={{ letterSpacing: "0.06em", marginTop: 8 }}>{t("anom.recentlyClosed")}</div>
                {recentlyClosed.map(card)}
              </>
            ) : null}
          </div>
          <div style={{ minWidth: 0 }}>
            {!selectedId ? <div className="fuel-empty">{t("anom.select")}</div> : null}
            {current.error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(current.error)}</span></div> : null}
            {selectedId && !current.data && !current.error ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}
            {current.data ? (
              <Detail
                key={current.data.id}
                a={current.data}
                t={t}
                raw={raw}
                n={n}
                day={day}
                dateTime={dateTime}
                canRestrict={current.data.can_restrict}
                initialClose={["explained", "dismissed"].includes(params.get("close")) ? params.get("close") : null}
                onChanged={() => setReload((r) => r + 1)}
              />
            ) : null}
          </div>
        </section>
      ) : null}
    </div>
  );
}

export default FuelAnomalies;
