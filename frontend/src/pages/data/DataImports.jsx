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
import { BatchStatus, Card, Check, DataPage, Field, Loading, Message, MessageBar, RuleText, Severity } from "./DataUi";
import { fileProblem, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · Imports. Upload -> match columns -> check -> publish.
 * Nothing in the trusted tables changes until Publish; every publish can
 * be undone (Mine Managers and above).
 */

const DATE_FORMATS = ["DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"];
const OPEN = ["draft", "checked"];

function Steps({ current }) {
  const { t, raw } = useDataText();
  const steps = raw("imports.steps") || [];
  return (
    <Card>
      <ol className="dp-steps" aria-label={t("imports.title")}>
        {steps.map((label, index) => {
          const state = index < current ? "is-done" : index === current ? "is-current" : "";
          return (
            <li key={label} className={state} aria-current={index === current ? "step" : undefined}>
              <span className="dp-steps__n" aria-hidden="true">{index < current ? "✓" : index + 1}</span>
              <span>{label}</span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

/* Board 04b: several sheets, or no header on the first row: the person chooses. */
function Layout({ batch, canResend, busy, onConfirm, onResend, onOther }) {
  const { t, n } = useDataText();
  const options = batch.options || {};
  const [sheet, setSheet] = useState(options.sheet || "");
  const [row, setRow] = useState(options.header_row || 1);
  const sheetChanged = Boolean(options.ask_sheet) && sheet !== options.sheet;
  const rowChanged = Boolean(options.ask_header) && !sheetChanged && Number(row) !== options.header_row;
  const changed = sheetChanged || rowChanged;
  const rowText = (cells) => {
    const filled = cells.filter(Boolean);
    return filled.slice(0, 4).join(" · ") + (filled.length > 4 ? "…" : "");
  };
  const go = () => {
    if (!changed) onConfirm();
    else if (sheetChanged) onResend({ sheet });
    else onResend({ sheet: options.sheet || undefined, header_row: Number(row) });
  };

  return (
    <Card title={options.ask_sheet ? t("imports.layout.sheetTitle") : t("imports.layout.headerTitle")} actions={<span className="dp-muted">{batch.filename}</span>}>
      <div className="data-stack">
        {options.ask_sheet ? <MessageBar tone="info">{t("imports.layout.sheetLine", { n: (options.sheets || []).length })}</MessageBar> : null}
        {options.ask_header && !sheetChanged ? <MessageBar tone="info">{t("imports.layout.headerLine", { row: options.header_row })}</MessageBar> : null}
        {options.ask_sheet ? (
          <fieldset className="data-choice">
            <legend className="dp-field__label">{t("imports.layout.sheetLabel")}</legend>
            {(options.sheets || []).map((s) => (
              <label key={s.name} className={`data-choice__item${sheet === s.name ? " is-selected" : ""}`}>
                <input type="radio" name={`sheet-${batch.id}`} value={s.name} checked={sheet === s.name} onChange={() => setSheet(s.name)} />
                <span>
                  <strong>{s.name}</strong>
                  <span className="dp-muted">
                    {" · "}{t("imports.layout.sheetRows", { n: n(s.rows, 0) })}{s.dated ? `, ${t("imports.layout.dated")}` : ""}
                    {s.name === options.sheet ? ` — ${t("imports.layout.suggested")}` : ""}
                  </span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        {options.ask_header && !sheetChanged ? (
          <Field label={t("imports.layout.headerLabel")}>
            {({ id }) => (
              <select id={id} className="dp-select" value={row} onChange={(e) => setRow(Number(e.target.value))}>
                {(options.top || []).map((cells, i) => (cells.some(Boolean) ? (
                  <option key={i} value={i + 1}>{t("imports.layout.rowOption", { row: i + 1, text: rowText(cells) })}</option>
                ) : null))}
              </select>
            )}
          </Field>
        ) : null}
        <p className="dp-muted" style={{ margin: 0 }}>{t("imports.layout.fix")}</p>
        {changed && !canResend ? <MessageBar tone="warning">{t("imports.layout.chooseAgain")}</MessageBar> : null}
        <div className="data-actions">
          <button type="button" className="dp-btn dp-btn--primary" onClick={go} disabled={busy || (changed && !canResend)}>
            {busy ? t("imports.uploading") : t("imports.layout.continue")}
          </button>
          <button type="button" className="dp-btn" onClick={onOther} disabled={busy}>{t("imports.layout.otherFile")}</button>
        </div>
      </div>
    </Card>
  );
}

function Mapping({ batch, onChecked, setMessage, onSwitch }) {
  const { t, fieldName, errorText, datasetName } = useDataText();
  const [mapping, setMapping] = useState(() => ({ ...(batch.mapping || {}) }));
  const [dateFormat, setDateFormat] = useState(batch.options?.date_format || "DD.MM.YYYY");
  const [busy, setBusy] = useState(false);
  const [keep, setKeep] = useState(false);
  const like = batch.options?.looks_like;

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
    <Card title={t("imports.mapTitle")} actions={<span className="dp-muted">{batch.filename}</span>}>
      <div className="data-stack">
        {like && !keep ? (
          <MessageBar
            tone="warning"
            action={
              <div className="data-actions">
                {onSwitch ? (
                  <button type="button" className="dp-btn dp-btn--primary" onClick={() => onSwitch(like.dataset)}>
                    {t("imports.looksLike.switch", { report: datasetName(like.dataset) })}
                  </button>
                ) : null}
                <button type="button" className="dp-btn" onClick={() => setKeep(true)}>{t("imports.looksLike.keep", { current: datasetName(batch.dataset) })}</button>
              </div>
            }
          >
            <strong>{t("imports.looksLike.title", { report: datasetName(like.dataset) })}</strong>{" "}
            {t("imports.looksLike.line", { columns: (like.columns || []).join(", "), current: datasetName(batch.dataset) })}
          </MessageBar>
        ) : null}
        <MessageBar tone={batch.options?.remembered_from ? "success" : "info"}>
          {batch.options?.remembered_from ? t("imports.remembered") : t("imports.mapHint")}
        </MessageBar>
        <div className="data-mapping">
          {(batch.fields || []).map((field) => (
            <Field key={field.key} label={`${fieldName(field.key)}${field.unit ? ` (${field.unit})` : ""}`}>
              {({ id }) => (
                <>
                  <select
                    id={id}
                    className="dp-select"
                    value={mapping[field.key] ?? ""}
                    onChange={(e) => setMapping({ ...mapping, [field.key]: e.target.value === "" ? null : Number(e.target.value) })}
                  >
                    <option value="">{t("imports.notMatched")}</option>
                    {(batch.columns || []).map((column, index) => (
                      <option key={`${column}-${index}`} value={index}>{column || `#${index + 1}`}</option>
                    ))}
                  </select>
                  <span className="data-sample" title={sample(mapping[field.key])}>{sample(mapping[field.key])}</span>
                </>
              )}
            </Field>
          ))}
          <Field label={t("imports.dateFormat")}>
            {({ id }) => (
              <select id={id} className="dp-select" value={dateFormat} onChange={(e) => setDateFormat(e.target.value)}>
                {DATE_FORMATS.map((format) => <option key={format} value={format}>{format}</option>)}
              </select>
            )}
          </Field>
        </div>
        <div className="data-actions">
          <button type="button" className="dp-btn dp-btn--primary" onClick={check} disabled={busy}>
            {busy ? t("imports.checking") : t("imports.check")}
          </button>
        </div>
      </div>
    </Card>
  );
}

function CheckResult({ batch, canManage, onPublished, onDiscarded, onRemap, setMessage }) {
  const { t, n, day, fieldName, errorText, datasetName } = useDataText();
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

  const box = (value, key, tone) => (
    <div className={`data-summary__box${tone ? ` is-${tone}` : ""}`}>
      <span>{t(`imports.summary.${key}`)}</span>
      <strong>{n(value || 0, 0)}</strong>
    </div>
  );

  return (
    <Card
      title={t("imports.resultTitle")}
      actions={
        <span className="data-actions">
          <span className="dp-muted">{batch.filename} · {datasetName(batch.dataset)}</span>
          <button type="button" className="dp-btn dp-btn--outline" onClick={onRemap}>{t("imports.mapTitle")}</button>
        </span>
      }
    >
      <div className="data-stack">
        <div className="data-summary">
          {box(summary.rows, "rows")}
          {box(summary.new_days, "new")}
          {box(summary.changed_days, "changed")}
          {box(summary.unchanged_days, "unchanged")}
          {box(summary.errors, "errors", summary.errors ? "bad" : "ok")}
          {box(summary.warnings, "warnings", summary.warnings ? "warn" : null)}
        </div>
        {!issues.length ? <MessageBar tone="success">{t("imports.noProblems")}</MessageBar> : null}
        {errors.length ? <MessageBar tone="error">{t("imports.errorsBlock")}</MessageBar> : null}
        {issues.length ? (
          <div className="dp-table-wrap">
            <table className="dp-table">
              <thead>
                <tr>
                  <th className="num">{t("quality.cols.row")}</th>
                  <th>{t("quality.cols.day")}</th>
                  <th>{t("quality.cols.field")}</th>
                  <th>{t("quality.cols.problem")}</th>
                  <th><span className="dp-sr-only">{t("severity.error")}</span></th>
                </tr>
              </thead>
              <tbody>
                {issues.slice(0, 200).map((issue) => (
                  <tr key={issue.id}>
                    <td className="num">{issue.row_number || "—"}</td>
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
          <Check label={t("imports.acceptWarnings", { n: warnings.length })} checked={accepted} onChange={setAccepted} />
        ) : null}
        <div className="data-actions">
          <button
            type="button"
            className="dp-btn dp-btn--primary"
            onClick={publish}
            disabled={busy || errors.length > 0 || (warnings.length > 0 && !accepted) || !summary.rows}
          >
            {busy ? t("imports.publishing") : t("imports.publish")}
          </button>
          <button type="button" className="dp-btn dp-btn--outline" onClick={discard} disabled={busy}>{t("imports.discard")}</button>
          {!canManage && summary.changed_days ? <span className="dp-muted">{t("imports.undoManager")}</span> : null}
        </div>
      </div>
    </Card>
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
  // The file behind the open import, so it can be sent again with a sheet or header choice.
  const [sent, setSent] = useState(null);
  const [retry, setRetry] = useState(false);

  const loadHistory = useCallback(() => {
    listImports().then(setHistory).catch(() => setHistory([]));
  }, []);

  useEffect(() => {
    if (!canUse) return;
    listDatasets().then(setDatasets).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
    loadHistory();
  }, [canUse, loadHistory, errorText]);

  const batchParam = params.get("batch");
  useEffect(() => {
    if (!canUse || !batchParam) return;
    getImport(batchParam).then(setBatch).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
  }, [canUse, batchParam, errorText]);

  const dataset = useMemo(() => {
    const keys = (datasets || []).map((d) => d.key);
    return keys.includes(chosen) ? chosen : keys[0] || "";
  }, [datasets, chosen]);

  const step = !batch ? 0 : batch.status === "draft" ? 1 : batch.status === "checked" ? 2 : 3;
  const asking = Boolean(batch && batch.status === "draft" && (batch.options?.ask_sheet || batch.options?.ask_header));

  const send = async (key, theFile, choice) => {
    setBusy(true);
    setMessage(null);
    setRetry(false);
    try {
      setBatch(await createImport(key, theFile, choice));
      setSent({ file: theFile, dataset: key });
      setFile(null);
      loadHistory();
      return true;
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      setRetry(err?.dataCode === "upload_network");
      return false;
    } finally {
      setBusy(false);
    }
  };

  const upload = async (event) => {
    event.preventDefault();
    if (!file || !dataset) return;
    const problem = fileProblem(file);
    if (problem) {
      setMessage({ kind: "error", text: t(`errors.${problem}`) });
      return;
    }
    await send(dataset, file);
  };

  // Send the same file again (another sheet, header row or report); the old draft is discarded.
  const resend = async (key, choice) => {
    if (!sent || !batch) return;
    const old = batch.id;
    if (await send(key, sent.file, choice)) {
      if (key !== dataset) choose(key);
      discardImport(old).then(loadHistory).catch(() => {});
    }
  };

  const confirmLayout = async () => {
    setBusy(true);
    setMessage(null);
    try {
      setBatch(await setImportMapping(batch.id, batch.mapping || {}, { confirm_layout: true }));
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const otherFile = async () => {
    setMessage(null);
    try {
      await discardImport(batch.id);
    } catch {
      // already closed: nothing to discard
    }
    setBatch(null);
    setSent(null);
    loadHistory();
  };

  const open = async (id) => {
    setMessage(null);
    try {
      setSent(null);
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
    <DataPage title={t("imports.title")} subtitle={t("imports.subtitle")} layer={t("layers.bronze")} layerTone="platform">
      <Steps current={step} />
      {retry && file ? (
        <MessageBar tone="error" action={<button type="button" className="dp-btn" disabled={busy} onClick={() => send(dataset, file)}>{t("imports.retry")}</button>}>
          {message?.text}
        </MessageBar>
      ) : <Message message={message} />}

      {!batch || !OPEN.includes(batch.status) ? (
        <Card>
          <form className="data-stack" onSubmit={upload}>
            <div className="data-upload">
              <Field label={t("imports.chooseDataset")}>
                {({ id }) => (
                  <select id={id} className="dp-select" value={dataset} onChange={(e) => choose(e.target.value)}>
                    {(datasets || []).map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
                  </select>
                )}
              </Field>
              <div className="data-upload__wide">
                <Field label={t("imports.chooseFile")}>
                  {({ id }) => <input id={id} className="dp-input" type="file" accept=".xlsx,.csv" onChange={(e) => setFile(e.target.files?.[0] || null)} />}
                </Field>
              </div>
              <button type="submit" className="dp-btn dp-btn--primary" disabled={busy || !file || !dataset}>
                {busy ? t("imports.uploading") : t("imports.upload")}
              </button>
            </div>
            <MessageBar tone="info">{t("imports.subtitle")}</MessageBar>
            <div className="data-actions">
              {dataset ? (
                <button type="button" className="dp-btn dp-btn--outline" onClick={() => downloadTemplate(dataset).catch((err) => setMessage({ kind: "error", text: errorText(err) }))}>
                  {t("imports.template")}
                </button>
              ) : null}
              <Link to="/app/upload">{t("imports.oldPage")}</Link>
            </div>
          </form>
        </Card>
      ) : null}

      {asking ? (
        <Layout key={batch.id} batch={batch} canResend={Boolean(sent)} busy={busy} onConfirm={confirmLayout}
          onResend={(choice) => resend(batch.dataset, choice)} onOther={otherFile} />
      ) : null}
      {batch && batch.status === "draft" && !asking ? (
        <Mapping key={batch.id} batch={batch} onChecked={setBatch} setMessage={setMessage} onSwitch={sent ? (key) => resend(key) : null} />
      ) : null}
      {batch && batch.status === "checked" ? (
        <CheckResult
          key={`${batch.id}-${batch.checked_at}`}
          batch={batch}
          canManage={canManage}
          setMessage={setMessage}
          onRemap={() => setBatch({ ...batch, status: "draft" })}
          onPublished={(result) => { setBatch(result); loadHistory(); }}
          onDiscarded={(result) => { setBatch(result); loadHistory(); }}
        />
      ) : null}

      <Card title={t("imports.historyTitle")} flush>
        {history === null ? <div className="dp-card__body"><Loading /></div> : null}
        {history && !history.length ? <div className="dp-empty">{t("imports.none")}</div> : null}
        {history && history.length ? (
          <div className="dp-table-wrap">
            <table className="dp-table">
              <thead>
                <tr>
                  <th>{t("imports.cols.file")}</th>
                  <th>{t("imports.cols.dataset")}</th>
                  <th>{t("imports.cols.status")}</th>
                  <th>{t("imports.cols.result")}</th>
                  <th>{t("imports.cols.by")}</th>
                  <th>{t("imports.cols.when")}</th>
                  <th><span className="dp-sr-only">{t("common.open")}</span></th>
                </tr>
              </thead>
              <tbody>
                {history.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <strong>{row.filename}</strong>
                      <div className="dp-muted">{t(`imports.channel.${row.channel}`)}</div>
                    </td>
                    <td>{datasetName(row.dataset)}</td>
                    <td><BatchStatus status={row.status} /></td>
                    <td>
                      {row.summary?.rows !== undefined
                        ? t("imports.resultLine", { new: n(row.summary.new_days || 0, 0), changed: n(row.summary.changed_days || 0, 0) })
                        : "—"}
                      {row.summary?.errors ? <div className="dp-muted">{n(row.summary.errors, 0)} {t("imports.summary.errors")}</div> : null}
                    </td>
                    <td>{row.published_by_name || row.created_by_name || "—"}</td>
                    <td>{dateTime(row.published_at || row.created_at)}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {OPEN.includes(row.status) ? <button type="button" className="dp-btn dp-btn--outline" onClick={() => open(row.id)}>{t("common.open")}</button> : null}
                      {row.status === "published" && canManage ? <button type="button" className="dp-btn dp-btn--danger" onClick={() => undo(row)}>{t("imports.undo")}</button> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Card>
    </DataPage>
  );
}

export default DataImports;
