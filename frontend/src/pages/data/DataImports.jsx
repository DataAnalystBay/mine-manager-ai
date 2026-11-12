import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import {
  checkImport,
  createImport,
  discardImport,
  downloadTemplate,
  getImport,
  listDatasets,
  listImports,
  publishImport,
  setImportMapping,
  undoImport,
} from "../../api/dataApi";
import { BatchStatus, DataPage, Message, RuleText, Severity } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · Imports. Upload -> match columns -> check -> publish.
 * Nothing in the trusted tables changes until Publish; every publish can
 * be undone (Mine Managers and above).
 */

const DATE_FORMATS = ["DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"];
const OPEN = ["draft", "checked"];

function Steps({ current }) {
  const { raw } = useDataText();
  const steps = raw("imports.steps") || [];
  return (
    <ol className="fuel-wizard" aria-label="Import steps">
      {steps.map((label, index) => {
        const state = index < current ? "is-done" : index === current ? "is-current" : "";
        return (
          <li key={label} className={`fuel-wizard__step ${state}`} aria-current={index === current ? "step" : undefined}>
            <span className="fuel-wizard__mark" aria-hidden="true">{index < current ? "✓" : index + 1}</span>
            <span>{label}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Mapping({ batch, onChecked, setMessage }) {
  const { t, fieldName, errorText } = useDataText();
  const [mapping, setMapping] = useState(() => ({ ...(batch.mapping || {}) }));
  const [dateFormat, setDateFormat] = useState(batch.options?.date_format || "DD.MM.YYYY");
  const [busy, setBusy] = useState(false);

  const sample = (index) =>
    index === null || index === undefined || index === ""
      ? ""
      : (batch.preview || []).slice(0, 3).map((row) => row[index]).filter((v) => v !== "").join(" · ");

  const check = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await setImportMapping(batch.id, mapping, { date_format: dateFormat });
      onChecked(await checkImport(batch.id));
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fuel-card" style={{ gap: 12 }}>
      <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("imports.mapTitle")}</h2>
      <p className="fuel-note" style={{ margin: 0 }}>{batch.options?.remembered_from ? t("imports.remembered") : t("imports.mapHint")}</p>
      <div className="data-mapping">
        {(batch.fields || []).map((field) => (
          <label key={field.key} className="fuel-field">
            <span>{fieldName(field.key)}{field.unit ? ` (${field.unit})` : ""}</span>
            <select
              className="fuel-input"
              value={mapping[field.key] ?? ""}
              onChange={(e) => setMapping({ ...mapping, [field.key]: e.target.value === "" ? null : Number(e.target.value) })}
            >
              <option value="">{t("imports.notMatched")}</option>
              {(batch.columns || []).map((column, index) => (
                <option key={`${column}-${index}`} value={index}>{column || `#${index + 1}`}</option>
              ))}
            </select>
            <span className="data-sample" title={sample(mapping[field.key])}>{sample(mapping[field.key]) || " "}</span>
          </label>
        ))}
        <label className="fuel-field">
          {t("imports.dateFormat")}
          <select className="fuel-input" value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>
            {DATE_FORMATS.map((format) => <option key={format} value={format}>{format}</option>)}
          </select>
        </label>
      </div>
      <div>
        <button type="button" className="fuel-btn is-primary" onClick={check} disabled={busy}>
          {busy ? t("imports.checking") : t("imports.check")}
        </button>
      </div>
    </div>
  );
}

function CheckResult({ batch, canManage, onPublished, onDiscarded, setMessage }) {
  const { t, n, day, fieldName, errorText } = useDataText();
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const summary = batch.summary || {};
  const issues = batch.issues || [];
  const errors = issues.filter((i) => i.severity === "error");
  const warnings = issues.filter((i) => i.severity === "warning");

  const publish = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const result = await publishImport(batch.id, accepted);
      onPublished(result);
      setMessage({ kind: "ok", text: t("imports.published", { inserted: result.result.inserted, updated: result.result.updated }) });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      setBusy(false);
    }
  };

  const discard = async () => {
    setBusy(true);
    try {
      onDiscarded(await discardImport(batch.id));
      setMessage({ kind: "ok", text: t("imports.discarded") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      setBusy(false);
    }
  };

  const chip = (value, key, tone) => (
    <span className={`fuel-pill ${tone}`}>{t(`imports.summary.${key}`)}: {n(value || 0, 0)}</span>
  );

  return (
    <div className="fuel-card" style={{ gap: 12 }}>
      <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("imports.resultTitle")}</h2>
      <div className="data-summary">
        {chip(summary.rows, "rows", "is-gray")}
        {chip(summary.new_days, "new", "is-green")}
        {chip(summary.changed_days, "changed", summary.changed_days ? "is-orange" : "is-gray")}
        {chip(summary.unchanged_days, "unchanged", "is-gray")}
        {chip(summary.errors, "errors", summary.errors ? "is-red" : "is-gray")}
        {chip(summary.warnings, "warnings", summary.warnings ? "is-orange" : "is-gray")}
      </div>
      {!issues.length ? <div className="fuel-alert is-green" role="status"><span>{t("imports.noProblems")}</span></div> : null}
      {errors.length ? <div className="fuel-alert is-red" role="alert"><span>{t("imports.errorsBlock")}</span></div> : null}
      {issues.length ? (
        <div className="fuel-table-wrap">
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("quality.cols.row")}</th>
                <th>{t("quality.cols.day")}</th>
                <th>{t("quality.cols.field")}</th>
                <th>{t("quality.cols.problem")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {issues.slice(0, 200).map((issue) => (
                <tr key={issue.id}>
                  <td className="is-num">{issue.row_number || "—"}</td>
                  <td>{issue.record_date ? day(issue.record_date) : "—"}</td>
                  <td>{issue.field ? fieldName(issue.field) : "—"}</td>
                  <td><RuleText issue={issue} /></td>
                  <td><Severity severity={issue.severity} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {!errors.length && warnings.length ? (
        <label className="fuel-check">
          <input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
          {t("imports.acceptWarnings", { n: warnings.length })}
        </label>
      ) : null}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button
          type="button"
          className="fuel-btn is-primary"
          onClick={publish}
          disabled={busy || errors.length > 0 || (warnings.length > 0 && !accepted) || !summary.rows}
        >
          {busy ? t("imports.publishing") : t("imports.publish")}
        </button>
        <button type="button" className="fuel-btn" onClick={discard} disabled={busy}>{t("imports.discard")}</button>
      </div>
      {!canManage && summary.changed_days ? <p className="fuel-note" style={{ margin: 0 }}>{t("imports.undoManager")}</p> : null}
    </div>
  );
}

function DataImports() {
  const { t, n, dateTime, datasetName, errorText } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [params, setParams] = useSearchParams();
  const [datasets, setDatasets] = useState(null);
  const [chosen, setChosen] = useState(params.get("dataset") || "");
  const [file, setFile] = useState(null);
  const [batch, setBatch] = useState(null);
  const [history, setHistory] = useState(null);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadHistory = useCallback(() => {
    listImports().then(setHistory).catch(() => setHistory([]));
  }, []);

  useEffect(() => {
    if (!canUse) return;
    listDatasets().then(setDatasets).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
    loadHistory();
  }, [canUse, loadHistory, errorText]);

  const dataset = useMemo(() => {
    const keys = (datasets || []).map((d) => d.key);
    return keys.includes(chosen) ? chosen : keys[0] || "";
  }, [datasets, chosen]);

  const step = !batch ? 0 : batch.status === "draft" ? 1 : batch.status === "checked" ? 2 : 3;

  const upload = async (event) => {
    event.preventDefault();
    if (!file || !dataset) return;
    setBusy(true);
    setMessage(null);
    try {
      setBatch(await createImport(dataset, file));
      setFile(null);
      loadHistory();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const open = async (id) => {
    setMessage(null);
    try {
      setBatch(await getImport(id));
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    }
  };

  const undo = async (row) => {
    if (!window.confirm(t("imports.undoConfirm"))) return;
    setMessage(null);
    try {
      const result = await undoImport(row.id);
      setMessage({ kind: "ok", text: t("imports.undone", result.result) });
      if (batch?.id === row.id) setBatch(result);
      loadHistory();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    }
  };

  const choose = (key) => {
    setChosen(key);
    setParams(key ? { dataset: key } : {}, { replace: true });
  };

  return (
    <DataPage title={t("imports.title")} subtitle={t("imports.subtitle")}>
      <Steps current={step} />
      <Message message={message} />

      {!batch || !OPEN.includes(batch.status) ? (
        <form className="fuel-card" onSubmit={upload} style={{ gap: 12 }}>
          <div className="fuel-filters">
            <label className="fuel-field">{t("imports.chooseDataset")}
              <select className="fuel-input" value={dataset} onChange={(e) => choose(e.target.value)}>
                {(datasets || []).map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
              </select>
            </label>
            <label className="fuel-field" style={{ flex: "2 1 260px" }}>{t("imports.chooseFile")}
              <input className="fuel-input" type="file" accept=".xlsx,.csv" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </label>
            <button type="submit" className="fuel-btn is-primary" disabled={busy || !file || !dataset}>
              {busy ? t("imports.uploading") : t("imports.upload")}
            </button>
          </div>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: 13 }}>
            {dataset ? (
              <button type="button" className="fuel-btn is-link" onClick={() => downloadTemplate(dataset).catch((err) => setMessage({ kind: "error", text: errorText(err) }))}>
                {t("imports.template")}
              </button>
            ) : null}
            <Link to="/app/upload" className="fuel-row-sub">{t("imports.oldPage")}</Link>
          </div>
        </form>
      ) : null}

      {batch && batch.status === "draft" ? (
        <Mapping key={batch.id} batch={batch} onChecked={setBatch} setMessage={setMessage} />
      ) : null}
      {batch && batch.status === "checked" ? (
        <>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span className="fuel-row-sub" style={{ fontSize: 13 }}><strong>{batch.filename}</strong> · {datasetName(batch.dataset)}</span>
            <button type="button" className="fuel-btn is-small" onClick={() => setBatch({ ...batch, status: "draft" })}>{t("imports.mapTitle")}</button>
          </div>
          <CheckResult
            key={`${batch.id}-${batch.checked_at}`}
            batch={batch}
            canManage={canManage}
            setMessage={setMessage}
            onPublished={(result) => { setBatch(result); loadHistory(); }}
            onDiscarded={(result) => { setBatch(result); loadHistory(); }}
          />
        </>
      ) : null}

      <div className="fuel-card">
        <h2 className="fuel-section-title">{t("imports.historyTitle")}</h2>
        {history === null ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {history && !history.length ? <div className="fuel-empty">{t("imports.none")}</div> : null}
        {history && history.length ? (
          <div className="fuel-table-wrap">
            <table className="fuel-table">
              <thead>
                <tr>
                  <th>{t("imports.cols.file")}</th>
                  <th>{t("imports.cols.dataset")}</th>
                  <th>{t("imports.cols.status")}</th>
                  <th>{t("imports.cols.result")}</th>
                  <th>{t("imports.cols.by")}</th>
                  <th>{t("imports.cols.when")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {history.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.filename}</strong>
                      <div className="fuel-row-sub">{t(`imports.channel.${row.channel}`)}</div>
                    </td>
                    <td>{datasetName(row.dataset)}</td>
                    <td><BatchStatus status={row.status} /></td>
                    <td>
                      {row.summary?.rows !== undefined
                        ? t("imports.resultLine", { new: n(row.summary.new_days || 0, 0), changed: n(row.summary.changed_days || 0, 0) })
                        : "—"}
                      {row.summary?.errors ? <div className="fuel-row-sub" style={{ color: "#991b1b" }}>{n(row.summary.errors, 0)} {t("imports.summary.errors")}</div> : null}
                    </td>
                    <td>{row.published_by_name || row.created_by_name || "—"}</td>
                    <td>{dateTime(row.published_at || row.created_at)}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {OPEN.includes(row.status) ? <button type="button" className="fuel-btn is-small" onClick={() => open(row.id)}>{t("common.open")}</button> : null}
                      {row.status === "published" && canManage ? <button type="button" className="fuel-btn is-small" onClick={() => undo(row)}>{t("imports.undo")}</button> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </DataPage>
  );
}

export default DataImports;
