import { useCallback } from "react";

import { useLanguage } from "../../context/LanguageContext";

/* Replace {name} placeholders. */
export function fmt(template, values = {}) {
  return String(template).replace(/\{(\w+)\}/g, (match, key) =>
    values[key] === undefined || values[key] === null ? match : String(values[key])
  );
}

/*
 * Dispatch strings: d("setup.title") reads dispatch.setup.title.
 * errorText(error) turns an API error into a translated sentence when
 * the backend sent a known rule code, else the server's own message.
 */
export default function useDispatchText() {
  const { t, language } = useLanguage();

  const d = useCallback(
    (key, values) => fmt(t(`dispatch.${key}`), values),
    [t]
  );

  const errorText = useCallback(
    (error) => {
      const code = error?.dispatchCode;
      if (code) {
        const key = `dispatch.errors.${code}`;
        const text = t(key);
        if (text !== key) {
          return text;
        }
      }
      if (error?.status === 403) {
        return t("dispatch.errors.forbidden");
      }
      return error?.userMessage || t("dispatch.errors.unknown");
    },
    [t]
  );

  const number = useCallback(
    (value, digits = 0) =>
      value === null || value === undefined
        ? "—"
        : Number(value).toLocaleString(language === "MN" ? "mn-MN" : "en-US", {
            maximumFractionDigits: digits,
            minimumFractionDigits: 0,
          }),
    [language]
  );

  return { d, errorText, number, language };
}
