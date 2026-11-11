import { useState } from "react";

import { createDelayReason, listDelayReasons, updateDelayReason } from "../../../api/dispatchApi";
import { Check, Chip, DetailPanel, Field, MessageBar } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { DELAY_CATEGORIES, DELAY_RECORDERS, toInput, toNumber, useLoad } from "./helpers";

/* 08 Setup · Delay reasons with category, who records and maintenance notice. */

const CATEGORY_TONE = { technical: "bad", operating: "warn", planned: "info" };

function ReasonForm({ row, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const computed = Boolean(row?.is_computed);
  const [form, setForm] = useState({
    code: row?.code || "",
    name: row?.name || "",
    name_en: row?.name_en || "",
    category: row?.category || "operating",
    recorded_by: row?.recorded_by || ["dispatcher"],
    notify_maintenance: Boolean(row?.notify_maintenance),
    note_required: Boolean(row?.note_required),
    sort: toInput(row?.sort ?? 50),
    is_active: row ? row.is_active : true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const toggle = (who) => (on) =>
    set("recorded_by")(on ? [...form.recorded_by, who] : form.recorded_by.filter((x) => x !== who));

  const save = async () => {
    setSaving(true);
    setError(null);
    const editable = computed
      ? { name: form.name, name_en: form.name_en.trim() || null, sort: toNumber(form.sort) ?? 0, is_active: form.is_active }
      : {
          name: form.name,
          name_en: form.name_en.trim() || null,
          category: form.category,
          recorded_by: form.recorded_by,
          notify_maintenance: form.notify_maintenance,
          note_required: form.note_required,
          sort: toNumber(form.sort) ?? 0,
        };
    try {
      if (row) {
        await updateDelayReason(row.id, computed ? editable : { ...editable, is_active: form.is_active });
      } else {
        await createDelayReason({ ...editable, code: form.code });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("reasons.editTitle", { name: row.name }) : d("reasons.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {computed ? <MessageBar>{d("reasons.computedHint")}</MessageBar> : null}
      {!row ? (
        <Field label={d("reasons.code")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={50} value={form.code}
              onChange={(event) => set("code")(event.target.value)} />
          )}
        </Field>
      ) : null}
      <div className="dp-row">
        <Field label={d("reasons.name")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={120} value={form.name}
              onChange={(event) => set("name")(event.target.value)} />
          )}
        </Field>
        <Field label={d("reasons.nameEn")}>
          {(props) => (
            <input {...props} className="dp-input" maxLength={120} value={form.name_en}
              onChange={(event) => set("name_en")(event.target.value)} />
          )}
        </Field>
      </div>
      {!computed ? (
        <>
          <Field label={d("reasons.category")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.category} onChange={(event) => set("category")(event.target.value)}>
                {DELAY_CATEGORIES.map((key) => (
                  <option key={key} value={key}>{d(`reasons.categories.${key}`)}</option>
                ))}
              </select>
            )}
          </Field>
          <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
            <legend className="dp-field__label">{d("reasons.recordedBy")}</legend>
            <div className="dp-checks">
              {DELAY_RECORDERS.map((who) => (
                <Check key={who} label={d(`reasons.recorders.${who}`)} checked={form.recorded_by.includes(who)} onChange={toggle(who)} />
              ))}
            </div>
          </fieldset>
          <Check label={d("reasons.notify")} checked={form.notify_maintenance} onChange={set("notify_maintenance")} />
          <Check label={d("reasons.noteRequired")} checked={form.note_required} onChange={set("note_required")} />
        </>
      ) : null}
      <Field label={d("reasons.sort")}>
        {(props) => (
          <input {...props} className="dp-input" type="number" min="0" max="1000" value={form.sort}
            onChange={(event) => set("sort")(event.target.value)} />
        )}
      </Field>
      {row ? <Check label={d("common.active")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

export default function ReasonsTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side }) {
  const { d } = useDispatchText();
  const { data, loaded } = useLoad(listDelayReasons, reloadKey);
  const rows = data || [];
  const open = (row) => {
    if (isAdmin) setPanel({ type: "reason", row });
  };
  const who = (row) =>
    row.is_computed ? d("reasons.computed") : row.recorded_by.map((key) => d(`reasons.recorders.${key}`)).join(", ");

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-reasons" aria-labelledby="dp-tab-reasons">
        <section className="dp-card">
          {loaded && !rows.length ? <div className="dp-empty">{d("reasons.empty")}</div> : null}
          {rows.length ? (
            <div className="dp-table-wrap">
              <table className="dp-table" style={{ minWidth: 640 }}>
                <thead>
                  <tr>
                    <th scope="col">{d("reasons.name")}</th>
                    <th scope="col">{d("reasons.category")}</th>
                    <th scope="col">{d("reasons.recordedBy")}</th>
                    <th scope="col">{d("reasons.notify")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr
                      key={row.id}
                      className={isAdmin ? "is-selectable" : undefined}
                      aria-selected={panel?.type === "reason" && panel.row?.id === row.id}
                      onClick={() => open(row)}
                    >
                      <td>
                        {isAdmin ? (
                          <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); open(row); }}>
                            {row.name}
                          </button>
                        ) : (
                          <strong>{row.name}</strong>
                        )}
                        {!row.is_active ? <span className="dp-muted"> · {d("common.inactive")}</span> : null}
                      </td>
                      <td><Chip tone={CATEGORY_TONE[row.category]}>{d(`reasons.categories.${row.category}`)}</Chip></td>
                      <td>{who(row)}</td>
                      <td>{row.notify_maintenance ? d("reasons.notifyValue") : d("common.none")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      </div>
      <div className="dp-split__side">
        {panel?.type === "reason" ? (
          <ReasonForm key={panel.row?.id || "new"} row={panel.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
