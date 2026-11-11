import { useState } from "react";

import {
  createLoadFactor,
  createMaterial,
  listLoadFactors,
  updateMaterial,
  voidLoadFactor,
} from "../../../api/dispatchApi";
import { Check, Chip, CmdButton, DetailPanel, Field, MessageBar } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { MATERIAL_KINDS, factorStatus, siteToday, toNumber, useLoad } from "./helpers";

/* 08 Setup · Materials and dated load factors. */

const STATUS_TONE = { inForce: "ok", future: "info", replaced: undefined, void: "bad" };

function MaterialForm({ row, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    code: row?.code || "",
    name: row?.name || "",
    name_en: row?.name_en || "",
    kind: row?.kind || "ore",
    is_active: row ? row.is_active : true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    const body = { name: form.name, name_en: form.name_en.trim() || null, kind: form.kind };
    try {
      if (row) {
        await updateMaterial(row.id, { ...body, is_active: form.is_active });
      } else {
        await createMaterial({ ...body, code: form.code });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("materials.editTitle", { name: row.name }) : d("materials.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <Field label={d("materials.code")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={30} value={form.code}
              onChange={(event) => set("code")(event.target.value)} />
          )}
        </Field>
      ) : null}
      <Field label={d("materials.name")}>
        {(props) => (
          <input {...props} className="dp-input" required maxLength={120} value={form.name}
            onChange={(event) => set("name")(event.target.value)} />
        )}
      </Field>
      <Field label={d("materials.nameEn")}>
        {(props) => (
          <input {...props} className="dp-input" maxLength={120} value={form.name_en}
            onChange={(event) => set("name_en")(event.target.value)} />
        )}
      </Field>
      <Field label={d("materials.kind")}>
        {(props) => (
          <select {...props} className="dp-select" value={form.kind} onChange={(event) => set("kind")(event.target.value)}>
            {MATERIAL_KINDS.map((key) => (
              <option key={key} value={key}>{d(`materials.kinds.${key}`)}</option>
            ))}
          </select>
        )}
      </Field>
      {row ? <Check label={d("common.active")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

function FactorForm({ materials, truckModels, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    material_id: materials[0]?.id || "",
    truck_model: truckModels[0] || "",
    tonnes: "",
    valid_from: siteToday(),
    source: "",
    sample_trips: "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await createLoadFactor({
        material_id: Number(form.material_id),
        truck_model: form.truck_model,
        tonnes: Number(form.tonnes),
        valid_from: form.valid_from,
        source: form.source.trim() || null,
        sample_trips: toNumber(form.sample_trips),
      });
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("factors.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      <Field label={d("factors.material")}>
        {(props) => (
          <select {...props} className="dp-select" required value={form.material_id}
            onChange={(event) => set("material_id")(event.target.value)}>
            {materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
          </select>
        )}
      </Field>
      <Field label={d("factors.truckModel")} hint={d("factors.truckModelHint")}>
        {(props) => (
          <>
            <input {...props} className="dp-input" required maxLength={120} list="dp-truck-models" value={form.truck_model}
              onChange={(event) => set("truck_model")(event.target.value)} />
            <datalist id="dp-truck-models">
              {truckModels.map((model) => <option key={model} value={model} />)}
            </datalist>
          </>
        )}
      </Field>
      <div className="dp-row">
        <Field label={`${d("factors.tonnes")} (${d("common.t")})`}>
          {(props) => (
            <input {...props} className="dp-input" type="number" required min="0.01" max="500" step="0.01"
              value={form.tonnes} onChange={(event) => set("tonnes")(event.target.value)} />
          )}
        </Field>
        <Field label={d("factors.validFrom")}>
          {(props) => (
            <input {...props} className="dp-input" type="date" required value={form.valid_from}
              onChange={(event) => set("valid_from")(event.target.value)} />
          )}
        </Field>
      </div>
      <div className="dp-row">
        <Field label={d("factors.source")} hint={d("factors.sourceHint")}>
          {(props) => (
            <input {...props} className="dp-input" maxLength={255} value={form.source}
              onChange={(event) => set("source")(event.target.value)} />
          )}
        </Field>
        <Field label={d("factors.sampleTrips")}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="1" step="1" value={form.sample_trips}
              onChange={(event) => set("sample_trips")(event.target.value)} />
          )}
        </Field>
      </div>
      <MessageBar>{d("factors.note")}</MessageBar>
    </DetailPanel>
  );
}

function FactorDetail({ factor, status, materialName, isAdmin, onCancel, onSaved }) {
  const { d, errorText, number } = useDispatchText();
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const canVoid = isAdmin && !factor.is_void;

  const doVoid = async () => {
    setSaving(true);
    setError(null);
    try {
      await voidLoadFactor(factor.id, reason);
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("factors.detailTitle")}
      onSave={canVoid ? doVoid : undefined}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("factors.voidAction")}
      cancelLabel={d("common.close")}
      closeLabel={d("common.close")}
    >
      <dl className="dp-kv">
        <dt>{d("factors.material")}</dt>
        <dd>{materialName}</dd>
        <dt>{d("factors.truckModel")}</dt>
        <dd>{factor.truck_model}</dd>
        <dt>{d("factors.tonnes")}</dt>
        <dd>{number(factor.tonnes, 2)} {d("common.t")}</dd>
        <dt>{d("factors.validFrom")}</dt>
        <dd>{factor.valid_from}</dd>
        <dt>{d("factors.source")}</dt>
        <dd>
          {factor.source || d("common.none")}
          {factor.sample_trips ? ` · ${d("factors.trips", { n: factor.sample_trips })}` : ""}
        </dd>
        <dt>{d("factors.createdBy")}</dt>
        <dd>{factor.created_by_name || d("common.none")}</dd>
        <dt>{d("factors.status")}</dt>
        <dd>
          <Chip tone={STATUS_TONE[status]}>
            {status === "future" ? d("factors.future", { date: factor.valid_from }) : d(`factors.${status}`)}
          </Chip>
        </dd>
      </dl>
      {factor.is_void ? (
        <MessageBar tone="warning">{d("factors.voidedBy", { name: factor.voided_by_name || "?", reason: factor.void_reason })}</MessageBar>
      ) : null}
      {canVoid ? (
        <Field label={d("factors.voidReason")} hint={d("factors.voidHint")}>
          {(props) => (
            <textarea {...props} className="dp-textarea" required minLength={3} maxLength={1000} value={reason}
              onChange={(event) => setReason(event.target.value)} />
          )}
        </Field>
      ) : null}
    </DetailPanel>
  );
}

