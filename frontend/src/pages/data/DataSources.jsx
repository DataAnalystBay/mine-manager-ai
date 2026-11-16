import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { getGrid, listPeople, listSources, updateSource } from "../../api/dataApi";
import { Strip } from "./DataGrid";
import { Card, Check, Chip, DataPage, DetailPanel, ErrorBar, Field, Loading, Message, PivotTabs, SourceStatus } from "./DataUi";
import { dueText, useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data Management · Sources: where data comes from, who owns it, whether
 * it is arriving, and when it counts as late (v2: due times and the
 * late-report email to the owner).
 */

const MODULES = ["core", "fuel", "dispatch"];
const OWNER_FILTERS = ["all", "late", "unowned"];
const TEXT_OWNER = "text";

function ownerChoice(source) {
  if (source.owner_user_id) return `u:${source.owner_user_id}`;
  return source.owner_name ? TEXT_OWNER : "";
}

function SourceStrip({ source, grid, day, t }) {
  const monthlyRow = grid.monthly.find((r) => r.key === source.key);
  const dailyRow = grid.daily.find((r) => r.key === source.key);
  if (monthlyRow) {
    return (
      <div className="data-stack" style={{ gap: 6 }}>
        <strong style={{ fontSize: 13 }}>{t("sources.strip12")}</strong>
        <Strip row={monthlyRow} labels={grid.months.map((m) => `${m.slice(0, 4)}.${m.slice(5)}`)} />
      </div>
    );
  }
  if (!dailyRow || dailyRow.mode === "off") return null;
  return (
    <div className="data-stack" style={{ gap: 6 }}>
      <strong style={{ fontSize: 13 }}>{t("sources.strip14")}</strong>
      <Strip row={dailyRow} labels={grid.days.map((d) => day(d))} />
    </div>
  );
}

function SourcePanel({ source, people, canManage, onClose, onSaved, grid }) {
  const { t, errorText, sourceName, dateTime, day } = useDataText();
  const [form, setForm] = useState(() => ({
    owner: ownerChoice(source),
    owner_name: source.owner_name || "",
    expected: source.expected,
    note: source.note || "",
    due_time: source.due_time || "10:00",
    due_day: source.due_day || 5,
    alert_enabled: source.alert_enabled !== false,
  }));
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }));

  const save = async () => {
    setBusy(true);
    setError(null);
    const person = form.owner.startsWith("u:") ? people.find((p) => `u:${p.id}` === form.owner) : null;
    const body = {
      expected: form.expected,
      note: form.note,
      due_time: form.due_time,
      due_day: Number(form.due_day),
      alert_enabled: form.alert_enabled,
      owner_user_id: person ? person.id : null,
      owner_name: person ? person.name : form.owner === TEXT_OWNER ? form.owner_name : "",
    };
    try {
      onSaved(await updateSource(source.id, body));
      setBusy(false);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  const roleName = (role) => t(`sources.roles.${role}`);
  const choices = people.some((p) => `u:${p.id}` === form.owner) || !source.owner_user_id
    ? people
    : [...people, { id: source.owner_user_id, name: source.owner_name || `#${source.owner_user_id}`, role: "", has_email: true }];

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
      {source.status === "late" && source.due_at ? <p className="dp-muted" style={{ margin: 0 }}>{t("sources.lateSince", { when: dateTime(source.due_at) })}</p> : null}
      {source.status === "ok" && source.due_at ? <p className="dp-muted" style={{ margin: 0 }}>{t("sources.nextDue", { when: dateTime(source.due_at) })}</p> : null}

      {grid ? <SourceStrip source={source} grid={grid} day={day} t={t} /> : null}

      <Field label={t("sources.ownerPick")}>
        {({ id }) => (
          <select id={id} className="dp-select" value={form.owner} disabled={!canManage} onChange={(e) => set("owner", e.target.value)}>
            <option value="">{t("sources.noOwner")}</option>
            {choices.map((p) => (
              <option key={p.id} value={`u:${p.id}`}>
                {p.name}{p.role ? ` · ${roleName(p.role)}` : ""}{p.has_email ? "" : ` · ${t("sources.noEmail")}`}
              </option>
            ))}
            <option value={TEXT_OWNER}>{t("sources.ownerText")}</option>
          </select>
        )}
      </Field>
      {form.owner === TEXT_OWNER ? (
        <Field label={t("sources.ownerName")}>
          {({ id }) => <input id={id} className="dp-input" value={form.owner_name} maxLength={255} disabled={!canManage} onChange={(e) => set("owner_name", e.target.value)} />}
        </Field>
      ) : null}
      <Field label={t("sources.expectedLabel")}>
        {({ id }) => (
          <select id={id} className="dp-select" value={form.expected} disabled={!canManage} onChange={(e) => set("expected", e.target.value)}>
            <option value="daily">{t("sources.expected.daily")}</option>
            <option value="monthly">{t("sources.expected.monthly")}</option>
            <option value="none">{t("sources.expected.none")}</option>
          </select>
        )}
      </Field>

      {form.expected !== "none" ? (
        <div className="data-alertbox">
          <div className="data-alertbox__head">
            <strong>{t("sources.alertTitle")}</strong>
            <Chip tone="ok">{t("common.phase1")}</Chip>
          </div>
          <Check label={t("sources.alertSwitch")} checked={form.alert_enabled} onChange={(v) => set("alert_enabled", v)} disabled={!canManage} />
          <div className="dp-row">
            <Field label={t("sources.dueTime")}>
              {({ id }) => <input id={id} className="dp-input" type="time" value={form.due_time} disabled={!canManage} onChange={(e) => set("due_time", e.target.value)} />}
            </Field>
            {form.expected === "monthly" ? (
              <Field label={t("sources.dueDay")}>
                {({ id }) => <input id={id} className="dp-input" type="number" min={1} max={28} value={form.due_day} disabled={!canManage} onChange={(e) => set("due_day", e.target.value)} />}
              </Field>
            ) : null}
          </div>
          <span className="dp-muted">{t("sources.alertNote")}</span>
          <div className="data-alertbox__later"><Chip tone="info">{t("common.phase2")}</Chip><span className="dp-muted">{t("sources.alertLater")}</span></div>
        </div>
      ) : null}

      <Field label={t("sources.noteLabel")}>
        {({ id }) => <textarea id={id} className="dp-textarea" value={form.note} maxLength={300} disabled={!canManage} onChange={(e) => set("note", e.target.value)} />}
      </Field>
      {!canManage ? <p className="dp-muted">{t("sources.managerOnly")}</p> : null}
    </DetailPanel>
  );
}

