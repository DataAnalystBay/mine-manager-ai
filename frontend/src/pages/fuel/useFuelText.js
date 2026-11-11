import { useCallback, useMemo } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { fmt } from "../../i18n/fuelTranslations";

/*
 * Text and number helpers for the Fuel pages.
 * Phase 1 shows times in the default site zone (Ulaanbaatar),
 * the same zone the backend uses for "today" and day filters.
 */

export const SITE_TIMEZONE = "Asia/Ulaanbaatar";

const numberFormats = {};

function numberFormat(digits) {
  if (!numberFormats[digits]) {
    numberFormats[digits] = new Intl.NumberFormat("en-US", {
      minimumFractionDigits: 0,
      maximumFractionDigits: digits,
    });
  }
  return numberFormats[digits];
}

function parts(value) {
  const date = value instanceof Date ? value : new Date(value);
  const map = {};
  for (const part of new Intl.DateTimeFormat("en-GB", {
    timeZone: SITE_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(date)) {
    map[part.type] = part.value;
  }
  return map;
}

const EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export default function useFuelText() {
  const { t, language, isMongolian } = useLanguage();

  const ft = useCallback(
    (key, values) => fmt(t(`fuel.${key}`), values),
    [t]
  );

  // Raw value (lists such as step names or check lists).
  const raw = useCallback((key) => t(`fuel.${key}`), [t]);

  const helpers = useMemo(() => {
    const n = (value, digits = 1) =>
      value === null || value === undefined || Number.isNaN(Number(value))
        ? "—"
        : numberFormat(digits).format(Number(value));

    const date = (value) => {
      if (!value) return "—";
      const p = parts(value);
      return isMongolian ? `${p.month}.${p.day}` : `${Number(p.day)} ${EN_MONTHS[Number(p.month) - 1]}`;
    };

    const time = (value) => {
      if (!value) return "—";
      const p = parts(value);
      return `${p.hour === "24" ? "00" : p.hour}:${p.minute}`;
    };

    const dateTime = (value) => (value ? `${date(value)} · ${time(value)}` : "—");

    // "YYYY-MM-DDTHH:mm" in site time, for <input type="datetime-local">.
    const localInput = (value = new Date()) => {
      const p = parts(value);
      return `${p.year}-${p.month}-${p.day}T${p.hour === "24" ? "00" : p.hour}:${p.minute}`;
    };

    // Plain day (YYYY-MM-DD) from the API.
    const day = (value) => {
      if (!value) return "—";
      const [, month, dayPart] = String(value).split("-");
      return isMongolian ? `${month}.${dayPart}` : `${Number(dayPart)} ${EN_MONTHS[Number(month) - 1]}`;
    };

    return { n, date, time, dateTime, localInput, day };
  }, [isMongolian]);

  const errorText = useCallback(
    (error) => {
      const code = error?.fuelCode;
      if (code) {
        const translated = t(`fuel.errors.${code}`);
        if (translated !== `fuel.errors.${code}`) {
          return translated;
        }
      }
      if (error?.response?.status === 403 && /not enabled/i.test(error?.userMessage || "")) {
        return t("fuel.errors.notLicensed");
      }
      return error?.userMessage || t("fuel.errors.generic");
    },
    [t]
  );

  const rateUnit = useCallback(
    (unit) => (unit === "l_per_100km" ? ft("units.l100") : ft("units.lph")),
    [ft]
  );

  return { t: ft, raw, language, isMongolian, errorText, rateUnit, ...helpers };
}
