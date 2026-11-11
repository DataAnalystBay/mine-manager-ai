import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { getOverview } from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { isAdministratorRole } from "../../utils/fuelRoles";
import { SEVERITY_PILL, anomalyLine, anomalyTitle, money, signedPct } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 01 — Fuel Overview (month to date).
 * Every figure says where it comes from; a missing source is named,
 * never shown as zero.
 */

function KpiCard({ label, pill, pillTone, value, unit, lines = [], children, dashed }) {
  return (
    <div className={`fuel-card${dashed ? " is-dashed" : ""}`} style={{ gap: 6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "flex-start" }}>
        <span className="fuel-card-label">{label}</span>
        {pill ? <span className={`fuel-pill ${pillTone || "is-gray"}`}>{pill}</span> : null}
      </div>
      {value !== undefined ? (
        <div style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
          <span className="fuel-big-number">{value}</span>
          {unit ? <span style={{ fontSize: 14, fontWeight: 800, color: "#475569" }}>{unit}</span> : null}
        </div>
      ) : null}
      {lines.filter(Boolean).map((line) => <div key={line} className="fuel-note" style={{ margin: 0 }}>{line}</div>)}
      {children}
    </div>
  );
}

function FuelOverview() {
  const { t, n, day, dateTime, localInput, errorText } = useFuelText();
  const { user } = useAuth();
  const isAdmin = isAdministratorRole(user?.role);
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [state, setState] = useState({ month: null, data: null, error: null });

  useEffect(() => {
    let active = true;
    getOverview(month)
      .then((data) => active && setState({ month, data, error: null }))
      .catch((error) => active && setState({ month, data: null, error }));
    return () => {
      active = false;
    };
  }, [month]);

  const data = state.data;
  const loading = state.month !== month;

  if (state.error && !loading) {
    return (
      <div className="fuel-page">
        <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div>
      </div>
    );
  }
  if (!data) {
    return <div className="fuel-page"><p role="status" className="fuel-subtitle">{t("common.loading")}</p></div>;
  }

  const from = day(data.from);
  const to = day(data.to);
  const plan = data.plan;
  const k = data.kpis;
  const stock = data.stock;
  const alert = stock.alert;
  const counts = data.anomalies.counts;
  const totalClass = data.classes.reduce((sum, c) => sum + c.litres, 0);
  // Within ±5 % of the plan to date counts as on plan.
  const planStatus = plan.vs_pct === null ? null : plan.vs_pct > 5 ? "abovePlan" : plan.vs_pct < -5 ? "belowPlan" : "onPlan";

  return (
    <div className="fuel-page" style={{ opacity: loading ? 0.6 : 1 }}>
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("ov.title")}</h1>
          <p className="fuel-subtitle">{t("ov.period", { from, to })}</p>
        </div>
        <div className="fuel-header__actions">
          <input
            className="fuel-input"
            type="month"
            value={month}
            max={localInput().slice(0, 7)}
            onChange={(e) => e.target.value && setMonth(e.target.value)}
            aria-label={t("ov.period", { from, to })}
            style={{ maxWidth: 170 }}
          />
        </div>
      </header>

      {!data.ready ? (
        <div className="fuel-alert is-blue" style={{ alignItems: "center", flexWrap: "wrap" }}>
          <span style={{ flex: 1, minWidth: 220 }}>{t("ov.notReady", { n: data.days_collected })}</span>
          <Link to="/app/fuel/first-day" style={{ fontWeight: 800 }}>{t("ov.openFirstDay")}</Link>
        </div>
      ) : null}

      <section className="fuel-hero">
        <div className="fuel-stack" style={{ gap: 8 }}>
          <div style={{ fontSize: 12, fontWeight: 800, letterSpacing: "0.06em", opacity: 0.85 }}>{t("ov.spendTitle")}</div>
          <div style={{ fontSize: 40, fontWeight: 900, letterSpacing: "-0.03em", lineHeight: 1.05 }}>
            {data.spend !== null ? money(data.spend, t, n) : "—"}
          </div>
          <div style={{ fontSize: 14, opacity: 0.9 }}>
            {data.price_per_l ? t("ov.spendLine", { litres: n(data.litres, 0), price: n(data.price_per_l, 0) }) : t("ov.noPrice")}
          </div>
          <div style={{ fontSize: 14, fontWeight: 800 }}>
            {plan.vs_pct === null
              ? <>{t("ov.noPlan")} {isAdmin ? <Link to="/app/fuel/setup?tab=rules">{t("ov.setPlan")}</Link> : null}</>
              : plan.vs_pct < -0.5
                ? t("ov.belowPlan", { pct: n(Math.abs(plan.vs_pct), 0), from, to })
                : plan.vs_pct > 0.5
                  ? t("ov.abovePlan", { pct: n(plan.vs_pct, 0), from, to })
                  : t("ov.onPlan", { from, to })}
          </div>
        </div>
        <div className="fuel-hero__panel">
          {alert ? (
            <>
              <strong style={{ fontSize: 16 }}>{t("ov.stockAlertTitle")}</strong>
              <span style={{ fontSize: 14, lineHeight: 1.5 }}>
                {t(alert.params.variance < 0 ? "ov.stockAlertShort" : "ov.stockAlertOver", {
                  tank: alert.params.tank,
                  date: day(alert.params.date),
                  litres: n(Math.abs(alert.params.variance), 0),
                  pct: signedPct(alert.params.variance_pct, n),
                  tol: n(alert.params.tolerance, 2),
                })}
              </span>
              <Link to="/app/fuel/tanks">{t("ov.openRecon")}</Link>
            </>
          ) : (
            <>
              <strong style={{ fontSize: 16 }}>{t("ov.stockOkTitle")}</strong>
              <span style={{ fontSize: 14 }}>
                {stock.tanks_checked_today
                  ? t("ov.stockOk", { within: stock.tanks_within_today, checked: stock.tanks_checked_today })
                  : t("ov.stockNone")}
              </span>
              <Link to="/app/fuel/tanks">{t("ov.openRecon")}</Link>
            </>
          )}
        </div>
      </section>

      <section className="fuel-card" style={{ minWidth: 0 }}>
        <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.chartTitle")}</h2>
        <div style={{ width: "100%", height: 200 }}>
          <ResponsiveContainer>
            <BarChart data={data.daily.map((d) => ({ ...d, label: day(d.date) }))} margin={{ top: 12, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#eef2f7" />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 11 }} width={52} />
              <Tooltip formatter={(value) => [`${n(value, 0)} ${t("units.l")}`]} />
              {plan.per_day ? (
                <ReferenceLine y={plan.per_day} stroke="#ea580c" strokeDasharray="5 4" label={{ value: t("ov.planLine", { n: n(plan.per_day, 0) }), position: "insideTopRight", fontSize: 11, fill: "#9a3412" }} />
              ) : null}
              <Bar dataKey="litres" fill="#2563eb" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.kpiTitle")}</h2>
      <section className="fuel-kpis">
        <KpiCard
          label={t("ov.kpi.dispensed")}
          pill={planStatus ? t(`ov.status.${planStatus}`) : null}
          pillTone={{ abovePlan: "is-orange", belowPlan: "is-blue", onPlan: "is-green" }[planStatus]}
          value={n(data.litres, 0)}
          unit={t("units.l")}
          lines={[plan.litres ? t("ov.kpi.planLine", { n: n(plan.to_date, 0) }) : t("ov.kpi.noPlan")]}
        />
        <KpiCard
          label={t("ov.kpi.fleetLph")}
          pill={k.fleet_vs_pct !== null && k.fleet_vs_pct >= 3 ? t("ov.status.watch") : null}
          pillTone="is-orange"
          value={k.fleet_lph !== null ? n(k.fleet_lph, 1) : "—"}
          unit={t("units.lph")}
          lines={[k.fleet_baseline ? t("ov.kpi.baseline", { b: n(k.fleet_baseline, 1) }) : null, t("ov.kpi.fillToFill")]}
        />
        <KpiCard
          label={t("ov.kpi.haulLpt")}
          pill={k.haul_lpt && k.haul_lpt_baseline && k.haul_lpt > k.haul_lpt_baseline * 1.03 ? t("ov.status.watch") : null}
          pillTone="is-orange"
          value={k.haul_lpt !== null ? n(k.haul_lpt, 2) : "—"}
          unit={k.haul_lpt !== null ? t("cons.metrics.lpt") : null}
          lines={k.haul_lpt !== null
            ? [k.haul_lpt_baseline ? t("ov.kpi.lptBaseline", { b: n(k.haul_lpt_baseline, 2) }) : null, t("ov.kpi.tonnesSource")]
            : [t("ov.kpi.noTonnes")]}
        />
        <KpiCard
          label={t("ov.kpi.unexplained")}
          pill={stock.unexplained_count ? t("ov.status.check") : t("ov.status.ok")}
          pillTone={stock.unexplained_count ? "is-orange" : "is-green"}
          value={stock.unexplained_count ? signedPct(stock.unexplained_litres, n, 0) : "0"}
          unit={t("units.l")}
          lines={[stock.unexplained_count ? t("ov.kpi.unexplainedLine", { n: stock.unexplained_count }) : null, t("ov.kpi.measuredVsBook")]}
        />
        <KpiCard
          label={t("ov.kpi.anomalies")}
          pill={counts.high ? t("ov.kpi.high", { n: counts.high }) : null}
          pillTone="is-red"
          value={n(counts.total, 0)}
          lines={[t("ov.kpi.rest", { n: counts.medium + counts.low })]}
        >
          <Link to="/app/fuel/anomalies" style={{ fontWeight: 800, fontSize: 13 }}>{t("ov.kpi.review")}</Link>
        </KpiCard>
        <KpiCard
          label={t("ov.kpi.savings")}
          pill={data.savings?.count ? t("ov.status.verified") : null}
          pillTone="is-green"
          value={data.savings?.count ? money(data.savings.cost, t, n) : undefined}
          lines={[data.savings?.count ? t("ovP4.savingsLine", { litres: n(data.savings.litres, 0), n: data.savings.count }) : t("ovP4.noSavings")]}
        >
          <Link to="/app/fuel/actions" style={{ fontWeight: 800, fontSize: 13 }}>{t("ovP4.openBoard")}</Link>
        </KpiCard>
      </section>

      <section className="fuel-split">
        <div className="fuel-card" style={{ minWidth: 0 }}>
          <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
            <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.aboveTitle")}</h2>
            <Link to="/app/fuel/consumption" style={{ fontWeight: 800, fontSize: 13 }}>{t("ov.allUnits")}</Link>
          </div>
          {data.units_above.length === 0 ? <div className="fuel-empty">{t("cons.noRates")}</div> : (
            <div className="fuel-table-wrap" style={{ border: 0 }}>
              <table className="fuel-table">
                <thead>
                  <tr>
                    <th>{t("ov.unitCols.unit")}</th>
                    <th className="is-num">{t("ov.unitCols.rate")}</th>
                    <th className="is-num">{t("ov.unitCols.vs")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.units_above.map((u) => (
                    <tr key={u.equipment_id}>
                      <td><strong>{u.code}</strong> <span className="fuel-row-sub">{t(`classes.${u.equipment_class}`)}</span></td>
                      <td className="is-num">{u.rate !== null ? n(u.rate, 1) : "—"}</td>
                      <td className="is-num" style={{ fontWeight: 800, color: u.vs_baseline_pct > 15 ? "#9a3412" : undefined }}>
                        {u.vs_baseline_pct !== null ? `${signedPct(u.vs_baseline_pct, n, 0)}%` : t("ov.meterStuck")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="fuel-card">
          <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.classesTitle")}</h2>
          {data.classes.length === 0 ? <div className="fuel-empty">{t("cons.empty")}</div> : data.classes.map((c) => (
            <div key={c.equipment_class} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                <span><strong>{t(`classes.${c.equipment_class}`)}</strong> ({c.units})</span>
                <span>{n(c.litres, 0)} {t("units.l")} · {totalClass ? n((c.litres / totalClass) * 100, 0) : 0}%</span>
              </div>
              <div style={{ height: 8, borderRadius: 99, background: "#eef2f7", overflow: "hidden" }}>
                <div style={{ height: "100%", width: `${totalClass ? (c.litres / totalClass) * 100 : 0}%`, background: "#2563eb" }} />
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="fuel-split">
        <div className="fuel-stack" style={{ gap: 14 }}>
          <div className="fuel-card" style={{ background: "#0f172a", color: "#ffffff", borderColor: "#0f172a" }}>
            <h2 className="fuel-section-title" style={{ margin: 0, color: "#ffffff" }}>{t("ov.briefingTitle")}</h2>
            {data.briefing ? (
              <>
                <div style={{ fontSize: 12, fontWeight: 800, letterSpacing: "0.06em", color: "#fdba74" }}>{t("ov.firstStep")}</div>
                <div style={{ fontSize: 16, fontWeight: 800, lineHeight: 1.45 }}>
                  {t(`anom.steps.${data.briefing.step}`, { tank: data.briefing.params.tank, code: data.briefing.params.code, fills: "" })}
                </div>
                <Link to={`/app/fuel/anomalies?id=${data.briefing.anomaly_id}`} style={{ color: "#bfdbfe", fontSize: 13 }}>
                  {anomalyTitle({ kind: data.briefing.kind, params: data.briefing.params }, t, n, day)}
                </Link>
              </>
            ) : (
              <div style={{ fontSize: 14 }}>{t("ov.briefingNone")}</div>
            )}
            <div style={{ fontSize: 12, color: "#cbd5e1" }}>{t("ov.briefingFooter", { n: n(data.fills, 0), at: dateTime(data.generated_at) })}</div>
          </div>

          <div className="fuel-card">
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.openCases")}</h2>
              {counts.total ? <Link to="/app/fuel/anomalies" style={{ fontWeight: 800, fontSize: 13 }}>{t("ov.seeAll", { n: counts.total })}</Link> : null}
            </div>
            {data.anomalies.top.length === 0 ? <div className="fuel-empty">{t("anom.none")}</div> : data.anomalies.top.map((a) => (
              <Link key={a.id} to={`/app/fuel/anomalies?id=${a.id}`} className="fuel-anomaly" style={{ textDecoration: "none" }}>
                <span className="fuel-header__row" style={{ gap: 8 }}>
                  <span className={`fuel-pill ${SEVERITY_PILL[a.severity]}`}>{t(`anom.severity.${a.severity}`)}</span>
                </span>
                <span className="fuel-anomaly__title">{anomalyTitle(a, t, n, day)}</span>
                {anomalyLine(a, t, n, day) ? <span className="fuel-anomaly__line">{anomalyLine(a, t, n, day)}</span> : null}
              </Link>
            ))}
          </div>
        </div>

        <div className="fuel-stack" style={{ gap: 14 }}>
          <div className="fuel-card">
            <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.trustTitle")}</h2>
            <div className="fuel-card-label">{t("ov.quality")}</div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
              <span className="fuel-big-number">{data.quality.passing_pct !== null ? `${n(data.quality.passing_pct, 0)}%` : "—"}</span>
              <span className="fuel-note">{t("ov.qualityLine")} {data.quality.needs_review ? t("ov.toReview", { n: data.quality.needs_review }) : ""}</span>
            </div>
            {data.quality.manual_pct !== null ? (
              <div className="fuel-header__row">
                <span className="fuel-pill is-gray">{t("ov.manual", { p: data.quality.manual_pct })}</span>
                <span className="fuel-pill is-gray">{t("ov.excel", { p: data.quality.excel_pct })}</span>
              </div>
            ) : null}
            <div className="fuel-note" style={{ margin: 0 }}>
              {data.quality.last_import
                ? t("ov.lastImport", { file: data.quality.last_import.filename, at: dateTime(data.quality.last_import.at) })
                : t("ov.noImport")}
            </div>
            <Link to="/app/fuel/import" style={{ fontWeight: 800, fontSize: 13 }}>{t("nav.import")}</Link>
          </div>
          <div className="fuel-card">
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("ov.actionsTitle")}</h2>
              <Link to="/app/fuel/actions" style={{ fontWeight: 800, fontSize: 13 }}>{t("ovP4.openBoard")}</Link>
            </div>
            {data.actions ? (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8, textAlign: "center" }}>
                  {[
                    ["openActions", data.actions.open, "#0f172a"],
                    ["overdueActions", data.actions.overdue, data.actions.overdue ? "#b91c1c" : "#0f172a"],
                    ["verifiedActions", data.actions.verified_count, "#166534"],
                  ].map(([key, value, color]) => (
                    <div key={key} style={{ padding: "8px 4px", borderRadius: 12, background: "#f8fafc" }}>
                      <div style={{ fontSize: 24, fontWeight: 900, color }}>{value}</div>
                      <div className="fuel-row-sub" style={{ fontSize: 12 }}>{t(`ovP4.${key}`)}</div>
                    </div>
                  ))}
                </div>
                {data.actions.next_due ? (
                  <div className="fuel-note" style={{ margin: 0 }}>
                    <strong>{t("ovP4.nextDue")}</strong> {data.actions.next_due.title}
                    {data.actions.next_due.owner_name ? ` · ${data.actions.next_due.owner_name}` : ""} · {day(data.actions.next_due.due_date)}
                  </div>
                ) : data.actions.open === 0 && data.actions.verified_count === 0 ? <div className="fuel-note" style={{ margin: 0 }}>{t("ovP4.noActions")}</div> : null}
              </>
            ) : null}
          </div>
        </div>
      </section>
    </div>
  );
}

export default FuelOverview;
