import {
  createContext,
  useContext,
} from "react";

/*
 * The language context and its hook live apart from LanguageProvider so
 * that LanguageContext.jsx only exports a component (Fast Refresh keeps
 * working when either file changes).
 */
export const LanguageContext =
  createContext(null);


export function useLanguage() {
  const context =
    useContext(
      LanguageContext
    );

  if (!context) {
    throw new Error(
      "useLanguage must be used inside LanguageProvider"
    );
  }

  return context;
}
