import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Dialog, DialogActions, DialogContent, DialogTitle } from "@mui/material";

import { getOverview, listDatasets, listIssues, updateIssue } from "../../api/dataApi";
import { DataPage, IssueStatus, Message, RuleText, Severity } from "./DataUi";
import { monthLabel, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Data quality: what the checks found, and who is fixing it. */

const STATUSES = ["open", "accepted", "fixed", "ignored", "all"];

function IssueDialog({ issue, onClose, onSaved }) {
  const { t, errorText } = useDataText();
  const [form, setForm] = useState(() => ({ status: issue.status, owner_name: issue.owner_name || "", note: issue.note || "" }));
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const isError = issue.severity === "error";
  const choices = isError ? ["open", "fixed"] : ["open", "accepted", "fixed", "ignored"];

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const body = { owner_name: form.owner_name, note: form.note };
      if (form.status !== issue.status) body.status = form.status;
      onSaved(await updateIssue(issue.id, body));
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      setBusy(false);
    }
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={save}>
        <DialogTitle sx={{ fontWeight: 900 }}>{t("quality.editTitle")}</DialogTitle>
        <DialogContent>
          <div className="data-dialog">
            <RuleText issue={issue} />
            <Message message={message} />
            {isError ? <p className="fuel-note" style={{ margin: 0 }}>{t("quality.errorHint")}</p> : null}
            <label className="fuel-field">{t("quality.markAs")}
              <select className="fuel-input" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                {choices.map((status) => <option key={status} value={status}>{t(`quality.statuses.${status}`)}</option>)}
              </select>
            </label>
            <label className="fuel-field">{t("quality.owner")}
              <input className="fuel-input" value={form.owner_name} maxLength={255} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} />
            </label>
            <label className="fuel-field">{t("quality.note")}
              <input className="fuel-input" value={form.note} maxLength={500} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            </label>
          </div>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <button type="button" className="fuel-btn" onClick={onClose}>{t("common.cancel")}</button>
          <button type="submit" className="fuel-btn is-primary" disabled={busy}>{t("common.save")}</button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

function DataQuality() {
  const { t, day, localInput, isMongolian, datasetName, fieldName, errorText } = useDataText();
  const { canUse } = useDataAccess();
  const [status, setStatus] = useState("open");
  const [dataset, setDataset] = useState("");
  const [datasets, setDatasets] = useState([]);
  const [state, setState] = useState({ key: null, rows: null, error: null });
  const [missing, setMissing] = useState(null);
  const [editing, setEditing] = useState(null);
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

  return (
    <DataPage title={t("quality.title")} subtitle={t("quality.subtitle")}>
      <Message message={message} />
      <div className="fuel-card" style={{ gap: 12 }}>
        <div className="fuel-filters">
          <label className="fuel-field">{t("quality.status")}
            <select className="fuel-input" value={status} onChange={(e) => setStatus(e.target.value)}>
              {STATUSES.map((s) => <option key={s} value={s}>{t(`quality.statuses.${s}`)}</option>)}
            </select>
          </label>
          <label className="fuel-field">{t("common.dataset")}
            <select className="fuel-input" value={dataset} onChange={(e) => setDataset(e.target.value)}>
              <option value="">{t("common.allDatasets")}</option>
              {datasets.map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
            </select>
          </label>
        </div>
        {state.error && state.key === key ? <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div> : null}
        {rows === null && !state.error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {rows && !rows.length ? <div className="fuel-empty">{t("quality.none")}</div> : null}
        {rows && rows.length ? (
          <div className="fuel-table-wrap">
            <table className="fuel-table">
              <thead>
                <tr>
                  <th>{t("quality.cols.report")}</th>
                  <th>{t("quality.cols.file")}</th>
                  <th className="is-num">{t("quality.cols.row")}</th>
                  <th>{t("quality.cols.day")}</th>
                  <th>{t("quality.cols.field")}</th>
                  <th>{t("quality.cols.problem")}</th>
                  <th>{t("quality.cols.status")}</th>
                  <th>{t("quality.cols.owner")}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((issue) => (
                  <tr key={issue.id}>
                    <td>{datasetName(issue.dataset)}</td>
                    <td>{issue.batch_filename || "—"}</td>
                    <td className="is-num">{issue.row_number || "—"}</td>
                    <td>{issue.record_date ? day(issue.record_date) : "—"}</td>
                    <td>{issue.field ? fieldName(issue.field) : "—"}</td>
                    <td><div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}><Severity severity={issue.severity} /><RuleText issue={issue} /></div></td>
                    <td><IssueStatus status={issue.status} /></td>
                    <td>
                      {issue.owner_name || "—"}
                      {issue.note ? <div className="fuel-row-sub">{issue.note}</div> : null}
                    </td>
                    <td><button type="button" className="fuel-btn is-small" onClick={() => setEditing(issue)}>{t("quality.edit")}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      {missing && missing.some((q) => q.missing.length) ? (
        <div className="fuel-card">
          <h2 className="fuel-section-title">{t("quality.missingTitle", { month: monthLabel(month, isMongolian) })}</h2>
          <div style={{ display: "grid", gap: 10 }}>
            {missing.filter((q) => q.missing.length).map((q) => (
              <div key={q.dataset} style={{ display: "grid", gap: 4 }}>
                <strong style={{ fontSize: 13 }}>{datasetName(q.dataset)}</strong>
                <div className="data-days">
                  {q.missing.map((d) => (
                    <span key={d} className="data-day">{q.every === "monthly" ? monthLabel(d.slice(0, 7), isMongolian) : day(d)}</span>
                  ))}
                </div>
                <Link to={`/app/data/imports?dataset=${q.dataset}`} style={{ fontWeight: 800, fontSize: 13 }}>{t("overview.import")} →</Link>
              </div>
            ))}
          </div>
          <p className="fuel-note" style={{ marginBottom: 0 }}>{t("overview.missingRule")}</p>
        </div>
      ) : null}

      {editing ? (
        <IssueDialog
          key={editing.id}
          issue={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setMessage({ kind: "ok", text: t("quality.saved") });
            load();
          }}
        />
      ) : null}
    </DataPage>
  );
}

export default DataQuality;
