import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  useConfig,
} from "./ConfigContext";

import {
  translations,
} from "../i18n/translations";

import {
  LanguageContext,
} from "./useLanguage";

const STORAGE_KEY =
  "mma_language";


function normalizeLanguage(
  value
) {
  const normalized =
    String(value || "")
      .trim()
      .toLowerCase();

  if (
    normalized === "mn" ||
    normalized === "mongolian" ||
    normalized === "\u043c\u043e\u043d\u0433\u043e\u043b"
  ) {
    return "MN";
  }

  return "EN";
}


function getTranslation(
  dictionary,
  key
) {
  return key
    .split(".")
    .reduce(
      (
        current,
        part
      ) => {
        if (
          current &&
          Object.prototype.hasOwnProperty.call(
            current,
            part
          )
        ) {
          return current[
            part
          ];
        }

        return undefined;
      },
      dictionary
    );
}


export function LanguageProvider({
  children,
}) {
  const {
    company,
    loading: configLoading,
  } = useConfig();

  /* ============================================================
     The person's own choice wins; until they make one, the
     company's configured language applies, then English.
     ============================================================ */

  const [
    chosenLanguage,
    setChosenLanguage,
  ] = useState(() => {
    const saved =
      localStorage.getItem(
        STORAGE_KEY
      );

    return saved
      ? normalizeLanguage(saved)
      : null;
  });

  const companyLanguage =
    !configLoading &&
    company?.language
      ? normalizeLanguage(
          company.language
        )
      : null;

  const language =
    chosenLanguage ||
    companyLanguage ||
    "EN";


  /* ============================================================
     Update document locale
     ============================================================ */

  useEffect(() => {
    document.documentElement.lang =
      language === "MN"
        ? "mn"
        : "en";
  }, [
    language,
  ]);


  /* ============================================================
     Public language controls
     ============================================================ */

  // Only an explicit choice is saved, so the company language keeps
  // applying until someone picks one.
  const setLanguage = useCallback(
    (value) => {
      const next =
        normalizeLanguage(value);

      localStorage.setItem(
        STORAGE_KEY,
        next
      );
      setChosenLanguage(next);
    },
    []
  );


  const toggleLanguage =
    useCallback(() => {
      setLanguage(
        language === "EN"
          ? "MN"
          : "EN"
      );
    }, [language, setLanguage]);


  /* ============================================================
     Translation function
     ============================================================ */

  const t = useCallback((
    key
  ) => {
    const selected =
      getTranslation(
        translations[
          language
        ],
        key
      );

    if (
      selected !==
      undefined
    ) {
      return selected;
    }

    const english =
      getTranslation(
        translations.EN,
        key
      );

    if (
      english !==
      undefined
    ) {
      return english;
    }

    return key;
  }, [language]);


  const value =
    useMemo(
      () => ({
        language,
        setLanguage,
        toggleLanguage,
        t,
        isMongolian:
          language === "MN",
      }),
      [
        language,
        setLanguage,
        toggleLanguage,
        t,
      ]
    );


  return (
    <LanguageContext.Provider
      value={value}
    >
      {children}
    </LanguageContext.Provider>
  );
}
