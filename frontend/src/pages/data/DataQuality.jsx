import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getOverview, listDatasets, listIssues, updateIssue } from "../../api/dataApi";
import { Card, DataPage, DetailPanel, ErrorBar, Field, IssueStatus, Loading, Message, MessageBar, PivotTabs, RuleText, Severity } from "./DataUi";
import { monthLabel, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Data quality: what the checks found, and who is fixing it. */

const STATUSES = ["open", "accepted", "fixed", "ignored", "all"];

function IssuePanel({ issue, onClose, onSaved }) {
  const { t, errorText, datasetName, day, fieldName } = useDataText();
  const [form, setForm] = useState(() => ({ status: issue.status, owner_name: issue.owner_name || "", note: issue.note || "" }));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const isError = issue.severity === "error";
  const choices = isError ? ["open", "fixed"] : ["open", "accepted", "fixed", "ignored"];

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = { owner_name: form.owner_name, note: form.note };
      if (form.status !== issue.status) body.status = form.status;
      onSaved(await updateIssue(issue.id, body));
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <DetailPanel
      title={t(`rules.${issue.rule}`)}
      onSave={save}
      onCancel={onClose}
      saving={busy}
      error={error}
      saveLabel={t("common.save")}
      cancelLabel={t("common.close")}
      closeLabel={t("common.close")}
    >
      <div className="dp-statusline"><Severity severity={issue.severity} /><IssueStatus status={issue.status} /></div>
      <p className="dp-muted" style={{ margin: 0 }}>
        {datasetName(issue.dataset)} · {issue.batch_filename || "—"}
        {issue.row_number ? ` · ${issue.row_number}` : ""}
        {issue.record_date ? ` · ${day(issue.record_date)}` : ""}
        {issue.field ? ` · ${fieldName(issue.field)}` : ""}
      </p>
      <RuleText issue={issue} />
      {isError ? <MessageBar tone="info">{t("quality.errorHint")}</MessageBar> : null}
      <Field label={t("quality.markAs")}>
        {({ id }) => (
          <select id={id} className="dp-select" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
            {choices.map((status) => <option key={status} value={status}>{t(`quality.statuses.${status}`)}</option>)}
          </select>
        )}
      </Field>
      <Field label={t("quality.owner")}>
        {({ id }) => <input id={id} className="dp-input" value={form.owner_name} maxLength={255} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} />}
      </Field>
      <Field label={t("quality.note")}>
        {({ id }) => <textarea id={id} className="dp-textarea" value={form.note} maxLength={500} onChange={(e) => setForm({ ...form, note: e.target.value })} />}
      </Field>
      {isError ? <Link className="dp-btn dp-btn--primary" to={`/app/data/imports?dataset=${issue.dataset}`}>{t("overview.import")}</Link> : null}
    </DetailPanel>
  );
}

