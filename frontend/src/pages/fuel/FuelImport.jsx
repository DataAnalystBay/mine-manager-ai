import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import {
  commitImport,
  downloadImportTemplate,
  getDataQuality,
  listEquipment,
  listImports,
  listTanks,
  saveImportMatches,
  setImportMapping,
  undoImport,
  uploadImport,
} from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { canCorrectFuel } from "../../utils/fuelRoles";
import useFuelText from "./useFuelText";
import "./fuel.css";

/*
 * Target Design board 07 — Import & data quality.
 * Upload → match columns → check rows → import. Nothing is written
 * until the last step, and every import can be undone as a whole.
 */

const DATASETS = ["fills", "deliveries", "dips"];
const DATE_FORMATS = ["DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"];
const UNITS = ["litres", "m3"];

// Data quality checks and the flags each one counts (board 07).
const QUALITY_CHECKS = [
  { key: "duplicates", flags: ["possible_duplicate"] },
  { key: "meter", flags: ["meter_backwards", "meter_not_moving", "meter_broken", "meter_missing"] },
  { key: "late", flags: ["late_entry"] },
  { key: "delivery", flags: ["delivery_short", "delivery_over"] },
  { key: "dips", flags: [] },
];

const MN_MONTH = (year, month) => `${year} оны ${Number(month)}-р сар`;
const EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function Wizard({ steps, current }) {
  return (
    <ol className="fuel-wizard" aria-label="Import steps">
      {steps.map((label, index) => {
        const state = index < current ? "is-done" : index === current ? "is-current" : "";
        return (
          <li key={label} className={`fuel-wizard__step ${state}`} aria-current={index === current ? "step" : undefined}>
            <span className="fuel-wizard__mark" aria-hidden="true">{index < current ? "✓" : index + 1}</span>
            <span>{label}</span>
          </li>
        );
      })}
    </ol>
  );
}

function DataQuality({ month, onMonth, t, raw, n, isMongolian }) {
  const [state, setState] = useState({ month: null, data: null, error: null });

  useEffect(() => {
    let active = true;
    getDataQuality(month)
      .then((data) => active && setState({ month, data, error: null }))
      .catch((error) => active && setState({ month, data: null, error }));
    return () => {
      active = false;
    };
  }, [month]);

  const current = state.month === month;
  const data = current ? state.data : null;
  const [year, number] = month.split("-");
  const monthLabel = isMongolian ? MN_MONTH(year, number) : `${EN_MONTHS[Number(number) - 1]} ${year}`;

  const countFor = (check) =>
    check.key === "dips" ? data?.missing_dip_days ?? 0 : check.flags.reduce((sum, flag) => sum + (data?.flags?.[flag] ?? 0), 0);

  const linkFor = (check) => {
    if (check.key === "dips") return "/app/fuel/tanks";
    const busiest = [...check.flags].sort((a, b) => (data?.flags?.[b] ?? 0) - (data?.flags?.[a] ?? 0))[0];
    return `/app/fuel/transactions?flag=${busiest}`;
  };

  return (
    <section className="fuel-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", alignItems: "start" }}>
      <div className="fuel-card">
        <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
          <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("imp.qualityTitle", { month: monthLabel })}</h2>
          <input
            className="fuel-input"
            type="month"
            value={month}
            onChange={(event) => event.target.value && onMonth(event.target.value)}
            aria-label={t("imp.qualityTitle", { month: monthLabel })}
            style={{ maxWidth: 170 }}
          />
        </div>
        {!current ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {current && state.error ? <div role="alert" className="fuel-alert is-red"><span>{t("errors.generic")}</span></div> : null}
        {data && data.records === 0 ? <div className="fuel-empty">{t("imp.noRecords")}</div> : null}
        {data && data.records > 0 ? (
          <>
            <div className="fuel-card-label">{t("imp.overall")}</div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
              <span className="fuel-big-number">{n(data.passing_pct, 1)}%</span>
              <span className="fuel-note">{t("imp.passing")}</span>
            </div>
            <div className="fuel-note">{t("imp.recordsLine", { records: n(data.records, 0), review: n(data.needs_review, 0) })}</div>
          </>
        ) : null}
      </div>

      <div className="fuel-card">
        <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("imp.checksTitle")}</h2>
        <div className="fuel-table-wrap" style={{ border: 0 }}>
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("imp.checkCols.check")}</th>
                <th>{t("imp.checkCols.looksFor")}</th>
                <th className="is-num">#</th>
                <th>{t("imp.checkCols.open")}</th>
              </tr>
            </thead>
            <tbody>
              {QUALITY_CHECKS.map((check) => {
                const [name, looksFor] = raw(`imp.checks.${check.key}`) || [];
                const count = countFor(check);
                return (
                  <tr key={check.key}>
                    <td><strong>{name}</strong></td>
                    <td className="fuel-row-sub" style={{ fontSize: 12 }}>{looksFor}</td>
                    <td className="is-num">
                      <span className={`fuel-pill ${count ? "is-orange" : "is-green"}`}>{n(count, 0)}</span>
                    </td>
                    <td>{count ? <Link to={linkFor(check)} style={{ fontWeight: 800 }}>{t("imp.reviewLink")}</Link> : "—"}</td>
                  </tr>
                );
              })}
              <TelematicsCheck telematics={data?.telematics} t={t} raw={raw} n={n} />
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

