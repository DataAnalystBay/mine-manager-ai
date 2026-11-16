import useAuth from "../../hooks/useAuth";
import { canManageData, canUseData } from "../../utils/dataRoles";

/* Non-component helpers shared by the Data Management pages. */

export function useDataAccess() {
  const { user } = useAuth();
  return { canUse: canUseData(user?.role), canManage: canManageData(user?.role) };
}

/* Board 04b: what is wrong with a file before it is sent (the server checks again). */
export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;

export function fileProblem(file) {
  if (!file) return null;
  const name = String(file.name || "").toLowerCase();
  if (!name.endsWith(".xlsx") && !name.endsWith(".csv")) return "file_type";
  if (file.size > MAX_UPLOAD_BYTES) return "file_too_large";
  return null;
}

/* "next day 10:00" / "day 5 of next month · 10:00" for a source. */
export function dueText(t, source) {
  if (source.expected === "daily") return t("sources.dueDaily", { time: source.due_time });
  if (source.expected === "monthly") return t("sources.dueMonthly", { day: source.due_day, time: source.due_time });
  return "—";
}

const EN_MONTHS =["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/* "2026-11" -> "2026 оны 11-р сар" / "November 2026". */
export function monthLabel(month, isMongolian) {
  const [year, number] = String(month || "").split("-");
  if (!year || !number) return month || "";
  return isMongolian ? `${year} оны ${Number(number)}-р сар` : `${EN_MONTHS[Number(number) - 1]} ${year}`;
}
