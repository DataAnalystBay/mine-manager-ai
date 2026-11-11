import { useState } from "react";

import {
  createPoint,
  createRoute,
  listPoints,
  listRoutes,
  updatePoint,
  updateRoute,
} from "../../../api/dispatchApi";
import { Check, CmdButton, DetailPanel, Field } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { POINT_KINDS, POINT_STATUSES, toInput, toNumber, useLoad } from "./helpers";

/* 08 Setup · Points and routes. */

function materialNames(ids, materials) {
  return (ids || [])
    .map((id) => materials.find((m) => m.id === id)?.name)
    .filter(Boolean)
    .join(", ");
}

function pointSummary(point, materials, d, number) {
  const parts = [d(`points.kinds.${point.kind}`)];
  const names = materialNames(point.allowed_material_ids, materials);
  if (names) {
    parts.push(point.kind === "dump" ? d("points.only", { names }) : names);
  }
  if (point.capacity_tph) {
    parts.push(`${number(point.capacity_tph)} ${d("common.tph")}`);
  }
  parts.push(d(`points.statuses.${point.status}`));
  if (point.status_note) {
    parts.push(point.status_note);
  }
  return parts.join(" · ");
}

function PointForm({ row, materials, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    kind: row?.kind || "load",
    code: row?.code || "",
    name: row?.name || "",
    bench: row?.bench || "",
    allowed: row?.allowed_material_ids || [],
    capacity_tph: toInput(row?.capacity_tph),
    status: row?.status || "active",
    status_note: row?.status_note || "",
    min_load_interval_min: toInput(row?.min_load_interval_min),
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const toggleMaterial = (id) => (on) =>
    set("allowed")(on ? [...form.allowed, id] : form.allowed.filter((x) => x !== id));

  const save = async () => {
    setSaving(true);
    setError(null);
    const body = {
      name: form.name,
      bench: form.bench.trim() || null,
      allowed_material_ids: form.allowed.length ? form.allowed : null,
      capacity_tph: toNumber(form.capacity_tph),
      status: form.status,
      status_note: form.status_note.trim() || null,
      min_load_interval_min: toNumber(form.min_load_interval_min),
    };
    try {
      if (row) {
        await updatePoint(row.id, body);
      } else {
        await createPoint({ ...body, kind: form.kind, code: form.code });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("points.editTitle", { name: row.name }) : d("points.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <div className="dp-row">
          <Field label={d("points.kind")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.kind} onChange={(event) => set("kind")(event.target.value)}>
                {POINT_KINDS.map((key) => (
                  <option key={key} value={key}>{d(`points.kinds.${key}`)}</option>
                ))}
              </select>
            )}
          </Field>
          <Field label={d("points.code")}>
            {(props) => (
              <input {...props} className="dp-input" required maxLength={50} value={form.code}
                onChange={(event) => set("code")(event.target.value)} />
            )}
          </Field>
        </div>
      ) : null}
      <div className="dp-row">
        <Field label={d("points.name")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={120} value={form.name}
              onChange={(event) => set("name")(event.target.value)} />
          )}
        </Field>
        <Field label={d("points.bench")}>
          {(props) => (
            <input {...props} className="dp-input" maxLength={30} placeholder="+1280" value={form.bench}
              onChange={(event) => set("bench")(event.target.value)} />
          )}
        </Field>
      </div>
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("points.materials")}</legend>
        <div className="dp-checks">
          {materials.map((material) => (
            <Check key={material.id} label={material.name} checked={form.allowed.includes(material.id)}
              onChange={toggleMaterial(material.id)} />
          ))}
        </div>
        {!form.allowed.length ? <span className="dp-field__hint">{d("points.anyMaterial")}</span> : null}
      </fieldset>
      <div className="dp-row">
        <Field label={`${d("points.capacity")} (${d("common.tph")})`}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0.1" step="0.1" value={form.capacity_tph}
              onChange={(event) => set("capacity_tph")(event.target.value)} />
          )}
        </Field>
        <Field label={d("points.status")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.status} onChange={(event) => set("status")(event.target.value)}>
              {POINT_STATUSES.map((key) => (
                <option key={key} value={key}>{d(`points.statuses.${key}`)}</option>
              ))}
            </select>
          )}
        </Field>
      </div>
      <Field label={d("points.statusNote")} hint={d("points.statusNoteHint")}>
        {(props) => (
          <input {...props} className="dp-input" maxLength={255} value={form.status_note}
            onChange={(event) => set("status_note")(event.target.value)} />
        )}
      </Field>
      {form.kind === "load" ? (
        <Field label={`${d("points.interval")} (${d("common.minutes")})`} hint={d("points.intervalHint")}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0.1" max="60" step="0.1"
              value={form.min_load_interval_min} onChange={(event) => set("min_load_interval_min")(event.target.value)} />
          )}
        </Field>
      ) : null}
    </DetailPanel>
  );
}

