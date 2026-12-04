import { createElement, lazy } from "react";

import NewVersionNotice from "../components/NewVersionNotice";

import {
  createChunkReloadGuard,
  guardChunkImport,
} from "./chunkReload";

/*
 * React.lazy for the app's pages: if a page's built file is gone after a
 * deploy, the page reloads once, then shows NewVersionNotice.
 * See chunkReload.js.
 *
 * Only lazy pages use this. Background prefetches (the Fuel phone
 * screens) keep catching their own errors: a failed prefetch must not
 * reload a screen someone is typing in.
 */

function sessionStore() {
  try {
    return window.sessionStorage;
  } catch {
    return null; // storage switched off: the guard then never reloads
  }
}

const chunkGuard = createChunkReloadGuard({
  storage: sessionStore(),
  reload: () => window.location.reload(),
  isOnline: () => navigator.onLine !== false,
});

function ChunkLoadNotice() {
  return createElement(NewVersionNotice, {
    onReload: chunkGuard.reloadFromNotice,
  });
}

export default function lazyPage(load) {
  return lazy(
    guardChunkImport(load, {
      guard: chunkGuard,
      Notice: ChunkLoadNotice,
    })
  );
}
