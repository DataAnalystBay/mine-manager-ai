import { useSyncExternalStore } from "react";

/*
 * Light / dark theme for Mine Dispatch pages only (decision T12).
 * Core and Fuel keep their look. The choice is a per-viewer
 * convenience kept in localStorage; when storage is unavailable the
 * pages simply start light.
 */

const STORAGE_KEY = "dispatch.theme";
const THEMES = ["light", "dark"];

function readStored() {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return THEMES.includes(value) ? value : "light";
  } catch {
    return "light";
  }
}

let current = typeof window === "undefined" ? "light" : readStored();
const listeners = new Set();

export function getDispatchTheme() {
  return current;
}

export function setDispatchTheme(value) {
  const next = THEMES.includes(value) ? value : "light";
  if (next === current) {
    return;
  }
  current = next;
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Private mode or blocked storage: keep the choice for this visit.
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useDispatchTheme() {
  const theme = useSyncExternalStore(subscribe, getDispatchTheme, () => "light");
  return [theme, setDispatchTheme];
}
