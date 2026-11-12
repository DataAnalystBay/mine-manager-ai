import { useEffect, useState } from "react";

import { getHistory, listDatasets } from "../../api/dataApi";
import { DataPage, ValueChange } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Change history: every published change to a report day. */

const TONES = { created: "is-green", updated: "is-orange", restored: "is-blue", removed: "is-gray" };

function DataHistory() {
  const { t, dateTime, datasetName, errorText, dayFull } = useDataText();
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
    <DataPage title={t("history.title")} subtitle={t("history.subtitle")}>
      <div className="fuel-card" style={{ gap: 12 }}>
        <div className="fuel-filters">
          <label className="fuel-field">{t("common.dataset")}
            <select className="fuel-input" value={filters.dataset} onChange={set("dataset")}>
              <option value="">{t("common.allDatasets")}</option>
              {datasets.map((d) => <option key={d.key} value={d.key}>{datasetName(d.key)}</option>)}
            </select>
          </label>
          <label className="fuel-field">{t("history.from")}
            <input className="fuel-input" type="date" value={filters.from} onChange={set("from")} />
          </label>
          <label className="fuel-field">{t("history.to")}
            <input className="fuel-input" type="date" value={filters.to} onChange={set("to")} />
          </label>
        </div>
        {state.error && state.key === key ? <div role="alert" className="fuel-alert is-red"><span>{errorText(state.error)}</span></div> : null}
        {rows === null && !state.error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {rows && !rows.length ? <div className="fuel-empty">{t("history.none")}</div> : null}
        {rows && rows.length ? (
          <div className="fuel-table-wrap">
            <table className="fuel-table">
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
                    <td><span className={`fuel-pill ${TONES[row.action] || "is-gray"}`}>{t(`history.actions.${row.action}`)}</span></td>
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
      </div>
    </DataPage>
  );
}

export default DataHistory;
