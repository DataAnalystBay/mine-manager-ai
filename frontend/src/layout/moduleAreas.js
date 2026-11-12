import InsightsIcon from "@mui/icons-material/Insights";
import LocalGasStationIcon from "@mui/icons-material/LocalGasStation";
import LocalShippingIcon from "@mui/icons-material/LocalShipping";
import AdminPanelSettingsIcon from "@mui/icons-material/AdminPanelSettings";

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

/* "core", "fuel" or "dispatch" for a pathname under /app. */
export function areaKeyForPath(pathname) {
  const module = MODULE_AREAS.find(
    (area) => area.key !== "core" && matches(pathname, area.prefix)
  );
  return module ? module.key : "core";
}

/*
 * Licensed areas a user can switch between. Phone-only roles do not
 * get the other module: Load Checkers never see Fuel, Fuel Attendants
 * never see Dispatch (the API refuses both).
 */
export function availableAreas(modules, isAdministrator, role) {
  const areas = MODULE_AREAS.filter(
    (area) =>
      modules[area.key] &&
      !(area.key === "fuel" && !canUseFuel(role)) &&
      !(area.key === "dispatch" && isFuelAttendant(role))
  );
  if (!modules.core && isAdministrator) {
    areas.push(ADMIN_AREA);
  }
  return areas;
}

/* Home of the first licensed module, or null when none is licensed. */
export function firstModuleHome(modules) {
  const area = MODULE_AREAS.find((item) => item.key !== "core" && modules[item.key]);
  return area ? area.path : null;
}
