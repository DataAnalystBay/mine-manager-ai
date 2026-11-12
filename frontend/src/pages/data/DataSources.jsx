import { useCallback, useEffect, useState } from "react";
import { Dialog, DialogActions, DialogContent, DialogTitle } from "@mui/material";

import { listSources, updateSource } from "../../api/dataApi";
import { DataPage, Message, SourceStatus } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Sources: where data comes from, who owns it, is it arriving. */

function OwnerDialog({ source, onClose, onSaved }) {
  const { t, errorText, sourceName } = useDataText();
  const [form, setForm] = useState(() => ({
    owner_name: source.owner_name || "",
    expected: source.expected,
    note: source.note || "",
  }));
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const saved = await updateSource(source.id, form);
      onSaved(saved);
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
      setBusy(false);
    }
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <form onSubmit={save}>
        <DialogTitle sx={{ fontWeight: 900 }}>{t("sources.editTitle")} · {sourceName(source.key)}</DialogTitle>
        <DialogContent>
          <div className="data-dialog">
            <Message message={message} />
            <label className="fuel-field">{t("sources.ownerLabel")}
              <input className="fuel-input" value={form.owner_name} maxLength={255} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} />
            </label>
            <label className="fuel-field">{t("sources.expectedLabel")}
              <select className="fuel-input" value={form.expected} onChange={(e) => setForm({ ...form, expected: e.target.value })}>
                <option value="daily">{t("sources.expected.daily")}</option>
                <option value="monthly">{t("sources.expected.monthly")}</option>
                <option value="none">{t("sources.expected.none")}</option>
              </select>
            </label>
            <label className="fuel-field">{t("sources.noteLabel")}
              <input className="fuel-input" value={form.note} maxLength={300} onChange={(e) => setForm({ ...form, note: e.target.value })} />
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

function DataSources() {
  const { t, dateTime, errorText, sourceName, dayFull } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [editing, setEditing] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(() => {
    listSources().then(setRows).catch(setError);
  }, []);

  useEffect(() => {
    if (canUse) load();
  }, [canUse, load]);

  return (
    <DataPage title={t("sources.title")} subtitle={t("sources.subtitle")}>
      {error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div> : null}
      <Message message={message} />
      {!canManage ? <p className="fuel-note" style={{ margin: 0 }}>{t("sources.managerOnly")}</p> : null}
      {rows === null && !error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
      {rows ? (
        <div className="fuel-card">
          <div className="fuel-table-wrap">
            <table className="fuel-table">
              <thead>
                <tr>
                  <th>{t("sources.cols.source")}</th>
                  <th>{t("sources.cols.module")}</th>
                  <th>{t("sources.cols.kind")}</th>
                  <th>{t("sources.cols.expected")}</th>
                  <th>{t("sources.cols.last")}</th>
                  <th>{t("sources.cols.status")}</th>
                  <th>{t("sources.cols.owner")}</th>
                  {canManage ? <th aria-label={t("sources.edit")} /> : null}
                </tr>
              </thead>
              <tbody>
                {rows.map((source) => (
                  <tr key={source.key}>
                    <td>
                      <strong>{sourceName(source.key)}</strong>
                      {source.detail?.rejected_7d ? <div className="fuel-row-sub">{t("sources.rejected7d", { n: source.detail.rejected_7d })}</div> : null}
                      {source.note ? <div className="fuel-row-sub">{source.note}</div> : null}
                    </td>
                    <td><span className="fuel-pill is-gray">{t(`sources.modules.${source.module}`)}</span></td>
                    <td>{t(`sources.kinds.${source.kind}`)}</td>
                    <td>{t(`sources.expected.${source.expected}`)}</td>
                    <td>{source.module === "core" && source.last_day ? dayFull(source.last_day) : source.last_at ? dateTime(source.last_at) : "—"}</td>
                    <td><SourceStatus source={source} /></td>
                    <td>{source.owner_name || <span className="fuel-row-sub">{t("sources.noOwner")}</span>}</td>
                    {canManage ? (
                      <td><button type="button" className="fuel-btn is-small" onClick={() => setEditing(source)}>{t("sources.edit")}</button></td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
      {editing ? (
        <OwnerDialog
          key={editing.id}
          source={editing}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setEditing(null);
            setRows((current) => current.map((row) => (row.id === saved.id ? saved : row)));
            setMessage({ kind: "ok", text: t("sources.saved") });
          }}
        />
      ) : null}
    </DataPage>
  );
}

export default DataSources;
