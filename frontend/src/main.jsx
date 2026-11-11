import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "./index.css";

import App from "./App.jsx";

import {
  AuthProvider,
} from "./context/AuthContext";

import {
  ConfigProvider,
} from "./context/ConfigContext";

import {
  LanguageProvider,
} from "./context/LanguageContext";


// Offline app shell for the Fuel phone screens (production builds only;
// the dev server reloads modules itself).
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/fuel-sw.js").catch(() => undefined);
    // Files loaded before the worker took over would otherwise not be stored.
    navigator.serviceWorker.ready.then((registration) => {
      registration.active?.postMessage({
        type: "cache-assets",
        urls: performance.getEntriesByType("resource").map((entry) => entry.name),
      });
    });
  });
}


createRoot(
  document.getElementById("root")
).render(
  <StrictMode>
    <AuthProvider>
      <ConfigProvider>
        <LanguageProvider>
          <App />
        </LanguageProvider>
      </ConfigProvider>
    </AuthProvider>
  </StrictMode>
);