// Hour meter at fills vs the telematics engine-hours counter (Phase 5).
function TelematicsCheck({ telematics, t, raw, n }) {
  const [name, looksFor] = raw("qualityP5.telematics") || [];
  const connected = Boolean(telematics?.units_with_data);
  const mismatch = telematics?.mismatch || [];
  return (
    <tr>
      <td><strong>{name}</strong></td>
      <td className="fuel-row-sub" style={{ fontSize: 12 }}>
        {looksFor}
        <div>
          {connected ? t("qualityP5.compared", { n: telematics.units_compared, bad: mismatch.length }) : t("qualityP5.none")}
        </div>
        {mismatch.slice(0, 5).map((m) => (
          <div key={m.equipment_id} style={{ color: "#9a3412" }}>
            {t("qualityP5.row", { code: m.code, meter: n(m.meter_hours, 0), tele: n(m.telematics_hours, 0), pct: `${m.diff_pct > 0 ? "+" : ""}${n(m.diff_pct, 0)}` })}
          </div>
        ))}
      </td>
      <td className="is-num">
        {connected ? <span className={`fuel-pill ${mismatch.length ? "is-orange" : "is-green"}`}>{n(mismatch.length, 0)}</span> : "—"}
      </td>
      <td>{mismatch.length ? <Link to="/app/fuel/anomalies" style={{ fontWeight: 800 }}>{t("imp.reviewLink")}</Link> : "—"}</td>
    </tr>
  );
}

