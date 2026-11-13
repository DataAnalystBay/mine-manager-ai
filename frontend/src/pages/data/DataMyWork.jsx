import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getMyWork } from "../../api/dataApi";
import useAuth from "../../hooks/useAuth";
import { Strip, TodoList } from "./DataGrid";
import { BatchStatus, Card, Chip, DataPage, ErrorBar, Kpi, Loading, SourceStatus, ViewTabs } from "./DataUi";
import { dueText, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · My work (Target Design v1, board 01b). A
 * Superintendent sees what is waiting on the reports they own; Mine
 * Managers and above see the decisions waiting on them for the site.
 */

function pct(part, whole) {
  return whole ? Math.round((part / whole) * 100) : null;
}

function SourcesTable({ data }) {
  const { t, sourceName, day, dateTime, dayFull } = useDataText();
  const labels = (row) => (row.expected === "monthly" ? data.months.map((m) => `${m.slice(0, 4)}.${m.slice(5)}`) : data.days.map((d) => day(d)));
  return (
    <div className="dp-table-wrap">
      <table className="dp-table">
        <thead>
          <tr>
            <th>{t("myWork.cols.source")}</th>
            <th>{t("myWork.cols.due")}</th>
            <th style={{ minWidth: 220 }}>{t("myWork.cols.strip")}</th>
            <th>{t("myWork.cols.last")}</th>
            <th>{t("myWork.cols.status")}</th>
            {data.role === "manager" ? <th>{t("myWork.cols.owner")}</th> : null}
          </tr>
        </thead>
        <tbody>
          {data.sources.map((row) => (
            <tr key={row.key}>
              <td>
                <strong>{sourceName(row.key)}</strong>
                <div className="dp-muted">{t(`sources.modules.${row.module}`)} · {t(`sources.kinds.${row.kind}`)}</div>
              </td>
              <td>{dueText(t, row)}</td>
              <td>{row.mode === "off" ? <span className="dp-muted">{t("overview.gridOff")}</span> : <Strip row={row} labels={labels(row)} />}</td>
              <td>{row.module === "core" && row.last_day ? dayFull(row.last_day) : row.last_at ? dateTime(row.last_at) : "—"}</td>
              <td><SourceStatus source={row} /></td>
              {data.role === "manager" ? <td>{row.owner_name || <span className="dp-muted">{t("sources.noOwner")}</span>}</td> : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UploadCard({ data }) {
  const { t } = useDataText();
  const core = data.sources.find((s) => s.module === "core");
  return (
    <Card title={t("myWork.uploadTitle")}>
      <div className="data-stack">
        <span className="dp-muted">{t("myWork.uploadHint")}</span>
        <div className="data-actions">
          <Link className="dp-btn dp-btn--primary" to={core ? `/app/data/imports?dataset=${core.key}` : "/app/data/imports"}>{t("myWork.uploadOpen")}</Link>
          <Link className="dp-btn dp-btn--outline" to="/app/data/phone">{t("myWork.phoneLink")}</Link>
        </div>
        <span className="dp-muted">{t("myWork.dueNote")}</span>
      </div>
    </Card>
  );
}

function TeamCard({ team }) {
  const { t } = useDataText();
  return (
    <Card title={t("myWork.teamTitle")} note={t("myWork.teamHint")}>
      {team.length ? (
        <ul className="data-team">
          {team.map((person) => {
            const value = pct(person.on_time, person.expected);
            return (
              <li key={person.owner_name}>
                <div className="data-team__top">
                  <strong>{person.owner_name}</strong>
                  <span className={value !== null && value < 90 ? "is-short" : ""}>{person.on_time} / {person.expected}</span>
                </div>
                <div className="data-bar" aria-hidden="true"><span style={{ width: `${value ?? 0}%` }} /></div>
              </li>
            );
          })}
        </ul>
      ) : <span className="dp-muted">{t("myWork.teamNone")}</span>}
    </Card>
  );
}

function Recent({ data }) {
  const { t, n, dateTime, datasetName, sourceName } = useDataText();
  const items = data.role === "manager" ? data.recent : data.imports;
  if (!items.length) return <div className="dp-empty">{t("myWork.recentNone")}</div>;
  return (
    <ul className="data-activity">
      {data.role === "manager"
        ? items.map((item, i) => (
          <li key={`${item.kind}-${i}`}>
            <span className="dp-muted">{dateTime(item.when)}</span>
            <span><strong>{item.by || "—"}</strong> · {t(`myWork.recent.${item.kind}`, { file: item.file, source: item.source ? sourceName(item.source) : "" })}</span>
          </li>
        ))
        : items.map((item) => (
          <li key={item.id}>
            <span className="dp-muted">{dateTime(item.when)}</span>
            <span>
              <strong>{item.filename}</strong> · {datasetName(item.dataset)} · <BatchStatus status={item.status} />
              {item.summary?.rows !== undefined ? <span className="dp-muted"> · {t("imports.resultLine", { new: n(item.summary.new_days || 0, 0), changed: n(item.summary.changed_days || 0, 0) })}</span> : null}
            </span>
          </li>
        ))}
    </ul>
  );
}

function DataMyWork() {
  const { t, n } = useDataText();
  const { user } = useAuth();
  const { canUse } = useDataAccess();
  const [state, setState] = useState({ data: null, error: null });

  useEffect(() => {
    if (!canUse) return undefined;
    let active = true;
    getMyWork()
      .then((data) => active && setState({ data, error: null }))
      .catch((error) => active && setState({ data: null, error }));
    return () => {
      active = false;
    };
  }, [canUse]);

  const data = state.data;
  const manager = data?.role === "manager";
  const name = user?.full_name || user?.email || "";
  const role = (user?.role || "").toLowerCase().replace(/[_-]/g, " ");

  return (
    <DataPage
      title={t("myWork.title")}
      badge={role ? <Chip>{t(`sources.roles.${role}`)}</Chip> : null}
      subtitle={data ? t(manager ? "myWork.greetingManager" : "myWork.greetingSuper", { name, n: data.tasks.length }) : null}
      layer={t("layers.sources")}
      actions={<ViewTabs current="mine" />}
    >
      <ErrorBar error={state.error} />
      {!data && !state.error ? <Loading /> : null}
      {data ? (
        <div className="data-stack">
          <div className="data-kpis">
            {manager ? (
              <>
                <Kpi label={t("myWork.cardDecisions")} value={n(data.tasks.length, 0)} />
                <Kpi label={t("myWork.cardWatch")} value={n(data.sources.length, 0)} />
                <Kpi label={t("myWork.cardSite")} value={data.site.expected ? `${pct(data.site.on_time, data.site.expected)}%` : "—"}
                  line={t("myWork.cardOnTimeLine", { late: data.site.late, missing: data.site.missing })} />
              </>
            ) : (
              <>
                <Kpi label={t("myWork.cardTodo")} value={n(data.tasks.length, 0)} />
                <Kpi label={t("myWork.cardMine")} value={n(data.sources.length, 0)} />
                <Kpi label={t("myWork.cardOnTime")} value={data.on_time.expected ? `${data.on_time.on_time} / ${data.on_time.expected}` : "—"}
                  line={t("myWork.cardOnTimeLine", { late: data.on_time.late, missing: data.on_time.missing })} />
              </>
            )}
          </div>

          <div className="dp-split">
            <div className="dp-split__main">
              <Card title={t(manager ? "myWork.listManager" : "myWork.listSuper")} flush>
                <TodoList items={data.tasks} emptyText={t(manager ? "myWork.doneManager" : "myWork.doneSuper")} />
              </Card>
            </div>
            <div className="dp-split__side">
              {manager ? <TeamCard team={data.team} /> : <UploadCard data={data} />}
            </div>
          </div>

          <Card title={t(manager ? "myWork.sourcesManager" : "myWork.sourcesSuper")} flush>
            {data.sources.length ? <SourcesTable data={data} /> : <div className="dp-empty">{t(manager ? "myWork.noWatch" : "myWork.noSources")}</div>}
          </Card>

          <Card title={t(manager ? "myWork.recentManager" : "myWork.recentSuper")} actions={<Link to={manager ? "/app/data/history" : "/app/data/imports"}>{t(manager ? "nav.history" : "nav.imports")}</Link>} flush>
            <Recent data={data} />
          </Card>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataMyWork;
