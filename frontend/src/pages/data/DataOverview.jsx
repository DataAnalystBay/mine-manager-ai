import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getGrid, getHistory, getOverview, getSetup, getTodo } from "../../api/dataApi";
import { BandBars, DailyGrid, GridLegend, MonthGrid, TodoList } from "./DataGrid";
import { Card, Chip, DataPage, ErrorBar, Kpi, Loading, MessageBar, ViewTabs } from "./DataUi";
import { monthLabel, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · Data health (Target Design v1, board 01): one ranked
 * "to do today" list, four KPIs, every source day by day (and monthly
 * reports month by month), and the latest published changes.
 */

const ACTIONS = { created: "ok", updated: "info", restored: "warn", removed: "bad" };

/*
 * Core reports received ÷ expected for the chosen month. A mine whose Core
 * reports come monthly has nothing due in the current month yet, so it
 * shows the latest month that is due instead.
 */
function coreCompleteness(quality, grid) {
  const expected = quality.reduce((sum, q) => sum + q.expected, 0);
  const present = quality.reduce((sum, q) => sum + q.present, 0);
  if (expected || !grid) return { expected, present, dueMonth: null };
  const rows = grid.monthly.filter((r) => r.module === "core");
  let index = -1;
  grid.months.forEach((_, i) => {
    if (rows.some((r) => ["ok", "late", "missing"].includes(r.cells[i]))) index = i;
  });
  if (index < 0) return { expected: 0, present: 0, dueMonth: null };
  return {
    expected: rows.length,
    present: rows.filter((r) => r.cells[index] === "ok" || r.cells[index] === "late").length,
    dueMonth: grid.months[index],
  };
}

function DataOverview() {
  const { t, n, localInput, isMongolian, datasetName, dateTime, dayFull } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [state, setState] = useState({ month: null, data: null, error: null });
  const [setup, setSetup] = useState(null);

  // A new site: show the first-day steps until they are all done (board 03).
  useEffect(() => {
    if (!canManage) return undefined;
    let active = true;
    getSetup().then((value) => active && setSetup(value)).catch(() => {});
    return () => {
      active = false;
    };
  }, [canManage]);

  useEffect(() => {
    if (!canUse) return undefined;
    let active = true;
    const [year, mon] = month.split("-").map(Number);
    const last = new Date(year, mon, 0).getDate();
    Promise.all([
      getOverview(month),
      getGrid({ month }),
      getTodo(),
      getHistory({ from: `${month}-01`, to: `${month}-${String(last).padStart(2, "0")}` }),
      getHistory({}),
    ])
      .then(([overview, grid, todo, monthChanges, recent]) => active && setState({
        month,
        data: { overview, grid, todo, changes: monthChanges.length, recent: recent.slice(0, 6), loadedAt: new Date().toISOString() },
        error: null,
      }))
      .catch((error) => active && setState({ month, data: null, error }));
    return () => {
      active = false;
    };
  }, [month, canUse]);

  const data = state.data;
  const overview = data?.overview;
  const sources = overview?.sources || [];
  const ok = sources.filter((s) => s.status === "ok").length;
  const late = sources.filter((s) => s.status === "late").length;
  const never = sources.filter((s) => s.status === "never" || s.status === "off").length;
  const { expected, present, dueMonth } = coreCompleteness(overview?.quality || [], data?.grid);
  const completeness = expected ? Math.round((present / expected) * 1000) / 10 : null;
  const label = monthLabel(month, isMongolian);
  const bandLabel = monthLabel(dueMonth || month, isMongolian);
  const issues = overview?.issues || { errors: 0, warnings: 0, waiting_imports: 0 };

  return (
    <DataPage
      title={t("overview.title")}
      subtitle={t("overview.subtitle")}
      layer={t("layers.all")}
      actions={
        <>
          <ViewTabs current="site" />
          <label className="dp-inline-field">
            {t("common.month")}
            <input className="dp-input dp-select--inline" type="month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
          </label>
        </>
      }
    >
      <div role="toolbar" aria-label={t("overview.title")} className="dp-commandbar">
        <Link className="dp-btn dp-btn--primary" to="/app/data/imports">{t("sources.upload")}</Link>
        <Link className="dp-btn" to="/app/data/sources">{t("nav.sources")}</Link>
        <Link className="dp-btn" to="/app/data/quality">{t("nav.quality")}</Link>
        <span className="dp-commandbar__spacer" />
        {data ? <span className="dp-commandbar__meta">{dateTime(data.loadedAt)}</span> : null}
      </div>
      <ErrorBar error={state.error} />
      {setup && !setup.complete ? (
        <MessageBar tone="info" action={<Link className="dp-btn dp-btn--primary" to="/app/data/first-day">{t("firstDay.bannerOpen")}</Link>}>
          <span className="data-setup-banner">
            <strong>{t("firstDay.banner", { done: setup.done, total: setup.total })}</strong>
            <span>{t("firstDay.bannerLine")}</span>
          </span>
        </MessageBar>
      ) : null}
      {!data && !state.error ? <Loading /> : null}
      {data ? (
        <div className="data-stack" style={{ opacity: state.month === month ? 1 : 0.6 }}>
          <section className="dp-band" aria-label={t("overview.bandComplete", { month: bandLabel })}>
            <div className="data-band-row">
              <div className="dp-band__fig">
                <span>{t("overview.bandComplete", { month: bandLabel })}</span>
                <strong className="data-band__big">{completeness === null ? "—" : `${n(completeness, 0)}%`}</strong>
                <small>{t("overview.bandLine", { present: n(present, 0), expected: n(expected, 0) })}</small>
              </div>
              <div className="dp-band__fig">
                <span>{t("overview.bandSources")}</span>
                <strong>{ok} / {sources.length}</strong>
                <small>{t("overview.kpiSourcesLine", { late, never })}</small>
              </div>
              <div className="dp-band__fig">
                <span>{t("overview.bandTodo")}</span>
                <strong>{data.todo.length}</strong>
                <small>{t("overview.missingRule")}</small>
              </div>
              <BandBars grid={data.grid} />
            </div>
          </section>

          <Card title={t("overview.todoTitle", { n: data.todo.length })} actions={<span className="dp-muted">{t("overview.todoHint")}</span>} flush>
            <TodoList items={data.todo} />
          </Card>

          <div className="data-kpis">
            <Kpi label={t("overview.kpiSources")} value={`${ok} / ${sources.length}`} line={t("overview.kpiSourcesLine", { late, never })}
              chip={late ? t("sources.statuses.late") : t("sources.statuses.ok")} chipTone={late ? "warn" : "ok"} />
            <Kpi label={t("overview.kpiCompleteness")} value={completeness === null ? "—" : `${n(completeness, 1)}%`} line={t("overview.kpiCompletenessLine")} />
            <Kpi label={t("overview.kpiWaiting")} value={n(issues.waiting_imports, 0)} line={t("overview.kpiWaitingLine", { errors: n(issues.errors, 0), warnings: n(issues.warnings, 0) })}
              chip={issues.errors ? t("severity.error") : null} chipTone="bad" />
            <Kpi label={t("overview.kpiChanges")} value={n(data.changes, 0)} line={t("overview.kpiChangesLine")} />
          </div>

          {data.grid.daily.length ? (
            <Card title={t("overview.gridDaily", { month: label })} flush note={t("overview.missingRule")}>
              <DailyGrid grid={data.grid} />
              <GridLegend />
            </Card>
          ) : null}

          {data.grid.monthly.length ? (
            <Card title={t("overview.gridMonthly")} flush note={t("overview.gridMonthlyNote")}>
              <MonthGrid grid={data.grid} />
            </Card>
          ) : null}

          <Card title={t("overview.activityTitle")} actions={<Link to="/app/data/history">{t("nav.history")}</Link>} flush>
            {data.recent.length ? (
              <ul className="data-activity">
                {data.recent.map((row) => (
                  <li key={row.id}>
                    <span className="dp-muted">{dateTime(row.changed_at)}</span>
                    <span>
                      <strong>{row.changed_by_name || "—"}</strong> · <Chip tone={ACTIONS[row.action]}>{t(`history.actions.${row.action}`)}</Chip>{" "}
                      {datasetName(row.dataset)} · {dayFull(row.record_date)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : <div className="dp-empty">{t("overview.noActivity")}</div>}
          </Card>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataOverview;
