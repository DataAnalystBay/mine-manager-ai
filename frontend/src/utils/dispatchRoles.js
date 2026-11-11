/* Mine Dispatch role helpers (tech plan decision T3). */

export const DISPATCHER_ROLE = "Dispatcher";
export const LOAD_CHECKER_ROLE = "Load Checker";

export const DISPATCH_HOME = "/app/dispatch";

const normalize = (role) =>
  String(role || "")
    .trim()
    .toLowerCase()
    .replaceAll("_", " ")
    .replaceAll("-", " ");

export const isDispatcher = (role) => normalize(role) === "dispatcher";

export const isLoadChecker = (role) => normalize(role) === "load checker";

// Superintendent (shift supervisor) and above publish plans and
// approve shift reports.
export const canApproveDispatch = (role) =>
  ["superintendent", "mine manager", "general manager", "administrator"].includes(
    normalize(role)
  );

// Dispatcher and above add radio trips and delays, correct them and
// move trucks (the API checks the same roles).
export const canDispatch = (role) => isDispatcher(role) || canApproveDispatch(role);
