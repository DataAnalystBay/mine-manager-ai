import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import CheckIcon from "@mui/icons-material/Check";
import ExpandLessIcon from "@mui/icons-material/ExpandLess";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";

import { downloadTemplate, getSetup, listDatasets, listPeople, listSources, markSetupStep, updateSource } from "../../api/dataApi";
import { Card, Check, Chip, DataPage, ErrorBar, Loading, MessageBar } from "./DataUi";
import { dueText, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · First day at a new site (Target Design v1, board 03):
 * six setup steps worked out from the site's data. A Mine Manager or above
 * can set owners and emails here, or mark a step done by hand.
 */

const LINKS = {
  sources: "/app/data/sources",
  master_data: "/app/data/master-data",
  owners: "/app/data/sources",
  first_week: "/app/data/health",
};

function StepSummary({ step, t, fullDate }) {
  const f = step.facts;
  const key = `firstDay.steps.${step.key}`;
  if (step.key === "sources") return t(`${key}.summary`, { n: f.count });
  if (step.key === "master_data") return f.active ? t(`${key}.summary`, { active: f.active, complete: f.complete }) : t(`${key}.summaryEmpty`);
  if (step.key === "owners") return t(`${key}.summary`, { owned: f.owned, total: f.total });
  if (step.key === "history") return f.first_day ? t(`${key}.summaryDone`, { date: fullDate(f.first_day) }) : t(`${key}.summary`);
  if (step.key === "alerts") return f.with_account ? t(`${key}.summary`, { on: f.on, n: f.with_account }) : t(`${key}.summaryNone`);
  return t(`${key}.summary`, { date: fullDate(f.due) });
}

function OwnerTable({ sources, people, canManage, busy, onOwner, t, sourceName }) {
  const roleName = (role) => t(`sources.roles.${role}`);
  return (
    <div className="dp-table-wrap">
      <table className="dp-table data-setup__owners">
        <thead>
          <tr>
            <th>{t("sources.cols.source")}</th>
            <th>{t("sources.cols.owner")}</th>
            <th>{t("sources.cols.expected")}</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((source) => {
            const value = source.owner_user_id ? `u:${source.owner_user_id}` : source.owner_name ? "text" : "";
            const known = people.some((p) => p.id === source.owner_user_id);
            return (
              <tr key={source.key}>
                <td>
                  {sourceName(source.key)}
                  <div className="dp-muted">{t(`sources.modules.${source.module}`)}</div>
                  <div className="dp-muted data-setup__inline">
                    {t(`sources.expected.${source.expected}`)}{source.expected !== "none" ? ` · ${dueText(t, source)}` : ""}
                  </div>
                </td>
                <td>
                  {canManage ? (
                    <select className={`dp-select${value ? "" : " data-setup__unowned"}`} value={value} disabled={busy}
                      aria-label={t("firstDay.ownerFor", { source: sourceName(source.key) })}
                      onChange={(e) => onOwner(source, e.target.value)}>
                      <option value="">{t("firstDay.choose")}</option>
                      {people.map((p) => (
                        <option key={p.id} value={`u:${p.id}`}>
                          {p.name}{p.role ? ` · ${roleName(p.role)}` : ""}{p.has_email ? "" : ` · ${t("sources.noEmail")}`}
                        </option>
                      ))}
                      {source.owner_user_id && !known ? <option value={value}>{source.owner_name || `#${source.owner_user_id}`}</option> : null}
                      {!source.owner_user_id && source.owner_name ? <option value="text">{source.owner_name}</option> : null}
                    </select>
                  ) : source.owner_name || <span className="dp-muted">{t("sources.noOwner")}</span>}
                </td>
                <td>
                  {t(`sources.expected.${source.expected}`)}
                  {source.expected !== "none" ? <div className="dp-muted">{dueText(t, source)}</div> : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function DataFirstDay() {
  const { t, day, isMongolian, errorText, datasetName, sourceName } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [state, setState] = useState({ setup: null, sources: [], people: [], datasets: [], error: null });
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  const fullDate = useCallback((value) => {
    if (!value) return "—";
    const year = String(value).slice(0, 4);
    return isMongolian ? `${year}.${day(value)}` : `${day(value)} ${year}`;
  }, [day, isMongolian]);

  const load = useCallback(() => Promise.all([
    getSetup(),
    listSources(),
    canManage ? listPeople().catch(() => []) : Promise.resolve([]),
    listDatasets().catch(() => []),
  ]).then(([setup, sources, people, datasets]) => {
    setState({ setup, sources, people, datasets, error: null });
    setOpen((current) => current ?? (setup.steps.find((s) => !s.done)?.key || null));
  }), [canManage]);

  useEffect(() => {
    if (!canUse) return;
    load().catch((error) => setState((s) => ({ ...s, error })));
  }, [canUse, load]);

  const run = async (work) => {
    setBusy(true);
    setMessage(null);
    try {
      await work();
      await load();
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const mark = (step, done) => run(() => markSetupStep(step, done));

  const setOwner = (source, value) => {
    if (value === "text") return;
    const person = state.people.find((p) => `u:${p.id}` === value);
    run(() => updateSource(source.id, person ? { owner_user_id: person.id, owner_name: person.name } : { owner_user_id: null, owner_name: "" }));
  };

  const owned = state.sources.filter((s) => s.owner_user_id);
  const setAlerts = (on) => run(() => Promise.all(owned.map((s) => updateSource(s.id, { alert_enabled: on }))));

  const setup = state.setup;
  const pct = setup ? Math.round((setup.done / setup.total) * 100) : 0;
  const preview = state.sources.filter((s) => s.expected !== "none").slice(0, 4);

  const body = (step) => {
    const key = `firstDay.steps.${step.key}`;
    const f = step.facts;
    return (
      <>
        <p className="data-setup__text">{t(`${key}.body`)}</p>
        {step.key === "owners" ? (
          <OwnerTable sources={state.sources} people={state.people} canManage={canManage} busy={busy} onOwner={setOwner} t={t} sourceName={sourceName} />
        ) : null}
        {step.key === "history" ? (
          <div className="data-setup__options">
            <div className="data-alertbox">
              <strong>{t(`${key}.templateTitle`)}</strong>
              <span className="dp-muted">{t(`${key}.templateLine`)}</span>
              <div className="data-actions">
                {state.datasets.map((d) => (
                  <button key={d.key} type="button" className="dp-btn dp-btn--outline" onClick={() => downloadTemplate(d.key).catch((err) => setMessage(errorText(err)))}>
                    {t(`${key}.template`, { report: datasetName(d.key) })}
                  </button>
                ))}
              </div>
            </div>
            <div className="data-alertbox">
              <strong>{t(`${key}.skipTitle`)}</strong>
              <span className="dp-muted">{t(`${key}.skipLine`)}</span>
            </div>
          </div>
        ) : null}
        {step.key === "alerts" ? (
          <div className="data-alertbox">
            <Check label={t(`${key}.toggle`, { n: f.with_account })} checked={f.with_account > 0 && f.on === f.with_account}
              disabled={!canManage || busy || !f.with_account} onChange={setAlerts} />
            <span className="dp-muted">{t(`${key}.note`)}</span>
          </div>
        ) : null}
        <div className="data-actions">
          {step.key === "history" ? <Link className="dp-btn dp-btn--primary" to="/app/data/imports">{t(`${key}.upload`)}</Link> : null}
          {LINKS[step.key] ? <Link className="dp-btn" to={LINKS[step.key]}>{t(`${key}.link`)}</Link> : null}
          {canManage && step.markable && !step.done ? (
            <button type="button" className="dp-btn dp-btn--outline" disabled={busy} onClick={() => mark(step.key, true)}>
              {step.key === "history" ? t(`${key}.skip`) : t("firstDay.markDone")}
            </button>
          ) : null}
        </div>
        {step.marked_by && !step.automatic ? (
          <div className="data-setup__marked dp-muted">
            {t("firstDay.markedBy", { name: step.marked_by, date: fullDate(step.marked_at?.slice(0, 10)) })}
            {canManage ? <button type="button" className="dp-btn" disabled={busy} onClick={() => mark(step.key, false)}>{t("firstDay.undoMark")}</button> : null}
          </div>
        ) : null}
      </>
    );
  };

  return (
    <DataPage
      title={t("firstDay.title")}
      subtitle={setup ? t("firstDay.subtitle", { date: fullDate(setup.started) }) : null}
      layer={t("firstDay.layer")}
      badge={<Chip tone="info">{t("firstDay.badge")}</Chip>}
    >
      <ErrorBar error={state.error} />
      {!setup && !state.error ? <Loading /> : null}
      {setup ? (
        <div className="dp-split">
          <div className="dp-split__main data-stack">
            <Card flush>
              <div className="data-setup__progress">
                <div className="data-setup__count">
                  <strong>{t("firstDay.progress", { done: setup.done, total: setup.total })}</strong>
                  <span className="dp-muted">{pct}%</span>
                </div>
                <div className="data-setup__track" role="progressbar" aria-valuemin={0} aria-valuemax={setup.total} aria-valuenow={setup.done}
                  aria-label={t("firstDay.progress", { done: setup.done, total: setup.total })}>
                  <span style={{ width: `${pct}%` }} />
                </div>
              </div>
              {setup.complete ? <div className="dp-card__body"><MessageBar tone="success">{t("firstDay.complete")}</MessageBar></div> : null}
              {!canManage ? <div className="dp-card__body"><MessageBar tone="info">{t("firstDay.managersOnly")}</MessageBar></div> : null}
              {message ? <div className="dp-card__body"><MessageBar tone="error">{message}</MessageBar></div> : null}
              <ol className="data-setup">
                {setup.steps.map((step) => {
                  const isOpen = open === step.key;
                  return (
                    <li key={step.key} className={`data-setup__step${step.done ? " is-done" : ""}${isOpen ? " is-open" : ""}`}>
                      <button type="button" className="data-setup__head" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : step.key)}>
                        <span className="data-setup__n" aria-hidden="true">{step.done ? <CheckIcon fontSize="inherit" /> : step.n}</span>
                        <span className="data-setup__titles">
                          <strong>{t(`firstDay.steps.${step.key}.title`)}</strong>
                          <span className="dp-muted"><StepSummary step={step} t={t} fullDate={fullDate} /></span>
                        </span>
                        {step.done ? <Chip tone="ok">{t("firstDay.done")}</Chip> : null}
                        {isOpen ? <ExpandLessIcon fontSize="small" aria-hidden="true" /> : <ExpandMoreIcon fontSize="small" aria-hidden="true" />}
                      </button>
                      {isOpen ? <div className="data-setup__body">{body(step)}</div> : null}
                    </li>
                  );
                })}
              </ol>
            </Card>
          </div>
          <div className="dp-split__side data-stack">
            <Card title={t("firstDay.previewTitle")}>
              <div className="data-setup__preview">
                {preview.map((source) => (
                  <div key={source.key} className="data-setup__previewrow">
                    <span className="dp-muted">{sourceName(source.key)}</span>
                    <div className="data-strip" aria-hidden="true">
                      {Array.from({ length: 12 }, (_, i) => <span key={i} className={`data-cell data-cell--${i === 11 ? "waiting" : "not_started"}`} />)}
                    </div>
                  </div>
                ))}
              </div>
              <ul className="data-legend data-setup__legend">
                <li><span className="data-cell data-cell--not_started" aria-hidden="true" />{t("firstDay.previewNotStarted")}</li>
                <li><span className="data-cell data-cell--waiting" aria-hidden="true" />{t("firstDay.previewWaiting")}</li>
              </ul>
              <p className="dp-muted data-setup__text">{t("firstDay.previewLine")}</p>
            </Card>
            <Card title={t("firstDay.helpTitle")}>
              <p className="data-setup__text">{t("firstDay.helpLine")}</p>
              <Link to="/app/data/kpis">{t("firstDay.helpKpis")}</Link>
            </Card>
          </div>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataFirstDay;
