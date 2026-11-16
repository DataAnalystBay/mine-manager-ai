import { useEffect, useState } from "react";

import { getHistory, listDatasets } from "../../api/dataApi";
import { Card, Chip, DataPage, ErrorBar, Loading, MessageBar, ValueChange } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Change history: every published change to a report day. */

const TONES = { created: "ok", updated: "info", restored: "warn", removed: "bad" };

function DataHistory() {
  const { t, dateTime, datasetName, dayFull } = useDataText();
  const { canUse } = useDataAccess();
  const [filters, setFilters] = useState({ dataset: "", from: "", to: "" });
  const [datasets, setDatasets] = useState([]);
  const [state, setState] = useState({ key: null, rows: null, error: null });
  const key = JSON.stringify(filters);

  useEffect(() => {
    if (canUse) listDatasets().then(setDatasets).catch(() => setDatasets([]));
  }, [canUse]);

  useEffect(() => {
    if (!canUse) return undefined;
    let active = true;
    const wanted = JSON.stringify(filters);
    const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
    getHistory(params)
      .then((rows) => active && setState({ key: wanted, rows, error: null }))
      .catch((error) => active && setState({ key: wanted, rows: null, error }));
    return () => {
      active = false;
    };
  }, [canUse, filters]);

  const rows = state.key === key ? state.rows : null;
  const set = (name) => (event) => setFilters({ ...filters, [name]: event.target.value });

  return (
    <DataPage title={t("history.title")} subtitle={t("history.subtitle")} layer={t("layers.silverHistory")} layerTone="platform">
      <div role="toolbar" aria-label={t("history.title")} className="dp-commandbar">
        <div className="dp-filters" style={{ padding: "4px 6px" }}>
          <label className="dp-inline-field">{t("common.dataset")}
            <select className="dp-select dp-select--inline" value={filters.dataset} onChange={set("dataset")}>
              <option value="">{t("common.allDatasets")}</option>
              {datasets.map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
            </select>
          </label>
          <label className="dp-inline-field">{t("history.from")}
            <input className="dp-input dp-select--inline" type="date" value={filters.from} onChange={set("from")} />
          </label>
          <label className="dp-inline-field">{t("history.to")}
            <input className="dp-input dp-select--inline" type="date" value={filters.to} onChange={set("to")} />
          </label>
        </div>
      </div>
      <MessageBar tone="info">{t("history.subtitle")}</MessageBar>
      {state.key === key ? <ErrorBar error={state.error} /> : null}
      <Card flush>
        {rows === null && !state.error ? <div className="dp-card__body"><Loading /></div> : null}
        {rows && !rows.length ? <div className="dp-empty">{t("history.none")}</div> : null}
        {rows && rows.length ? (
          <div className="dp-table-wrap">
            <table className="dp-table">
              <thead>
                <tr>
                  <th>{t("history.cols.day")}</th>
                  <th>{t("history.cols.report")}</th>
                  <th>{t("history.cols.action")}</th>
                  <th>{t("history.cols.values")}</th>
                  <th>{t("history.cols.file")}</th>
                  <th>{t("history.cols.by")}</th>
                  <th>{t("history.cols.when")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td><strong>{dayFull(row.record_date)}</strong></td>
                    <td>{datasetName(row.dataset)}</td>
                    <td><Chip tone={TONES[row.action]}>{t(`history.actions.${row.action}`)}</Chip></td>
                    <td><ValueChange before={row.old_values} after={row.new_values} /></td>
                    <td>{row.batch_filename || "—"}</td>
                    <td>{row.changed_by_name || "—"}</td>
                    <td>{dateTime(row.changed_at)}</td>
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

export default DataHistory;