export default function MaterialsTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side, materials, equipment, settings }) {
  const { d, number } = useDispatchText();
  const factors = useLoad(listLoadFactors, reloadKey);
  const rows = factors.data || [];
  const today = siteToday(settings?.timezone);
  const materialName = (id) => materials.find((m) => m.id === id)?.name || "?";
  const truckModels = [...new Set(equipment.filter((e) => e.dispatch_role === "haul" && e.model).map((e) => e.model))];
  const activeMaterials = materials.filter((m) => m.is_active);

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-materials" aria-labelledby="dp-tab-materials">
        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("materials.title")}</h2>
          </div>
          {!materials.length ? <div className="dp-empty">{d("materials.empty")}</div> : null}
          <div className="dp-tiles">
            {materials.map((material) => (
              <button
                key={material.id}
                type="button"
                className="dp-tile"
                aria-pressed={panel?.type === "material" && panel.row?.id === material.id}
                onClick={() => isAdmin && setPanel({ type: "material", row: material })}
                disabled={!isAdmin}
              >
                <strong>{material.name}</strong>
                <span className="dp-muted">
                  {d(`materials.kinds.${material.kind}`)} · {material.is_active ? d("common.active") : d("common.inactive")}
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("factors.title")}</h2>
            {isAdmin && activeMaterials.length ? (
              <CmdButton variant="outline" onClick={() => setPanel({ type: "factor-add" })}>
                {d("factors.add")}
              </CmdButton>
            ) : null}
          </div>
          {factors.loaded && !rows.length ? <div className="dp-empty">{d("factors.empty")}</div> : null}
          {rows.length ? (
            <div className="dp-table-wrap">
              <table className="dp-table" style={{ minWidth: 680 }}>
                <thead>
                  <tr>
                    <th scope="col">{d("factors.material")}</th>
                    <th scope="col">{d("factors.truckModel")}</th>
                    <th scope="col" className="num">{d("factors.tonnes")}</th>
                    <th scope="col">{d("factors.validFrom")}</th>
                    <th scope="col">{d("factors.source")}</th>
                    <th scope="col">{d("factors.status")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((factor) => {
                    const status = factorStatus(factor, rows, today);
                    return (
                      <tr
                        key={factor.id}
                        className={`is-selectable${factor.is_void ? " is-void" : ""}`}
                        aria-selected={panel?.type === "factor" && panel.row?.id === factor.id}
                        onClick={() => setPanel({ type: "factor", row: factor })}
                      >
                        <td>
                          <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); setPanel({ type: "factor", row: factor }); }}>
                            {materialName(factor.material_id)}
                          </button>
                        </td>
                        <td>{factor.truck_model}</td>
                        <td className="num">{number(factor.tonnes, 2)} {d("common.t")}</td>
                        <td>{factor.valid_from}</td>
                        <td>
                          {factor.source || d("common.none")}
                          {factor.sample_trips ? ` · ${d("factors.trips", { n: factor.sample_trips })}` : ""}
                        </td>
                        <td>
                          <Chip tone={STATUS_TONE[status]}>
                            {status === "future" ? d("factors.future", { date: factor.valid_from }) : d(`factors.${status}`)}
                          </Chip>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : null}
          <div className="dp-card__note">{d("factors.note")}</div>
        </section>
      </div>
      <div className="dp-split__side">
        {panel?.type === "material" ? (
          <MaterialForm key={panel.row?.id || "new"} row={panel.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : panel?.type === "factor-add" ? (
          <FactorForm materials={activeMaterials} truckModels={truckModels} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : panel?.type === "factor" ? (
          <FactorDetail
            key={panel.row.id}
            factor={panel.row}
            status={factorStatus(panel.row, rows, today)}
            materialName={materialName(panel.row.material_id)}
            isAdmin={isAdmin}
            onCancel={() => setPanel(null)}
            onSaved={onSaved}
          />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
