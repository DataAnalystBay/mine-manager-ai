import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getOverview } from "../../api/dataApi";
import { Bar, DataPage, Kpi, SourceStatus } from "./DataUi";
import { monthLabel, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Data health: what arrived, what is missing, what needs fixing. */

const SHOWN_DAYS = 6;

function DataOverview() {
  const { t, n, day, dateTime, localInput, isMongolian, datasetName, sourceName, errorText, dayFull } = useDataText();
  const { canUse } = useDataAccess();
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [state, setState] = useState({ month: null, data: null, error: null });

  useEffect(() => {
    if (!canUse) return undefined;
    let active = true;
    getOverview(month)
      .then((data) => active && setState({ month, data, error: null }))
      .catch((error) => active && setState({ month, data: null, error }));
    return () => {
      active = false;
    };
  }, [month, canUse]);

  const data = state.data;
  const sources = data?.sources || [];
  const ok = sources.filter((s) => s.status === "ok").length;
  const late = sources.filter((s) => s.status === "late").length;
  const never = sources.filter((s) => s.status === "never").length;
  const quality = data?.quality || [];
  const expected = quality.reduce((sum, q) => sum + q.expected, 0);
  const present = quality.reduce((sum, q) => sum + q.present, 0);
  const completeness = expected ? Math.round((present / expected) * 1000) / 10 : null;
  const attention = sources.filter((s) => s.status === "late" || s.status === "error" || (s.status === "never" && s.expected === "daily"));
  const lastDay = Object.fromEntries(sources.map((s) => [s.key, s.last_day]));
  const label = monthLabel(month, isMongolian);

  return (
    <DataPage
      title={t("overview.title")}
      subtitle={t("overview.subtitle")}
      actions={
        <label className="fuel-field" style={{ minWidth: 170 }}>
          {t("common.month")}
          <input className="fuel-input" type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        </label>
      }
    >
      {state.error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div> : null}
      {!data && !state.error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
      {data ? (
        <div className="fuel-stack" style={{ opacity: state.month === month ? 1 : 0.6 }}>
          <div className="data-kpis">
            <Kpi label={t("overview.kpiSources")} value={`${ok} / ${sources.length}`} line={t("overview.kpiSourcesLine", { late, never })} tone={late ? "warn" : null} />
            <Kpi label={t("overview.kpiCompleteness")} value={completeness === null ? "—" : `${n(completeness, 1)}%`} line={t("overview.kpiCompletenessLine")} tone={completeness !== null && completeness < 95 ? "warn" : null} />
            <Kpi label={t("overview.kpiErrors")} value={n(data.issues.errors, 0)} line={t("overview.kpiErrorsLine", { n: data.issues.waiting_imports })} tone={data.issues.errors ? "warn" : null} />
            <Kpi label={t("overview.kpiWarnings")} value={n(data.issues.warnings, 0)} line={t("overview.kpiWarningsLine")} />
          </div>

          {quality.length ? (
            <div className="fuel-card">
              <h2 className="fuel-section-title">{t("overview.reportsTitle", { month: label })}</h2>
              <div className="fuel-table-wrap">
                <table className="fuel-table">
                  <thead>
                    <tr>
                      <th>{t("overview.cols.dataset")}</th>
                      <th>{t("overview.cols.complete")}</th>
                      <th className="is-num">{t("overview.cols.days")}</th>
                      <th>{t("overview.cols.missing")}</th>
                      <th>{t("overview.cols.last")}</th>
                      <th aria-label={t("overview.import")} />
                    </tr>
                  </thead>
                  <tbody>
                    {quality.map((q) => (
                      <tr key={q.dataset}>
                        <td><strong>{datasetName(q.dataset)}</strong></td>
                        <td>
                          {!q.started ? <span className="fuel-row-sub">{t("overview.noData")}</span>
                            : q.score === null ? <span className="fuel-row-sub">{t("overview.notDue")}</span>
                              : <Bar pct={q.score} />}
                        </td>
                        <td className="is-num">
                          {q.started ? `${q.present} / ${q.expected}` : "—"}
                          {q.every === "monthly" ? <div className="fuel-row-sub">{t("overview.monthly")}</div> : null}
                        </td>
                        <td>
                          {q.missing.length ? (
                            <div className="data-days">
                              {q.missing.slice(0, SHOWN_DAYS).map((d) => (
                                <span key={d} className="data-day">{q.every === "monthly" ? monthLabel(d.slice(0, 7), isMongolian) : day(d)}</span>
                              ))}
                              {q.missing.length > SHOWN_DAYS ? <span className="data-day">{t("overview.moreMissing", { n: q.missing.length - SHOWN_DAYS })}</span> : null}
                            </div>
                          ) : q.started ? <span className="fuel-row-sub">{t("overview.noneMissing")}</span> : "—"}
                        </td>
                        <td>{lastDay[q.dataset] ? dayFull(lastDay[q.dataset]) : "—"}</td>
                        <td><Link className="fuel-btn is-small" to={`/app/data/imports?dataset=${q.dataset}`}>{t("overview.import")}</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fuel-note" style={{ marginBottom: 0 }}>{t("overview.missingRule")}</p>
            </div>
          ) : null}

          <div className="fuel-grid">
            <div className="fuel-card">
              <h2 className="fuel-section-title">{t("overview.attention")}</h2>
              {attention.length ? (
                <div style={{ display: "grid", gap: 8 }}>
                  {attention.map((s) => (
                    <div key={s.key} style={{ display: "flex", justifyContent: "space-between", gap: 10, alignItems: "center", fontSize: 13 }}>
                      <span>
                        <strong>{sourceName(s.key)}</strong>
                        <span className="fuel-row-sub"> · {s.module === "core" && s.last_day ? dayFull(s.last_day) : s.last_at ? dateTime(s.last_at) : t("sources.statuses.never")}</span>
                      </span>
                      <SourceStatus source={s} />
                    </div>
                  ))}
                  <Link to="/app/data/sources" style={{ fontWeight: 800, fontSize: 13 }}>{t("nav.sources")} →</Link>
                </div>
              ) : <div className="fuel-empty">{t("overview.allGood")}</div>}
            </div>

            {data.fuel || data.dispatch ? (
              <div className="fuel-card">
                <h2 className="fuel-section-title">{t("overview.modulesTitle")}</h2>
                <div style={{ display: "grid", gap: 14 }}>
                  {data.fuel ? (
                    <div style={{ display: "grid", gap: 4 }}>
                      <strong>{t("overview.fuel")}</strong>
                      <span className="fuel-row-sub" style={{ fontSize: 13 }}>
                        {t("overview.fuelLine", {
                          records: n(data.fuel.records, 0),
                          pct: data.fuel.passing_pct === null ? "—" : n(data.fuel.passing_pct, 0),
                          review: n(data.fuel.needs_review, 0),
                          dips: n(data.fuel.missing_dip_days, 0),
                        })}
                      </span>
                      <Link to="/app/fuel/import" style={{ fontWeight: 800, fontSize: 13 }}>{t("overview.openFuel")} →</Link>
                    </div>
                  ) : null}
                  {data.dispatch ? (
                    <div style={{ display: "grid", gap: 4 }}>
                      <strong>{t("overview.dispatch")}</strong>
                      <span className="fuel-row-sub" style={{ fontSize: 13 }}>
                        {t("overview.dispatchLine", {
                          trips: n(data.dispatch.trips, 0),
                          pct: data.dispatch.passing_pct === null ? "—" : n(data.dispatch.passing_pct, 0),
                          review: n(data.dispatch.needs_review, 0),
                        })}
                      </span>
                      <Link to="/app/dispatch/trips" style={{ fontWeight: 800, fontSize: 13 }}>{t("overview.openDispatch")} →</Link>
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataOverview;
