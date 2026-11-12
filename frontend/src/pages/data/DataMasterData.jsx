import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getMasterData } from "../../api/dataApi";
import useModules from "../../hooks/useModules";
import { DataPage } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Master data: the site, its equipment and its shifts. */

function DataMasterData() {
  const { t, n, has, errorText } = useDataText();
  const { canUse } = useDataAccess();
  const { modules } = useModules();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (canUse) getMasterData().then(setData).catch(setError);
  }, [canUse]);

  const className = (key) => (has(`master.classes.${key}`) ? t(`master.classes.${key}`) : key);
  const equipment = data?.equipment;

  return (
    <DataPage title={t("master.title")} subtitle={t("master.subtitle")}>
      {error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div> : null}
      {!data && !error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
      {data ? (
        <>
          <div className="fuel-grid">
            <div className="fuel-card">
              <h2 className="fuel-section-title">{t("master.site")}</h2>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <span><span className="fuel-row-sub">{t("master.company")}: </span><strong>{data.site.company_name || "—"}</strong></span>
                <span><span className="fuel-row-sub">{t("master.mine")}: </span><strong>{data.site.mine_name || "—"}</strong></span>
                <span><span className="fuel-row-sub">{t("master.type")}: </span><strong>{data.site.mine_type || data.site.operation_profile || "—"}</strong></span>
              </div>
            </div>
            <div className="fuel-card">
              <h2 className="fuel-section-title">{t("master.equipment")}</h2>
              <div style={{ display: "grid", gap: 6, fontSize: 13 }}>
                <strong style={{ fontSize: 16 }}>{t("master.active", { n: n(equipment.active, 0) })}</strong>
                <span>{t("master.complete", { n: n(equipment.complete, 0) })} · {t("master.telematics", { n: n(equipment.with_telematics, 0) })}</span>
                <div className="data-summary" aria-label={t("master.byClass")}>
                  {Object.entries(equipment.by_class).map(([cls, count]) => (
                    <span key={cls} className="fuel-pill is-gray">{className(cls)} · {count}</span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <div className="fuel-card">
            <h2 className="fuel-section-title">{t("master.incompleteTitle")}</h2>
            {equipment.incomplete.length ? (
              <>
                <div className="fuel-table-wrap">
                  <table className="fuel-table">
                    <thead>
                      <tr>
                        <th>{t("master.cols.code")}</th>
                        <th>{t("master.cols.cls")}</th>
                        <th>{t("master.cols.missing")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {equipment.incomplete.map((unit) => (
                        <tr key={unit.id}>
                          <td><strong>{unit.code}</strong></td>
                          <td>{className(unit.equipment_class)}</td>
                          <td>{unit.missing.map((m) => t(`master.missing.${m}`)).join(", ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginTop: 10, fontSize: 13 }}>
                  {modules.fuel ? <Link to="/app/fuel/setup?tab=equipment" style={{ fontWeight: 800 }}>{t("master.editFuel")} →</Link> : null}
                  {modules.dispatch ? <Link to="/app/dispatch/setup" style={{ fontWeight: 800 }}>{t("master.editDispatch")} →</Link> : null}
                </div>
              </>
            ) : <div className="fuel-empty">{t("master.allComplete")}</div>}
          </div>

          <div className="fuel-card">
            <h2 className="fuel-section-title">{t("master.shifts")}</h2>
            {data.shifts.length ? (
              <div className="fuel-table-wrap">
                <table className="fuel-table">
                  <tbody>
                    {data.shifts.map((shift, index) => (
                      <tr key={`${shift.source}-${shift.name}-${index}`}>
                        <td><strong>{shift.name}</strong></td>
                        <td>{shift.start}–{shift.end}</td>
                        <td><span className="fuel-pill is-gray">{t(`master.shiftSource.${shift.source}`)}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="fuel-empty">{t("master.noShifts")}</div>}
          </div>
        </>
      ) : null}
    </DataPage>
  );
}

export default DataMasterData;
