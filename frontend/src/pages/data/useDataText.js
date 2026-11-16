import { useCallback } from "react";

import { useLanguage } from "../../context/LanguageContext";
import { fmt } from "../../i18n/dataTranslations";
import useFuelText from "../fuel/useFuelText";

/*
 * Text helpers for the Data Management pages: t("imports.title"),
 * raw(...) for lists, and the shared number / date formats.
 */
export default function useDataText() {
  const { t: base, isMongolian } = useLanguage();
  const { n, day, date, dateTime, localInput } = useFuelText();

  const t = useCallback((key, values) => fmt(base(`data.${key}`), values), [base]);
  const raw = useCallback((key) => base(`data.${key}`), [base]);

  const has = useCallback((key) => base(`data.${key}`) !== `data.${key}`, [base]);

  const errorText = useCallback(
    (error) => {
      const code = error?.dataCode;
      if (code && has(`errors.${code}`)) {
        const days = (error?.dataDetail?.days || []).map((d) => day(d)).join(", ");
        return t(`errors.${code}`, { days });
      }
      return error?.userMessage || t("errors.generic");
    },
    [day, has, t]
  );

  // Keys such as "core.production" contain dots, so look them up in their table.
  const lookup = useCallback((table, key) => {
    const values = base(`data.${table}`);
    return values && typeof values === "object" && values[key] ? values[key] : key;
  }, [base]);
  const datasetName = useCallback((key) => lookup("datasets", key), [lookup]);
  const sourceName = useCallback((key) => lookup("sources.names", key), [lookup]);
  // A day from another year shows its year too ("1 Dec 2025").
  const dayFull = useCallback((value) => {
    if (!value) return "—";
    const year = String(value).slice(0, 4);
    return year === localInput().slice(0, 4) ? day(value) : isMongolian ? `${year}.${day(value)}` : `${day(value)} ${year}`;
  }, [day, isMongolian, localInput]);
  const fieldName = useCallback((key) => (key && has(`fields.${key}`) ? t(`fields.${key}`) : key || "—"), [has, t]);

  return { t, raw, has, n, day, date, dateTime, localInput, isMongolian, errorText, datasetName, sourceName, fieldName, dayFull };
}