function DataQuality() {
  const { t, day, localInput, isMongolian, datasetName, fieldName } = useDataText();
  const { canUse } = useDataAccess();
  const [status, setStatus] = useState("open");
  const [dataset, setDataset] = useState("");
  const [datasets, setDatasets] = useState([]);
  const [state, setState] = useState({ key: null, rows: null, error: null });
  const [missing, setMissing] = useState(null);
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState(null);
  const month = localInput().slice(0, 7);
  const key = `${status}|${dataset}`;

  const load = useCallback(() => {
    const wanted = `${status}|${dataset}`;
    listIssues({ status, ...(dataset ? { dataset } : {}) })
      .then((rows) => setState({ key: wanted, rows, error: null }))
      .catch((error) => setState({ key: wanted, rows: null, error }));
  }, [status, dataset]);

  useEffect(() => {
    if (canUse) load();
  }, [canUse, load]);

  useEffect(() => {
    if (!canUse) return;
    listDatasets().then(setDatasets).catch(() => setDatasets([]));
    getOverview(month).then((data) => setMissing(data.quality)).catch(() => setMissing([]));
  }, [canUse, month]);

  const rows = state.key === key ? state.rows : null;
  const current = rows && selected ? rows.find((r) => r.id === selected) : null;

  return (
    <DataPage title={t("quality.title")} subtitle={t("quality.subtitle")} layer={t("layers.silver")} layerTone="platform">
      <Message message={message} />
      <PivotTabs
        label={t("quality.status")}
        tabs={STATUSES.map((s) => ({ key: s, label: t(`quality.statuses.${s}`) }))}
        value={status}
        onChange={(value) => { setStatus(value); setSelected(null); }}
      />
      <div className="dp-filters">
        <label className="dp-inline-field">{t("common.dataset")}
          <select className="dp-select dp-select--inline" value={dataset} onChange={(e) => setDataset(e.target.value)}>
            <option value="">{t("common.allDatasets")}</option>
            {datasets.map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
          </select>
        </label>
      </div>
      {state.key === key ? <ErrorBar error={state.error} /> : null}
      <div className="dp-split">
        <div className="dp-split__main">
          <Card flush>
            {rows === null && !state.error ? <div className="dp-card__body"><Loading /></div> : null}
            {rows && !rows.length ? <div className="dp-empty">{t("quality.none")}</div> : null}
            {rows && rows.length ? (
              <div className="dp-table-wrap">
                <table className="dp-table">
                  <thead>
                    <tr>
                      <th>{t("quality.cols.problem")}</th>
                      <th>{t("quality.cols.report")}</th>
                      <th>{t("quality.cols.day")}</th>
                      <th>{t("quality.cols.status")}</th>
                      <th>{t("quality.cols.owner")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((issue) => (
                      <tr key={issue.id} className="is-selectable" aria-selected={issue.id === selected} onClick={() => setSelected(issue.id)}>
                        <td>
                          <div className="dp-statusline">
                            <Severity severity={issue.severity} />
                            <button type="button" className="dp-row-button" onClick={() => setSelected(issue.id)}>{t(`rules.${issue.rule}`)}</button>
                          </div>
                          {issue.field ? <div className="dp-muted">{fieldName(issue.field)}</div> : null}
                        </td>
                        <td>
                          {datasetName(issue.dataset)}
                          <div className="dp-muted">{issue.batch_filename || "—"}</div>
                        </td>
                        <td>
                          {issue.record_date ? day(issue.record_date) : "—"}
                          {issue.row_number ? <div className="dp-muted">{t("ruleDetail.rows", { rows: issue.row_number })}</div> : null}
                        </td>
                        <td><IssueStatus status={issue.status} /></td>
                        <td>
                          {issue.owner_name || "—"}
                          {issue.note ? <div className="dp-muted">{issue.note}</div> : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </Card>
        </div>
        {current ? (
          <div className="dp-split__side">
            <IssuePanel
              key={current.id}
              issue={current}
              onClose={() => setSelected(null)}
              onSaved={() => {
                setMessage({ kind: "ok", text: t("quality.saved") });
                load();
              }}
            />
          </div>
        ) : null}
      </div>

      {missing && missing.some((q) => q.missing.length) ? (
        <Card title={t("quality.missingTitle", { month: monthLabel(month, isMongolian) })} note={t("overview.missingRule")}>
          <div className="data-stack">
            {missing.filter((q) => q.missing.length).map((q) => (
              <div key={q.dataset} className="data-rule">
                <strong>{datasetName(q.dataset)}</strong>
                <div className="data-days">
                  {q.missing.map((d) => (
                    <span key={d} className="data-day">{q.every === "monthly" ? monthLabel(d.slice(0, 7), isMongolian) : day(d)}</span>
                  ))}
                </div>
                <Link to={`/app/data/imports?dataset=${q.dataset}`}>{t("overview.import")}</Link>
              </div>
            ))}
          </div>
        </Card>
      ) : null}
    </DataPage>
  );
}

export default DataQuality;