function RouteForm({ row, points, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const loadPoints = points.filter((p) => p.kind === "load");
  const dumpPoints = points.filter((p) => p.kind === "dump");
  const [form, setForm] = useState({
    code: row?.code || "",
    name: row?.name || "",
    from_point_id: row?.from_point_id || loadPoints[0]?.id || "",
    to_point_id: row?.to_point_id || dumpPoints[0]?.id || "",
    distance_km: toInput(row?.distance_km),
    cycle_min_minutes: toInput(row?.cycle_min_minutes),
    cycle_max_minutes: toInput(row?.cycle_max_minutes),
    is_active: row ? row.is_active : true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    const body = {
      name: form.name.trim() || null,
      distance_km: toNumber(form.distance_km),
      cycle_min_minutes: toNumber(form.cycle_min_minutes),
      cycle_max_minutes: toNumber(form.cycle_max_minutes),
    };
    try {
      if (row) {
        await updateRoute(row.id, { ...body, is_active: form.is_active });
      } else {
        await createRoute({
          ...body,
          code: form.code,
          from_point_id: Number(form.from_point_id),
          to_point_id: Number(form.to_point_id),
        });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  const canAdd = row || (loadPoints.length && dumpPoints.length);

  return (
    <DetailPanel
      title={row ? d("routes.editTitle", { code: row.code }) : d("routes.addTitle")}
      onSave={canAdd ? save : undefined}
      onCancel={onCancel}
      saving={saving}
      error={error || (!canAdd ? d("routes.needPoints") : null)}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <>
          <Field label={d("routes.road")}>
            {(props) => (
              <input {...props} className="dp-input" required maxLength={50} placeholder="Зам №1" value={form.code}
                onChange={(event) => set("code")(event.target.value)} />
            )}
          </Field>
          <Field label={d("routes.from")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.from_point_id}
                onChange={(event) => set("from_point_id")(event.target.value)}>
                {loadPoints.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            )}
          </Field>
          <Field label={d("routes.to")}>
            {(props) => (
              <select {...props} className="dp-select" value={form.to_point_id}
                onChange={(event) => set("to_point_id")(event.target.value)}>
                {dumpPoints.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            )}
          </Field>
        </>
      ) : null}
      <Field label={d("routes.name")}>
        {(props) => (
          <input {...props} className="dp-input" maxLength={120} value={form.name}
            onChange={(event) => set("name")(event.target.value)} />
        )}
      </Field>
      <div className="dp-row">
        <Field label={`${d("routes.distance")} (${d("common.km")})`}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0.01" step="0.01" value={form.distance_km}
              onChange={(event) => set("distance_km")(event.target.value)} />
          )}
        </Field>
        <Field label={`${d("routes.cycleMin")} (${d("common.minutes")})`}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0.1" step="0.1" value={form.cycle_min_minutes}
              onChange={(event) => set("cycle_min_minutes")(event.target.value)} />
          )}
        </Field>
        <Field label={`${d("routes.cycleMax")} (${d("common.minutes")})`}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0.1" step="0.1" value={form.cycle_max_minutes}
              onChange={(event) => set("cycle_max_minutes")(event.target.value)} />
          )}
        </Field>
      </div>
      {row ? <Check label={d("common.active")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

export default function PointsTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side, materials }) {
  const { d, number } = useDispatchText();
  const points = useLoad(listPoints, reloadKey);
  const routes = useLoad(listRoutes, reloadKey);
  // Load points first, then dump and service points (canvas order).
  const pointRows = [...(points.data || [])].sort(
    (a, b) => POINT_KINDS.indexOf(a.kind) - POINT_KINDS.indexOf(b.kind) || a.code.localeCompare(b.code)
  );
  const routeRows = routes.data || [];
  const pointName = (id) => pointRows.find((p) => p.id === id)?.name || "?";

  const open = (type, row) => {
    if (isAdmin) setPanel({ type, row });
  };

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-points" aria-labelledby="dp-tab-points">
        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("points.title")}</h2>
          </div>
          {points.loaded && !pointRows.length ? <div className="dp-empty">{d("points.empty")}</div> : null}
          <div className="dp-tiles">
            {pointRows.map((point) => (
              <button
                key={point.id}
                type="button"
                className="dp-tile"
                aria-pressed={panel?.type === "point" && panel.row?.id === point.id}
                onClick={() => open("point", point)}
                disabled={!isAdmin}
              >
                <strong>{point.bench ? `${point.name} · ${point.bench}` : point.name}</strong>
                <span className="dp-muted">{pointSummary(point, materials, d, number)}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="dp-card">
          <div className="dp-card__head">
            <div>
              <h2 className="dp-h2">{d("routes.title")}</h2>
              <div className="dp-muted">{d("routes.note")}</div>
            </div>
            {isAdmin ? (
              <CmdButton variant="outline" onClick={() => setPanel({ type: "route", row: null })}>
                {d("routes.add")}
              </CmdButton>
            ) : null}
          </div>
          {routes.loaded && !routeRows.length ? <div className="dp-empty">{d("routes.empty")}</div> : null}
          {routeRows.length ? (
            <div className="dp-table-wrap">
              <table className="dp-table" style={{ minWidth: 640 }}>
                <thead>
                  <tr>
                    <th scope="col">{d("routes.route")}</th>
                    <th scope="col">{d("routes.road")}</th>
                    <th scope="col" className="num">{d("routes.distance")}</th>
                    <th scope="col" className="num">{d("routes.limits")}</th>
                  </tr>
                </thead>
                <tbody>
                  {routeRows.map((route) => (
                    <tr
                      key={route.id}
                      className={isAdmin ? "is-selectable" : undefined}
                      aria-selected={panel?.type === "route" && panel.row?.id === route.id}
                      onClick={() => open("route", route)}
                    >
                      <td>
                        {isAdmin ? (
                          <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); open("route", route); }}>
                            {pointName(route.from_point_id)} → {pointName(route.to_point_id)}
                          </button>
                        ) : (
                          <strong>{pointName(route.from_point_id)} → {pointName(route.to_point_id)}</strong>
                        )}
                        {!route.is_active ? <span className="dp-muted"> · {d("common.inactive")}</span> : null}
                      </td>
                      <td>{route.code}</td>
                      <td className="num">{route.distance_km === null ? d("common.none") : `${number(route.distance_km, 2)} ${d("common.km")}`}</td>
                      <td className="num">
                        {route.cycle_min_minutes === null && route.cycle_max_minutes === null
                          ? d("common.none")
                          : `${number(route.cycle_min_minutes, 1)}–${number(route.cycle_max_minutes, 1)} ${d("common.minutes")}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      </div>
      <div className="dp-split__side">
        {panel?.type === "point" ? (
          <PointForm key={panel.row?.id || "new"} row={panel.row} materials={materials} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : panel?.type === "route" ? (
          <RouteForm key={panel.row?.id || "new"} row={panel.row} points={pointRows} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
