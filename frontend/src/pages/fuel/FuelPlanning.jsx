import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { createPurchaseRequest, getPlanning } from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { canCorrectFuel } from "../../utils/fuelRoles";
import { money } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 09 — Planning & forecast.
 * Every figure is an estimate, and the page says what it was built from.
 */

const EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function Kpi({ label, value, unit, line, tone }) {
  return (
    <div className="fuel-card" style={{ gap: 6 }}>
      <span className="fuel-card-label">{label}</span>
      <span style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
        <span className="fuel-big-number" style={{ color: tone }}>{value}</span>
        {unit ? <span style={{ fontWeight: 800, color: "#475569" }}>{unit}</span> : null}
      </span>
      {line ? <span className="fuel-note" style={{ margin: 0 }}>{line}</span> : null}
    </div>
  );
}

function FuelPlanning() {
  const { t, n, day, localInput, errorText, isMongolian } = useFuelText();
  const { user } = useAuth();
  const canRequest = canCorrectFuel(user?.role);
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [state, setState] = useState({ month: null, data: null, error: null });
  const [whatIf, setWhatIf] = useState({ distance: false, price: false, units: [] });
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getPlanning(month)
      .then((data) => active && setState({ month, data, error: null }))
      .catch((error) => active && setState({ month, data: null, error }));
    return () => {
      active = false;
    };
  }, [month]);

  const data = state.data;
  const [year, number] = month.split("-");
  const monthName = isMongolian ? `${Number(number)}-р сар` : EN_MONTHS[Number(number) - 1];
  const monthLabel = isMongolian ? `${year} оны ${monthName}` : `${monthName} ${year}`;

  if (state.error && state.month === month) {
    return <div className="fuel-page"><div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div></div>;
  }
  if (!data) return <div className="fuel-page"><p role="status" className="fuel-subtitle">{t("common.loading")}</p></div>;

  const r = data.reorder;
  const w = data.what_if;
  const supplier = r.supplier || t("pl.reorder.supplierFallback");
  const series = data.series.map((p) => ({ ...p, label: day(p.date), band: p.low !== undefined ? [p.low, p.high] : undefined }));
  const todayLabel = day(data.today);

  const whatIfLitres = (whatIf.distance ? w.distance_litres_month : 0)
    - whatIf.units.reduce((sum, id) => sum + (w.units.find((u) => u.equipment_id === id)?.litres_month || 0), 0);
  const whatIfCost = (whatIf.price ? w.price_cost_month || 0 : 0) + (data.price_per_l ? whatIfLitres * data.price_per_l : 0);

  const request = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await createPurchaseRequest({
        title: t("pl.reorder.requestTitle", { litres: n(r.order_size_l, 0), supplier, date: day(r.delivery_by) }),
        owner_team: t("pl.reorder.procurement"),
        due_date: r.order_by,
      });
      setMessage({ kind: "ok", text: t("pl.reorder.created") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fuel-page" style={{ opacity: state.month === month ? 1 : 0.6 }}>
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("pl.title")}</h1>
          <p className="fuel-subtitle">{t("pl.subtitle")}</p>
        </div>
        <div className="fuel-header__actions">
          <input className="fuel-input" type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label={t("pl.month")} style={{ maxWidth: 170 }} />
        </div>
      </header>

      <section className="fuel-kpis">
        <Kpi
          label={t("pl.kpi.plan", { month: monthName })}
          value={data.plan_litres ? n(data.plan_litres, 0) : "—"}
          unit={data.plan_litres ? t("units.l") : null}
          line={data.plan_litres && data.price_per_l ? t("pl.kpi.planLine", { cost: money(data.plan_cost, t, n), price: n(data.price_per_l, 0) }) : t("pl.kpi.noPlan")}
        />
        <Kpi
          label={t("pl.kpi.forecast")}
          value={n(data.forecast, 0)}
          unit={t("units.l")}
          tone={data.vs_plan_pct > 0 ? "#9a3412" : undefined}
          line={[
            data.vs_plan_pct !== null
              ? t(data.vs_plan_pct < 0 ? "pl.kpi.below" : "pl.kpi.above", { pct: n(Math.abs(data.vs_plan_pct), 0), cost: money(data.forecast_cost, t, n) })
              : null,
            data.remaining_days ? t("pl.kpi.range", { low: n(data.forecast_low, 0), high: n(data.forecast_high, 0) }) : null,
          ].filter(Boolean).join(" · ")}
        />
        <Kpi
          label={t("pl.kpi.stock")}
          value={data.stock.book_litres !== null ? n(data.stock.book_litres, 0) : "—"}
          unit={data.stock.book_litres !== null ? t("units.l") : null}
          line={r.safety_date ? t("pl.kpi.stockLine", { date: day(r.safety_date) }) : data.stock.days_of_cover ? t("pl.kpi.cover", { days: n(data.stock.days_of_cover, 0) }) : t("pl.kpi.noSafety")}
        />
        <Kpi
          label={t("pl.kpi.nextOrder")}
          value={r.order_by ? n(r.order_size_l, 0) : "—"}
          unit={r.order_by ? t("units.l") : null}
          tone={r.urgent ? "#b91c1c" : undefined}
          line={r.order_by ? (r.urgent ? t("pl.kpi.orderToday") : t("pl.kpi.delivery", { date: day(r.delivery_by) })) : t(`pl.reorder.${r.status}`)}
        />
      </section>

      <section className="fuel-split">
        <div className="fuel-card" style={{ minWidth: 0 }}>
          <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("pl.chart.title", { month: monthLabel })}</h2>
          <div style={{ width: "100%", height: 280 }}>
            <ResponsiveContainer>
              <ComposedChart data={series} margin={{ top: 12, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#eef2f7" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                <YAxis tick={{ fontSize: 11 }} width={60} tickFormatter={(v) => n(v / 1000, 0) + (isMongolian ? " мян" : "k")} />
                <Tooltip formatter={(value) => (Array.isArray(value) ? `${n(value[0], 0)}–${n(value[1], 0)} ${t("units.l")}` : `${n(value, 0)} ${t("units.l")}`)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area dataKey="band" name={t("pl.chart.band")} stroke="none" fill="#bfdbfe" fillOpacity={0.6} isAnimationActive={false} />
                <Line dataKey="actual" name={t("pl.chart.actual")} stroke="#1d4ed8" strokeWidth={3} dot={false} isAnimationActive={false} />
                <Line dataKey="forecast" name={t("pl.chart.forecast")} stroke="#1d4ed8" strokeDasharray="6 4" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line dataKey="plan" name={t("pl.chart.plan")} stroke="#ea580c" strokeWidth={2} dot={false} isAnimationActive={false} />
                <ReferenceLine x={todayLabel} stroke="#94a3b8" label={{ value: t("pl.chart.today"), position: "insideTopLeft", fontSize: 11, fill: "#475569" }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <p className="fuel-note" style={{ margin: 0 }}>
            {t(`pl.method.${data.method}`, { n: data.history_days, factor: n(data.haul_scale, 2) })}
          </p>
        </div>

        <div className="fuel-stack" style={{ gap: 14, minWidth: 0 }}>
          <div className={`fuel-card${r.urgent ? " is-warning" : ""}`} style={{ gap: 10 }}>
            <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("pl.reorder.title")}</h2>
            {r.status === "ok" ? (
              <>
                <p style={{ margin: 0, fontSize: 14, lineHeight: 1.6 }}>
                  {t("pl.reorder.text", {
                    daily: n(data.daily_need, 0),
                    safety: n(r.safety_stock_l, 0),
                    date: day(r.safety_date),
                    supplier,
                    lead: r.lead_days,
                    order: n(r.order_size_l, 0),
                    delivery: day(r.delivery_by),
                  })}
                </p>
                {r.urgent ? <div className="fuel-alert is-red"><span>{t("pl.reorder.urgent")}</span></div> : null}
                {canRequest ? (
                  <div className="fuel-header__row">
                    <button type="button" className="fuel-btn is-primary" onClick={request} disabled={busy}>{t("pl.reorder.button")}</button>
                    <Link to="/app/fuel/actions" style={{ fontWeight: 800, fontSize: 13 }}>{t("pl.reorder.openBoard")}</Link>
                  </div>
                ) : null}
              </>
            ) : (
              <>
                <p className="fuel-note" style={{ margin: 0 }}>{t(`pl.reorder.${r.status}`)}</p>
                <Link to="/app/fuel/setup?tab=rules" style={{ fontWeight: 800, fontSize: 13 }}>{t("pl.reorder.settings")}</Link>
              </>
            )}
            {message ? <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}><span>{message.text}</span></div> : null}
          </div>

          <div className="fuel-card is-dashed" style={{ gap: 8 }}>
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("pl.whatIf.title")}</h2>
              <span className="fuel-pill is-gray">{t("pl.whatIf.estimate")}</span>
            </div>
            <label className="fuel-check" style={{ justifyContent: "space-between" }}>
              <span><input type="checkbox" checked={whatIf.distance} onChange={(e) => setWhatIf({ ...whatIf, distance: e.target.checked })} /> {t("pl.whatIf.distance", { pct: w.distance_pct })}</span>
              <strong>{t("pl.whatIf.distanceValue", { litres: n(w.distance_litres_month, 0) })}</strong>
            </label>
            {w.price_cost_month !== null ? (
              <label className="fuel-check" style={{ justifyContent: "space-between" }}>
                <span><input type="checkbox" checked={whatIf.price} onChange={(e) => setWhatIf({ ...whatIf, price: e.target.checked })} /> {t("pl.whatIf.price", { pct: w.price_pct })}</span>
                <strong>{t("pl.whatIf.priceValue", { cost: money(w.price_cost_month, t, n) })}</strong>
              </label>
            ) : null}
            {w.units.length === 0 ? <div className="fuel-note" style={{ margin: 0 }}>{t("pl.whatIf.none")}</div> : w.units.map((unit) => (
              <label key={unit.equipment_id} className="fuel-check" style={{ justifyContent: "space-between" }}>
                <span>
                  <input
                    type="checkbox"
                    checked={whatIf.units.includes(unit.equipment_id)}
                    onChange={(e) => setWhatIf({
                      ...whatIf,
                      units: e.target.checked ? [...whatIf.units, unit.equipment_id] : whatIf.units.filter((id) => id !== unit.equipment_id),
                    })}
                  />{" "}
                  {t("pl.whatIf.unit", { code: unit.code })}
                </span>
                <strong style={{ color: "#166534" }}>{t("pl.whatIf.unitValue", { litres: n(unit.litres_month, 0) })}</strong>
              </label>
            ))}
            {whatIf.distance || whatIf.price || whatIf.units.length ? (
              <div className="fuel-alert is-blue">
                <span>
                  <strong>{whatIfLitres >= 0 ? "+" : "−"}{n(Math.abs(whatIfLitres), 0)} {t("units.l")}</strong>
                  {data.price_per_l ? ` · ${whatIfCost >= 0 ? "+" : "−"}${money(Math.abs(whatIfCost), t, n)}` : ""} / {isMongolian ? "сар" : "month"}
                </span>
              </div>
            ) : null}
          </div>
        </div>
      </section>

      <section className="fuel-stack">
        <h2 className="fuel-section-title">{t("pl.weeks.title")}</h2>
        <div className="fuel-table-wrap">
          <table className="fuel-table" style={{ minWidth: 560 }}>
            <thead>
              <tr>
                <th>{t("pl.weeks.cls")}</th>
                {data.weeks.map((week) => <th key={week.from} className="is-num">{day(week.from)}–{day(week.to)}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.demand.map((row) => (
                <tr key={row.equipment_class}>
                  <td>{t(`classes.${row.equipment_class}`)}</td>
                  {row.weeks.map((value, index) => <td key={index} className="is-num">{n(value, 0)}</td>)}
                </tr>
              ))}
              <tr>
                <td><strong>{t("pl.weeks.total")}</strong></td>
                {data.weeks.map((week, index) => (
                  <td key={week.from} className="is-num"><strong>{n(data.demand.reduce((sum, row) => sum + row.weeks[index], 0), 0)}</strong></td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export default FuelPlanning;
