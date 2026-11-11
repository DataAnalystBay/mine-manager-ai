import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Dialog, DialogContent, DialogTitle } from "@mui/material";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";

import {
  createTransfer,
  getStockSummary,
  investigateAnomaly,
  listAnomalies,
  getTankReconciliationHistory,
  listDeliveries,
  listTanks,
} from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { canCorrectFuel, canRecordFuel } from "../../utils/fuelRoles";
import DeliveryForm from "./DeliveryForm";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 03 — Tanks & reconciliation.
 * Dip-to-dip: expected = opening + receipts − dispensed − transfers out + in;
 * variance = measured − expected; tolerance is % of expected stock (D1).
 */

function signed(n, value, digits = 1) {
  if (value === null || value === undefined) return "—";
  return `${value > 0 ? "+" : ""}${n(value, digits)}`;
}

function TransferForm({ tanks, onSaved, onCancel }) {
  const { t, errorText } = useFuelText();
  const [form, setForm] = useState(() => ({
    from: tanks[0] ? String(tanks[0].id) : "",
    to: tanks[1] ? String(tanks[1].id) : "",
    litres: "",
    note: "",
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await createTransfer({
        from_tank_id: Number(form.from),
        to_tank_id: Number(form.to),
        litres: Number(form.litres),
        note: form.note || null,
        source: "web",
      });
      onSaved();
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  };

  return (
    <form className="fuel-stack" onSubmit={save}>
      <div className="fuel-form-grid">
        <label className="fuel-field">{t("transfer.from")}
          <select className="fuel-select" value={form.from} onChange={set("from")}>
            {tanks.map((tank) => <option key={tank.id} value={tank.id}>{tank.code}</option>)}
          </select>
        </label>
        <label className="fuel-field">{t("transfer.to")}
          <select className="fuel-select" value={form.to} onChange={set("to")}>
            {tanks.map((tank) => <option key={tank.id} value={tank.id}>{tank.code}</option>)}
          </select>
        </label>
        <label className="fuel-field">{t("transfer.litres")}
          <input className="fuel-input" required type="number" min="0.1" step="0.1" value={form.litres} onChange={set("litres")} />
        </label>
      </div>
      <label className="fuel-field">{t("fill.note")}
        <textarea className="fuel-textarea" value={form.note} onChange={set("note")} />
      </label>
      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}
      <div style={{ display: "flex", gap: 10 }}>
        <button type="button" className="fuel-btn" onClick={onCancel}>{t("common.cancel")}</button>
        <button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("transfer.save")}</button>
      </div>
    </form>
  );
}

function TrendChart({ history, tolerance, t, n, day }) {
  const points = [...history].reverse();
  const width = 560;
  const height = 180;
  const top = 20;
  const bottom = 140;
  const values = points.filter((p) => !p.missing && p.variance_pct !== null).map((p) => Math.abs(p.variance_pct));
  const limit = Math.max(tolerance * 2, ...values, 0.5);
  const y = (pct) => top + ((limit - pct) / (2 * limit)) * (bottom - top);
  const step = (width - 60) / Math.max(points.length - 1, 1);
  const x = (index) => 40 + index * step;

  const label = points
    .map((p) => `${day(p.date)}: ${p.missing ? (p.first_dip ? t("tanks.firstDip") : t("tanks.missingDay")) : `${signed(n, p.variance_pct, 2)}%`}`)
    .join(", ");

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", height: "auto", display: "block" }} role="img" aria-label={label}>
      <rect x="30" y={y(tolerance)} width={width - 40} height={y(-tolerance) - y(tolerance)} fill="#dbeafe" opacity="0.6" />
      <line x1="30" x2={width - 10} y1={y(0)} y2={y(0)} stroke="#94a3b8" strokeDasharray="4 4" />
      <text x="26" y={y(tolerance) + 4} textAnchor="end" fontSize="10" fill="#475569" fontFamily="Inter, sans-serif">+{n(tolerance, 2)}%</text>
      <text x="26" y={y(-tolerance) + 4} textAnchor="end" fontSize="10" fill="#475569" fontFamily="Inter, sans-serif">−{n(tolerance, 2)}%</text>
      {points.map((p, index) => {
        if (p.missing || p.variance_pct === null) {
          return <circle key={p.date} cx={x(index)} cy={y(0)} r="4" fill="none" stroke="#94a3b8" strokeDasharray="2 2" />;
        }
        const outside = Math.abs(p.variance_pct) > tolerance;
        return (
          <g key={p.date}>
            <line x1={x(index)} x2={x(index)} y1={y(0)} y2={y(p.variance_pct)} stroke={outside ? "#ea580c" : "#2563eb"} strokeWidth="3" />
            <circle cx={x(index)} cy={y(p.variance_pct)} r="5" fill={outside ? "#ea580c" : "#2563eb"} />
          </g>
        );
      })}
      {points.length ? (
        <>
          <text x={x(0)} y="165" fontSize="11" fill="#475569" fontFamily="Inter, sans-serif" textAnchor="middle">{day(points[0].date)}</text>
          <text x={x(points.length - 1)} y="165" fontSize="11" fill="#475569" fontFamily="Inter, sans-serif" textAnchor="middle">{day(points[points.length - 1].date)}</text>
        </>
      ) : null}
    </svg>
  );
}

