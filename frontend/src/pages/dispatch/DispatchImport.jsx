import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";
import UndoIcon from "@mui/icons-material/Undo";

import {
  commitImport,
  downloadImportTemplate,
  getNearbyShifts,
  getSettings,
  listDelayReasons,
  listDispatchEquipment,
  listImports,
  listMaterials,
  listPoints,
  saveImportAliases,
  setImportMapping,
  undoImport,
  uploadImport,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canApproveDispatch } from "../../utils/dispatchRoles";
import { Chip, CmdButton, CommandBar, DispatchPage, Field, MessageBar } from "./components/ui";
import { shiftLabel } from "./components/shiftChoice";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { mdhm } from "./siteTime";

/*
 * Excel import for Dispatch: shift plan (03), trips (04), delays (05).
 * The same four steps as Fuel's import page: upload, match columns,
 * check rows, import. Nothing is saved before the last step, and an
 * import can be undone whole.
 */

const DATASETS = ["plan", "trips", "delays"];
const DATE_FORMATS = ["DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"];
const STEPS = ["upload", "columns", "check", "done"];
const OPEN_PAGE = { plan: "/app/dispatch/plan", trips: "/app/dispatch/trips", delays: "/app/dispatch/delays" };

function Steps({ step }) {
  const { d } = useDispatchText();
  const index = STEPS.indexOf(step);
  return (
    <ol className="dp-steps" aria-label={d("imports.stepsLabel")}>
      {STEPS.map((key, i) => (
        <li key={key} className={i === index ? "is-current" : i < index ? "is-done" : undefined} aria-current={i === index ? "step" : undefined}>
          <span className="dp-steps__n">{i + 1}</span>
          {d(`imports.steps.${key}`)}
        </li>
      ))}
    </ol>
  );
}

function reasonText(d, code) {
  const key = `imports.reasons.${code}`;
  const text = d(key);
  return text.endsWith(key) ? code : text;
}

/* ---------- Step 1 ---------- */

