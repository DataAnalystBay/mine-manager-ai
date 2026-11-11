import { FUEL_PHONE_HOME, isFuelAttendant } from "./fuelRoles";
import { DISPATCH_HOME, isDispatcher, isLoadChecker } from "./dispatchRoles";

/*
 * Where a user lands after signing in, for every module.
 * Field roles go straight to their module; everyone else to /app,
 * where the app home sends Fuel-only or Dispatch-only sites on.
 */
export const homePathForRole = (role) => {
  if (isFuelAttendant(role)) {
    return FUEL_PHONE_HOME;
  }
  // Load checkers get their phone screens in a later phase (D6).
  if (isDispatcher(role) || isLoadChecker(role)) {
    return DISPATCH_HOME;
  }
  return "/app";
};