function TankCard({ tank, selected, onSelect, t, n, dateTime }) {
  const period = tank.latest_period;
  const status = !tank.measured_at ? "noDips" : !period ? "noPeriod" : period.within_tolerance ? "within" : "outside";
  const pill = { within: "is-green", outside: "is-orange", noPeriod: "is-gray", noDips: "is-gray" }[status];
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`fuel-card${status === "outside" ? " is-warning" : ""}`}
      style={{
        flexDirection: "row",
        gap: 16,
        textAlign: "left",
        cursor: "pointer",
        font: "inherit",
        color: "inherit",
        outline: selected ? "3px solid #2563eb" : "none",
        outlineOffset: 2,
      }}
    >
      <span aria-hidden="true" style={{ width: 46, height: 140, borderRadius: 12, background: "#eef2f7", border: "1px solid #cbd5e1", display: "flex", flexDirection: "column", justifyContent: "flex-end", overflow: "hidden", flexShrink: 0 }}>
        <span style={{ height: `${Math.min(100, tank.fill_pct || 0)}%`, background: "#2563eb" }} />
      </span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 6 }}>
        <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
          <span>
            <strong style={{ display: "block", fontSize: 16 }}>{tank.code}</strong>
            <span className="fuel-note">{t(`tankKinds.${tank.kind}`)} · {n(tank.capacity_l, 0)} {t("units.l")}</span>
          </span>
          <span className={`fuel-pill ${pill}`} style={{ alignSelf: "flex-start" }}>{t(`tanks.${status}`)}</span>
        </span>
        <span style={{ fontSize: 26, fontWeight: 900, letterSpacing: "-0.03em" }}>
          {tank.measured_litres !== null ? `${n(tank.measured_litres, 0)} ${t("units.l")}` : "—"}{" "}
          {tank.fill_pct !== null ? <span style={{ fontSize: 13, fontWeight: 700, color: "#475569" }}>{n(tank.fill_pct, 0)}%</span> : null}
        </span>
        {tank.measured_at ? (
          <span style={{ fontSize: 12, color: "#334155" }}>
            {t("tanks.measuredLine", { at: dateTime(tank.measured_at), book: n(tank.book_litres, 0) })}
          </span>
        ) : null}
        {period ? (
          <span style={{ fontSize: 12, fontWeight: 800, color: period.within_tolerance ? "#166534" : "#9a3412" }}>
            {t("tanks.varianceLine", { variance: signed(n, period.variance, 0), pct: signed(n, period.variance_pct, 2) })}
          </span>
        ) : null}
      </span>
    </button>
  );
}

/* Board 03 → 05/11: the stock-variance case behind an outside-tolerance day. */
function TankCaseActions({ tankId, date, t }) {
  const navigate = useNavigate();
  const [state, setState] = useState({ key: null, item: null });
  const key = `${tankId}:${date}`;

  useEffect(() => {
    let active = true;
    listAnomalies({ kind: "stock_variance", subject_id: tankId })
      .then((data) => {
        const item = (data.items || []).find((a) => a.params?.date === date) || null;
        if (active) setState({ key, item });
      })
      .catch(() => active && setState({ key, item: null }));
    return () => {
      active = false;
    };
  }, [key, tankId, date]);

  const item = state.key === key ? state.item : null;
  if (!item) return null;
  if (item.status === "closed") {
    return (
      <div className="fuel-header__row">
        <span className="fuel-pill is-green">{t(`anom.reasons.${item.close_reason}`)}</span>
        <Link to={`/app/fuel/anomalies?id=${item.id}`} style={{ fontWeight: 800, fontSize: 13 }}>{t("anom.statuses.closed")}</Link>
      </div>
    );
  }

  const investigate = async () => {
    try {
      if (item.status === "open") await investigateAnomaly(item.id);
    } finally {
      navigate(`/app/fuel/anomalies?id=${item.id}`);
    }
  };

  return (
    <div className="fuel-header__row">
      <button type="button" className="fuel-btn" onClick={investigate}>{t("tanks.openInvestigation")}</button>
      <Link className="fuel-btn" to={`/app/fuel/anomalies?id=${item.id}&close=explained`}>{t("anom.closeExplained")}</Link>
    </div>
  );
}

