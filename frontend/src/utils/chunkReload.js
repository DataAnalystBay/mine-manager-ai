/*
 * Recovery when a page's built file is gone after a deploy.
 *
 * Every build gives its files new names, and the host keeps only the
 * newest build. A tab opened before a deploy still asks for the old
 * names, so opening a page there fails and used to leave a blank screen.
 *
 * The first failure reloads the page once: the new index.html names the
 * new files. If the page load that this reload started fails as well, the
 * page shows a "new version" notice instead, so it can never reload in a
 * loop. A sessionStorage flag carries "this load was our reload" across
 * the reload; it is read and cleared as soon as the app starts.
 *
 * This file has no React in it so the Node tests can load it.
 */

export const CHUNK_RELOAD_KEY = "mma_chunk_reload";

const CHUNK_ERROR_PATTERNS = [
  /Failed to fetch dynamically imported module/i, // Chrome, Edge
  /error loading dynamically imported module/i, // Firefox
  /Importing a module script failed/i, // Safari
  /Expected a JavaScript.*module script/i, // host answered with index.html
  /Unable to preload CSS/i, // Vite's CSS preload
  /Loading (CSS )?chunk .* failed/i,
];

export function isChunkLoadError(error) {
  if (!error) return false;

  const message =
    typeof error === "string"
      ? error
      : `${error.name || ""} ${error.message || ""}`;

  return CHUNK_ERROR_PATTERNS.some((pattern) => pattern.test(message));
}

/*
 * storage: sessionStorage (or a stand-in in tests)
 * reload: location.reload
 * isOnline: with no signal a reload cannot fetch anything new, so the
 *   notice shows straight away (the Fuel phone screens work offline)
 */
export function createChunkReloadGuard({
  storage,
  reload,
  isOnline = () => true,
}) {
  let storageWorks = true;
  let startedByReload = false;

  try {
    startedByReload = storage.getItem(CHUNK_RELOAD_KEY) !== null;
    storage.removeItem(CHUNK_RELOAD_KEY);
  } catch {
    // Without storage the guard cannot tell a reload apart: never reload.
    storageWorks = false;
  }

  let reloading = false;

  function reloadMarked() {
    try {
      storage.setItem(CHUNK_RELOAD_KEY, String(Date.now()));
    } catch {
      return false;
    }

    reloading = true;
    reload();
    return true;
  }

  return {
    // Was this page load started by the guard's own reload?
    get startedByReload() {
      return startedByReload;
    },

    /*
     * Returns "reload" when the page is reloading (keep showing the
     * loader) or "notice" when the page should show the notice.
     */
    handle() {
      if (reloading) return "reload";

      if (startedByReload || !storageWorks || !isOnline()) {
        return "notice";
      }

      return reloadMarked() ? "reload" : "notice";
    },

    /*
     * The notice's button. The load it starts counts as a guard reload,
     * so if the file is still missing the notice shows again at once
     * instead of reloading a second time.
     */
    reloadFromNotice() {
      if (!reloadMarked()) reload();
    },
  };
}

/*
 * Wraps a page's import() for React.lazy. A missing-file error either
 * reloads the page (the import never settles, so the loader stays up
 * until the new page arrives) or resolves to the notice component.
 * Any other error is passed on unchanged.
 */
export function guardChunkImport(load, { guard, Notice }) {
  return () =>
    load().catch((error) => {
      if (!isChunkLoadError(error)) throw error;

      if (guard.handle(error) === "reload") {
        return new Promise(() => {});
      }

      return { default: Notice };
    });
}
