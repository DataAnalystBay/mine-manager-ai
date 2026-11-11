import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import * as XLSX from "xlsx";

import { getConsumption } from "../../api/fuelApi";
import { signedPct } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 04 — Fuel consumption.
 * Dispensed fuel, measured fill to fill; a unit whose hour meter is
 * not moving shows its reason instead of a number.
 */

const BAND = 0.1;

function Kpi({ label, value, unit, line, tone }) {
  return (
    <div className="fuel-card" style={{ gap: 6 }}>
      <div className="fuel-card-label">{label}</div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
        <span className="fuel-big-number" style={{ color: tone === "muted" ? "#64748b" : undefined, fontSize: tone === "muted" ? 20 : undefined }}>{value}</span>
        {unit ? <span style={{ fontSize: 14, fontWeight: 800, color: "#475569" }}>{unit}</span> : null}
      </div>
      {line ? <div className="fuel-note" style={{ margin: 0 }}>{line}</div> : null}
    </div>
  );
}

function FuelConsumption() {
  const { t, raw, n, day, localInput, errorText } = useFuelText();
  const today = localInput().slice(0, 10);
  const [range, setRange] = useState(() => ({ from: `${today.slice(0, 8)}01`, to: today }));
  const [cls, setCls] = useState("");
  const [metric, setMetric] = useState("lph");
  const [state, setState] = useState({ key: null, data: null, error: null });

  const key = JSON.stringify({ ...range, cls });
  useEffect(() => {
    let active = true;
    getConsumption({ from: range.from, to: range.to, equipmentClass: cls || undefined })
      .then((data) => active && setState({ key, data, error: null }))
      .catch((error) => active && setState({ key, data: null, error }));
    return () => {
      active = false;
    };
  }, [key, range.from, range.to, cls]);

  const current = state.key === key;
  const data = state.data; // the last result stays visible while the next one loads
  const loading = !current;

  const chartClass = useMemo(() => {
    if (!data) return null;
    if (cls) return cls;
    if (data.classes.some((c) => c.equipment_class === "haul_truck")) return "haul_truck";
    return data.classes[0]?.equipment_class || null;
  }, [data, cls]);

  const chartUnits = useMemo(
    () => (data?.units || []).filter((u) => u.equipment_class === chartClass && u.usage_meter !== "km"),
    [data, chartClass]
  );
  // The band shows the baseline the units are actually compared with:
  // the median of their own baselines (admin figures win over the class median).
  const unitBaselines = chartUnits.map((u) => u.baseline).filter((b) => b !== null).sort((a, b) => a - b);
  const classBaseline = unitBaselines.length
    ? unitBaselines[Math.floor((unitBaselines.length - 1) / 2)]
    : data?.baselines?.[chartClass]?.value ?? null;
  const alert = data?.alert_pct ?? 15;
  // The telematics column appears once a connector has sent engine hours.
  const hasTelematics = Boolean(data?.units?.some((u) => u.telematics_hours !== null && u.telematics_hours !== undefined));

  const chartRows = chartUnits
    .filter((u) => (metric === "lpd" ? u.litres_per_day : u.rate) !== null)
    .map((u) => ({
      code: u.code,
      value: metric === "lpd" ? u.litres_per_day : u.rate,
      over: metric !== "lpd" && u.vs_baseline_pct !== null && u.vs_baseline_pct > alert,
    }))
    .sort((a, b) => a.code.localeCompare(b.code));

  const exportExcel = () => {
    const rows = (data?.units || []).map((u) => ({
      [t("cons.cols.unit")]: u.code,
      [t("cons.cols.cls")]: t(`classes.${u.equipment_class}`),
      [t("cons.cols.hours")]: u.hours,
      [t("consP5.telematicsCol")]: u.telematics_hours ?? "",
      [t("cons.cols.litres")]: u.litres,
      [t("cons.cols.rate")]: u.rate,
      [t("cons.cols.baseline")]: u.baseline,
      [t("cons.cols.vs")]: u.vs_baseline_pct,
      [t("cons.cols.perDay")]: u.litres_per_day,
      [t("cons.cols.flag")]: u.flag ? t(`cons.flags.${u.flag}`) : u.reason ? t(`cons.reasons.${u.reason}`, { since: day((u.reason_since || "").slice(0, 10)) }) : "",
    }));
    const sheet = XLSX.utils.json_to_sheet(rows);
    const book = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(book, sheet, "Fuel");
    XLSX.writeFile(book, `fuel_consumption_${range.from}_${range.to}.xlsx`);
  };

  const k = data?.kpis;
  const totalUnits = (data?.classes || []).reduce((sum, c) => sum + c.units, 0);

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("cons.title")}</h1>
          <p className="fuel-subtitle">{t("cons.subtitle")}</p>
        </div>
        <div className="fuel-header__actions">
          <div className="fuel-tabs" role="tablist" aria-label={t("cons.title")}>
            {["lph", "lpt", "lpd"].map((m) => (
              <button key={m} type="button" role="tab" className="fuel-tab" aria-selected={metric === m} onClick={() => setMetric(m)}>
                {t(`cons.metrics.${m}`)}
              </button>
            ))}
          </div>
        </div>
      </header>

      <section className="fuel-card" style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "flex-end", gap: 14 }}>
        <label className="fuel-field" style={{ maxWidth: 170 }}>{t("cons.period")}
          <input className="fuel-input" type="date" value={range.from} max={range.to} onChange={(e) => e.target.value && setRange({ ...range, from: e.target.value })} />
        </label>
        <label className="fuel-field" style={{ maxWidth: 170 }}>&nbsp;
          <input className="fuel-input" type="date" value={range.to} min={range.from} max={today} onChange={(e) => e.target.value && setRange({ ...range, to: e.target.value })} aria-label={t("cons.period")} />
        </label>
        <div className="fuel-chips" style={{ flex: 1, minWidth: 260 }}>
          <button type="button" className="fuel-chip" aria-pressed={!cls} onClick={() => setCls("")}>
            {t("cons.allEquipment")} · {totalUnits}
          </button>
          {(data?.classes || []).map((c) => (
            <button key={c.equipment_class} type="button" className="fuel-chip" aria-pressed={cls === c.equipment_class} onClick={() => setCls(c.equipment_class)}>
              {t(`classes.${c.equipment_class}`)} · {c.units}
            </button>
          ))}
        </div>
      </section>

      <div className="fuel-alert is-blue">
        <span><strong style={{ display: "inline" }}>{t("cons.howTitle")}</strong> <strong style={{ display: "inline" }}>{t("cons.dispensed")}</strong> {t("cons.howText")}</span>
      </div>

      {state.error && current ? <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div> : null}
      {loading && !data ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}

      {k ? (
        <section className="fuel-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", opacity: loading ? 0.6 : 1 }}>
          <Kpi
            label={t("cons.fleetLph")}
            value={k.fleet_lph !== null ? n(k.fleet_lph, 1) : "—"}
            unit={t("units.lph")}
            line={k.fleet_baseline ? `${t("cons.baselineLine", { b: n(k.fleet_baseline, 1) })} · ${signedPct(k.fleet_vs_pct, n, 0)}%` : t("cons.noBaseline")}
          />
          <Kpi
            label={t("cons.haulLpt")}
            value={k.haul_lpt !== null ? n(k.haul_lpt, 2) : "—"}
            unit={k.haul_lpt !== null ? t("cons.metrics.lpt") : null}
            line={k.tonnes ? `${t("cons.tonnesLine", { t: n(k.tonnes, 0) })}${k.haul_lpt_baseline ? ` · ${t("cons.lptBaseline", { b: n(k.haul_lpt_baseline, 2) })}` : ""}` : t("cons.noTonnes")}
            tone={k.haul_lpt === null ? "muted" : undefined}
          />
          <Kpi
            label={t("cons.costPerTonne")}
            value={k.cost_per_tonne !== null ? `₮${n(k.cost_per_tonne, 0)}` : "—"}
            line={k.cost_per_tonne !== null ? t("cons.costLine", { lpt: n(k.haul_lpt, 2), price: n(k.price_per_l, 0) }) : t("cons.noCost")}
            tone={k.cost_per_tonne === null ? "muted" : undefined}
          />
          <div className="fuel-card is-dashed" style={{ gap: 6 }}>
            <div className="fuel-card-label">{t("cons.idleTitle")}</div>
            <div style={{ fontSize: 18, fontWeight: 900, color: "#64748b" }}>{t("cons.idleValue")}</div>
            <div className="fuel-note" style={{ margin: 0 }}>{t("cons.idleText")} <Link to="/app/fuel/setup?tab=equipment">{t("cons.seeSources")}</Link></div>
          </div>
        </section>
      ) : null}

      {data ? (
        <section className="fuel-split">
          <div className="fuel-card" style={{ minWidth: 0 }}>
            <h2 className="fuel-section-title" style={{ margin: 0 }}>
              {t("cons.chartTitle", { cls: chartClass ? t(`classes.${chartClass}`) : "—" })}
            </h2>
            {metric === "lpt" ? (
              <div className="fuel-empty">{t("cons.perMachineTonnes")} · {t("cons.sourcesNote")}</div>
            ) : chartRows.length === 0 ? (
              <div className="fuel-empty">{t("cons.noRates")}</div>
            ) : (
              <div style={{ width: "100%", height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={chartRows} margin={{ top: 16, right: 12, left: 0, bottom: 4 }}>
                    <CartesianGrid vertical={false} stroke="#eef2f7" />
                    <XAxis dataKey="code" tick={{ fontSize: 11 }} interval={0} />
                    <YAxis tick={{ fontSize: 11 }} width={44} />
                    <Tooltip formatter={(value) => [`${n(value, 1)} ${metric === "lpd" ? t("cons.metrics.lpd") : t("units.lph")}`]} />
                    {metric === "lph" && classBaseline ? (
                      <>
                        <ReferenceArea y1={classBaseline * (1 - BAND)} y2={classBaseline * (1 + BAND)} fill="#dbeafe" fillOpacity={0.7} />
                        <ReferenceLine y={classBaseline} stroke="#2563eb" strokeDasharray="4 4" label={{ value: t("anom.baselineMark", { b: n(classBaseline, 1) }), position: "insideTopRight", fontSize: 11, fill: "#1e40af" }} />
                      </>
                    ) : null}
                    <Bar dataKey="value" radius={[6, 6, 0, 0]} isAnimationActive={false}>
                      {chartRows.map((row) => <Cell key={row.code} fill={row.over ? "#ea580c" : "#2563eb"} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            <div className="fuel-note" style={{ margin: 0 }}>
              {metric === "lph" && classBaseline ? t("cons.chartNote", { b: n(classBaseline, 1), alert: n(alert, 0) }) : metric === "lph" ? t("cons.chartNoBaseline") : null}
            </div>
          </div>

          <div className="fuel-stack" style={{ gap: 14 }}>
            <div className="fuel-card" style={{ gap: 8 }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("cons.dayNight", { cls: chartClass ? t(`classes.${chartClass}`) : t("cons.allEquipment") })}</h2>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                <span>{t("cons.day")}</span><strong>{data.day_night.day !== null ? `${n(data.day_night.day, 1)} ${t("units.lph")}` : "—"}</strong>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 14 }}>
                <span>{t("cons.night")}</span>
                <strong>
                  {data.day_night.night !== null ? `${n(data.day_night.night, 1)} ${t("units.lph")}` : "—"}
                  {data.day_night.day && data.day_night.night ? ` · ${signedPct(((data.day_night.night - data.day_night.day) / data.day_night.day) * 100, n, 0)}%` : ""}
                </strong>
              </div>
              <div className="fuel-note" style={{ margin: 0 }}>{t("cons.dayWindow", { start: data.day_night.day_start, end: data.day_night.day_end })}</div>
            </div>
            <div className="fuel-card" style={{ gap: 6 }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("cons.sourcesTitle")}</h2>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, lineHeight: 1.6, color: "#334155" }}>
                {(raw("cons.sources") || []).map((line) => <li key={line}>{line}</li>)}
              </ul>
              <div className="fuel-note" style={{ margin: 0 }}>{t("cons.sourcesNote")}</div>
            </div>
          </div>
        </section>
      ) : null}

      {data ? (
        <section className="fuel-stack">
          <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
            <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("cons.tableTitle")}</h2>
            <button type="button" className="fuel-btn" onClick={exportExcel} disabled={!data.units.length}>{t("cons.exportExcel")}</button>
          </div>
          {data.units.length === 0 ? <div className="fuel-empty">{t("cons.empty")}</div> : (
            <div className="fuel-table-wrap">
              <table className="fuel-table" style={{ minWidth: 900 }}>
                <thead>
                  <tr>
                    <th>{t("cons.cols.unit")}</th>
                    <th>{t("cons.cols.cls")}</th>
                    <th className="is-num">{t("cons.cols.hours")}</th>
                    {hasTelematics ? <th className="is-num" title={t("consP5.telematicsNote")}>{t("consP5.telematicsCol")}</th> : null}
                    <th className="is-num">{t("cons.cols.litres")}</th>
                    <th className="is-num">{metric === "lpd" ? t("cons.cols.perDay") : t("cons.cols.rate")}</th>
                    <th className="is-num">{t("cons.cols.baseline")}</th>
                    <th className="is-num">{t("cons.cols.vs")}</th>
                    <th className="is-num">{t("cons.cols.tonnes")}</th>
                    <th className="is-num">{t("cons.cols.lpt")}</th>
                    <th>{t("cons.cols.flag")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.units.map((u) => (
                    <tr key={u.equipment_id}>
                      <td><strong>{u.code}</strong></td>
                      <td>{t(`classes.${u.equipment_class}`)}</td>
                      <td className="is-num">{u.hours !== null ? n(u.hours, 0) : "—"}</td>
                      {hasTelematics ? <td className="is-num">{u.telematics_hours !== null && u.telematics_hours !== undefined ? n(u.telematics_hours, 0) : "—"}</td> : null}
                      <td className="is-num">{n(u.litres, 0)}</td>
                      <td className="is-num"><strong>{metric === "lpd" ? n(u.litres_per_day, 0) : u.rate !== null ? n(u.rate, 1) : "—"}</strong></td>
                      <td className="is-num" title={u.baseline_source ? t(`cons.sources_baseline.${u.baseline_source}`) : undefined}>{u.baseline !== null ? n(u.baseline, 1) : "—"}</td>
                      <td className="is-num" style={{ color: u.vs_baseline_pct > alert ? "#9a3412" : u.vs_baseline_pct >= 8 ? "#a16207" : undefined, fontWeight: 800 }}>
                        {u.vs_baseline_pct !== null ? `${signedPct(u.vs_baseline_pct, n, 0)}%` : "—"}
                      </td>
                      <td className="is-num" title={u.equipment_class === "haul_truck" ? t("cons.perMachineTonnes") : undefined}>—</td>
                      <td className="is-num">—</td>
                      <td>
                        {u.flag === "case" ? (
                          <Link className="fuel-pill is-orange" to={`/app/fuel/anomalies?id=${u.anomaly_id}`}>{t("cons.flags.case")}</Link>
                        ) : u.flag === "watch" ? (
                          <span className="fuel-pill is-gray">{t("cons.flags.watch")}</span>
                        ) : u.reason ? (
                          <span className="fuel-row-sub" style={{ fontSize: 12 }}>{t(`cons.reasons.${u.reason}`, { since: u.reason_since ? day(u.reason_since.slice(0, 10)) : "—" })}</span>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="fuel-note" style={{ margin: 0 }}>{t("cons.tonnesNote")} {t("cons.perMachineTonnes")}.</p>
        </section>
      ) : null}
    </div>
  );
}

export default FuelConsumption;