function FuelTanks() {
  const { t, raw, n, day, dateTime, errorText } = useFuelText();
  const { user } = useAuth();
  const canRecord = canRecordFuel(user?.role);
  const canInvestigate = canCorrectFuel(user?.role);

  const [summary, setSummary] = useState(null);
  const [tanks, setTanks] = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [history, setHistory] = useState(null);
  const [error, setError] = useState(null);
  const [dialog, setDialog] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(() => {
    Promise.all([getStockSummary(), listTanks({ active_only: true }), listDeliveries(20)])
      .then(([stock, tankRows, deliveryRows]) => {
        setSummary(stock);
        setTanks(tankRows);
        setDeliveries(deliveryRows);
        setError(null);
      })
      .catch(setError);
  }, []);

  useEffect(() => { load(); }, [load]);

  const defaultId = useMemo(() => {
    if (!summary?.tanks?.length) return null;
    // Open on the tank that most needs a look: outside tolerance, then
    // one with a reconciled period, then one with any dip.
    const outside = summary.tanks.find((tank) => tank.latest_period && !tank.latest_period.within_tolerance);
    const reconciled = summary.tanks.find((tank) => tank.latest_period);
    const measured = summary.tanks.find((tank) => tank.measured_at);
    return (outside || reconciled || measured || summary.tanks[0]).tank_id;
  }, [summary]);
  const activeId = selectedId ?? defaultId;
  const activeTank = summary?.tanks?.find((tank) => tank.tank_id === activeId) || null;

  useEffect(() => {
    if (!activeId) return undefined;
    let active = true;
    getTankReconciliationHistory(activeId, 14)
      .then((rows) => active && setHistory({ tankId: activeId, rows }))
      .catch(() => active && setHistory({ tankId: activeId, rows: [] }));
    return () => {
      active = false;
    };
  }, [activeId, summary]);

  const rows = history && history.tankId === activeId ? history.rows : null;
  const latest = rows?.find((row) => !row.missing) || null;
  const tolerance = summary?.tolerance_pct ?? 0.5;

  const saved = (text) => {
    setDialog(null);
    setMessage(text);
    load();
  };

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("tanks.title")}</h1>
          <p className="fuel-subtitle">{t("tanks.subtitle")}</p>
        </div>
        {canRecord ? (
          <div className="fuel-header__actions">
            <button type="button" className="fuel-btn" onClick={() => setDialog("delivery")} disabled={!tanks.length}>{t("tanks.addDelivery")}</button>
            <button type="button" className="fuel-btn" onClick={() => setDialog("transfer")} disabled={tanks.length < 2}>{t("tanks.transfer")}</button>
            <Link className="fuel-btn is-primary" to="/app/fuel/phone/dip">{t("tanks.recordDip")}</Link>
          </div>
        ) : null}
      </header>

      {message ? <div role="status" className="fuel-alert is-green"><span>{message}</span></div> : null}
      {error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div> : null}
      {!summary && !error ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}

      {summary ? (
        <section className="fuel-card" style={{ flexDirection: "row", flexWrap: "wrap", gap: 28, alignItems: "center" }}>
          <div>
            <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("tanks.siteStock")}</div>
            <div style={{ fontSize: 28, fontWeight: 900 }}>{summary.measured_litres !== null ? `${n(summary.measured_litres, 0)} ${t("units.l")}` : "—"}</div>
          </div>
          <div>
            <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("tanks.daysCover")}</div>
            <div style={{ fontSize: 28, fontWeight: 900 }}>
              {summary.days_of_cover !== null ? n(summary.days_of_cover, 1) : "—"}{" "}
              {summary.daily_avg_dispensed ? <span style={{ fontSize: 14, fontWeight: 700, color: "#475569" }}>{t("tanks.atRate", { rate: n(summary.daily_avg_dispensed, 0) })}</span> : null}
            </div>
          </div>
          <div>
            <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("tanks.lastDelivery")}</div>
            <div style={{ fontSize: 18, fontWeight: 900 }}>
              {summary.last_delivery ? `${day(summary.last_delivery.at.slice(0, 10))} · ${n(summary.last_delivery.litres, 0)} ${t("units.l")}` : t("tanks.none")}
            </div>
          </div>
          <div>
            <div className="fuel-card-label" style={{ letterSpacing: "0.06em" }}>{t("tanks.todayChecks")}</div>
            <div style={{ fontSize: 18, fontWeight: 900 }}>
              {summary.tanks_checked_today ? t("tanks.checksOf", { within: summary.tanks_within_today, checked: summary.tanks_checked_today }) : t("tanks.noChecksToday")}
            </div>
          </div>
        </section>
      ) : null}

      <section className="fuel-alert is-blue" style={{ alignItems: "center", flexWrap: "wrap" }}>
        <InfoOutlinedIcon fontSize="small" aria-hidden="true" />
        <span style={{ flex: 1, minWidth: 240 }}><strong style={{ display: "inline", fontSize: 13 }}>{t("tanks.gaugeTitle")}</strong> {t("tanks.gaugeText")}</span>
        <Link to="/app/fuel/setup" style={{ fontWeight: 800 }}>{t("tanks.seeSources")}</Link>
      </section>

      {summary && summary.tanks.length === 0 ? <div className="fuel-empty">{t("tanks.noTanks")}</div> : null}

      {summary && summary.tanks.length > 0 ? (
        <section className="fuel-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
          {summary.tanks.map((tank) => (
            <TankCard key={tank.tank_id} tank={tank} selected={tank.tank_id === activeId} onSelect={() => setSelectedId(tank.tank_id)} t={t} n={n} dateTime={dateTime} />
          ))}
        </section>
      ) : null}

      {activeTank && rows ? (
        <section className="fuel-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))" }}>
          <div className="fuel-card">
            <h2 className="fuel-section-title">
              {t("tanks.dailyTitle", { tank: activeTank.code, date: latest ? day(latest.date) : "—" })}
            </h2>
            {latest ? (
              <>
                <div style={{ overflowX: "auto" }}>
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
                        <td className="is-num">{n(latest.opening, 0)}</td>
                        <td className="is-num">+{n(latest.receipts, 0)}</td>
                        <td className="is-num">−{n(latest.fills, 0)}</td>
                        <td className="is-num">−{n(latest.transfers_out, 0)}</td>
                        <td className="is-num">+{n(latest.transfers_in, 0)}</td>
                        <td className="is-num"><strong>{n(latest.expected, 0)}</strong></td>
                        <td className="is-num"><strong>{n(latest.measured, 0)}</strong></td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div className={`fuel-alert ${latest.within_tolerance ? "is-green" : "is-orange"}`}>
                  <span>
                    <strong>{t("tanks.cols.variance")}: {signed(n, latest.variance, 0)} {t("units.l")} · {signed(n, latest.variance_pct, 2)}%</strong>
                    {t("tanks.tolerance", { tol: n(tolerance, 2) })}
                  </span>
                </div>
                {latest.measured_by_name ? (
                  <div className="fuel-note">{t("tanks.measuredBy", { by: latest.measured_by_name, version: latest.calibration_version ?? "—" })}</div>
                ) : null}
                {!latest.within_tolerance ? (
                  <div className="fuel-stack" style={{ gap: 8 }}>
                    <div style={{ fontSize: 13, fontWeight: 850 }}>{t("tanks.checkTitle")}</div>
                    <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13, lineHeight: 1.6, color: "#334155" }}>
                      {(raw("tanks.checks") || []).map((item) => <li key={item}>{item}</li>)}
                    </ul>
                    {canInvestigate ? <TankCaseActions tankId={activeId} date={latest.date} t={t} /> : null}
                  </div>
                ) : null}
              </>
            ) : (
              <div className="fuel-empty">{t("tanks.noPeriod")}</div>
            )}
          </div>

          <div className="fuel-card">
            <h2 className="fuel-section-title">{t("tanks.trendTitle", { tank: activeTank.code })}</h2>
            <TrendChart history={rows.slice(0, 7)} tolerance={tolerance} t={t} n={n} day={day} />
            <div className="fuel-note">{t("tanks.trendNote", { tol: n(tolerance, 2) })}</div>
          </div>
        </section>
      ) : null}

      {activeTank && rows ? (
        <section className="fuel-stack">
          <h2 className="fuel-section-title">{t("tanks.historyTitle", { tank: activeTank.code })}</h2>
          <div className="fuel-table-wrap">
            <table className="fuel-table" style={{ minWidth: 640 }}>
              <thead>
                <tr>
                  <th>{t("tanks.cols.day")}</th>
                  <th className="is-num">{t("tanks.cols.opening")}</th>
                  <th className="is-num">{t("tanks.cols.expected")}</th>
                  <th className="is-num">{t("tanks.cols.measured")}</th>
                  <th className="is-num">{t("tanks.cols.variance")}</th>
                  <th>{t("tanks.cols.status")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.date}>
                    <td>{day(row.date)}</td>
                    {row.missing ? (
                      <td colSpan={5} style={{ color: "#475569" }}>{row.first_dip ? t("tanks.firstDip") : t("tanks.missingDay")}</td>
                    ) : (
                      <>
                        <td className="is-num">{n(row.opening, 0)}</td>
                        <td className="is-num">{n(row.expected, 0)}</td>
                        <td className="is-num">{n(row.measured, 0)}</td>
                        <td className="is-num">{signed(n, row.variance, 0)} ({signed(n, row.variance_pct, 2)}%)</td>
                        <td><span className={`fuel-pill ${row.within_tolerance ? "is-green" : "is-orange"}`}>{row.within_tolerance ? t("tanks.within") : t("tanks.outside")}</span></td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <section className="fuel-stack">
        <h2 className="fuel-section-title">{t("tanks.deliveriesTitle")}</h2>
        <p className="fuel-note" style={{ margin: 0 }}>{t("tanks.deliveriesNote")}</p>
        {deliveries.length === 0 ? <div className="fuel-empty">{t("tanks.noDeliveries")}</div> : (
          <div className="fuel-table-wrap">
            <table className="fuel-table" style={{ minWidth: 760 }}>
              <thead>
                <tr>
                  <th>{t("tanks.deliveryCols.date")}</th>
                  <th>{t("tanks.deliveryCols.supplier")}</th>
                  <th>{t("tanks.deliveryCols.reference")}</th>
                  <th>{t("tanks.deliveryCols.tank")}</th>
                  <th className="is-num">{t("tanks.deliveryCols.invoiced")}</th>
                  <th className="is-num">{t("tanks.deliveryCols.received")}</th>
                  <th className="is-num">{t("tanks.deliveryCols.difference")}</th>
                  <th>{t("tanks.deliveryCols.status")}</th>
                </tr>
              </thead>
              <tbody>
                {deliveries.map((row) => (
                  <tr key={row.id}>
                    <td>{dateTime(row.occurred_at)}</td>
                    <td>{row.supplier || "—"}</td>
                    <td>{row.reference || "—"}</td>
                    <td>{row.tank_code}</td>
                    <td className="is-num">{n(row.invoiced_l, 0)}</td>
                    <td className="is-num">{n(row.litres, 0)}</td>
                    <td className="is-num">{signed(n, row.difference, 0)} ({signed(n, row.difference_pct, 2)}%)</td>
                    <td>
                      {row.flags.length
                        ? <span className="fuel-pill is-orange">{t(`flags.${row.flags[0]}`)}</span>
                        : <span className="fuel-pill is-green">{t(`status.${row.status}`)}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <Dialog open={dialog === "delivery"} onClose={() => setDialog(null)} fullWidth maxWidth="sm">
        <DialogTitle sx={{ fontWeight: 900 }}>{t("delivery.title")}</DialogTitle>
        <DialogContent>
          {dialog === "delivery" ? (
            <DeliveryForm
              tanks={tanks}
              initialTankId={activeId}
              variant="desktop"
              source="web"
              onCancel={() => setDialog(null)}
              onSaved={(row) => saved(t("delivery.saved", { litres: n(row.litres, 0) }))}
            />
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={dialog === "transfer"} onClose={() => setDialog(null)} fullWidth maxWidth="sm">
        <DialogTitle sx={{ fontWeight: 900 }}>{t("transfer.title")}</DialogTitle>
        <DialogContent>
          {dialog === "transfer" ? (
            <TransferForm tanks={tanks} onCancel={() => setDialog(null)} onSaved={() => saved(t("transfer.saved"))} />
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default FuelTanks;
