import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  getExecutiveActionAnalytics,
} from "../api/executiveActionsApi";

function getErrorMessage(error) {
  return (
    error?.userMessage ||
    error?.response?.data?.detail ||
    error?.message ||
    "Unable to load executive action analytics."
  );
}

export default function useExecutiveActionAnalytics(
  options = {}
) {
  const {
    autoLoad = true,
  } = options;

  const [analytics, setAnalytics] =
    useState(null);

  const [loading, setLoading] =
    useState(autoLoad);

  const [error, setError] =
    useState("");

  // Fetch only: state changes happen after the response, so the automatic
  // first load can run from an effect.
  const fetchAnalytics = useCallback(
    () =>
      getExecutiveActionAnalytics()
        .then((data) => {
          setError("");
          setAnalytics(data);

          return data;
        })
        .catch((requestError) => {
          console.error(
            "Failed to load executive action analytics:",
            requestError
          );

          const message =
            getErrorMessage(requestError);

          setError(message);
          setAnalytics(null);

          throw requestError;
        })
        .finally(() => {
          setLoading(false);
        }),
    []
  );

  // For callers: shows loading, then fetches.
  const loadAnalytics = useCallback(
    () => {
      setLoading(true);
      setError("");

      return fetchAnalytics();
    },
    [fetchAnalytics]
  );

  const refreshAnalytics = useCallback(
    async () => {
      return loadAnalytics();
    },
    [loadAnalytics]
  );

  const clearError = useCallback(() => {
    setError("");
  }, []);

  useEffect(() => {
    // Without autoLoad, loading starts false and stays so until a caller loads.
    if (!autoLoad) {
      return;
    }

    fetchAnalytics().catch(() => {
      // Error state is already handled inside
      // fetchAnalytics.
    });
  }, [autoLoad, fetchAnalytics]);

  return {
    analytics,
    loading,
    error,
    loadAnalytics,
    refreshAnalytics,
    clearError,
    setAnalytics,
  };
}