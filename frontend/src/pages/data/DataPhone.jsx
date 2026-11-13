import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import StorageOutlinedIcon from "@mui/icons-material/StorageOutlined";

import { checkImport, createImport, getTodo, listDatasets, publishImport } from "../../api/dataApi";
import { Check, Chip, MessageBar, RuleText } from "./DataUi";
import { useDispatchTheme } from "../dispatch/theme/dispatchTheme";
import { fileProblem, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";
import "./data.css";

/*
 * Data Management on a phone (Target Design v1, board M1): my tasks,
 * then upload -> check -> accept warnings -> publish. Full screen, no
 * sidebar. A file whose columns cannot all be matched is finished on a
 * computer (the mapping screen needs room).
 */

function DataPhone() {
  const [theme] = useDispatchTheme();
  const { t, n, day, dateTime, errorText, datasetName, sourceName } = useDataText();
  const { canUse } = useDataAccess();
  const [screen, setScreen] = useState("home");
  const [tasks, setTasks] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [dataset, setDataset] = useState("");
  const [file, setFile] = useState(null);
  const [batch, setBatch] = useState(null);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!canUse) return;
    getTodo("mine").then(setTasks).catch(() => setTasks([]));
    listDatasets().then((list) => {
      setDatasets(list);
      setDataset((current) => current || list[0]?.key || "");
    }).catch(() => setDatasets([]));
  }, [canUse]);

  const issues = batch?.issues || [];
  const errors = issues.filter((i) => i.severity === "error");
  const warnings = issues.filter((i) => i.severity === "warning");
  // Columns that need matching, or a sheet / header row to choose: finished on a computer.
  const needsDesktop = (b) => Boolean(b && (b.options?.ask_sheet || b.options?.ask_header
    || Object.values(b.mapping || {}).some((v) => v === null || v === undefined)));
  const unmatched = needsDesktop(batch);

  const check = async () => {
    if (!file || !dataset) return;
    const problem = fileProblem(file);
    if (problem) {
      setError(t(`errors.${problem}`));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await createImport(dataset, file);
      if (needsDesktop(created)) {
        setBatch(created);
      } else {
        setBatch(await checkImport(created.id));
      }
      setAccepted(false);
      setScreen("check");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const publish = async () => {
    setBusy(true);
    setError(null);
    try {
      const published = await publishImport(batch.id, accepted);
      setResult(published.result);
      setScreen("done");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const restart = () => {
    setScreen("home");
    setBatch(null);
    setFile(null);
    setResult(null);
    getTodo("mine").then(setTasks).catch(() => setTasks([]));
  };

  const titles = { home: t("phone.title"), upload: t("phone.upload"), check: t("imports.resultTitle"), done: t("phone.doneTitle") };

  return (
    <div className="dispatch-root data-root data-phone" data-theme={theme}>
      <header className="data-phone__bar">
        {screen === "upload" || screen === "check" ? (
          <button type="button" className="data-phone__back" aria-label={t("phone.back")} onClick={() => setScreen(screen === "check" ? "upload" : "home")}>
            <ArrowBackIcon fontSize="small" aria-hidden="true" />
          </button>
        ) : null}
        <span className="data-phone__mark" aria-hidden="true"><StorageOutlinedIcon fontSize="small" /></span>
        <div className="data-phone__titles">
          <span>{t("module.data")}</span>
          <strong>{titles[screen]}</strong>
        </div>
      </header>

      {!canUse ? <main className="data-phone__body"><MessageBar tone="info">{t("common.noAccess")}</MessageBar></main> : null}

      {canUse && screen === "home" ? (
        <>
          <main className="data-phone__body">
            {tasks === null ? <p className="dp-muted">{t("common.loading")}</p> : null}
            {tasks && !tasks.length ? <MessageBar tone="success">{t("phone.nothing")}</MessageBar> : null}
            {(tasks || []).map((item, i) => (
              <div key={`${item.kind}-${item.batch_id || item.source || i}`} className="data-phone__card">
                <Chip tone={item.kind === "errors" || item.kind === "missing" ? "bad" : "warn"}>{t(`overview.todo.${item.kind}.chip`)}</Chip>
                <strong>{t(`overview.todo.${item.kind}.title`, {
                  source: item.source ? sourceName(item.source) : "",
                  period: item.period ? (item.period.length === 7 ? item.period : day(item.period)) : "",
                  file: item.filename,
                  days: (item.days || []).map((d) => day(d)).join(", "),
                  count: item.count,
                })}</strong>
                <span className="dp-muted">{t(`overview.todo.${item.kind}.line`, { due: item.due_at ? dateTime(item.due_at) : "—", errors: item.errors, warnings: item.warnings })}</span>
              </div>
            ))}
          </main>
          <footer className="data-phone__foot">
            <button type="button" className="dp-btn dp-btn--primary data-phone__cta" onClick={() => setScreen("upload")}>{t("phone.upload")}</button>
          </footer>
        </>
      ) : null}

      {canUse && screen === "upload" ? (
        <>
          <main className="data-phone__body">
            <label className="dp-field">
              <span className="dp-field__label">{t("phone.report")}</span>
              <select className="dp-select data-phone__input" value={dataset} onChange={(e) => setDataset(e.target.value)}>
                {datasets.map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
              </select>
            </label>
            <label className="dp-field">
              <span className="dp-field__label">{t("phone.file")}</span>
              <input className="dp-input data-phone__input" type="file" accept=".xlsx,.csv" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </label>
            <MessageBar tone="info">{t("imports.subtitle")}</MessageBar>
            {error ? <MessageBar tone="error">{error}</MessageBar> : null}
          </main>
          <footer className="data-phone__foot">
            <button type="button" className="dp-btn dp-btn--primary data-phone__cta" onClick={check} disabled={busy || !file || !dataset}>
              {busy ? t("phone.checking") : t("phone.check")}
            </button>
          </footer>
        </>
      ) : null}

      {canUse && screen === "check" && batch ? (
        <>
          <main className="data-phone__body">
            {unmatched ? (
              <>
                <MessageBar tone="warning">{t("phone.mapNeeded")}</MessageBar>
                <Link className="dp-btn dp-btn--outline data-phone__cta" to={`/app/data/imports?batch=${batch.id}`}>{t("phone.openDesktop")}</Link>
              </>
            ) : (
              <>
                <div className="data-summary">
                  <div className="data-summary__box"><span>{t("imports.summary.new")}</span><strong>{n(batch.summary?.new_days || 0, 0)}</strong></div>
                  <div className="data-summary__box"><span>{t("imports.summary.changed")}</span><strong>{n(batch.summary?.changed_days || 0, 0)}</strong></div>
                  <div className={`data-summary__box ${errors.length ? "is-bad" : "is-ok"}`}><span>{t("imports.summary.errors")}</span><strong>{errors.length}</strong></div>
                </div>
                {errors.length ? <MessageBar tone="error">{t("phone.errorsFound", { n: errors.length })}</MessageBar> : null}
                {!errors.length && warnings.length ? <MessageBar tone="warning">{t("phone.warningsFound", { n: warnings.length })}</MessageBar> : null}
                {!issues.length ? <MessageBar tone="success">{t("phone.noProblems")}</MessageBar> : null}
                {issues.slice(0, 20).map((issue) => (
                  <div key={issue.id} className="data-phone__card"><RuleText issue={issue} /></div>
                ))}
                {!errors.length && warnings.length ? (
                  <Check label={t("imports.acceptWarnings", { n: warnings.length })} checked={accepted} onChange={setAccepted} />
                ) : null}
                {error ? <MessageBar tone="error">{error}</MessageBar> : null}
              </>
            )}
          </main>
          {!unmatched ? (
            <footer className="data-phone__foot">
              <button type="button" className="dp-btn dp-btn--primary data-phone__cta" onClick={publish}
                disabled={busy || errors.length > 0 || (warnings.length > 0 && !accepted) || !batch.summary?.rows}>
                {t("phone.publish")}
              </button>
            </footer>
          ) : null}
        </>
      ) : null}

      {canUse && screen === "done" ? (
        <>
          <main className="data-phone__body data-phone__done">
            <MessageBar tone="success">{t("phone.doneLine", { inserted: result?.inserted || 0, updated: result?.updated || 0 })}</MessageBar>
          </main>
          <footer className="data-phone__foot">
            <button type="button" className="dp-btn dp-btn--outline data-phone__cta" onClick={restart}>{t("phone.home")}</button>
          </footer>
        </>
      ) : null}
    </div>
  );
}

export default DataPhone;
