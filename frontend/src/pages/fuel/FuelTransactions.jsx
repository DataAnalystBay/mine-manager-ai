import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Dialog, DialogActions, DialogContent, DialogTitle, Drawer } from "@mui/material";

import {
  correctTransaction,
  createFill,
  getTransactionHistory,
  listEquipment,
  listTanks,
  listTransactions,
} from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { canCorrectFuel, canRecordFuel } from "../../utils/fuelRoles";
import FillCheckMessage from "./FillCheckMessage";
import useFillCheck, { buildFillPayload } from "./useFillCheck";
import useFuelText from "./useFuelText";
import "./fuel.css";

/* Target Design board 02 — Fuel Transactions. */

const PAGE_SIZE = 25;
const CLASSES = ["haul_truck", "excavator", "loader", "dozer", "light_vehicle", "other"];
const STATUSES = ["validated", "needs_review", "corrected", "void"];
const SOURCES = ["web", "phone", "excel", "api"];

const STATUS_PILL = {
  validated: "is-green",
  needs_review: "is-orange",
  corrected: "is-blue",
  void: "is-gray",
};

/* ---------------- New fill dialog ---------------- */

function NewFillDialog({ open, onClose, onSaved, equipment, tanks }) {
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      {open ? <NewFillForm onClose={onClose} onSaved={onSaved} equipment={equipment} tanks={tanks} /> : null}
    </Dialog>
  );
}

function NewFillForm({ onClose, onSaved, equipment, tanks }) {
  const { t, n, localInput, errorText } = useFuelText();
  const [form, setForm] = useState(() => ({
    equipmentId: "",
    tankId: tanks[0]?.id ? String(tanks[0].id) : "",
    litres: "",
    meter: "",
    meterBroken: false,
    occurredAt: localInput(),
    operator: "",
    note: "",
  }));
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);

  const unit = useMemo(
    () => equipment.find((e) => String(e.id) === String(form.equipmentId)) || null,
    [equipment, form.equipmentId]
  );

  const { check, checking, error } = useFillCheck({
    equipment: unit,
    tankId: form.tankId,
    litres: form.litres,
    meter: form.meter,
    meterBroken: form.meterBroken,
    occurredAt: form.occurredAt,
  });

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const blocked = Boolean(check?.blocked);

  const save = async (another) => {
    if (!unit) {
      setSaveError(t("fill.chooseUnit"));
      return;
    }
    setSaving(true);
    setSaveError(null);
    try {
      await createFill({
        ...buildFillPayload({
          equipment: unit,
          tankId: form.tankId,
          litres: form.litres,
          meter: form.meter,
          meterBroken: form.meterBroken,
          occurredAt: form.occurredAt,
        }),
        operator_ref: form.operator || null,
        note: form.note || null,
        source: "web",
      });
      onSaved();
      if (another) {
        setForm({ ...form, equipmentId: "", litres: "", meter: "", meterBroken: false, operator: "", note: "" });
      } else {
        onClose();
      }
    } catch (err) {
      setSaveError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
      <form onSubmit={(event) => { event.preventDefault(); save(false); }}>
        <DialogTitle sx={{ fontWeight: 900 }}>{t("fill.title")}</DialogTitle>
        <DialogContent>
          <div className="fuel-stack" style={{ paddingTop: 4 }}>
            {equipment.length === 0 ? <div className="fuel-alert is-orange"><span>{t("fill.noUnits")}</span></div> : null}
            {tanks.length === 0 ? <div className="fuel-alert is-orange"><span>{t("fill.noTanks")}</span></div> : null}
            <div className="fuel-form-grid">
              <label className="fuel-field">{t("fill.equipment")}
                <select className="fuel-select" required value={form.equipmentId} onChange={set("equipmentId")}>
                  <option value="">—</option>
                  {equipment.map((e) => (
                    <option key={e.id} value={e.id}>{e.code} · {t(`classes.${e.equipment_class}`)}</option>
                  ))}
                </select>
              </label>
              <label className="fuel-field">{t("fill.tank")}
                <select className="fuel-select" required value={form.tankId} onChange={set("tankId")}>
                  {tanks.map((tank) => <option key={tank.id} value={tank.id}>{tank.code}</option>)}
                </select>
              </label>
              <label className="fuel-field">{t("fill.litres")}
                <input
                  className="fuel-input"
                  required
                  type="number"
                  inputMode="decimal"
                  min="0.1"
                  step="0.1"
                  value={form.litres}
                  aria-invalid={blocked && check?.block_code === "over_tank_capacity"}
                  onChange={set("litres")}
                />
              </label>
              <label className="fuel-field">{unit?.usage_meter === "km" ? t("fill.odometer") : t("fill.hourMeter")}
                <input className="fuel-input" type="number" inputMode="decimal" min="0" step="0.1" value={form.meter} onChange={set("meter")} disabled={form.meterBroken} />
              </label>
              <label className="fuel-field">{t("fill.occurredAt")}
                <input className="fuel-input" type="datetime-local" required value={form.occurredAt} onChange={set("occurredAt")} />
              </label>
              <label className="fuel-field">{t("fill.operator")}
                <input className="fuel-input" maxLength={120} value={form.operator} onChange={set("operator")} placeholder={t("fill.operatorPlaceholder")} />
              </label>
            </div>
            {unit?.fuel_tank_l ? (
              <div className="fuel-note">{unit.code} · {t("setup.fields.fuelTank")}: {n(unit.fuel_tank_l)} {t("units.l")}</div>
            ) : null}
            <label className="fuel-check">
              <input type="checkbox" checked={form.meterBroken} onChange={set("meterBroken")} />
              {t("fill.meterBroken")}
            </label>
            <label className="fuel-field">{t("fill.note")}
              <textarea className="fuel-textarea" maxLength={2000} value={form.note} onChange={set("note")} />
            </label>
            <FillCheckMessage check={check} checking={checking} error={error} equipment={unit} />
            {saveError ? <div role="alert" className="fuel-alert is-red"><span>{saveError}</span></div> : null}
          </div>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2, flexWrap: "wrap", gap: 1 }}>
          <button type="button" className="fuel-btn" onClick={onClose}>{t("common.cancel")}</button>
          <button type="button" className="fuel-btn" disabled={saving || blocked} onClick={() => save(true)}>{t("fill.saveAnother")}</button>
          <button type="submit" className={`fuel-btn ${check?.flags?.length ? "is-warn" : "is-primary"}`} disabled={saving || blocked}>
            {saving ? t("common.saving") : blocked ? t("fill.blockedSave") : check?.flags?.length ? t("fill.warnSave") : t("fill.save")}
          </button>
        </DialogActions>
      </form>
  );
}

