import { useState } from "react";

import { createEquipment, listDispatchEquipment, updateEquipment } from "../../../api/dispatchApi";
import { Check, Chip, DetailPanel, Field } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { DISPATCH_ROLES, EQUIPMENT_CLASSES, toInput, toNumber, useLoad } from "./helpers";

/* 08 Setup · Equipment: the shared registry with the Dispatch fields. */

function phoneText(row, d) {
  if (row.dispatch_role === "haul") {
    return row.has_driver_phone ? d("common.yes") : d("common.no");
  }
  if (row.dispatch_role === "load") {
    return d("equipment.checkerPhone");
  }
  return d("common.none");
}

function EquipmentForm({ row, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    code: row?.code || "",
    model: row?.model || "",
    equipment_class: row?.equipment_class || "haul_truck",
    dispatch_role: row?.dispatch_role || "",
    nominal_payload_t: toInput(row?.nominal_payload_t),
    has_driver_phone: Boolean(row?.has_driver_phone),
    is_active: row ? row.is_active : true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    const body = {
      model: form.model.trim() || null,
      equipment_class: form.equipment_class,
      dispatch_role: form.dispatch_role || null,
      nominal_payload_t: toNumber(form.nominal_payload_t),
      has_driver_phone: form.dispatch_role === "haul" ? form.has_driver_phone : false,
    };
    try {
      if (row) {
        await updateEquipment(row.id, { ...body, is_active: form.is_active });
      } else {
        await createEquipment({ ...body, code: form.code });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("equipment.editTitle", { code: row.code }) : d("equipment.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <Field label={d("equipment.code")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={50} value={form.code}
              onChange={(event) => set("code")(event.target.value)} />
          )}
        </Field>
      ) : null}
      <div className="dp-row">
        <Field label={d("equipment.classLabel")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.equipment_class}
              onChange={(event) => set("equipment_class")(event.target.value)}>
              {EQUIPMENT_CLASSES.map((key) => (
                <option key={key} value={key}>{d(`classes.${key}`)}</option>
              ))}
            </select>
          )}
        </Field>
        <Field label={d("equipment.model")}>
          {(props) => (
            <input {...props} className="dp-input" maxLength={120} value={form.model}
              onChange={(event) => set("model")(event.target.value)} />
          )}
        </Field>
      </div>
      <Field label={d("equipment.role")}>
        {(props) => (
          <select {...props} className="dp-select" value={form.dispatch_role}
            onChange={(event) => set("dispatch_role")(event.target.value)}>
            <option value="">{d("equipment.noRole")}</option>
            {DISPATCH_ROLES.map((key) => (
              <option key={key} value={key}>{d(`roles.${key}`)}</option>
            ))}
          </select>
        )}
      </Field>
      <Field label={`${d("equipment.payload")} (${d("common.t")})`} hint={d("equipment.payloadHint")}>
        {(props) => (
          <input {...props} className="dp-input" type="number" min="0.1" max="500" step="0.1"
            value={form.nominal_payload_t} onChange={(event) => set("nominal_payload_t")(event.target.value)} />
        )}
      </Field>
      {form.dispatch_role === "haul" ? (
        <Check label={d("equipment.hasDriverPhone")} checked={form.has_driver_phone} onChange={set("has_driver_phone")} />
      ) : null}
      {row ? <Check label={d("equipment.activeLabel")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

export default function EquipmentTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side }) {
  const { d, number } = useDispatchText();
  const { data, error, loaded } = useLoad(listDispatchEquipment, reloadKey);
  const rows = data || [];
  const editing = panel?.type === "equipment" ? panel : null;

  const open = (row) => {
    if (isAdmin) setPanel({ type: "equipment", row });
  };

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-equipment" aria-labelledby="dp-tab-equipment">
        <section className="dp-card">
          {!loaded ? <div className="dp-empty">{d("common.loading")}</div> : null}
          {loaded && error && !data ? <div className="dp-empty">{d("errors.unknown")}</div> : null}
          {loaded && data && !rows.length ? <div className="dp-empty">{d("equipment.empty")}</div> : null}
          {rows.length ? (
            <div className="dp-table-wrap">
              <table className="dp-table" style={{ minWidth: 820 }}>
                <thead>
                  <tr>
                    <th scope="col">{d("equipment.code")} ↑</th>
                    <th scope="col">{d("equipment.type")}</th>
                    <th scope="col">{d("equipment.model")}</th>
                    <th scope="col">{d("equipment.role")}</th>
                    <th scope="col">{d("equipment.driverPhone")}</th>
                    <th scope="col" className="num">{d("equipment.payload")}</th>
                    <th scope="col">{d("equipment.status")}</th>
                    <th scope="col">{d("equipment.modules")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr
                      key={row.id}
                      className={isAdmin ? "is-selectable" : undefined}
                      aria-selected={editing?.row?.id === row.id}
                      onClick={() => open(row)}
                    >
                      <td>
                        {isAdmin ? (
                          <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); open(row); }}>
                            {row.code}
                          </button>
                        ) : (
                          <strong>{row.code}</strong>
                        )}
                      </td>
                      <td>{d(`classes.${row.equipment_class}`)}</td>
                      <td>{row.model || d("common.none")}</td>
                      <td>{row.dispatch_role ? d(`roles.${row.dispatch_role}`) : d("common.none")}</td>
                      <td>{phoneText(row, d)}</td>
                      <td className="num">
                        {row.nominal_payload_t === null ? d("common.none") : `${number(row.nominal_payload_t, 1)} ${d("common.t")}`}
                      </td>
                      <td>
                        <Chip tone={row.is_active ? "ok" : undefined}>
                          {row.is_active ? d("common.active") : d("common.inactive")}
                        </Chip>
                      </td>
                      <td>{row.modules.map((key) => d(`equipment.moduleNames.${key}`)).join(", ") || d("common.none")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      </div>
      <div className="dp-split__side">
        {editing ? (
          <EquipmentForm key={editing.row?.id || "new"} row={editing.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
