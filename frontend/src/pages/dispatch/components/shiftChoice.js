import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { getNearbyShifts, getSettings, getShift } from "../../../api/dispatchApi";
import { hm, mdhm } from "../siteTime";

/*
 * The shift a page shows: the shift running now and the two before and
 * after it. The choice is kept in the address (?shift=), so a link opens
 * the same shift. 03 opens on the next shift (a supervisor plans ahead);
 * 04 and 05 open on the current one.
 */
export function useShiftChoice(prefer = "current") {
  const [params, setParams] = useSearchParams();
  const [state, setState] = useState({ shifts: [], zone: null, error: null, loaded: false });

  useEffect(() => {
    let alive = true;
    Promise.all([getNearbyShifts(), getSettings().catch(() => null)])
      .then(([shifts, settings]) => {
        if (alive) setState({ shifts, zone: settings?.timezone || null, error: null, loaded: true });
      })
      .catch((error) => {
        if (alive) setState({ shifts: [], zone: null, error, loaded: true });
      });
    return () => {
      alive = false;
    };
  }, []);

  const asked = Number(params.get("shift")) || null;

  // A shift opened by link that is not near today is added to the list.
  useEffect(() => {
    if (!state.loaded || !asked || state.shifts.some((s) => s.id === asked)) return undefined;
    let alive = true;
    getShift(asked)
      .then((extra) => {
        if (!alive) return;
        setState((previous) => ({
          ...previous,
          shifts: [...previous.shifts, extra].sort((a, b) => (a.starts_at < b.starts_at ? -1 : 1)),
        }));
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [state.loaded, state.shifts, asked]);

  const shift = useMemo(() => {
    const { shifts } = state;
    if (!shifts.length) return null;
    const chosen = shifts.find((s) => s.id === asked);
    if (chosen) return chosen;
    const current = shifts.findIndex((s) => s.is_current);
    if (prefer === "next" && current >= 0 && shifts[current + 1]) return shifts[current + 1];
    // 07 opens on the shift that ended last: the one to approve.
    if (prefer === "previous" && current > 0) return shifts[current - 1];
    return shifts[current >= 0 ? current : 0];
  }, [state, asked, prefer]);

  const choose = (id) => {
    const next = new URLSearchParams(params);
    next.set("shift", String(id));
    setParams(next, { replace: true });
  };

  return { ...state, shift, choose, params, setParams };
}

/* "Night shift · 11.10 20:00 – 08:00 · Crew B · now" */
export function shiftLabel(shift, zone, d, { markNow = true } = {}) {
  if (!shift) return "";
  const crew = shift.crew_name ? ` · ${shift.crew_name}` : "";
  const now = markNow && shift.is_current ? ` · ${d("shift.now")}` : "";
  const name = (d("common.lang") === "en" && shift.pattern_name_en) || shift.pattern_name || shift.pattern_code;
  return `${name} · ${mdhm(shift.starts_at, zone)} – ${hm(shift.ends_at, zone)}${crew}${now}`;
}
