import InsightsIcon from "@mui/icons-material/Insights";
import LocalGasStationIcon from "@mui/icons-material/LocalGasStation";
import LocalShippingIcon from "@mui/icons-material/LocalShipping";
import AdminPanelSettingsIcon from "@mui/icons-material/AdminPanelSettings";
import StorageOutlinedIcon from "@mui/icons-material/StorageOutlined";

import { canUseData } from "../utils/dataRoles.js";

import { canUseFuel, isFuelAttendant } from "../utils/fuelRoles.js";

/*
 * The product areas of the app, in switcher order. A module's pages
 * live under its path prefix; everything else under /app is Core.
 * Shared by the sidebar, the module switcher and the app home.
 */

export const MODULE_AREAS = [
  { key: "core", labelKey: "fuel.module.core", path: "/app", prefix: "/app", icon: InsightsIcon },
  { key: "fuel", labelKey: "fuel.module.fuel", path: "/app/fuel", prefix: "/app/fuel", icon: LocalGasStationIcon },
  { key: "dispatch", labelKey: "dispatch.module.dispatch", path: "/app/dispatch", prefix: "/app/dispatch", icon: LocalShippingIcon },
  // Data Management is not licensed per site: the Essential tier comes
  // with every module, for Superintendents and above.
  { key: "data", labelKey: "data.module.data", path: "/app/data", prefix: "/app/data", icon: StorageOutlinedIcon, byRole: true },
];

/*
 * When a site has Core switched off, administrators still need the
 * platform pages (users, audit trail, settings). They appear as their
 * own area in the switcher.
 */
export const ADMIN_AREA = {
  key: "admin",
  labelKey: "dispatch.module.admin",
  path: "/app/users",
  prefix: "/app",
  icon: AdminPanelSettingsIcon,
};

const matches = (pathname, prefix) =>
  pathname === prefix || pathname.startsWith(`${prefix}/`);

/* "core", "fuel", "dispatch" or "data" for a pathname under /app. */
export function areaKeyForPath(pathname) {
  const module = MODULE_AREAS.find(
    (area) => area.key !== "core" && matches(pathname, area.prefix)
  );
  return module ? module.key : "core";
}

/*
 * Areas a user can switch between: licensed modules, plus Data
 * Management by role. Phone-only roles do not get the other module:
 * Load Checkers never see Fuel, Fuel Attendants never see Dispatch
 * (the API refuses both).
 */
export function availableAreas(modules, isAdministrator, role) {
  const areas = MODULE_AREAS.filter((area) => {
    if (area.byRole) return canUseData(role);
    return (
      modules[area.key] &&
      !(area.key === "fuel" && !canUseFuel(role)) &&
      !(area.key === "dispatch" && isFuelAttendant(role))
    );
  });
  if (!modules.core && isAdministrator) {
    areas.push(ADMIN_AREA);
  }
  return areas;
}

/* Home of the first licensed module, or null when none is licensed. */
export function firstModuleHome(modules) {
  const area = MODULE_AREAS.find((item) => item.key !== "core" && !item.byRole && modules[item.key]);
  return area ? area.path : null;
}
