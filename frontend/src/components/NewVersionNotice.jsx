import { useContext } from "react";

import { LanguageContext } from "../context/useLanguage";
import { useWebsiteLanguage } from "../website/i18n/useWebsiteCopy";

/*
 * Shown in place of a page whose built file could not be loaded, after
 * the one automatic reload did not help (see utils/chunkReload.js).
 *
 * The words live here rather than in the translation files: this shows
 * when part of the app failed to load, so it depends on as little as
 * possible. The offline words match the Fuel phone screens.
 */
const TEXT = {
  EN: {
    updateTitle: "A new version is available",
    updateBody: "Mine Manager AI has been updated. Reload the page to continue.",
    offlineTitle: "This page could not open offline",
    offlineBody: "Open this screen once with signal so it works offline.",
    reload: "Reload",
  },
  MN: {
    updateTitle: "Шинэ хувилбар гарлаа",
    updateBody: "Mine Manager AI шинэчлэгдсэн. Үргэлжлүүлэхийн тулд хуудсыг шинэчилнэ үү.",
    offlineTitle: "Энэ хуудас офлайн нээгдсэнгүй",
    offlineBody: "Офлайн ажиллуулахын тулд энэ дэлгэцийг нэг удаа сүлжээтэй үед нээнэ үү.",
    reload: "Шинэчлэх",
  },
};

export default function NewVersionNotice({ onReload }) {
  // Website pages keep their own language; the app has the person's.
  const websiteLanguage = useWebsiteLanguage();
  const appLanguage = useContext(LanguageContext);
  const mongolian = websiteLanguage
    ? websiteLanguage === "MN"
    : appLanguage
      ? appLanguage.isMongolian
      : document.documentElement.lang === "mn";
  const text = TEXT[mongolian ? "MN" : "EN"];
  const offline = navigator.onLine === false;

  return (
    <div
      role="alertdialog"
      aria-labelledby="new-version-title"
      aria-describedby="new-version-body"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 1400,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 16,
        background: "rgba(15, 23, 42, 0.35)",
      }}
    >
      <div
        style={{
          maxWidth: 360,
          padding: "20px 24px",
          borderRadius: 12,
          background: "#ffffff",
          boxShadow: "0 12px 32px rgba(15, 23, 42, 0.2)",
          textAlign: "center",
          fontFamily: "inherit",
        }}
      >
        <div
          id="new-version-title"
          style={{ fontSize: 17, fontWeight: 700, color: "#1e3a8a" }}
        >
          {offline ? text.offlineTitle : text.updateTitle}
        </div>

        <p
          id="new-version-body"
          style={{ margin: "8px 0 16px", fontSize: 14, color: "#334155" }}
        >
          {offline ? text.offlineBody : text.updateBody}
        </p>

        <button
          type="button"
          onClick={onReload}
          autoFocus
          style={{
            padding: "8px 20px",
            border: "none",
            borderRadius: 8,
            background: "#2563eb",
            color: "#ffffff",
            fontSize: 14,
            fontWeight: 700,
            cursor: "pointer",
          }}
        >
          {text.reload}
        </button>
      </div>
    </div>
  );
}