function UploadStep({ dataset, setDataset, shifts, zone, initialShift, onUploaded }) {
  const { d, errorText } = useDispatchText();
  const [file, setFile] = useState(null);
  const [picked, setShiftId] = useState(initialShift ? String(initialShift) : "");
  const [dateFormat, setDateFormat] = useState("DD.MM.YYYY");
  const [dateBasis, setDateBasis] = useState("calendar");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // A plan is usually for the next shift.
  const current = shifts.findIndex((s) => s.is_current);
  const fallback = shifts[current + 1] || shifts[current] || shifts[0];
  const shiftId = picked || (fallback ? String(fallback.id) : "");

  const upload = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const batch = await uploadImport({
        dataset,
        file,
        shiftId: dataset === "plan" ? shiftId : null,
        dateFormat,
        dateBasis: dataset === "plan" ? null : dateBasis,
      });
      onUploaded(batch);
    } catch (failure) {
      setError(errorText(failure));
      setBusy(false);
    }
  };

  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("imports.steps.upload")}</h2></div>
      <form className="dp-card__body dp-form" onSubmit={upload}>
        <fieldset className="dp-fieldset">
          <legend className="dp-field__label">{d("imports.dataset")}</legend>
          <div className="dp-choices">
            {DATASETS.map((key) => (
              <label key={key} className="dp-choice">
                <input type="radio" name="dataset" value={key} checked={dataset === key} onChange={() => setDataset(key)} />
                <span>
                  <strong>{d(`imports.datasets.${key}`)}</strong>
                  <span className="dp-muted">{d(`imports.datasetHints.${key}`)}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="dp-row">
          {dataset === "plan" ? (
            <Field label={d("imports.shift")}>
              {(props) => (
                <select {...props} className="dp-select" required value={shiftId} onChange={(event) => setShiftId(event.target.value)}>
                  {shifts.map((s) => <option key={s.id} value={s.id}>{shiftLabel(s, zone, d)}</option>)}
                </select>
              )}
            </Field>
          ) : (
            <Field label={d("imports.dateBasis")} hint={d("imports.dateBasisHint")}>
              {(props) => (
                <select {...props} className="dp-select" value={dateBasis} onChange={(event) => setDateBasis(event.target.value)}>
                  <option value="calendar">{d("imports.basis.calendar")}</option>
                  <option value="shift">{d("imports.basis.shift")}</option>
                </select>
              )}
            </Field>
          )}
          <Field label={d("imports.dateFormat")}>
            {(props) => (
              <select {...props} className="dp-select" value={dateFormat} onChange={(event) => setDateFormat(event.target.value)}>
                {DATE_FORMATS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            )}
          </Field>
        </div>
        <Field label={d("imports.file")} hint={d("imports.fileHint")}>
          {(props) => (
            <input {...props} className="dp-input" type="file" required accept=".xlsx,.csv,.txt"
              onChange={(event) => setFile(event.target.files?.[0] || null)} />
          )}
        </Field>
        {error ? <MessageBar tone="error">{error}</MessageBar> : null}
        <div className="dp-form__actions">
          <button type="submit" className="dp-btn dp-btn--primary" disabled={busy || !file}>{d("imports.upload")}</button>
          <CmdButton variant="outline" icon={FileDownloadOutlinedIcon} onClick={() => downloadImportTemplate(dataset).catch((failure) => setError(errorText(failure)))}>
            {d("imports.template")}
          </CmdButton>
        </div>
        <MessageBar>{d(`imports.columnsNote.${dataset}`)}</MessageBar>
      </form>
    </section>
  );
}

/* ---------- Step 2 ---------- */

function ColumnsStep({ batch, shifts, zone, onChecked, onBack }) {
  const { d, errorText } = useDispatchText();
  const [mapping, setMapping] = useState(() => ({ ...batch.mapping }));
  const [options, setOptions] = useState(() => ({ ...batch.options }));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      onChecked(await setImportMapping(batch.id, mapping, options));
    } catch (failure) {
      setError(errorText(failure));
      setBusy(false);
    }
  };

  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("imports.steps.columns")}</h2>
        <span className="dp-muted">{d("imports.fileRows", { name: batch.filename, n: batch.rows })}</span>
      </div>
      <div className="dp-table-wrap">
        <table className="dp-table" style={{ minWidth: 560 }}>
          <thead>
            <tr>
              <th scope="col">{d("imports.field")}</th>
              <th scope="col">{d("imports.column")}</th>
              <th scope="col">{d("imports.sample")}</th>
            </tr>
          </thead>
          <tbody>
            {batch.fields.map((field) => {
              const index = mapping[field.key];
              return (
                <tr key={field.key}>
                  <th scope="row">
                    {d(`imports.fields.${batch.dataset}.${field.key}`)}
                    {field.required ? <span className="dp-required" aria-label={d("imports.required")}> *</span> : null}
                  </th>
                  <td>
                    <select className="dp-select" aria-label={d(`imports.fields.${batch.dataset}.${field.key}`)}
                      value={index ?? ""} onChange={(event) => setMapping({ ...mapping, [field.key]: event.target.value === "" ? null : Number(event.target.value) })}>
                      <option value="">{d("imports.notInFile")}</option>
                      {batch.columns.map((column, i) => <option key={i} value={i}>{column || d("imports.unnamed", { n: i + 1 })}</option>)}
                    </select>
                  </td>
                  <td className="dp-muted">{index === null || index === undefined ? "" : (batch.samples[index] || []).filter(Boolean).join(" · ")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="dp-card__body dp-row">
        {batch.dataset === "plan" ? (
          <Field label={d("imports.shift")}>
            {(props) => (
              <select {...props} className="dp-select" value={options.shift_id || ""} onChange={(event) => setOptions({ ...options, shift_id: event.target.value ? Number(event.target.value) : null })}>
                <option value="">{d("common.choose")}</option>
                {shifts.map((s) => <option key={s.id} value={s.id}>{shiftLabel(s, zone, d)}</option>)}
              </select>
            )}
          </Field>
        ) : (
          <Field label={d("imports.dateBasis")}>
            {(props) => (
              <select {...props} className="dp-select" value={options.date_basis || "calendar"} onChange={(event) => setOptions({ ...options, date_basis: event.target.value })}>
                <option value="calendar">{d("imports.basis.calendar")}</option>
                <option value="shift">{d("imports.basis.shift")}</option>
              </select>
            )}
          </Field>
        )}
        <Field label={d("imports.dateFormat")}>
          {(props) => (
            <select {...props} className="dp-select" value={options.date_format || "DD.MM.YYYY"} onChange={(event) => setOptions({ ...options, date_format: event.target.value })}>
              {DATE_FORMATS.map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          )}
        </Field>
      </div>
      {error ? <div className="dp-card__body"><MessageBar tone="error">{error}</MessageBar></div> : null}
      <div className="dp-panel__foot">
        <button type="button" className="dp-btn dp-btn--primary" disabled={busy} onClick={save}>{d("imports.checkRows")}</button>
        <button type="button" className="dp-btn dp-btn--outline" onClick={onBack}>{d("imports.startOver")}</button>
      </div>
    </section>
  );
}

/* ---------- Step 3 ---------- */

function UnknownNames({ batch, targets, onChecked }) {
  const { d, errorText } = useDispatchText();
  const unknown = batch.summary?.unknown || {};
  const entries = Object.entries(unknown).flatMap(([kind, rows]) => rows.map((row) => ({ kind, ...row })));
  const [choices, setChoices] = useState(() =>
    Object.fromEntries(entries.map((e) => [`${e.kind}|${e.value}`, e.suggestion ? String(e.suggestion.id) : ""]))
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  if (!entries.length) return null;

  const save = async () => {
    const matches = entries
      .filter((e) => choices[`${e.kind}|${e.value}`])
      .map((e) => ({ kind: e.kind, value: e.value, target_id: Number(choices[`${e.kind}|${e.value}`]) }));
    if (!matches.length) return;
    setBusy(true);
    setError(null);
    try {
      onChecked(await saveImportAliases(batch.id, matches));
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("imports.unknownTitle")}</h2>
        <span className="dp-muted">{d("imports.unknownHint")}</span>
      </div>
      <div className="dp-table-wrap">
        <table className="dp-table" style={{ minWidth: 520 }}>
          <thead>
            <tr>
              <th scope="col">{d("imports.inFile")}</th>
              <th scope="col" className="num">{d("imports.rowsCount")}</th>
              <th scope="col">{d("imports.matchTo")}</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => {
              const key = `${e.kind}|${e.value}`;
              return (
                <tr key={key}>
                  <td><strong>{e.value}</strong> <span className="dp-muted">· {d(`imports.kinds.${e.kind}`)}</span></td>
                  <td className="num">{e.rows}</td>
                  <td>
                    <select className="dp-select" aria-label={d("imports.matchTo")} value={choices[key]} onChange={(event) => setChoices({ ...choices, [key]: event.target.value })}>
                      <option value="">{d("imports.leaveUnmatched")}</option>
                      {(targets[e.kind] || []).map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
                    </select>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {error ? <div className="dp-card__body"><MessageBar tone="error">{error}</MessageBar></div> : null}
      <div className="dp-panel__foot">
        <button type="button" className="dp-btn dp-btn--outline" disabled={busy} onClick={save}>{d("imports.rememberMatches")}</button>
      </div>
    </section>
  );
}

function CheckStep({ batch, targets, onChecked, onBack, onImported }) {
  const { d, errorText, number } = useDispatchText();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const s = batch.summary || {};
  const blocked = (s.missing_columns || []).length || (s.missing_options || []).length;
  const importable = (s.ready || 0) + (s.review || 0);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      onImported(await commitImport(batch.id));
    } catch (failure) {
      setError(errorText(failure));
      setBusy(false);
    }
  };

  return (
    <>
      <section className="dp-card">
        <div className="dp-card__head">
          <h2 className="dp-h2">{d("imports.steps.check")}</h2>
          <span className="dp-muted">{d("imports.fileRows", { name: batch.filename, n: s.rows })}</span>
        </div>
        <div className="dp-kpis dp-kpis--card">
          <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.ready")}</span><strong className="dp-kpi__value">{number(importable)}</strong></div>
          <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.duplicates")}</span><strong className="dp-kpi__value">{number(s.duplicate)}</strong></div>
          <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.errors")}</span><strong className="dp-kpi__value">{number(s.error)}</strong></div>
          {batch.dataset === "trips" ? (
            <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.noFactor")}</span><strong className="dp-kpi__value">{number(s.no_load_factor)}</strong></div>
          ) : null}
          {batch.dataset === "plan" ? (
            <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.planLines")}</span><strong className="dp-kpi__value">{d("imports.planLinesValue", { loaders: s.loaders || 0, trucks: s.trucks || 0 })}</strong></div>
          ) : (
            <div className="dp-kpi"><span className="dp-kpi__label">{d("imports.dates")}</span><strong className="dp-kpi__value">{s.date_from ? `${s.date_from}${s.date_to !== s.date_from ? ` – ${s.date_to}` : ""}` : d("common.none")}</strong></div>
          )}
        </div>
        <div className="dp-card__body">
          {(s.missing_columns || []).length ? (
            <MessageBar tone="error">{d("imports.missingColumns", { fields: s.missing_columns.map((f) => d(`imports.fields.${batch.dataset}.${f}`)).join(", ") })}</MessageBar>
          ) : null}
          {(s.missing_options || []).includes("shift_id") ? <MessageBar tone="error">{d("imports.missingShift")}</MessageBar> : null}
          {batch.dataset === "plan" && s.plan_status === "published" ? <MessageBar tone="warning">{d("imports.planPublished")}</MessageBar> : null}
          {batch.dataset === "plan" && s.plan_status === "draft" ? <MessageBar>{d("imports.planDraft")}</MessageBar> : null}
          {s.no_load_factor ? <MessageBar tone="warning">{d("imports.noFactorText", { n: s.no_load_factor })}</MessageBar> : null}
          <MessageBar>{d(`imports.reviewNote.${batch.dataset}`)}</MessageBar>
          {error ? <MessageBar tone="error">{error}</MessageBar> : null}
        </div>
        <div className="dp-panel__foot">
          <button type="button" className="dp-btn dp-btn--primary" disabled={busy || blocked || !importable} onClick={run}>
            {d("imports.importRows", { n: importable })}
          </button>
          <button type="button" className="dp-btn dp-btn--outline" onClick={onBack}>{d("imports.backToColumns")}</button>
        </div>
      </section>

      <UnknownNames key={JSON.stringify(s.unknown || {})} batch={batch} targets={targets} onChecked={onChecked} />

      {(s.errors || []).length ? (
        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("imports.errorRows")}</h2>
            <span className="dp-muted">{d("imports.errorRowsHint")}</span>
          </div>
          <div className="dp-table-wrap">
            <table className="dp-table">
              <thead>
                <tr>
                  <th scope="col" className="num">{d("imports.row")}</th>
                  <th scope="col">{d("imports.problem")}</th>
                </tr>
              </thead>
              <tbody>
                {s.errors.map((e) => (
                  <tr key={e.row}>
                    <td className="num">{e.row}</td>
                    <td>{e.reasons.map((code) => reasonText(d, code)).join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </>
  );
}

/* ---------- Step 4 and history ---------- */

function DoneStep({ batch, onUndo, onAnother }) {
  const { d, number } = useDispatchText();
  const s = batch.summary || {};
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("imports.steps.done")}</h2></div>
      <div className="dp-card__body">
        <MessageBar tone="success">
          {batch.dataset === "plan"
            ? d("imports.donePlan", { n: number(s.imported) })
            : d("imports.doneRecords", { n: number(s.imported), review: number(s.needs_review || 0), dup: number(s.duplicate), err: number(s.error) })}
        </MessageBar>
      </div>
      <div className="dp-panel__foot">
        <Link className="dp-btn dp-btn--primary" to={batch.dataset === "plan" && batch.options?.shift_id ? `${OPEN_PAGE.plan}?shift=${batch.options.shift_id}` : OPEN_PAGE[batch.dataset]}>
          {d(`imports.open.${batch.dataset}`)}
        </Link>
        <CmdButton variant="outline" icon={UndoIcon} onClick={onUndo}>{d("imports.undo")}</CmdButton>
        <CmdButton variant="outline" onClick={onAnother}>{d("imports.another")}</CmdButton>
      </div>
    </section>
  );
}

function History({ rows, zone, onUndo }) {
  const { d, number } = useDispatchText();
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("imports.history")}</h2></div>
      {!rows.length ? <div className="dp-empty">{d("imports.noHistory")}</div> : (
        <ul className="dp-sources">
          {rows.map((batch) => (
            <li key={batch.id}>
              <div>
                <strong>{d(`imports.datasets.${batch.dataset}`)}</strong> · {batch.filename}
                <div className="dp-muted">
                  {mdhm(batch.imported_at || batch.created_at, zone)} · {batch.created_by_name || ""} · {d("imports.importedCount", { n: number(batch.summary?.imported || 0) })}
                </div>
                {batch.status === "undone" ? <div className="dp-muted">{d("imports.undoneBy", { name: batch.undone_by_name || "", time: mdhm(batch.undone_at, zone) })}</div> : null}
              </div>
              {batch.status === "imported" ? (
                <CmdButton variant="outline" icon={UndoIcon} onClick={() => onUndo(batch)}>{d("imports.undo")}</CmdButton>
              ) : <Chip>{d("imports.undone")}</Chip>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------- Page ---------- */

function DispatchImport() {
  const { d, errorText } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const [params, setParams] = useSearchParams();
  const [batch, setBatch] = useState(null);
  const [step, setStep] = useState("upload");
  const [notice, setNotice] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [shifts, setShifts] = useState([]);
  const [zone, setZone] = useState(null);

  const allowed = canApproveDispatch(user?.role);
  const dataset = DATASETS.includes(params.get("dataset")) ? params.get("dataset") : "trips";
  const setDataset = (key) => setParams({ dataset: key }, { replace: true });

  useEffect(() => {
    let alive = true;
    Promise.all([getNearbyShifts({ before: 1, after: 3 }), getSettings().catch(() => null)])
      .then(([rows, settings]) => {
        if (!alive) return;
        setShifts(rows);
        setZone(settings?.timezone || null);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const loadHistory = useCallback(() => (allowed ? listImports() : Promise.resolve([])), [allowed]);
  const history = useLoad(loadHistory, reloadKey);
  const equipment = useLoad(listDispatchEquipment, 0);
  const materials = useLoad(listMaterials, 0);
  const points = useLoad(listPoints, 0);
  const reasons = useLoad(listDelayReasons, 0);
  const targets = useMemo(() => ({
    equipment: (equipment.data || []).filter((e) => e.is_active).map((e) => ({ id: e.id, label: e.code })),
    point: (points.data || []).map((p) => ({ id: p.id, label: `${p.code} · ${p.name || ""}` })),
    material: (materials.data || []).map((m) => ({ id: m.id, label: m.name })),
    reason: (reasons.data || []).filter((r) => !r.is_computed).map((r) => ({ id: r.id, label: r.name })),
  }), [equipment.data, materials.data, points.data, reasons.data]);

  const undo = async (target) => {
    setNotice(null);
    try {
      const result = await undoImport(target.id);
      setNotice({ tone: "success", text: d("imports.undoneNotice", { n: result.undone }) });
      if (batch?.id === target.id) {
        setBatch(null);
        setStep("upload");
      }
      setReloadKey((key) => key + 1);
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    }
  };

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("imports.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }
  if (!allowed) {
    return (
      <DispatchPage title={d("imports.title")}>
        <MessageBar tone="warning">{d("imports.onlySupervisors")}</MessageBar>
      </DispatchPage>
    );
  }

  return (
    <DispatchPage title={d("imports.title")} subtitle={d("imports.subtitle")}>
      <CommandBar label={d("imports.commands")}>
        <Steps step={step} />
      </CommandBar>
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}
      <div className="dp-split">
        <div className="dp-split__main">
          {step === "upload" ? (
            <UploadStep key={dataset} dataset={dataset} setDataset={setDataset} shifts={shifts} zone={zone}
              initialShift={Number(params.get("shift")) || null}
              onUploaded={(next) => { setBatch(next); setStep(next.summary?.missing_columns?.length ? "columns" : "check"); }} />
          ) : null}
          {step === "columns" && batch ? (
            <ColumnsStep batch={batch} shifts={shifts} zone={zone} onChecked={(next) => { setBatch(next); setStep("check"); }}
              onBack={() => { setBatch(null); setStep("upload"); }} />
          ) : null}
          {step === "check" && batch ? (
            <CheckStep batch={batch} targets={targets} onChecked={setBatch} onBack={() => setStep("columns")}
              onImported={(next) => { setBatch(next); setStep("done"); setReloadKey((key) => key + 1); }} />
          ) : null}
          {step === "done" && batch ? (
            <DoneStep batch={batch} onUndo={() => undo(batch)} onAnother={() => { setBatch(null); setStep("upload"); }} />
          ) : null}
        </div>
        <div className="dp-split__side">
          <History rows={history.data || []} zone={zone} onUndo={undo} />
        </div>
      </div>
    </DispatchPage>
  );
}

export default DispatchImport;
