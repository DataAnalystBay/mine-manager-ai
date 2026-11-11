import { useCallback, useState } from "react";

import TaskAltIcon from "@mui/icons-material/TaskAlt";
import UndoIcon from "@mui/icons-material/Undo";
import PictureAsPdfOutlinedIcon from "@mui/icons-material/PictureAsPdfOutlined";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";
import MailOutlineIcon from "@mui/icons-material/MailOutlined";

import {
  addHandoverNote,
  approveShiftReport,
  downloadReportExcel,
  downloadReportPdf,
  emailShiftReport,
  getShiftReport,
  previewMorningEmail,
  returnShiftReport,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canDispatch, isLoadChecker } from "../../utils/dispatchRoles";
import AlertList from "./components/AlertList";
import ShiftPicker from "./components/ShiftPicker";
import { shiftLabel, useShiftChoice } from "./components/shiftChoice";
import { Check, Chip, CmdButton, CommandBar, DetailPanel, DispatchPage, Field, MessageBar } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { hm, mdhm } from "./siteTime";

/*
 * 07 Shift report (Target Design v1, stable board).
 * The shift's totals, loading points, main delays and handover notes,
 * the supervisor's check and approval, PDF and Excel, and the morning
 * email. Approval freezes the figures; a change afterwards keeps its
 * reason and shows next to the approved numbers. Who approves is a
 * Setup choice.
 */

const CATEGORY_TONE = { technical: "bad", operating: "warn", planned: "info" };
const STATUS_TONE = { approved: "ok", returned: "bad", draft: "warn", in_progress: undefined };

function ReturnForm({ shiftId, onCancel, onDone }) {
  const { d, errorText } = useDispatchText();
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await returnShiftReport(shiftId, reason.trim());
      onDone(d("report.returnedNotice"));
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };
  return (
    <DetailPanel title={d("report.returnTitle")} onSave={save} onCancel={onCancel} saving={saving} error={error}
      saveLabel={d("report.return")} cancelLabel={d("common.cancel")} closeLabel={d("common.close")}>
      <Field label={d("trips.reason")} hint={d("report.returnHint")}>
        {(props) => (
          <textarea {...props} className="dp-textarea" required minLength={3} maxLength={1000} value={reason}
            onChange={(event) => setReason(event.target.value)} />
        )}
      </Field>
    </DetailPanel>
  );
}

function EmailPanel({ shiftId, onCancel, onDone }) {
  const { d, errorText } = useDispatchText();
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(() => emailShiftReport(shiftId, true), [shiftId]);
  const dry = useLoad(load, 0);
  const shown = preview || dry.data;

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await emailShiftReport(shiftId, false);
      setPreview(result);
      onDone(d(`report.emailResult.${result.status}`, { n: result.recipients }), result.status === "sent" ? "success" : "warning");
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  };

  return (
    <DetailPanel title={d("report.emailTitle")} onSave={shown?.recipients ? send : undefined} onCancel={onCancel}
      saving={busy} error={error || (dry.error ? errorText(dry.error) : null)} saveLabel={d("report.emailSend")}
      cancelLabel={d("common.close")} closeLabel={d("common.close")}>
      {shown ? (
        <>
          <dl className="dp-kv">
            <dt>{d("report.emailSubject")}</dt>
            <dd>{shown.subject}</dd>
            <dt>{d("report.emailTo")}</dt>
            <dd>{d("report.emailRecipients", { n: shown.recipients })}</dd>
          </dl>
          <iframe className="dp-mail-preview" title={d("report.emailPreview")} sandbox="" srcDoc={shown.html} />
          <MessageBar>{d("report.emailNote")}</MessageBar>
        </>
      ) : <div className="dp-empty">{d("common.loading")}</div>}
    </DetailPanel>
  );
}

