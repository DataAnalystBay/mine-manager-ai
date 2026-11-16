import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getMasterData } from "../../api/dataApi";
import useModules from "../../hooks/useModules";
import { Card, Chip, DataPage, ErrorBar, Loading, MessageBar } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · Master data: the site, its equipment and its shifts. */

function DataMasterData() {
  const { t, n, has } = useDataText();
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
    <DataPage title={t("master.title")} subtitle={t("master.subtitle")} layer={t("layers.goldMaster")} layerTone="platform">
      <ErrorBar error={error} />
      {!data && !error ? <Loading /> : null}
      {data ? (
        <>
          <div className="dp-grid2">
            <Card title={t("master.site")}>
              <dl className="data-kv">
                <dt>{t("master.company")}</dt><dd>{data.site.company_name || "—"}</dd>
                <dt>{t("master.mine")}</dt><dd>{data.site.mine_name || "—"}</dd>
                <dt>{t("master.type")}</dt><dd>{data.site.mine_type || data.site.operation_profile || "—"}</dd>
              </dl>
            </Card>
            <Card title={t("master.equipment")}>
              <div className="data-stack">
                <strong style={{ fontSize: 18 }}>{t("master.active", { n: n(equipment.active, 0) })}</strong>
                <span className="dp-muted">{t("master.complete", { n: n(equipment.complete, 0) })} · {t("master.telematics", { n: n(equipment.with_telematics, 0) })}</span>
                <div className="dp-chips" aria-label={t("master.byClass")}>
                  {Object.entries(equipment.by_class).map(([cls, count]) => (
                    <Chip key={cls}>{className(cls)} · {count}</Chip>
                  ))}
                </div>
              </div>
            </Card>
          </div>

          <Card
            title={t("master.incompleteTitle")}
            flush
            actions={
              equipment.incomplete.length ? (
                <span className="data-actions">
                  {modules.fuel ? <Link to="/app/fuel/setup?tab=equipment">{t("master.editFuel")}</Link> : null}
                  {modules.dispatch ? <Link to="/app/dispatch/setup">{t("master.editDispatch")}</Link> : null}
                </span>
              ) : null
            }
          >
            {equipment.incomplete.length ? (
              <div className="dp-table-wrap">
                <table className="dp-table">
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
                        <td><div className="dp-chips">{unit.missing.map((m) => <Chip key={m} tone="warn">{t(`master.missing.${m}`)}</Chip>)}</div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="dp-empty">{t("master.allComplete")}</div>}
          </Card>

          <Card title={t("master.shifts")} flush>
            {data.shifts.length ? (
              <div className="dp-table-wrap">
                <table className="dp-table">
                  <tbody>
                    {data.shifts.map((shift, index) => (
                      <tr key={`${shift.source}-${shift.name}-${index}`}>
                        <td><strong>{shift.name}</strong></td>
                        <td className="num">{shift.start}–{shift.end}</td>
                        <td><Chip>{t(`master.shiftSource.${shift.source}`)}</Chip></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <div className="dp-empty">{t("master.noShifts")}</div>}
          </Card>
          <MessageBar tone="info">{t("master.subtitle")}</MessageBar>
        </>
      ) : null}
    </DataPage>
  );
}

export default DataMasterData;