function FuelImport() {
  const { t, raw, n, day, dateTime, errorText, localInput, isMongolian } = useFuelText();
  const { user } = useAuth();
  const supervisor = canCorrectFuel(user?.role);

  const [dataset, setDataset] = useState("fills");
  const [batch, setBatch] = useState(null);
  const [view, setView] = useState("upload");
  const [mapping, setMapping] = useState({});
  const [options, setOptions] = useState({ date_format: "DD.MM.YYYY", unit: "litres" });
  const [matches, setMatches] = useState({});
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const [history, setHistory] = useState([]);
  const [registry, setRegistry] = useState({ equipment: [], tank: [] });
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [qualityKey, setQualityKey] = useState(0);

  const loadHistory = useCallback(() => {
    if (!supervisor) return;
    listImports().then(setHistory).catch(() => setHistory([]));
  }, [supervisor]);

  useEffect(() => { loadHistory(); }, [loadHistory]);

  useEffect(() => {
    if (!supervisor) return;
    Promise.all([listEquipment({ active_only: true }), listTanks({ active_only: true })])
      .then(([equipment, tanks]) => setRegistry({ equipment, tank: tanks }))
      .catch(() => undefined);
  }, [supervisor]);

  const steps = raw("imp.steps") || [];
  const stepIndex = { upload: 0, map: 1, check: 2, done: 4 }[view];
  const summary = batch?.summary || null;

  const run = async (label, action) => {
    setBusy(label);
    setError(null);
    setMessage(null);
    try {
      await action();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(null);
    }
  };

  const upload = (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    run("upload", async () => {
      const result = await uploadImport(dataset, file);
      setBatch(result);
      setMapping(result.mapping || {});
      setOptions(result.options || { date_format: "DD.MM.YYYY", unit: "litres" });
      setMatches({});
      setView("map");
    });
  };

  const checkRows = () =>
    run("check", async () => {
      const result = await setImportMapping(batch.id, { mapping, options });
      setBatch(result);
      setView("check");
    });

  const unknown = useMemo(() => {
    if (!summary?.unknown) return [];
    return ["equipment", "tank"].flatMap((kind) =>
      (summary.unknown[kind] || []).map((item) => ({ ...item, kind, key: `${kind}:${item.value}` }))
    );
  }, [summary]);

  const matchValue = (item) => matches[item.key] ?? (item.suggestion ? String(item.suggestion.id) : "");

  const saveMatches = () =>
    run("matches", async () => {
      const chosen = unknown
        .filter((item) => matchValue(item))
        .map((item) => ({ kind: item.kind, value: item.value, target_id: Number(matchValue(item)) }));
      if (!chosen.length) return;
      const result = await saveImportMatches(batch.id, chosen);
      setBatch(result);
      setMatches({});
    });

  const commit = () =>
    run("commit", async () => {
      const result = await commitImport(batch.id);
      setBatch(result);
      setView("done");
      setMessage(t("imp.done", { n: n(result.summary?.imported ?? 0, 0) }));
      loadHistory();
      setQualityKey((key) => key + 1);
    });

  const restart = () => {
    setBatch(null);
    setView("upload");
    setMessage(null);
    setError(null);
  };

  const undo = (row) => {
    if (!window.confirm(t("imp.undoConfirm"))) return;
    run(`undo-${row.id}`, async () => {
      const result = await undoImport(row.id);
      loadHistory();
      setQualityKey((key) => key + 1);
      setMessage(t("imp.undone", { n: n(result.voided, 0) }));
    });
  };

  const reasonText = (code) => {
    for (const key of [`imp.reasons.${code}`, `errors.${code}`, `flags.${code}`]) {
      const text = t(key);
      if (text !== `fuel.${key}`) return text;
    }
    return code;
  };

  const importable = summary ? summary.ready + summary.review : 0;

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("imp.title")}</h1>
          <p className="fuel-subtitle">{t("imp.subtitle")}</p>
        </div>
        <div className="fuel-header__actions">
          <select className="fuel-select" value={dataset} onChange={(event) => setDataset(event.target.value)} aria-label={t("imp.dataset")} disabled={view !== "upload"}>
            {DATASETS.map((key) => <option key={key} value={key}>{t(`imp.datasets.${key}`)}</option>)}
          </select>
          <button type="button" className="fuel-btn" onClick={() => downloadImportTemplate(dataset).catch((err) => setError(errorText(err)))}>
            {t("imp.templates")}
          </button>
        </div>
      </header>

      {message ? <div role="status" className="fuel-alert is-green"><span>{message}</span></div> : null}
      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}

      {!supervisor ? (
        <div className="fuel-alert is-blue"><span>{t("imp.onlySupervisors")}</span></div>
      ) : (
        <section className="fuel-card" style={{ gap: 16 }}>
          <Wizard steps={steps} current={stepIndex} />

          {view === "upload" ? (
            <div className="fuel-stack">
              <div className="fuel-form-grid">
                <label className="fuel-field">{t("imp.dataset")}
                  <select className="fuel-select" value={dataset} onChange={(event) => setDataset(event.target.value)}>
                    {DATASETS.map((key) => <option key={key} value={key}>{t(`imp.datasets.${key}`)}</option>)}
                  </select>
                </label>
              </div>
              <label className="fuel-dropzone">
                <input type="file" accept=".xlsx,.csv" onChange={upload} disabled={Boolean(busy)} className="fuel-visually-hidden" />
                <strong>{busy === "upload" ? t("imp.uploading") : t("imp.chooseFile")}</strong>
                <span className="fuel-note">{t("imp.undoNote")}</span>
              </label>
            </div>
          ) : null}

          {batch && view !== "upload" ? (
            <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
              <span className="fuel-pill is-blue">{t(`imp.datasets.${batch.dataset}`)}</span>
              <span className="fuel-note">{t("imp.fileInfo", { file: batch.filename, rows: n(batch.rows, 0) })}</span>
            </div>
          ) : null}

          {view === "map" && batch ? (
            <div className="fuel-stack">
              <div className="fuel-form-grid">
                <label className="fuel-field">{t("imp.dateFormat")}
                  <select className="fuel-select" value={options.date_format} onChange={(event) => setOptions({ ...options, date_format: event.target.value })}>
                    {DATE_FORMATS.map((format) => <option key={format} value={format}>{format}</option>)}
                  </select>
                </label>
                <label className="fuel-field">{t("imp.unit")}
                  <select className="fuel-select" value={options.unit} onChange={(event) => setOptions({ ...options, unit: event.target.value })}>
                    {UNITS.map((unit) => <option key={unit} value={unit}>{t(`imp.units.${unit}`)}</option>)}
                  </select>
                </label>
              </div>
              <div className="fuel-table-wrap">
                <table className="fuel-table" style={{ minWidth: 620 }}>
                  <thead>
                    <tr>
                      <th>{t("imp.colField")}</th>
                      <th>{t("imp.colColumn")}</th>
                      <th>{t("imp.colSample")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(batch.fields || []).map((field) => {
                      const index = mapping[field.key];
                      const sample = index === null || index === undefined ? [] : batch.samples?.[index] || [];
                      return (
                        <tr key={field.key}>
                          <td>
                            <strong>{t(`imp.fields.${field.key}`)}</strong>
                            {field.required ? <span className="fuel-row-sub"> · {t("imp.required")}</span> : null}
                          </td>
                          <td>
                            <select
                              className="fuel-select"
                              aria-label={t(`imp.fields.${field.key}`)}
                              value={index === null || index === undefined ? "" : String(index)}
                              onChange={(event) =>
                                setMapping({ ...mapping, [field.key]: event.target.value === "" ? null : Number(event.target.value) })
                              }
                            >
                              <option value="">{t("imp.notImported")}</option>
                              {batch.columns.map((column, columnIndex) => (
                                <option key={`${column}-${columnIndex}`} value={columnIndex}>{column || `#${columnIndex + 1}`}</option>
                              ))}
                            </select>
                          </td>
                          <td className="fuel-row-sub" style={{ fontSize: 12 }}>{sample.filter(Boolean).join(" · ") || "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="fuel-header__row">
                <button type="button" className="fuel-btn" onClick={restart}>{t("imp.back")}</button>
                <button type="button" className="fuel-btn is-primary" onClick={checkRows} disabled={Boolean(busy)}>
                  {busy === "check" ? t("common.saving") : t("imp.check")}
                </button>
              </div>
            </div>
          ) : null}

          {view === "check" && summary ? (
            <div className="fuel-stack">
              {summary.missing_columns?.length ? (
                <div role="alert" className="fuel-alert is-red">
                  <span>{t("errors.column_missing")} ({summary.missing_columns.map((key) => t(`imp.fields.${key}`)).join(", ")})</span>
                </div>
              ) : null}

              {unknown.length ? (
                <div className="fuel-stack" style={{ gap: 10 }}>
                  <div>
                    <strong style={{ fontSize: 14 }}>{batch.dataset === "fills" && unknown.some((u) => u.kind === "equipment") ? t("imp.matchEquipment") : t("imp.matchTanks")}</strong>
                    <p className="fuel-note" style={{ margin: "4px 0 0" }}>{t("imp.matchNote")}</p>
                  </div>
                  <div className="fuel-form-grid">
                    {unknown.map((item) => (
                      <label key={item.key} className="fuel-field">
                        {t("imp.matchLabel", { value: item.value })} <span className="fuel-row-sub">· {t("imp.matchRows", { n: item.rows })}</span>
                        <select
                          className="fuel-select"
                          value={matchValue(item)}
                          onChange={(event) => setMatches({ ...matches, [item.key]: event.target.value })}
                        >
                          <option value="">{t("imp.choose")}</option>
                          {registry[item.kind].map((row) => (
                            <option key={row.id} value={row.id}>
                              {row.code}{item.suggestion?.id === row.id ? ` ${t("imp.suggested")}` : ""}
                            </option>
                          ))}
                        </select>
                      </label>
                    ))}
                  </div>
                  <div>
                    <button type="button" className="fuel-btn" onClick={saveMatches} disabled={Boolean(busy) || !unknown.some(matchValue)}>
                      {busy === "matches" ? t("common.saving") : t("imp.saveMatches")}
                    </button>
                  </div>
                </div>
              ) : null}

              <div className="fuel-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
                <div className="fuel-alert is-green"><span><strong>{t("imp.ready", { n: n(summary.ready, 0) })}</strong></span></div>
                <div className="fuel-alert is-orange"><span><strong>{t("imp.review", { n: n(summary.review, 0) })}</strong></span></div>
                <div className="fuel-alert is-blue"><span><strong>{t("imp.duplicate", { n: n(summary.duplicate, 0) })}</strong></span></div>
                <div className="fuel-alert is-red"><span><strong>{t("imp.error", { n: n(summary.error, 0) })}</strong></span></div>
              </div>
              {summary.date_from ? (
                <div className="fuel-note">{t("imp.dateRange", { from: day(summary.date_from), to: day(summary.date_to) })}</div>
              ) : null}

              {summary.errors?.length ? (
                <div className="fuel-stack" style={{ gap: 6 }}>
                  <strong style={{ fontSize: 14 }}>{t("imp.errorsTitle")}</strong>
                  <ul style={{ margin: 0, paddingLeft: 20, fontSize: 13, lineHeight: 1.6, color: "#334155", maxHeight: 220, overflowY: "auto" }}>
                    {summary.errors.map((item) => (
                      <li key={item.row}>{t("imp.errorRow", { row: item.row, reasons: item.reasons.map(reasonText).join(", ") })}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="fuel-header__row">
                <button type="button" className="fuel-btn" onClick={() => setView("map")}>{t("imp.back")}</button>
                <button
                  type="button"
                  className="fuel-btn is-primary"
                  onClick={commit}
                  disabled={Boolean(busy) || importable === 0 || Boolean(summary.missing_columns?.length)}
                >
                  {busy === "commit" ? t("imp.importing") : t("imp.importN", { n: n(importable, 0) })}
                </button>
              </div>
            </div>
          ) : null}

          {view === "done" ? (
            <div className="fuel-header__row">
              <button type="button" className="fuel-btn is-primary" onClick={restart}>{t("imp.newImport")}</button>
              <Link className="fuel-btn" to="/app/fuel/transactions?source=excel">{t("nav.transactions")}</Link>
            </div>
          ) : null}
        </section>
      )}

      <DataQuality key={qualityKey} month={month} onMonth={setMonth} t={t} raw={raw} n={n} isMongolian={isMongolian} />

      {supervisor ? (
        <section className="fuel-stack">
          <h2 className="fuel-section-title">{t("imp.historyTitle")}</h2>
          <p className="fuel-note" style={{ margin: 0 }}>{t("imp.undoNote")}</p>
          {history.length === 0 ? <div className="fuel-empty">{t("imp.noHistory")}</div> : (
            <div className="fuel-table-wrap">
              <table className="fuel-table" style={{ minWidth: 820 }}>
                <thead>
                  <tr>
                    <th>{t("imp.historyCols.date")}</th>
                    <th>{t("imp.historyCols.file")}</th>
                    <th>{t("imp.historyCols.dataset")}</th>
                    <th className="is-num">{t("imp.historyCols.rows")}</th>
                    <th className="is-num">{t("imp.historyCols.imported")}</th>
                    <th className="is-num">{t("imp.historyCols.review")}</th>
                    <th className="is-num">{t("imp.historyCols.skipped")}</th>
                    <th>{t("imp.historyCols.by")}</th>
                    <th>{t("imp.historyCols.status")}</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {history.map((row) => (
                    <tr key={row.id}>
                      <td>{dateTime(row.imported_at || row.created_at)}</td>
                      <td style={{ maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={row.filename}>{row.filename}</td>
                      <td>{t(`imp.datasets.${row.dataset}`)}</td>
                      <td className="is-num">{n(row.rows, 0)}</td>
                      <td className="is-num">{n(row.summary?.imported ?? 0, 0)}</td>
                      <td className="is-num">{n(row.summary?.review ?? 0, 0)}</td>
                      <td className="is-num">{n((row.summary?.duplicate ?? 0) + (row.summary?.error ?? 0), 0)}</td>
                      <td>{row.created_by_name || "—"}</td>
                      <td>
                        <span className={`fuel-pill ${row.status === "imported" ? "is-green" : "is-gray"}`}>{t(`imp.statuses.${row.status}`)}</span>
                      </td>
                      <td>
                        {row.status === "imported" ? (
                          <button type="button" className="fuel-btn" onClick={() => undo(row)} disabled={Boolean(busy)}>
                            {t("imp.undo")}
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
}

export default FuelImport;