function MorningCard({ report, zone, canPreview }) {
  const { d } = useDispatchText();
  const [preview, setPreview] = useState(null);
  const [open, setOpen] = useState(false);
  const show = async () => {
    setOpen(true);
    if (!preview) {
      try {
        setPreview(await previewMorningEmail());
      } catch {
        setPreview({ error: true });
      }
    }
  };
  const roles = (report.email.roles || []).map((role) => d(`alerts.people.${role}`)).join(", ");
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("report.morningTitle", { time: report.email.time })}</h2>
        <Chip tone={report.email.enabled ? "ok" : undefined}>{report.email.enabled ? d("report.morningOn") : d("report.morningOff")}</Chip>
      </div>
      <div className="dp-card__body">
        <p>{roles || d("common.none")}</p>
        {report.emailed_at ? <p className="dp-muted">{d("report.emailedAt", { time: mdhm(report.emailed_at, zone) })}</p> : null}
        {canPreview ? (
          <button type="button" className="dp-btn dp-btn--outline" onClick={() => (open ? setOpen(false) : show())} aria-expanded={open}>
            {open ? d("report.morningHide") : d("report.morningPreview")}
          </button>
        ) : null}
        {open && preview && !preview.error ? (
          <>
            <p className="dp-muted">{preview.subject} · {d("report.emailRecipients", { n: preview.recipients })}</p>
            <iframe className="dp-mail-preview" title={d("report.emailPreview")} sandbox="" srcDoc={preview.html} />
          </>
        ) : null}
      </div>
      <div className="dp-card__note">{d("report.morningNote")}</div>
    </section>
  );
}

