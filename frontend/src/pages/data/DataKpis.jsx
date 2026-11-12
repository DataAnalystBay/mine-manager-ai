import { useEffect, useState } from "react";

import { listKpis } from "../../api/dataApi";
import { DataPage } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · KPI dictionary: one definition per KPI. */

const MODULES = ["core", "fuel", "dispatch"];

function DataKpis() {
  const { t, raw, errorText, sourceName } = useDataText();
  const { canUse } = useDataAccess();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (canUse) listKpis().then(setRows).catch(setError);
  }, [canUse]);

  return (
    <DataPage title={t("kpis.title")} subtitle={t("kpis.subtitle")}>
      {error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div> : null}
      {rows === null && !error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
      {rows
        ? MODULES.filter((module) => rows.some((k) => k.module === module)).map((module) => (
          <div key={module} className="fuel-card">
            <h2 className="fuel-section-title">{t(`sources.modules.${module}`)}</h2>
            <div className="fuel-table-wrap">
              <table className="fuel-table">
                <thead>
                  <tr>
                    <th>{t("kpis.cols.kpi")}</th>
                    <th>{t("kpis.cols.meaning")}</th>
                    <th>{t("kpis.cols.formula")}</th>
                    <th>{t("kpis.cols.unit")}</th>
                    <th>{t("kpis.cols.source")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.filter((k) => k.module === module).map((kpi) => {
                    const [name, meaning] = raw(`kpis.names.${kpi.key}`) || [kpi.key, ""];
                    return (
                      <tr key={kpi.key}>
                        <td><strong>{name}</strong></td>
                        <td>{meaning}</td>
                        <td><code style={{ fontSize: 12 }}>{kpi.formula}</code></td>
                        <td>{kpi.unit}</td>
                        <td>{sourceName(kpi.dataset)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        ))
        : null}
    </DataPage>
  );
}

export default DataKpis;
