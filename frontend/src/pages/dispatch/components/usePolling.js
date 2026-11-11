import { useCallback, useEffect, useRef, useState } from "react";

/*
 * Load data now and again every `intervalMs` while the browser tab is
 * visible (null = load once). Keeps the last data while a reload is in
 * flight and when one fails, so a short network drop does not blank
 * the page. `loader` must be stable (useCallback).
 */
export default function usePolling(loader, intervalMs = null) {
  const [state, setState] = useState({ data: null, error: null, loaded: false, at: null });
  const [tick, setTick] = useState(0);
  const busy = useRef(false);

  useEffect(() => {
    let alive = true;
    busy.current = true;
    loader()
      .then((data) => {
        if (alive) setState({ data, error: null, loaded: true, at: new Date() });
      })
      .catch((error) => {
        if (alive) setState((previous) => ({ ...previous, error, loaded: true }));
      })
      .finally(() => {
        busy.current = false;
      });
    return () => {
      alive = false;
    };
  }, [loader, tick]);

  useEffect(() => {
    if (!intervalMs) return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible" && !busy.current) setTick((n) => n + 1);
    }, intervalMs);
    return () => clearInterval(timer);
  }, [intervalMs]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { ...state, reload };
}
