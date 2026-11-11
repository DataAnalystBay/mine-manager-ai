import { useEffect, useState } from "react";
import { getModules } from "../api/modulesApi";

/*
 * Modules licensed to the signed-in user's site.
 * Core is on unless the site has switched it off (a Fuel-only or
 * Dispatch-only customer); Fuel and Dispatch only when bought.
 * One request per page load, shared by every caller.
 */

const DEFAULT_MODULES = { core: true, fuel: false, dispatch: false };

let cached = null;
let pending = null;

function loadModules() {
  if (cached) {
    return Promise.resolve(cached);
  }
  if (!pending) {
    pending = getModules()
      .then((modules) => {
        cached = { ...DEFAULT_MODULES, ...modules };
        return cached;
      })
      .catch(() => DEFAULT_MODULES)
      .finally(() => {
        pending = null;
      });
  }
  return pending;
}

export function resetModulesCache() {
  cached = null;
}

export default function useModules() {
  const [modules, setModules] = useState(cached || DEFAULT_MODULES);
  const [loading, setLoading] = useState(!cached);

  useEffect(() => {
    let active = true;
    loadModules().then((result) => {
      if (active) {
        setModules(result);
        setLoading(false);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  return { modules, loading };
}
