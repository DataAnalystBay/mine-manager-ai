import { useEffect, useState } from "react";

import { listKpis } from "../../api/dataApi";
import { Card, Chip, DataPage, ErrorBar, Loading } from "./DataUi";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/* Data Management · KPI dictionary: one definition per KPI. */

const MODULES = ["core", "fuel", "dispatch"];

function DataKpis() {
  const { t, raw, sourceName } = useDataText();
  const { canUse } = useDataAccess();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    if (canUse) listKpis().then(setRows).catch(setError);
  }, [canUse]);

  const nameOf = (kpi) => (raw(`kpis.names.${kpi.key}`) || [kpi.key, ""]);
  const current = rows ? rows.find((k) => k.key === selected) || rows[0] : null;

  return (
    <DataPage title={t("kpis.title")} subtitle={t("kpis.subtitle")} layer={t("layers.goldKpi")} layerTone="platform">
      <ErrorBar error={error} />
      {rows === null && !error ? <Loading /> : null}
      {rows && current ? (
        <div className="dp-split">
          <div className="dp-split__side" style={{ flex: "1 1 280px" }}>
            <Card flush>
              {MODULES.filter((module) => rows.some((k) => k.module === module)).map((module) => (
                <div key={module}>
                  <div className="dp-card__head"><h2 className="dp-h2">{t(`sources.modules.${module}`)}</h2></div>
                  <ul className="dp-sources">
                    {rows.filter((k) => k.module === module).map((kpi) => (
                      <li key={kpi.key} aria-current={kpi.key === current.key ? "true" : undefined} style={kpi.key === current.key ? { background: "var(--selbg)" } : undefined}>
                        <button type="button" className="dp-row-button" onClick={() => setSelected(kpi.key)}>{nameOf(kpi)[0]}</button>
                        <span className="dp-muted">{kpi.unit}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </Card>
          </div>
          <div className="dp-split__main">
            <Card title={nameOf(current)[0]} actions={<Chip>{t(`sources.modules.${current.module}`)}</Chip>}>
              <div className="data-stack">
                <p className="dp-subtitle" style={{ margin: 0 }}>{nameOf(current)[1]}</p>
                <div className="dp-note"><span className="dp-muted">{t("kpis.cols.formula")}</span><div className="data-formula" style={{ fontSize: 15, marginTop: 4 }}>{current.formula}</div></div>
                <dl className="data-kv">
                  <dt>{t("kpis.cols.unit")}</dt><dd>{current.unit || "—"}</dd>
                  <dt>{t("kpis.cols.source")}</dt><dd>{sourceName(current.dataset)}</dd>
                </dl>
              </div>
            </Card>
          </div>
        </div>
      ) : null}
    </DataPage>
  );
}

export default DataKpis;
