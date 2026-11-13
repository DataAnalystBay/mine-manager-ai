import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getOverview } from "../../api/dataApi";
import { Bar, Card, DataPage, ErrorBar, Kpi, Loading, SourceStatus } from "./DataUi";
import { monthLabel, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Data health: what arrived, what is missing, what needs fixing. */

const SHOWN_DAYS = 6;

function DataOverview() {
  const { t, n, day, dateTime, localInput, isMongolian, datasetName, sourceName, dayFull } = useDataText();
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
      layer={t("layers.all")}
      actions={
        <label className="dp-inline-field">
          {t("common.month")}
          <input className="dp-input dp-select--inline" type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
        </label>
      }
    >
      <ErrorBar error={state.error} />
      {!data && !state.error ? <Loading /> : null}
      {data ? (
        <div className="data-stack" style={{ opacity: state.month === month ? 1 : 0.6 }}>
          <div className="data-kpis">
            <Kpi label={t("overview.kpiSources")} value={`${ok} / ${sources.length}`} line={t("overview.kpiSourcesLine", { late, never })} />
            <Kpi label={t("overview.kpiCompleteness")} value={completeness === null ? "—" : `${n(completeness, 1)}%`} line={t("overview.kpiCompletenessLine")} />
            <Kpi label={t("overview.kpiErrors")} value={n(data.issues.errors, 0)} line={t("overview.kpiErrorsLine", { n: data.issues.waiting_imports })} />
            <Kpi label={t("overview.kpiWarnings")} value={n(data.issues.warnings, 0)} line={t("overview.kpiWarningsLine")} />
          </div>

          {quality.length ? (
            <Card title={t("overview.reportsTitle", { month: label })} flush note={t("overview.missingRule")}>
              <div className="dp-table-wrap">
                <table className="dp-table">
                  <thead>
                    <tr>
                      <th>{t("overview.cols.dataset")}</th>
                      <th>{t("overview.cols.complete")}</th>
                      <th className="num">{t("overview.cols.days")}</th>
                      <th>{t("overview.cols.missing")}</th>
                      <th>{t("overview.cols.last")}</th>
                      <th><span className="dp-sr-only">{t("overview.import")}</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {quality.map((q) => (
                      <tr key={q.dataset}>
                        <td><strong>{datasetName(q.dataset)}</strong></td>
                        <td>
                          {!q.started ? <span className="dp-muted">{t("overview.noData")}</span>
                            : q.score === null ? <span className="dp-muted">{t("overview.notDue")}</span>
                              : <Bar pct={q.score} />}
                        </td>
                        <td className="num">
                          {q.started ? `${q.present} / ${q.expected}` : "—"}
                          {q.every === "monthly" ? <div className="dp-muted">{t("overview.monthly")}</div> : null}
                        </td>
                        <td>
                          {q.missing.length ? (
                            <div className="data-days">
                              {q.missing.slice(0, SHOWN_DAYS).map((d) => (
                                <span key={d} className="data-day">{q.every === "monthly" ? monthLabel(d.slice(0, 7), isMongolian) : day(d)}</span>
                              ))}
                              {q.missing.length > SHOWN_DAYS ? <span className="data-day">{t("overview.moreMissing", { n: q.missing.length - SHOWN_DAYS })}</span> : null}
                            </div>
                          ) : q.started ? <span className="dp-muted">{t("overview.noneMissing")}</span> : "—"}
                        </td>
                        <td>{lastDay[q.dataset] ? dayFull(lastDay[q.dataset]) : "—"}</td>
                        <td><Link className="dp-btn dp-btn--outline" to={`/app/data/imports?dataset=${q.dataset}`}>{t("overview.import")}</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          ) : null}

          <div className="dp-grid2">
            <Card title={t("overview.attention")} actions={<Link to="/app/data/sources">{t("nav.sources")}</Link>} flush>
              {attention.length ? (
                <ul className="dp-sources">
                  {attention.map((s) => (
                    <li key={s.key}>
                      <span>
                        <strong>{sourceName(s.key)}</strong>
                        <span className="dp-muted"> · {s.module === "core" && s.last_day ? dayFull(s.last_day) : s.last_at ? dateTime(s.last_at) : t("sources.statuses.never")}</span>
                      </span>
                      <SourceStatus source={s} />
                    </li>
                  ))}
                </ul>
              ) : <div className="dp-empty">{t("overview.allGood")}</div>}
            </Card>

            {data.fuel || data.dispatch ? (
              <Card title={t("overview.modulesTitle")}>
                <div className="data-stack">
                  {data.fuel ? (
                    <div className="data-rule">
                      <strong>{t("overview.fuel")}</strong>
                      <span className="dp-muted">
                        {t("overview.fuelLine", {
                          records: n(data.fuel.records, 0),
                          pct: data.fuel.passing_pct === null ? "—" : n(data.fuel.passing_pct, 0),
                          review: n(data.fuel.needs_review, 0),
                          dips: n(data.fuel.missing_dip_days, 0),
                        })}
                      </span>
                      <Link to="/app/fuel/import">{t("overview.openFuel")}</Link>
                    </div>
                  ) : null}
                  {data.dispatch ? (
                    <div className="data-rule">
                      <strong>{t("overview.dispatch")}</strong>
                      <span className="dp-muted">
                        {t("overview.dispatchLine", {
                          trips: n(data.dispatch.trips, 0),
                          pct: data.dispatch.passing_pct === null ? "—" : n(data.dispatch.passing_pct, 0),
                          review: n(data.dispatch.needs_review, 0),
                        })}
                      </span>
                      <Link to="/app/dispatch/trips">{t("overview.openDispatch")}</Link>
                    </div>
                  ) : null}
                </div>
              </Card>
            ) : null}
          </div>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataOverview;