/* ---------------- Record panel: history + correction ---------------- */

function RecordPanel({ record, onClose, onChanged, canCorrect }) {
  return (
    <Drawer anchor="right" open={Boolean(record)} onClose={onClose} PaperProps={{ sx: { width: { xs: "100%", sm: 440 } } }}>
      {record ? <RecordBody key={record.id} record={record} onClose={onClose} onChanged={onChanged} canCorrect={canCorrect} /> : null}
    </Drawer>
  );
}

function RecordBody({ record, onClose, onChanged, canCorrect }) {
  const { t, n, dateTime, localInput, errorText } = useFuelText();
  const [history, setHistory] = useState(null);
  const [form, setForm] = useState(() => ({
    litres: record.litres ?? "",
    meter: record.hour_meter ?? record.odometer ?? "",
    occurredAt: localInput(record.occurred_at),
    note: record.note || "",
    voidRecord: false,
    reason: "",
  }));
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);

  // Reload the history whenever the record changes (e.g. after a correction).
  useEffect(() => {
    let active = true;
    getTransactionHistory(record.id)
      .then((entries) => active && setHistory(entries))
      .catch((err) => active && setMessage({ kind: "error", text: errorText(err) }));
    return () => {
      active = false;
    };
  }, [record, errorText]);

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const meterKey = record.odometer !== null && record.hour_meter === null ? "odometer" : "hour_meter";

  const describe = (field, value) => {
    if (value === null || value === undefined || value === "") return "—";
    if (field === "occurred_at") return dateTime(value);
    if (typeof value === "number") return n(value);
    if (typeof value === "boolean") return value ? t("common.yes") : t("common.no");
    if (field === "status") return t(`status.${value}`);
    return String(value);
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    const body = { reason: form.reason };
    if (form.voidRecord) {
      body.void = true;
    } else {
      if (Number(form.litres) !== Number(record.litres)) body.litres = Number(form.litres);
      const originalMeter = record[meterKey];
      if (form.meter !== "" && Number(form.meter) !== Number(originalMeter)) body[meterKey] = Number(form.meter);
      if (form.occurredAt !== localInput(record.occurred_at)) body.occurred_at = form.occurredAt;
      if ((form.note || "") !== (record.note || "")) body.note = form.note;
    }
    try {
      const updated = await correctTransaction(record.id, body);
      setMessage({ kind: "ok", text: t("tx.correctionSaved") });
      setForm((previous) => ({ ...previous, reason: "", voidRecord: false }));
      onChanged(updated);
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
      <div className="fuel-stack" style={{ padding: 20, fontFamily: "Inter, system-ui, sans-serif", color: "#0f172a" }}>
        <div className="fuel-header">
          <div>
            <h2 className="fuel-section-title">{t("tx.historyTitle")}</h2>
            <div className="fuel-card-title">{record.equipment_code} · {n(record.litres)} {t("units.l")}</div>
            <div className="fuel-note">{dateTime(record.occurred_at)} · {record.tank_code}</div>
          </div>
          <button type="button" className="fuel-btn is-small" onClick={onClose}>{t("common.close")}</button>
        </div>

        <div className="fuel-header__row">
          <span className={`fuel-pill ${STATUS_PILL[record.status] || "is-gray"}`}>{t(`status.${record.status}`)}</span>
          {record.flags.map((flag) => <span key={flag} className="fuel-pill is-orange">{t(`flags.${flag}`)}</span>)}
        </div>

        {history ? (
          <ul className="fuel-history">
            {history.map((entry, index) => (
              <li key={`${entry.kind}-${index}`}>
                {entry.kind === "created" ? (
                  <>
                    <strong>{t("tx.created", { litres: describe("litres", entry.changes?.litres?.to) })}</strong>
                    <span className="fuel-row-sub">
                      {t("tx.createdBy", { by: entry.by || "—", source: t(`sources.${entry.source}`), at: dateTime(entry.at) })}
                    </span>
                  </>
                ) : (
                  <>
                    {Object.entries(entry.changes).map(([field, change]) => (
                      <strong key={field} style={{ display: "block" }}>
                        {t("tx.corrected", {
                          field: t(`tx.fieldNames.${field}`),
                          from: describe(field, change.from),
                          to: describe(field, change.to),
                        })}
                      </strong>
                    ))}
                    <span className="fuel-row-sub">{t("tx.correctedBy", { by: entry.by || "—", at: dateTime(entry.at), reason: entry.reason })}</span>
                  </>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p role="status" className="fuel-note">{t("common.loading")}</p>
        )}
        <p className="fuel-note" style={{ margin: 0 }}>{t("tx.originalKept")}</p>

        {record.status === "void" ? null : canCorrect ? (
          <form className="fuel-card" onSubmit={save}>
            <h3 className="fuel-section-title" style={{ fontSize: 15 }}>{t("tx.correctTitle")}</h3>
            <div className="fuel-form-grid">
              <label className="fuel-field">{t("fill.litres")}
                <input className="fuel-input" type="number" min="0.1" step="0.1" value={form.litres} onChange={set("litres")} disabled={form.voidRecord} />
              </label>
              <label className="fuel-field">{meterKey === "odometer" ? t("fill.odometer") : t("fill.hourMeter")}
                <input className="fuel-input" type="number" min="0" step="0.1" value={form.meter} onChange={set("meter")} disabled={form.voidRecord} />
              </label>
              <label className="fuel-field">{t("fill.occurredAt")}
                <input className="fuel-input" type="datetime-local" value={form.occurredAt} onChange={set("occurredAt")} disabled={form.voidRecord} />
              </label>
            </div>
            <label className="fuel-field">{t("fill.note")}
              <textarea className="fuel-textarea" value={form.note} onChange={set("note")} disabled={form.voidRecord} />
            </label>
            <label className="fuel-check">
              <input type="checkbox" checked={form.voidRecord} onChange={set("voidRecord")} />
              {t("tx.voidRecord")}
            </label>
            <label className="fuel-field">{t("tx.reason")}
              <textarea className="fuel-textarea" required minLength={3} value={form.reason} onChange={set("reason")} placeholder={t("tx.reasonPlaceholder")} />
            </label>
            {message ? (
              <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}>
                <span>{message.text}</span>
              </div>
            ) : null}
            <div><button type="submit" className="fuel-btn is-primary" disabled={saving || form.reason.trim().length < 3}>{saving ? t("common.saving") : t("tx.saveCorrection")}</button></div>
          </form>
        ) : (
          <div className="fuel-alert is-blue"><span>{t("tx.noCorrectRights")}</span></div>
        )}
      </div>
  );
}

/* ---------------- Page ---------------- */

function FuelTransactions() {
  const { t, n, dateTime, errorText } = useFuelText();
  const { user } = useAuth();
  const [params] = useSearchParams();

  const [filters, setFilters] = useState({
    search: "",
    date_from: "",
    date_to: "",
    equipment_class: "",
    tank_id: "",
    source: "",
    status: STATUSES.includes(params.get("status")) ? params.get("status") : "",
  });
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [tanks, setTanks] = useState([]);
  const [equipment, setEquipment] = useState([]);
  const [selected, setSelected] = useState(null);
  const [fillOpen, setFillOpen] = useState(false);

  const load = useCallback(() => {
    const query = { page, page_size: PAGE_SIZE };
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== "") query[key] = value;
    });
    listTransactions(query)
      .then((result) => {
        setData(result);
        setError(null);
      })
      .catch(setError);
  }, [filters, page]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    listTanks({ active_only: true }).then(setTanks).catch(() => setTanks([]));
    listEquipment({ active_only: true }).then(setEquipment).catch(() => setEquipment([]));
  }, []);

  const setFilter = (key) => (event) => {
    setPage(1);
    setFilters({ ...filters, [key]: event.target.value });
  };

  const total = data?.total ?? 0;
  const from = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const to = Math.min(page * PAGE_SIZE, total);
  const anyFilter = Object.values(filters).some((value) => value !== "");
  const unitLabel = (row) => (row.odometer !== null && row.hour_meter === null ? t("units.km") : t("units.meterH"));

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <h1 className="fuel-title">{t("tx.title")}</h1>
          <p className="fuel-subtitle">{t("tx.subtitle")}</p>
        </div>
        <div className="fuel-header__actions">
          <Link className="fuel-btn" to="/app/fuel/phone/new">{t("tx.phoneEntry")}</Link>
          {canRecordFuel(user?.role) ? (
            <button type="button" className="fuel-btn is-primary" onClick={() => setFillOpen(true)}>{t("tx.newFill")}</button>
          ) : null}
        </div>
      </header>

      <section className="fuel-card" aria-label={t("tx.title")}>
        <div className="fuel-filters">
          <label className="fuel-field" style={{ flex: "2 1 220px" }}>{t("tx.search")}
            <input className="fuel-input" type="search" value={filters.search} onChange={setFilter("search")} placeholder={t("tx.searchPlaceholder")} />
          </label>
          <label className="fuel-field">{t("tx.dateFrom")}
            <input className="fuel-input" type="date" value={filters.date_from} onChange={setFilter("date_from")} />
          </label>
          <label className="fuel-field">{t("tx.dateTo")}
            <input className="fuel-input" type="date" value={filters.date_to} onChange={setFilter("date_to")} />
          </label>
          <label className="fuel-field">{t("tx.class")}
            <select className="fuel-select" value={filters.equipment_class} onChange={setFilter("equipment_class")}>
              <option value="">{t("tx.allClasses")}</option>
              {CLASSES.map((c) => <option key={c} value={c}>{t(`classes.${c}`)}</option>)}
            </select>
          </label>
          <label className="fuel-field">{t("tx.tank")}
            <select className="fuel-select" value={filters.tank_id} onChange={setFilter("tank_id")}>
              <option value="">{t("tx.allTanks")}</option>
              {tanks.map((tank) => <option key={tank.id} value={tank.id}>{tank.code}</option>)}
            </select>
          </label>
          <label className="fuel-field">{t("tx.source")}
            <select className="fuel-select" value={filters.source} onChange={setFilter("source")}>
              <option value="">{t("tx.allSources")}</option>
              {SOURCES.map((s) => <option key={s} value={s}>{t(`sources.${s}`)}</option>)}
            </select>
          </label>
          <label className="fuel-field">{t("tx.status")}
            <select className="fuel-select" value={filters.status} onChange={setFilter("status")}>
              <option value="">{t("tx.allStatuses")}</option>
              {STATUSES.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
            </select>
          </label>
        </div>
      </section>

      {data ? (
        <div className="fuel-header__row" style={{ gap: 18, fontSize: 14 }}>
          <span><strong>{n(data.summary.fills, 0)}</strong> {t("tx.summaryFills")}</span>
          <span><strong>{n(data.summary.litres, 0)} {t("units.l")}</strong>{data.summary.price_per_l ? ` · ${t("tx.summaryAt", { price: n(data.summary.price_per_l, 2) })}` : ""}</span>
          {data.summary.cost ? <span><strong>₮{n(data.summary.cost, 0)}</strong></span> : null}
          <span className={`fuel-pill ${data.summary.needs_review ? "is-orange" : "is-green"}`}>
            {n(data.summary.needs_review, 0)} {t("tx.summaryNeedReview")}
          </span>
        </div>
      ) : null}

      {error ? (
        <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div>
      ) : null}

      {data && data.items.length === 0 ? (
        <div className="fuel-empty">{anyFilter ? t("tx.empty") : t("tx.emptyFirst")}</div>
      ) : null}

      {data && data.items.length > 0 ? (
        <>
          <div className="fuel-table-wrap">
            <table className="fuel-table">
              <thead>
                <tr>
                  <th>{t("tx.cols.when")}</th>
                  <th>{t("tx.cols.equipment")}</th>
                  <th className="is-num">{t("tx.cols.litres")}</th>
                  <th className="is-num">{t("tx.cols.meter")}</th>
                  <th className="is-num">{t("tx.cols.since")}</th>
                  <th>{t("tx.cols.tank")}</th>
                  <th>{t("tx.cols.attendant")}</th>
                  <th>{t("tx.cols.source")}</th>
                  <th>{t("tx.cols.status")}</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr
                    key={row.id}
                    className={`is-clickable${selected?.id === row.id ? " is-selected" : ""}`}
                    tabIndex={0}
                    onClick={() => setSelected(row)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        setSelected(row);
                      }
                    }}
                    aria-label={`${row.equipment_code} ${n(row.litres)} ${t("units.l")} · ${dateTime(row.occurred_at)}`}
                  >
                    <td style={{ whiteSpace: "nowrap" }}>{dateTime(row.occurred_at)}</td>
                    <td>
                      <strong>{row.equipment_code}</strong>
                      <span className="fuel-row-sub">{row.equipment_class ? t(`classes.${row.equipment_class}`) : ""}</span>
                    </td>
                    <td className="is-num"><strong>{n(row.litres)}</strong></td>
                    <td className="is-num">{row.meter_broken ? "—" : n(row.hour_meter ?? row.odometer)}</td>
                    <td className="is-num">{row.meter_since_last !== null ? `${n(row.meter_since_last)} ${unitLabel(row)}` : "—"}</td>
                    <td>{row.tank_code}</td>
                    <td>{row.attendant_name || "—"}</td>
                    <td>{t(`sources.${row.source}`)}</td>
                    <td>
                      <span className={`fuel-pill ${STATUS_PILL[row.status] || "is-gray"}`}>{t(`status.${row.status}`)}</span>
                      {row.flags.length ? <span className="fuel-row-sub">{t(`flags.${row.flags[0]}`)}</span> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="fuel-pager">
            <span>{t("tx.showing", { from: n(from, 0), to: n(to, 0), total: n(total, 0) })}</span>
            <span style={{ display: "flex", gap: 8 }}>
              <button type="button" className="fuel-btn is-small" disabled={page <= 1} onClick={() => setPage(page - 1)}>{t("tx.previous")}</button>
              <button type="button" className="fuel-btn is-small" disabled={to >= total} onClick={() => setPage(page + 1)}>{t("tx.next")}</button>
            </span>
          </div>
        </>
      ) : null}

      {!data && !error ? <p role="status" className="fuel-subtitle">{t("common.loading")}</p> : null}

      <RecordPanel
        record={selected}
        onClose={() => setSelected(null)}
        onChanged={(updated) => {
          load();
          if (updated) setSelected(updated);
        }}
        canCorrect={canCorrectFuel(user?.role)}
      />

      <NewFillDialog
        open={fillOpen}
        onClose={() => setFillOpen(false)}
        onSaved={load}
        equipment={equipment}
        tanks={tanks}
      />
    </div>
  );
}

export default FuelTransactions;
