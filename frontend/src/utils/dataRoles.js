/* Data Management role helpers (same tiers as the backend). */

import { canCorrectFuel, isFuelManager } from "./fuelRoles.js";

// Superintendent and above: see Data Management, import and publish.
export const canUseData = (role) => canCorrectFuel(role);

// Mine Manager and above: undo imports, set source owners.
export const canManageData = (role) => isFuelManager(role);
