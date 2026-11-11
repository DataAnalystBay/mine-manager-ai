import { useEffect, useMemo, useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";

import { createFill, getSettings, listEquipment, listTanks } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import FillCheckMessage from "../FillCheckMessage";
import useFillCheck, { buildFillPayload } from "../useFillCheck";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";
import { phoneUserKey, readCache, rememberFill } from "./fuelCache";
import { enqueue, newClientRef, offlineCheck } from "./offlineQueue";

/*
 * Target Design M1 (new fill) with the M2 checks inline:
 * warning = can save, a supervisor reviews; blocked = cannot save.
 * Without signal the fill is saved on the phone and sent later; the
 * checks then run on the phone from the last data it had.
 */

const RECENT_KEY = "mma_fuel_recent_units";
const TANK_KEY = "mma_fuel_last_tank";

function readRecent() {
  try {
    const value = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

function remember(unitId, tankId) {
  try {
    const recent = [unitId, ...readRecent().filter((id) => id !== unitId)].slice(0, 6);
    localStorage.setItem(RECENT_KEY, JSON.stringify(recent));
    localStorage.setItem(TANK_KEY, String(tankId));
  } catch {
    /* storage unavailable: nothing to remember */
  }
}

function PhoneNewFill() {
  const { t, n, errorText } = useFuelText();
  const { online, queue = [] } = useOutletContext();
  const { user } = useAuth();
  const userId = phoneUserKey(user);
  const navigate = useNavigate();

  const [equipment, setEquipment] = useState([]);
  const [tanks, setTanks] = useState([]);
  const [pinRequired, setPinRequired] = useState(false);
  const [loadError, setLoadError] = useState(null);

  const [search, setSearch] = useState("");
  const [unitId, setUnitId] = useState(null);
  const [tankId, setTankId] = useState("");
  const [litres, setLitres] = useState("");
  const [meter, setMeter] = useState("");
  const [meterBroken, setMeterBroken] = useState(false);
  const [operator, setOperator] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);

  useEffect(() => {
    const apply = (units, tankRows, settings) => {
      setEquipment(units);
      setTanks(tankRows);
      setPinRequired(Boolean(settings?.operator_pin_required));
      let lastTank = null;
      try {
        lastTank = localStorage.getItem(TANK_KEY);
      } catch {
        lastTank = null;
      }
      const preferred = tankRows.find((tank) => String(tank.id) === lastTank) || tankRows[0];
      setTankId(preferred ? String(preferred.id) : "");
    };
    // Offline (or the request fails): use what the phone kept.
    const fromCache = (error) => {
      const cached = readCache(userId);
      if (cached?.equipment) apply(cached.equipment, cached.tanks || [], cached.settings);
      else setLoadError(error || { fuelCode: "network" });
    };
    if (!navigator.onLine) {
      fromCache(null);
      return;
    }
    Promise.all([listEquipment({ active_only: true }), listTanks({ active_only: true }), getSettings()])
      .then(([units, tankRows, settings]) => apply(units, tankRows, settings))
      .catch(fromCache);
  }, [userId]);

  const unit = useMemo(() => equipment.find((e) => e.id === unitId) || null, [equipment, unitId]);

  const chips = useMemo(() => {
    const term = search.trim().toUpperCase();
    if (term) {
      return equipment.filter((e) => e.code.toUpperCase().includes(term)).slice(0, 8);
    }
    const recent = readRecent();
    const recentUnits = recent.map((id) => equipment.find((e) => e.id === id)).filter(Boolean);
    // Recent units first, then the rest, so the row is never just one machine.
    const rest = equipment.filter((e) => !recent.includes(e.id));
    return [...recentUnits, ...rest].slice(0, 6);
  }, [equipment, search]);

  const live = useFillCheck({
    equipment: unit,
    tankId,
    litres,
    meter,
    meterBroken,
    enabled: online,
  });
  const localCheck = useMemo(() => {
    if (online || !unit || !tankId || !(Number(litres) > 0)) return null;
    const cached = readCache(userId);
    return offlineCheck({
      unit,
      litres,
      meter,
      meterBroken,
      lastFill: cached?.lastFills?.[unit.id] || null,
      queued: queue,
      duplicateMinutes: Number(cached?.settings?.duplicate_window_min) || 10,
    });
  }, [online, unit, tankId, litres, meter, meterBroken, queue, userId]);
  const check = online ? live.check : localCheck;
  const checking = online ? live.checking : false;
  const error = online ? live.error : null;

  const blocked = Boolean(check?.blocked);
  const warned = Boolean(check?.flags?.length);
  const meterFlag = check?.flags?.some((flag) => flag === "meter_not_moving" || flag === "meter_backwards");
  const showBroken = meterBroken || meterFlag || check?.block_code === "meter_required";
  const canSave = unit && tankId && Number(litres) > 0 && !blocked && !saving && (!pinRequired || operator.trim());

  const save = async (event) => {
    event.preventDefault();
    if (!canSave) return;
    setSaving(true);
    setSaveError(null);
    const savedAt = new Date().toISOString();
    const body = {
      ...buildFillPayload({ equipment: unit, tankId, litres, meter, meterBroken }),
      operator_ref: operator.trim() || null,
      source: "phone",
      // The same id on every retry: the server keeps the fill once.
      client_ref: newClientRef(),
      recorded_at: savedAt,
    };
    const queueIt = () => {
      // Queued fills carry the phone's time; sent ones use the server's.
      if (!enqueue(userId, { ...body, occurred_at: savedAt })) {
        setSaveError(t("off.noCache"));
        setSaving(false);
        return;
      }
      rememberFill(userId, { ...body, occurred_at: savedAt });
      remember(unit.id, tankId);
      navigate("/app/fuel/phone/today", { state: { saved: t("off.queued") } });
    };
    if (!online) {
      queueIt();
      return;
    }
    try {
      const result = await createFill(body);
      rememberFill(userId, body);
      remember(unit.id, tankId);
      navigate("/app/fuel/phone/today", {
        state: {
          saved:
            result.transaction.status === "needs_review"
              ? t("fill.savedReview")
              : t("fill.saved"),
        },
      });
    } catch (err) {
      // The signal dropped mid-send: keep the fill on the phone.
      if (!err?.response) {
        queueIt();
        return;
      }
      setSaveError(errorText(err));
      setSaving(false);
    }
  };

  const sub = user?.full_name || "";

  return (
    <>
      <PhoneHeader title={t("fill.title")} sub={sub} online={online} />
      <form className="fuel-phone__body" onSubmit={save}>
        {loadError ? <div role="alert" className="fuel-alert is-red"><span>{errorText(loadError)}</span></div> : null}
        {!loadError && equipment.length === 0 ? <div className="fuel-alert is-orange"><span>{t("fill.noUnits")}</span></div> : null}

        <div className="fuel-stack" style={{ gap: 8 }}>
          <label className="fuel-phone__label" htmlFor="fuel-unit-search">{t("fill.equipment")}</label>
          <input
            id="fuel-unit-search"
            className="fuel-input"
            type="search"
            autoComplete="off"
            placeholder={t("fill.searchUnit")}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <div className="fuel-chips" role="group" aria-label={t("fill.recent")}>
            {chips.map((e) => (
              <button
                key={e.id}
                type="button"
                className="fuel-chip"
                aria-pressed={e.id === unitId}
                onClick={() => {
                  setUnitId(e.id);
                  setMeterBroken(false);
                }}
              >
                {e.code}
              </button>
            ))}
          </div>
          {unit ? (
            <div className="fuel-phone__info">
              <strong style={{ color: "#0f172a" }}>{unit.code} · {t(`classes.${unit.equipment_class}`)}</strong>
              {unit.fuel_tank_l ? <><br />{t("setup.fields.fuelTank")}: {n(unit.fuel_tank_l)} {t("units.l")}</> : null}
              {check?.previous ? (
                <>
                  <br />
                  {n(check.previous.meter)} {unit.usage_meter === "km" ? t("units.km") : t("units.meterH")} · {n(check.previous.litres)} {t("units.l")}
                </>
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="fuel-phone__pair">
          <label className="fuel-field">{t("fill.litres")}
            <input
              className={`fuel-phone__big-input${check?.block_code === "over_tank_capacity" ? " is-error" : ""}`}
              type="number"
              inputMode="decimal"
              min="0.1"
              step="0.1"
              value={litres}
              aria-invalid={check?.block_code === "over_tank_capacity"}
              onChange={(event) => setLitres(event.target.value)}
            />
          </label>
          <label className="fuel-field">{unit?.usage_meter === "km" ? t("fill.odometer") : t("fill.hourMeter")}
            <input
              className={`fuel-phone__big-input${meterFlag ? " is-warn" : ""}`}
              type="number"
              inputMode="decimal"
              min="0"
              step="0.1"
              value={meter}
              disabled={meterBroken}
              onChange={(event) => setMeter(event.target.value)}
            />
          </label>
        </div>

        <div className="fuel-stack" style={{ gap: 6 }}>
          <span className="fuel-phone__label" id="fuel-tank-label">{t("fill.tank")}</span>
          {tanks.length === 0 && !loadError ? <div className="fuel-alert is-orange"><span>{t("fill.noTanks")}</span></div> : null}
          <div className="fuel-choice" role="radiogroup" aria-labelledby="fuel-tank-label">
            {tanks.map((tank) => (
              <button
                key={tank.id}
                type="button"
                role="radio"
                aria-checked={String(tank.id) === tankId}
                onClick={() => setTankId(String(tank.id))}
              >
                {tank.code}
              </button>
            ))}
          </div>
        </div>

        {pinRequired ? (
          <label className="fuel-field">{t("fill.operatorPlaceholder")}
            <input className="fuel-input" required maxLength={120} value={operator} onChange={(event) => setOperator(event.target.value)} />
          </label>
        ) : null}

        {showBroken ? (
          <label className="fuel-check" style={{ padding: "0 12px", borderRadius: 12, background: "#ffffff", border: "1px solid #fdba74", color: "#7c2d12" }}>
            <input type="checkbox" checked={meterBroken} onChange={(event) => setMeterBroken(event.target.checked)} />
            {t("fill.meterBroken")}
          </label>
        ) : null}

        <FillCheckMessage check={check} checking={checking} error={error} equipment={unit} />
        {saveError ? <div role="alert" className="fuel-alert is-red"><span>{saveError}</span></div> : null}
        {!online ? <div role="status" className="fuel-alert is-orange"><span>{t("off.savedOffline")}{check?.offline ? ` ${t("off.offlineCheck")}` : ""}</span></div> : null}

        <button type="submit" className={`fuel-phone__save${warned && !blocked ? " is-warn" : ""}`} disabled={!canSave}>
          {saving
            ? t("common.saving")
            : blocked
              ? t("fill.blockedSave")
              : warned
                ? t("fill.warnSave")
                : t("fill.save")}
        </button>
      </form>
    </>
  );
}

export default PhoneNewFill;
