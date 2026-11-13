import { useCallback, useEffect, useState } from "react";

import { listSources, updateSource } from "../../api/dataApi";
import { Card, Chip, DataPage, DetailPanel, ErrorBar, Field, Loading, Message, SourceStatus } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Sources: where data comes from, who owns it, is it arriving. */

function SourcePanel({ source, canManage, onClose, onSaved }) {
  const { t, errorText, sourceName } = useDataText();
  const [form, setForm] = useState(() => ({
    owner_name: source.owner_name || "",
    expected: source.expected,
    note: source.note || "",
  }));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      onSaved(await updateSource(source.id, form));
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <DetailPanel
      title={sourceName(source.key)}
      onSave={canManage ? save : undefined}
      onCancel={onClose}
      saving={busy}
      error={error}
      saveLabel={t("common.save")}
      cancelLabel={t("common.close")}
      closeLabel={t("common.close")}
    >
      <div className="dp-statusline">
        <Chip>{t(`sources.modules.${source.module}`)} · {t(`sources.kinds.${source.kind}`)}</Chip>
        <SourceStatus source={source} />
      </div>
      <Field label={t("sources.ownerLabel")}>
        {({ id }) => <input id={id} className="dp-input" value={form.owner_name} maxLength={255} disabled={!canManage} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} />}
      </Field>
      <Field label={t("sources.expectedLabel")}>
        {({ id }) => (
          <select id={id} className="dp-select" value={form.expected} disabled={!canManage} onChange={(e) => setForm({ ...form, expected: e.target.value })}>
            <option value="daily">{t("sources.expected.daily")}</option>
            <option value="monthly">{t("sources.expected.monthly")}</option>
            <option value="none">{t("sources.expected.none")}</option>
          </select>
        )}
      </Field>
      <Field label={t("sources.noteLabel")}>
        {({ id }) => <textarea id={id} className="dp-textarea" value={form.note} maxLength={300} disabled={!canManage} onChange={(e) => setForm({ ...form, note: e.target.value })} />}
      </Field>
      {!canManage ? <p className="dp-muted">{t("sources.managerOnly")}</p> : null}
    </DetailPanel>
  );
}

function DataSources() {
  const { t, dateTime, sourceName, dayFull } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(() => {
    listSources().then(setRows).catch(setError);
  }, []);

  useEffect(() => {
    if (canUse) load();
  }, [canUse, load]);

  const current = rows && selected ? rows.find((row) => row.id === selected) : null;

  return (
    <DataPage title={t("sources.title")} subtitle={t("sources.subtitle")} layer={t("layers.sources")}>
      <ErrorBar error={error} />
      <Message message={message} />
      {rows === null && !error ? <Loading /> : null}
      {rows ? (
        <div className="dp-split">
          <div className="dp-split__main">
            <Card flush>
              <div className="dp-table-wrap">
                <table className="dp-table">
                  <thead>
                    <tr>
                      <th>{t("sources.cols.source")}</th>
                      <th>{t("sources.cols.kind")}</th>
                      <th>{t("sources.cols.expected")}</th>
                      <th>{t("sources.cols.last")}</th>
                      <th>{t("sources.cols.status")}</th>
                      <th>{t("sources.cols.owner")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((source) => (
                      <tr key={source.key} className="is-selectable" aria-selected={source.id === selected} onClick={() => setSelected(source.id)}>
                        <td>
                          <button type="button" className="dp-row-button" onClick={() => setSelected(source.id)}>{sourceName(source.key)}</button>
                          <div className="dp-muted">{t(`sources.modules.${source.module}`)}</div>
                          {source.detail?.rejected_7d ? <div className="dp-muted">{t("sources.rejected7d", { n: source.detail.rejected_7d })}</div> : null}
                        </td>
                        <td>{t(`sources.kinds.${source.kind}`)}</td>
                        <td>{t(`sources.expected.${source.expected}`)}</td>
                        <td>{source.module === "core" && source.last_day ? dayFull(source.last_day) : source.last_at ? dateTime(source.last_at) : "—"}</td>
                        <td><SourceStatus source={source} /></td>
                        <td>{source.owner_name || <span className="dp-muted">{t("sources.noOwner")}</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
          {current ? (
            <div className="dp-split__side">
              <SourcePanel
                key={current.id}
                source={current}
                canManage={canManage}
                onClose={() => setSelected(null)}
                onSaved={(saved) => {
                  setRows((list) => list.map((row) => (row.id === saved.id ? saved : row)));
                  setMessage({ kind: "ok", text: t("sources.saved") });
                }}
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataSources;