function DataSources() {
  const { t, dateTime, sourceName, dayFull } = useDataText();
  const { canUse, canManage } = useDataAccess();
  const [rows, setRows] = useState(null);
  const [people, setPeople] = useState([]);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState(null);
  const [module, setModule] = useState("all");
  const [ownerFilter, setOwnerFilter] = useState("all");
  const [grid, setGrid] = useState(null);

  const load = useCallback(() => {
    listSources().then(setRows).catch(setError);
  }, []);

  useEffect(() => {
    if (canUse) load();
  }, [canUse, load]);

  useEffect(() => {
    if (canManage) listPeople().then(setPeople).catch(() => setPeople([]));
  }, [canManage]);

  useEffect(() => {
    if (canUse) getGrid({ last: 14 }).then(setGrid).catch(() => setGrid(null));
  }, [canUse, rows]);

  const passOwner = useCallback(
    (row) => ownerFilter === "all" || (ownerFilter === "late" && row.status === "late") || (ownerFilter === "unowned" && !row.owner_name && !row.owner_user_id),
    [ownerFilter]
  );
  const modulesHere = useMemo(() => MODULES.filter((m) => (rows || []).some((r) => r.module === m)), [rows]);
  const shown = (rows || []).filter((r) => (module === "all" || r.module === module) && passOwner(r));
  const current = rows && selected ? rows.find((row) => row.id === selected) : null;
  const counts = (key) => (rows || []).filter((r) => (key === "all" || r.module === key) && passOwner(r)).length;
  const summary = {
    ok: (rows || []).filter((r) => r.status === "ok").length,
    late: (rows || []).filter((r) => r.status === "late").length,
    off: (rows || []).filter((r) => r.status === "off" || r.status === "never").length,
  };

  return (
    <DataPage
      title={t("sources.title")}
      subtitle={t("sources.subtitle")}
      layer={t("layers.sources")}
      actions={rows ? (
        <div className="dp-chips">
          <Chip tone="ok">{summary.ok} {t("sources.statuses.ok")}</Chip>
          <Chip tone="warn">{summary.late} {t("sources.statuses.late")}</Chip>
          <Chip>{summary.off} {t("sources.statuses.off")}</Chip>
        </div>
      ) : null}
    >
      <ErrorBar error={error} />
      <Message message={message} />
      <div role="toolbar" aria-label={t("sources.title")} className="dp-commandbar">
        <Link className="dp-btn dp-btn--primary" to="/app/data/imports">{t("sources.upload")}</Link>
        <span className="dp-commandbar__spacer" />
        <div className="dp-segmented" role="radiogroup" aria-label={t("sources.cols.owner")}>
          {OWNER_FILTERS.map((key) => (
            <button key={key} type="button" role="radio" aria-checked={ownerFilter === key} className="dp-segmented__item" onClick={() => setOwnerFilter(key)}>
              {t(`sources.filters.${key}`)}
            </button>
          ))}
        </div>
      </div>
      {rows === null && !error ? <Loading /> : null}
      {rows ? (
        <>
          <PivotTabs
            label={t("sources.cols.module")}
            tabs={["all", ...modulesHere].map((key) => ({
              key,
              label: `${key === "all" ? t("sources.tabs.all") : t(`sources.modules.${key}`)} · ${counts(key)}`,
            }))}
            value={module}
            onChange={setModule}
          />
          <div className="dp-split">
            <div className="dp-split__main">
              <Card flush>
                {shown.length ? (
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
                        {shown.map((source) => (
                          <tr key={source.key} className="is-selectable" aria-selected={source.id === selected} onClick={() => setSelected(source.id)}>
                            <td>
                              <button type="button" className="dp-row-button" onClick={() => setSelected(source.id)}>{sourceName(source.key)}</button>
                              <div className="dp-muted">{t(`sources.modules.${source.module}`)}</div>
                              {source.detail?.rejected_7d ? <div className="dp-muted">{t("sources.rejected7d", { n: source.detail.rejected_7d })}</div> : null}
                            </td>
                            <td>{t(`sources.kinds.${source.kind}`)}</td>
                            <td>
                              {t(`sources.expected.${source.expected}`)}
                              {source.expected !== "none" ? <div className="dp-muted">{dueText(t, source)}</div> : null}
                            </td>
                            <td>{source.module === "core" && source.last_day ? dayFull(source.last_day) : source.last_at ? dateTime(source.last_at) : "—"}</td>
                            <td><SourceStatus source={source} /></td>
                            <td>{source.owner_name || <span className="dp-muted">{t("sources.noOwner")}</span>}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : <div className="dp-empty">{t("common.none")}</div>}
              </Card>
            </div>
            {current ? (
              <div className="dp-split__side">
                <SourcePanel
                  key={`${current.id}-${current.due_time}-${current.owner_user_id}-${current.expected}`}
                  source={current}
                  people={people}
                  grid={grid}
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
        </>
      ) : null}
    </DataPage>
  );
}

export default DataSources;
