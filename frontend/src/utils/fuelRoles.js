/* Fuel Management role helpers. */

export const FUEL_ATTENDANT_ROLE = "Fuel Attendant";

export const FUEL_PHONE_HOME = "/app/fuel/phone/new";

const normalize = (role) =>
  String(role || "")
    .trim()
    .toLowerCase()
    .replaceAll("_", " ")
    .replaceAll("-", " ");

export const isFuelAttendant = (role) =>
  normalize(role) === "fuel attendant";

// Every role uses Fuel except Load Checkers, a phone-only Dispatch role
// (the API refuses them too: require_fuel_reader).
export const canUseFuel = (role) =>
  normalize(role) !== "load checker";

// Superintendent and above may correct fuel records (reason required).
export const canCorrectFuel = (role) =>
  ["superintendent", "mine manager", "general manager", "administrator"].includes(
    normalize(role)
  );

export const canRecordFuel = (role) =>
  isFuelAttendant(role) || canCorrectFuel(role);

export const isAdministratorRole = (role) =>
  normalize(role) === "administrator";

// Mine Manager and above: verify savings, email reports, restricted cases.
export const isFuelManager = (role) =>
  ["mine manager", "general manager", "administrator"].includes(normalize(role));

export const homePathForRole = (role) =>
  isFuelAttendant(role) ? FUEL_PHONE_HOME : "/app";
