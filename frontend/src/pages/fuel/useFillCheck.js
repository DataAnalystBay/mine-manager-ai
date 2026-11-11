import { useEffect, useMemo, useState } from "react";
import { checkFill } from "../../api/fuelApi";

/*
 * Live fill check for M1/M2 and the desktop New fill dialog.
 * Runs the server rules as the attendant types (debounced) so a
 * mistake is caught before saving, not after.
 */

export function buildFillPayload({ equipment, tankId, litres, meter, meterBroken, occurredAt }) {
  const meterValue = meter === "" || meter === null || meter === undefined ? null : Number(meter);
  const payload = {
    equipment_id: equipment.id,
    tank_id: Number(tankId),
    litres: Number(litres),
    meter_broken: Boolean(meterBroken),
  };
  if (equipment.usage_meter === "km") {
    payload.odometer = meterValue;
  } else {
    payload.hour_meter = meterValue;
  }
  if (occurredAt) {
    payload.occurred_at = occurredAt;
  }
  return payload;
}

export default function useFillCheck({ equipment, tankId, litres, meter, meterBroken, occurredAt, enabled = true }) {
  // Offline (enabled = false) the phone runs its own checks instead.
  const ready = Boolean(enabled && equipment && tankId && litres !== "" && Number(litres) > 0);

  // The result is stored with the inputs it belongs to, so a stale
  // answer is never shown for newer inputs.
  const key = useMemo(
    () =>
      ready
        ? JSON.stringify(buildFillPayload({ equipment, tankId, litres, meter, meterBroken, occurredAt }))
        : null,
    [ready, equipment, tankId, litres, meter, meterBroken, occurredAt]
  );

  const [result, setResult] = useState({ key: null, check: null, error: null });

  useEffect(() => {
    if (!key) return undefined;

    let active = true;
    const timer = setTimeout(() => {
      checkFill(JSON.parse(key))
        .then((check) => {
          if (active) setResult({ key, check, error: null });
        })
        .catch((error) => {
          if (active) setResult({ key, check: null, error });
        });
    }, 350);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [key]);

  const current = key !== null && result.key === key;

  return {
    check: current ? result.check : null,
    error: current ? result.error : null,
    checking: key !== null && !current,
  };
}
