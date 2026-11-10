import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import CheckIcon from "@mui/icons-material/Check";

import { getSetupProgress, getStockSummary } from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { canCorrectFuel, isAdministratorRole } from "../../utils/fuelRoles";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 10 — first day at a new site.
 * Fuel home in Phase 1: shows what is missing and when numbers
 * will be ready. Missing data is never drawn as zero.
 */

const STEP_LINKS = {
  tanks_and_charts: "/app/fuel/setup?tab=tanks",
  equipment: "/app/fuel/setup?tab=equipment",
  price: "/app/fuel/setup?tab=prices",
  attendants: "/app/users",
  first_dips: "/app/fuel/phone/dip",
  history_import: "/app/fuel/import",
};

function daysBetween(fromIso, toDate = new Date()) {
  const from = new Date(`${fromIso}T00:00:00`);
  return Math.max(1, Math.floor((toDate - from) / 86400000) + 1);
}

function addDays(isoDay, days) {
  const date = new Date(`${isoDay}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function DailyChart({ daily, endLabel, t, day, n }) {
  const values = daily.map((d) => (d.litres === null ? null : Number(d.litres)));
  const max = Math.max(1, ...values.filter((v) => v !== null));
  const width = 560;
  const height = 170;
  const slot = (width - 20) / daily.length;
  const barWidth = Math.min(26, slot - 10);
  const recorded = daily.filter((d) => d.litres !== null);

  const label =
    recorded.length === 0
      ? t("firstDay.chartNote")
      : `${recorded.map((d) => `${day(d.date)}: ${n(d.litres, 0)} ${t("units.l")}`).join(", ")}. ${t("firstDay.chartNote")}`;

  return (
    <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", height: "auto", display: "block" }} role="img" aria-label={label}>
      <line x1="10" x2={width - 10} y1="140" y2="140" stroke="#e2e8f0" />
      {daily.map((d, index) => {
        const x = 14 + index * slot;
        if (d.litres === null) {
          return (
            <rect key={d.date} x={x} y="30" width={barWidth} height="110" rx="5" fill="none" stroke="#94a3b8" strokeDasharray="4 4" />
          );
        }
        const h = Math.max(4, (Number(d.litres) / max) * 110);
        return <rect key={d.date} x={x} y={140 - h} width={barWidth} height={h} rx="5" fill="#2563eb" />;
      })}
      <text x="14" y="160" fontSize="11" fill="#475569" fontFamily="Inter, sans-serif">
        {day(daily[0]?.date)}
      </text>
      <text x={width - 10} y="160" textAnchor="end" fontSize="11" fill="#475569" fontFamily="Inter, sans-serif">
        {endLabel}
      </text>
    </svg>
  );
}

function FuelFirstDay() {
  const { t, n, day, errorText } = useFuelText();
  const { user } = useAuth();
  const isAdmin = isAdministratorRole(user?.role);

  const [progress, setProgress] = useState(null);
  const [error, setError] = useState(null);
  const [stock, setStock] = useState(null);

  const load = useCallback(() => {
    getSetupProgress()
      .then((result) => {
        setProgress(result);
        setError(null);
      })
      .catch(setError);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Reconciliation card (Phase 2); the page still works without it.
  useEffect(() => {
    getStockSummary().then(setStock).catch(() => setStock(null));
  }, []);

  if (error) {
    return (
      <div className="fuel-page">
        <div role="alert" className="fuel-alert is-red">
          <span>{errorText(error)}</span>
        </div>
        <div>
          <button type="button" className="fuel-btn" onClick={load}>{t("common.retry")}</button>
        </div>
      </div>
    );
  }

  if (!progress) {
    return (
      <div className="fuel-page">
        <p role="status" className="fuel-subtitle">{t("common.loading")}</p>
      </div>
    );
  }

  const required = progress.baseline_days_required;
  const collected = progress.baseline_days_collected;
  const baselineReady = collected >= required;
  const remaining = progress.steps.filter((s) => !s.done);
  const pct = Math.round((progress.steps_done / progress.steps_total) * 100);
  const nextStep = remaining.find((s) => s.available !== false);
  const siteDay = progress.first_fill_date ? daysBetween(progress.first_fill_date) : 1;

  const stepDetail = (step) => {
    if (step.key === "price") {
      return step.done ? t("firstDay.stepDetail.price") : t("firstDay.stepDetail.pricePending");
    }
    return t(`firstDay.stepDetail.${step.key}`, { count: step.count, total: step.total ?? 0 });
  };

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <div className="fuel-header__row">
            <h1 className="fuel-title">{t("firstDay.title")}</h1>
            {!baselineReady ? (
              <span className="fuel-pill is-blue">{t("firstDay.badge", { n: siteDay })}</span>
            ) : null}
          </div>
          <p className="fuel-subtitle">{t("firstDay.subtitle")}</p>
        </div>
        {remaining.length > 0 && isAdmin ? (
          <Link className="fuel-btn is-primary" to="/app/fuel/setup">{t("firstDay.continueSetup")}</Link>
        ) : null}
      </header>

      <section className="fuel-hero" aria-label={t("firstDay.setupLabel")}>
        <div className="fuel-stack">
          <div style={{ fontSize: 12, fontWeight: 700, color: "rgba(255,255,255,0.8)" }}>{t("firstDay.setupLabel")}</div>
          <div style={{ fontSize: 44, fontWeight: 900, letterSpacing: "-0.04em", lineHeight: 1 }}>
            {t("firstDay.stepsOf", { done: progress.steps_done, total: progress.steps_total })}
          </div>
          <div className="fuel-progress" aria-hidden="true"><span style={{ width: `${pct}%` }} /></div>
          <div style={{ fontSize: 14, fontWeight: 700, color: "rgba(255,255,255,0.88)" }}>
            {remaining.length === 0
              ? t("firstDay.allDone")
              : t("firstDay.remaining", { items: remaining.map((s) => t(`firstDay.steps.${s.key}`)).join(", ") })}
          </div>
        </div>
        <div className="fuel-hero__panel">
          <div style={{ fontSize: 20, fontWeight: 900 }}>{t("firstDay.baselineTitle")}</div>
          <div className="fuel-days" role="img" aria-label={t("firstDay.baselineText", { n: collected, total: required })}>
            {Array.from({ length: required }, (_, index) => (
              <span key={index} className={index < collected ? "is-done" : ""} />
            ))}
          </div>
          <div style={{ fontSize: 13, lineHeight: 1.5, color: "rgba(255,255,255,0.88)" }}>
            {baselineReady
              ? t("firstDay.baselineReady", { total: required })
              : t("firstDay.baselineText", { n: collected, total: required })}
          </div>
        </div>
      </section>

      <section className="fuel-grid">
        <div className="fuel-card">
          <h2 className="fuel-section-title">{t("firstDay.stepsTitle")}</h2>
          <ol className="fuel-steps">
            {progress.steps.map((step, index) => {
              const isNext = nextStep && step.key === nextStep.key;
              const link = STEP_LINKS[step.key];
              const canAct = link && (step.key === "first_dips" || isAdmin || (step.key === "history_import" && canCorrectFuel(user?.role)));
              return (
                <li key={step.key} className={`fuel-step${step.done ? " is-done" : ""}${isNext ? " is-next" : ""}`}>
                  <span className="fuel-step__mark" aria-hidden="true">
                    {step.done ? <CheckIcon sx={{ fontSize: 16 }} /> : index + 1}
                  </span>
                  <span className="fuel-step__text">
                    <strong>{t(`firstDay.steps.${step.key}`)}</strong>
                    <span>{stepDetail(step)}</span>
                  </span>
                  {step.done ? (
                    <span className="fuel-pill is-green">{t("common.done")}</span>
                  ) : step.available === false ? (
                    <span className="fuel-pill is-gray">{t("common.comingPhase2")}</span>
                  ) : canAct ? (
                    <Link className={`fuel-btn is-small${isNext ? " is-warn" : ""}`} to={link}>
                      {t("common.add")}
                    </Link>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </div>

        <div className="fuel-stack">
          <div className="fuel-card">
            <div className="fuel-card-label">{t("firstDay.dispensed")}</div>
            {progress.fills > 0 ? (
              <>
                <div className="fuel-big-number">{n(progress.litres, 0)} {t("units.l")}</div>
                <div className="fuel-note">
                  {t("firstDay.fillsPassing", { fills: n(progress.fills, 0), pct: n(progress.fills_passing_pct, 0) })}
                </div>
              </>
            ) : (
              <div className="fuel-card-title">{t("firstDay.noFills")}</div>
            )}
          </div>
          <div className="fuel-card is-dashed">
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <span className="fuel-card-label">{t("firstDay.rateTitle")}</span>
              <span className="fuel-pill is-blue">{collected} / {required}</span>
            </div>
            <div className="fuel-card-title">{t("firstDay.rateWaiting")}</div>
            <div className="fuel-note">{t("firstDay.rateWaitingText", { total: required })}</div>
          </div>
          <div className={`fuel-card${stock?.tanks_checked_today ? "" : " is-dashed"}`}>
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <span className="fuel-card-label">{t("firstDay.reconTitle")}</span>
              {stock?.tanks_checked_today ? (
                <span className={`fuel-pill ${stock.tanks_within_today === stock.tanks_checked_today ? "is-green" : "is-orange"}`}>
                  {stock.tanks_within_today} / {stock.tanks_checked_today}
                </span>
              ) : null}
            </div>
            <div className="fuel-note">
              {stock?.tanks_checked_today
                ? t("firstDayP2.reconText", { within: stock.tanks_within_today, checked: stock.tanks_checked_today })
                : t("firstDayP2.reconNone")}
            </div>
            <div><Link className="fuel-btn is-small" to="/app/fuel/tanks">{t("firstDayP2.openTanks")}</Link></div>
          </div>
          <div className="fuel-card is-dashed">
            <div className="fuel-card-label">{t("firstDay.tonnesTitle")}</div>
            <div className="fuel-note">{t("firstDay.tonnesText")}</div>
          </div>
        </div>
      </section>

      <section className="fuel-grid">
        <div className="fuel-card">
          <h2 className="fuel-section-title">{t("firstDay.chartTitle")}</h2>
          <DailyChart
            daily={progress.daily}
            endLabel={
              baselineReady || !progress.first_fill_date
                ? day(progress.daily[progress.daily.length - 1]?.date)
                : t("firstDay.chartReady", { date: day(addDays(progress.first_fill_date, required - 1)) })
            }
            t={t}
            day={day}
            n={n}
          />
          <div className="fuel-note">{t("firstDay.chartNote")}</div>
        </div>
        <div className="fuel-card">
          <h2 className="fuel-section-title">{t("tx.title")}</h2>
          <div className="fuel-card-title">
            {progress.needs_review > 0
              ? t("firstDay.needsReview", { n: progress.needs_review })
              : t("firstDay.fillsPassing", { fills: n(progress.fills, 0), pct: n(progress.fills_passing_pct ?? 100, 0) })}
          </div>
          <div>
            <Link className="fuel-btn" to={progress.needs_review > 0 ? "/app/fuel/transactions?status=needs_review" : "/app/fuel/transactions"}>
              {t("firstDay.openTransactions")}
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}

export default FuelFirstDay;
