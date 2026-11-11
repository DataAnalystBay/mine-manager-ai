import useDispatchText from "../useDispatchText";
import { shiftLabel } from "./shiftChoice";

/* Shift picker for 03, 04 and 05 (state from useShiftChoice). */
export default function ShiftPicker({ choice, id = "dp-shift" }) {
  const { d } = useDispatchText();
  const { shifts, shift, zone, choose } = choice;
  if (!shifts.length) return null;
  return (
    <label className="dp-inline-field" htmlFor={id}>
      <span>{d("shift.label")}</span>
      <select id={id} className="dp-select dp-select--inline" value={shift?.id || ""} onChange={(event) => choose(Number(event.target.value))}>
        {shifts.map((s) => (
          <option key={s.id} value={s.id}>
            {shiftLabel(s, zone, d)}
          </option>
        ))}
      </select>
    </label>
  );
}