function NotesCard({ shiftId, notes, zone, canAdd, onAdded }) {
  const { d, errorText } = useDispatchText();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const add = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await addHandoverNote(shiftId, { text: text.trim() });
      setText("");
      onAdded();
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("report.handover")}</h2></div>
      {!notes.length ? <div className="dp-empty">{d("report.noNotes")}</div> : (
        <ul className="dp-sources">
          {notes.map((note) => (
            <li key={note.id}>
              <div>
                {note.text}
                <div className="dp-muted">
                  {d(`report.roles.${note.author_role}`)} {note.author_name || ""}{note.equipment ? ` · ${note.equipment}` : ""} · {hm(note.created_at, zone)}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {canAdd ? (
        <form className="dp-card__body dp-form" onSubmit={add}>
          <Field label={d("report.addNote")}>
            {(props) => (
              <textarea {...props} className="dp-textarea" required minLength={2} maxLength={2000} value={text}
                onChange={(event) => setText(event.target.value)} />
            )}
          </Field>
          {error ? <MessageBar tone="error">{error}</MessageBar> : null}
          <div className="dp-form__actions">
            <button type="submit" className="dp-btn dp-btn--outline" disabled={busy || text.trim().length < 2}>{d("report.saveNote")}</button>
          </div>
        </form>
      ) : null}
    </section>
  );
}

function CheckCard({ report, figures, zone, onApprove, busy }) {
  const { d } = useDispatchText();
  const [checked, setChecked] = useState(false);
  const q = figures.quality;
  const rows = [
    ["closes", `${q.closes_sent} / ${q.closes_expected}`, q.close_mismatches ? "warn" : undefined],
    ["radio", q.radio],
    ["excel", q.excel],
    ["corrected", q.corrected],
    ["open", q.open, q.open ? "warn" : undefined],
    ["review", q.review, q.review ? "bad" : undefined],
  ];
  const canApprove = report.can_approve && report.ended && report.status !== "approved";
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("report.checkTitle")}</h2></div>
      <div className="dp-card__body">
        <dl className="dp-kv">
          {rows.map(([key, value, tone]) => (
            <div key={key} style={{ display: "contents" }}>
              <dt>{d(`report.quality.${key}`)}</dt>
              <dd>{tone ? <Chip tone={tone}>{value}</Chip> : value}</dd>
            </div>
          ))}
        </dl>
        {q.close_mismatches ? <MessageBar tone="warning">{d("report.closeMismatch", { n: q.close_mismatches })}</MessageBar> : null}
        {q.review && report.status !== "approved" ? <MessageBar tone="warning">{d("report.reviewFirst", { n: q.review })}</MessageBar> : null}
        {canApprove ? (
          <div className="dp-form">
            <Check label={d("report.checkedLabel")} checked={checked} onChange={setChecked} />
            <button type="button" className="dp-btn dp-btn--primary" disabled={!checked || busy || q.review > 0} onClick={onApprove}>
              <TaskAltIcon fontSize="inherit" aria-hidden="true" /> {d("report.approve")}
            </button>
          </div>
        ) : null}
        <p className="dp-muted">
          {report.status === "approved"
            ? d("report.approvedLine", { time: mdhm(report.approved_at, zone), name: report.approved_by_name || "" })
            : report.ended
              ? d("report.waitingLine", { time: hm(report.shift.ends_at, zone), due: hm(report.approval_due_at, zone) })
              : d("report.inProgressLine", { time: hm(report.shift.ends_at, zone) })}
        </p>
        {!report.can_approve ? (
          <p className="dp-muted">{d("report.approverRoles", { roles: report.approver_roles.map((r) => d(`settings.approvers.${r}`)).join(", ") })}</p>
        ) : null}
      </div>
    </section>
  );
}

function DispatchReport() {
  const { d, errorText, number } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("previous");
  const { shift, zone } = choice;
  const [reloadKey, setReloadKey] = useState(0);
  const [panel, setPanel] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showLive, setShowLive] = useState(false);

  const loadReport = useCallback(() => (shift ? getShiftReport(shift.id) : Promise.resolve(null)), [shift]);
  const report = useLoad(loadReport, reloadKey);
  const data = report.data && shift && report.data.shift.id === shift.id ? report.data : null;

  const done = (message, tone = "success") => {
    setPanel(null);
    setNotice({ tone, text: message });
    setReloadKey((key) => key + 1);
  };

  const approve = async () => {
    setBusy(true);
    setNotice(null);
    try {
      await approveShiftReport(shift.id);
      done(d("report.approvedNotice"));
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    } finally {
      setBusy(false);
    }
  };

  const download = async (kind) => {
    try {
      const name = `shift_report_${shift.shift_date}_${shift.pattern_code}.${kind === "pdf" ? "pdf" : "xlsx"}`;
      await (kind === "pdf" ? downloadReportPdf(shift.id, name) : downloadReportExcel(shift.id, name));
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    }
  };

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("report.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  const approved = data?.status === "approved";
  const figures = data ? (approved && !showLive ? data.snapshot : data.live) : null;
  const totals = figures?.totals;
  const model = figures?.time_model;
  const canRecord = canDispatch(user?.role) || isLoadChecker(user?.role);
  const canApprove = Boolean(data?.can_approve && data.ended);

  let side = null;
  if (panel === "return" && shift) {
    side = <ReturnForm shiftId={shift.id} onCancel={() => setPanel(null)} onDone={done} />;
  } else if (panel === "email" && shift) {
    side = <EmailPanel shiftId={shift.id} onCancel={() => setPanel(null)} onDone={done} />;
  }

  return (
    <DispatchPage title={d("report.title")} subtitle={shift ? shiftLabel(shift, zone, d) : null}>
      <CommandBar label={d("report.commands")} meta={<ShiftPicker choice={choice} />}>
        {canApprove && !approved ? (
          <CmdButton primary icon={TaskAltIcon} disabled={busy || !data || data.live.quality.review > 0}
            onClick={() => document.getElementById("dp-report-check")?.scrollIntoView({ behavior: "smooth" })}>
            {d("report.approve")}
          </CmdButton>
        ) : null}
        {canApprove ? (
          <CmdButton icon={UndoIcon} onClick={() => { setNotice(null); setPanel("return"); }}>{d("report.return")}</CmdButton>
        ) : null}
        <CmdButton icon={PictureAsPdfOutlinedIcon} disabled={!shift} onClick={() => download("pdf")}>PDF</CmdButton>
        <CmdButton icon={FileDownloadOutlinedIcon} disabled={!shift} onClick={() => download("xlsx")}>Excel</CmdButton>
        {data?.can_approve ? (
          <CmdButton icon={MailOutlineIcon} disabled={!shift} onClick={() => { setNotice(null); setPanel("email"); }}>{d("report.email")}</CmdButton>
        ) : null}
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {report.error ? <MessageBar tone="error">{errorText(report.error)}</MessageBar> : null}
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}

      {data ? (
        <>
          <div className="dp-statusline">
            <Chip tone={STATUS_TONE[data.status]}>{d(`report.status.${data.status}`)}</Chip>
            {approved ? (
              <span className="dp-muted">{d("report.approvedLine", { time: mdhm(data.approved_at, zone), name: data.approved_by_name || "" })}</span>
            ) : null}
            {data.overdue ? <Chip tone="warn">{d("report.overdue")}</Chip> : null}
          </div>

          {approved ? (
            <MessageBar tone="success">
              {d("report.approvedText", {
                time: mdhm(data.approved_at, zone), name: data.approved_by_name || "", email: data.email.time,
                roles: (data.email.roles || []).map((r) => d(`alerts.people.${r}`)).join(", "),
              })}
            </MessageBar>
          ) : null}
          {data.status === "returned" ? (
            <MessageBar tone="warning">{d("report.returnedText", { name: data.returned_by_name || "", reason: data.returned_reason || "" })}</MessageBar>
          ) : null}
          {data.changed_after_approval ? (
            <MessageBar
              tone="warning"
              action={
                <CmdButton variant="outline" onClick={() => setShowLive((value) => !value)}>
                  {showLive ? d("report.showApproved") : d("report.showNow")}
                </CmdButton>
              }
            >
              {d("report.changedText", {
                n: data.changes.length,
                approved: number(data.snapshot.totals.nominal_t),
                now: number(data.live.totals.nominal_t),
              })}
            </MessageBar>
          ) : null}
          {approved ? <p className="dp-muted">{showLive ? d("report.showingNow") : d("report.showingApproved")}</p> : null}

          <div className="dp-kpis">
            <div className="dp-kpi">
              <span className="dp-kpi__label">{d("report.totalNominal")}</span>
              <strong className="dp-kpi__value">{totals.nominal_t === null ? d("common.none") : `${number(totals.nominal_t)} ${d("common.t")}`}</strong>
              <span className="dp-muted">
                {totals.nominal_t === null
                  ? d("report.missingFactor", { n: totals.trips_without_factor })
                  : d("report.planLine", { plan: number(totals.planned_t), pct: totals.tonnes_pct === null ? d("common.none") : `${number(totals.tonnes_pct, 1)}%` })}
              </span>
            </div>
            {figures.by_material.map((m) => (
              <div key={m.material_id} className="dp-kpi">
                <span className="dp-kpi__label">{m.name}</span>
                <strong className="dp-kpi__value">{m.nominal_t === null ? d("common.none") : `${number(m.nominal_t)} ${d("common.t")}`}</strong>
                <span className="dp-muted">
                  {d("report.tripsLine", { done: m.trips, plan: m.planned_trips ?? d("common.none"), pct: m.trips_pct === null ? d("common.none") : `${number(m.trips_pct, 1)}%` })}
                </span>
              </div>
            ))}
            <div className="dp-kpi">
              <span className="dp-kpi__label">{d("report.trucks")}</span>
              <strong className="dp-kpi__value">{model.availability === null ? d("common.none") : `${number(model.availability * 100, 1)}%`}</strong>
              <span className="dp-muted">
                {d("report.availabilityLine", { util: model.utilisation === null ? d("common.none") : `${number(model.utilisation * 100, 0)}%` })}
              </span>
            </div>
          </div>

          <div className="dp-split">
            <div className="dp-split__main">
              <section className="dp-card">
                <div className="dp-card__head"><h2 className="dp-h2">{d("report.byLoader")}</h2></div>
                {!figures.loaders.length ? <div className="dp-empty">{d("report.noTrips")}</div> : (
                  <div className="dp-table-wrap">
                    <table className="dp-table" style={{ minWidth: 560 }}>
                      <caption className="dp-sr-only">{d("report.byLoader")}</caption>
                      <thead>
                        <tr>
                          <th scope="col">{d("plan.loader")}</th>
                          <th scope="col">{d("trips.materialPoint")}</th>
                          <th scope="col" className="num">{d("plan.trips")}</th>
                          <th scope="col" className="num">{d("plan.tonnes")}</th>
                          <th scope="col" className="num">{d("report.done")}</th>
                          <th scope="col" className="num">{d("report.avgCycle")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {figures.loaders.map((row) => (
                          <tr key={row.loader_equipment_id}>
                            <td><strong>{row.loader}</strong></td>
                            <td>{row.material || d("common.none")} → {row.dump_point || d("common.none")}</td>
                            <td className="num">{row.trips} / {row.planned_trips ?? d("common.none")}</td>
                            <td className="num">{row.nominal_t === null ? d("common.none") : number(row.nominal_t)}</td>
                            <td className="num">{row.done_pct === null ? d("common.none") : `${number(row.done_pct, 1)}%`}</td>
                            <td className="num">{row.avg_cycle_min === null ? d("common.none") : `${number(row.avg_cycle_min, 1)} ${d("common.minutes")}`}</td>
                          </tr>
                        ))}
                      </tbody>
                      <tfoot>
                        <tr>
                          <th scope="row" colSpan={2}>{d("plan.total")}</th>
                          <td className="num"><strong>{totals.trips} / {totals.planned_trips ?? d("common.none")}</strong></td>
                          <td className="num"><strong>{totals.nominal_t === null ? d("common.none") : number(totals.nominal_t)}</strong></td>
                          <td className="num">{totals.trips_pct === null ? d("common.none") : `${number(totals.trips_pct, 1)}%`}</td>
                          <td />
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                )}
                <div className="dp-card__note">{d("trips.tonnesRule")}</div>
              </section>

              <div className="dp-grid2">
                <section className="dp-card">
                  <div className="dp-card__head">
                    <h2 className="dp-h2">{d("report.mainDelays")}</h2>
                    <span className="dp-muted">{d("delays.byReasonSum", { min: number(figures.delays.total_minutes) })}</span>
                  </div>
                  {!figures.delays.by_reason.length ? <div className="dp-empty">{d("delays.none")}</div> : (
                    <ul className="dp-sources">
                      {figures.delays.by_reason.slice(0, 8).map((row) => (
                        <li key={row.reason_code}>
                          <div>
                            <strong>{row.reason || row.reason_code}</strong>
                            {row.equipment ? ` · ${row.equipment}` : row.machines > 1 ? ` · ${d("report.machines", { n: row.machines })}` : ""}
                            <div><Chip tone={CATEGORY_TONE[row.category]}>{d(`delays.categories.${row.category}`)}</Chip>{row.computed ? ` ${d("delays.auto")}` : ""}</div>
                          </div>
                          <strong>{number(row.minutes)}</strong>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
                <NotesCard shiftId={shift.id} notes={data.live.notes} zone={zone} canAdd={canRecord}
                  onAdded={() => setReloadKey((key) => key + 1)} />
              </div>
            </div>
            <div className="dp-split__side" id="dp-report-check">
              {side || (
                <>
                  <CheckCard report={data} figures={data.live} zone={zone} onApprove={approve} busy={busy} />
                  <MorningCard report={data} zone={zone} canPreview={data.can_approve} />
                  <AlertList shiftId={shift.id} zone={zone} canAck={canDispatch(user?.role)} reloadKey={reloadKey} />
                </>
              )}
            </div>
          </div>
        </>
      ) : null}
    </DispatchPage>
  );
}

export default DispatchReport;
