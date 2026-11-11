import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  downloadMonthlyPdf,
  getEmailLog,
  getEmailSettings,
  getMonthlyReport,
  getMorningPreview,
  sendReport,
} from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { isFuelManager } from "../../utils/fuelRoles";
import { money, signedPct } from "./anomalyText";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 12 — monthly report and morning email.
 * The on-screen report shows the same figures as the PDF.
 */

const EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function Tile({ label, value, line }) {
  return (
    <div style={{ padding: "12px 14px", borderRadius: 12, border: "1px solid #e2e8f0", display: "flex", flexDirection: "column", gap: 2 }}>
      <span className="fuel-card-label">{label}</span>
      <strong style={{ fontSize: 20, color: "#10234f" }}>{value}</strong>
      {line ? <span style={{ fontSize: 12, color: "#475569" }}>{line}</span> : null}
    </div>
  );
}

export function EmailLog({ rows, t, dateTime }) {
  if (!rows) return null;
  if (rows.length === 0) return <div className="fuel-note" style={{ margin: 0 }}>{t("rep.noLog")}</div>;
  return (
    <ul className="fuel-history">
      {rows.slice(0, 6).map((row) => (
        <li key={row.id}>
          <strong>
            {t(`rep.kinds.${row.kind}`)} · {row.period_key.slice(0, 10)}{" "}
            <span className={`fuel-pill ${row.status === "sent" ? "is-green" : row.status === "failed" ? "is-red" : "is-gray"}`}>{t(`rep.statuses.${row.status}`)}</span>
          </strong>
          <span className="fuel-row-sub">
            {dateTime(row.sent_at)} · {row.recipients}
            {row.sent_by_name ? ` · ${t("rep.manual", { name: row.sent_by_name })}` : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}

function FuelReport() {
  const { t, n, day, dateTime, localInput, errorText, isMongolian, language } = useFuelText();
  const { user } = useAuth();
  const manager = isFuelManager(user?.role);
  const lang = isMongolian ? "mn" : "en";
  const [month, setMonth] = useState(() => {
    const today = localInput().slice(0, 10);
    const first = new Date(`${today.slice(0, 7)}-01T00:00:00`);
    first.setMonth(first.getMonth() - 1);
    return `${first.getFullYear()}-${String(first.getMonth() + 1).padStart(2, "0")}`;
  });
  const [report, setReport] = useState({ key: null, data: null, error: null });
  const [preview, setPreview] = useState(null);
  const [settings, setSettings] = useState(null);
  const [log, setLog] = useState(null);
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState(null);

  const key = `${month}:${lang}`;
  useEffect(() => {
    let active = true;
    getMonthlyReport(month, lang)
      .then((data) => active && setReport({ key, data, error: null }))
      .catch((error) => active && setReport({ key, data: null, error }));
    return () => {
      active = false;
    };
  }, [key, month, lang]);

  useEffect(() => {
    if (!manager) return;
    getMorningPreview().then(setPreview).catch(() => setPreview(null));
    getEmailSettings().then(setSettings).catch(() => setSettings(null));
    getEmailLog().then(setLog).catch(() => setLog([]));
  }, [manager]);

  const data = report.data;
  const loading = report.key !== key;
  const [year, number] = month.split("-");
  const monthLabel = isMongolian ? `${year} оны ${Number(number)}-р сар` : `${EN_MONTHS[Number(number) - 1]} ${year}`;

  const run = async (label, call, okText) => {
    setBusy(label);
    setMessage(null);
    try {
      const result = await call();
      if (okText) setMessage({ kind: "ok", text: okText(result) });
      if (manager) getEmailLog().then(setLog).catch(() => undefined);
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      if (manager) getEmailLog().then(setLog).catch(() => undefined);
    } finally {
      setBusy(null);
    }
  };

  const k = data?.kpis;
  const stock = data?.stock;

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("rep.title")}</h1>
          <p className="fuel-subtitle">{t("rep.subtitle")}</p>
        </div>
        <div className="fuel-header__actions">
          <input className="fuel-input" type="month" value={month} max={localInput().slice(0, 7)} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label={t("rep.month")} style={{ maxWidth: 170 }} />
          <button type="button" className="fuel-btn" disabled={Boolean(busy)} onClick={() => run("pdf", () => downloadMonthlyPdf(month, lang))}>
            {busy === "pdf" ? t("common.loading") : t("rep.download")}
          </button>
          {manager ? (
            <button type="button" className="fuel-btn is-primary" disabled={Boolean(busy)} onClick={() => run("send", () => sendReport("monthly", month), (row) => t("rep.sent", { n: row.recipients }))}>
              {t("rep.send")}
            </button>
          ) : null}
        </div>
      </header>

      {message ? <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}><span>{message.text}</span></div> : null}
      {report.error && !loading ? <div role="alert" className="fuel-alert is-red"><span>{errorText(report.error)}</span></div> : null}

      <section className="fuel-split">
        <div className="fuel-card" style={{ gap: 14, minWidth: 0, opacity: loading ? 0.6 : 1 }}>
          {!data ? <p role="status" className="fuel-note">{t("common.loading")}</p> : (
            <>
              <div>
                <div className="fuel-card-label" style={{ letterSpacing: "0.08em" }}>{t("rep.reportTitle")}</div>
                <div style={{ fontSize: 24, fontWeight: 900, color: "#10234f" }}>{monthLabel}</div>
                <div className="fuel-note" style={{ margin: 0 }}>
                  {data.company} · {data.mine} · {t("rep.generated", { date: day(data.generated) })} · Mine Manager AI
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 10 }}>
                <Tile label={t("rep.tiles.spend")} value={data.spend !== null ? money(data.spend, t, n) : "—"}
                  line={data.price_per_l ? t("rep.tiles.spendLine", { litres: n(data.litres, 0), price: n(data.price_per_l, 0) }) : null} />
                <Tile label={t("rep.tiles.lph")} value={k.fleet_lph !== null ? `${n(k.fleet_lph, 1)} ${t("units.lph")}` : "—"}
                  line={k.fleet_baseline ? t("rep.tiles.lphLine", { b: n(k.fleet_baseline, 1), pct: `${signedPct(k.fleet_vs_pct, n, 0)}%` }) : null} />
                <Tile label={t("rep.tiles.lpt")} value={k.haul_lpt !== null ? `${n(k.haul_lpt, 2)} ${t("cons.metrics.lpt")}` : "—"}
                  line={k.cost_per_tonne ? t("rep.tiles.lptLine", { cost: n(k.cost_per_tonne, 0) }) : t("rep.tiles.noTonnes")} />
                <Tile label={t("rep.tiles.variance")} value={stock.pct !== null ? `${signedPct(stock.pct, n)}%` : "—"}
                  line={stock.pct !== null ? t("rep.tiles.varianceLine", { litres: signedPct(stock.variance, n, 0), state: stock.within ? t("rep.tiles.within") : t("rep.tiles.outside") }) : null} />
                <Tile label={t("rep.tiles.savings")} value={money(data.savings.cost, t, n)}
                  line={t("rep.tiles.savingsLine", { litres: n(data.savings.litres, 0), n: data.savings.count })} />
                <Tile label={t("rep.tiles.quality")} value={data.quality.passing_pct !== null ? `${n(data.quality.passing_pct, 0)}%` : "—"}
                  line={t("rep.tiles.qualityLine", { n: n(data.quality.records, 0) })} />
              </div>
              <div className="fuel-stack" style={{ gap: 6 }}>
                <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("rep.events")}</h2>
                {data.events.length ? (
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14, lineHeight: 1.6 }}>
                    {data.events.map((event) => <li key={event}>{event}</li>)}
                  </ul>
                ) : <div className="fuel-note" style={{ margin: 0 }}>{t("rep.noEvents")}</div>}
              </div>
              <div className="fuel-stack" style={{ gap: 6 }}>
                <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("rep.byClass")}</h2>
                <div className="fuel-table-wrap" style={{ border: 0 }}>
                  <table className="fuel-table" style={{ minWidth: 0 }}>
                    <thead>
                      <tr>
                        <th>{t("rep.cols.cls")}</th>
                        <th className="is-num">{t("rep.cols.litres")}</th>
                        <th className="is-num">{t("rep.cols.rate")}</th>
                        <th className="is-num">{t("rep.cols.vs")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.classes.map((row) => (
                        <tr key={row.equipment_class}>
                          <td>{t(`classes.${row.equipment_class}`)} ({row.units})</td>
                          <td className="is-num">{n(row.litres, 0)}</td>
                          <td className="is-num">{row.rate !== null ? n(row.rate, 1) : "—"}</td>
                          <td className="is-num">{row.vs_baseline_pct !== null ? `${signedPct(row.vs_baseline_pct, n, 0)}%` : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
              <p className="fuel-note" style={{ margin: 0 }}>{t("rep.footer")}</p>
            </>
          )}
        </div>

        <div className="fuel-stack" style={{ gap: 14, minWidth: 0 }}>
          <div className="fuel-card" style={{ gap: 10 }}>
            <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("rep.emailTitle")}</h2>
            {!manager ? <div className="fuel-note" style={{ margin: 0 }}>{t("rep.managersOnly")}</div> : null}
            {manager && preview ? (
              <>
                <div style={{ fontSize: 13, display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 10px" }}>
                  <span className="fuel-row-sub">{t("rep.from")}</span><span>Mine Manager AI</span>
                  <span className="fuel-row-sub">{t("rep.to")}</span><span>{t("rep.toLine", { n: preview.recipients })}</span>
                  <span className="fuel-row-sub">{t("rep.subject")}</span><strong>{preview.subject}</strong>
                </div>
                <iframe
                  title={t("rep.emailTitle")}
                  srcDoc={preview.html}
                  sandbox=""
                  lang={language}
                  style={{ width: "100%", minHeight: 300, border: "1px solid #e2e8f0", borderRadius: 12, background: "#ffffff" }}
                />
                <div className="fuel-note" style={{ margin: 0 }}>{t("rep.emailFooter")}</div>
              </>
            ) : null}
          </div>

          {manager ? (
            <div className="fuel-card" style={{ gap: 8 }}>
              <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("rep.scheduleTitle")}</h2>
              {settings ? (
                <>
                  {[
                    ["morning", settings.email_morning_enabled, t("rep.schedule.morning", { time: settings.email_morning_time })],
                    ["monthly", settings.email_monthly_enabled, t("rep.schedule.monthly", { day: settings.email_monthly_day })],
                    ["alerts", settings.email_alerts_enabled, t("rep.schedule.alerts")],
                  ].map(([name, on, label]) => (
                    <div key={name} style={{ display: "flex", justifyContent: "space-between", gap: 10, fontSize: 13 }}>
                      <span>{label}</span>
                      <span className={`fuel-pill ${on ? "is-green" : "is-gray"}`}>{on ? t("rep.on") : t("rep.off")}</span>
                    </div>
                  ))}
                  <div className="fuel-note" style={{ margin: 0 }}>{t("rep.scheduleNote")}</div>
                  {!settings.mail_configured ? <div className="fuel-alert is-orange"><span>{t("rep.notConfigured")}</span></div> : null}
                  <Link to="/app/fuel/setup?tab=email" style={{ fontWeight: 800, fontSize: 13 }}>{t("rep.settingsLink")}</Link>
                </>
              ) : <p role="status" className="fuel-note">{t("common.loading")}</p>}
              <h3 className="fuel-section-title" style={{ margin: "6px 0 0", fontSize: 14 }}>{t("rep.logTitle")}</h3>
              <EmailLog rows={log} t={t} dateTime={dateTime} />
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}

export default FuelReport;
