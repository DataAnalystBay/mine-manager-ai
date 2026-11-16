import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  getExecutiveActions,
  updateExecutiveActionStatus,
} from "../api/executiveActionsApi";

const NO_ACTIONS = [];

function normalizeStatus(status) {
  return String(status || "")
    .trim()
    .toLowerCase()
    .replaceAll("-", "_")
    .replaceAll(" ", "_");
}

function getActionId(action) {
  return action?.id ?? action?.action_id ?? null;
}

function getErrorMessage(error, fallbackMessage) {
  return (
    error?.userMessage ||
    error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    fallbackMessage
  );
}

function actionList(response) {
  if (Array.isArray(response)) return response;
  if (Array.isArray(response?.items)) return response.items;
  if (Array.isArray(response?.actions)) return response.actions;
  return NO_ACTIONS;
}

export default function useKpiExecutiveActions(kpiKey) {
  // What was loaded, and for which KPI: anything else is still loading.
  const [loaded, setLoaded] = useState({ key: null, actions: NO_ACTIONS, error: "" });
  const [refreshing, setRefreshing] = useState(false);
  const [updatingStatusId, setUpdatingStatusId] = useState(null);

  const current = Boolean(kpiKey) && loaded.key === kpiKey;
  const actions = useMemo(() => (current ? loaded.actions : NO_ACTIONS), [current, loaded]);
  const error = current ? loaded.error : "";
  const loading = Boolean(kpiKey) && (!current || refreshing);

  // Fetch only: state changes happen after the response, so the first load
  // can run from an effect.
  const fetchActions = useCallback(() => {
    if (!kpiKey) return Promise.resolve();
    const key = kpiKey;

    return getExecutiveActions({
      kpi_key: key,
      skip: 0,
      limit: 100,
    })
      .then((response) => {
        setLoaded({ key, actions: actionList(response), error: "" });
      })
      .catch((requestError) => {
        setLoaded({
          key,
          actions: NO_ACTIONS,
          error: getErrorMessage(requestError, "Failed to load related executive actions."),
        });
      })
      .finally(() => {
        setRefreshing(false);
      });
  }, [kpiKey]);

  useEffect(() => {
    fetchActions();
  }, [fetchActions]);

  const refresh = useCallback(() => {
    setRefreshing(true);
    return fetchActions();
  }, [fetchActions]);

  const updateStatus = useCallback(async (actionOrId, nextStatus) => {
    const actionId =
      typeof actionOrId === "object"
        ? getActionId(actionOrId)
        : actionOrId;

    if (!actionId) throw new Error("Executive action ID is required.");

    setUpdatingStatusId(actionId);
    try {
      const updatedAction = await updateExecutiveActionStatus(
        actionId,
        nextStatus
      );

      setLoaded((state) => ({
        ...state,
        actions: state.actions.map((action) =>
          getActionId(action) === actionId ? updatedAction : action
        ),
      }));

      return updatedAction;
    } finally {
      setUpdatingStatusId(null);
    }
  }, []);

  const summary = useMemo(() => {
    const counts = {
      open: 0,
      inProgress: 0,
      completed: 0,
      blocked: 0,
    };

    actions.forEach((action) => {
      const status = normalizeStatus(action?.status);

      if (status === "in_progress") counts.inProgress++;
      else if (status === "completed") counts.completed++;
      else if (status === "blocked") counts.blocked++;
      else counts.open++;
    });

    const total = actions.length;

    return {
      total,
      open: counts.open,
      inProgress: counts.inProgress,
      completed: counts.completed,
      blocked: counts.blocked,
      completionRate:
        total > 0
          ? Math.round((counts.completed / total) * 100)
          : 0,
    };
  }, [actions]);

  return {
    actions,
    summary,
    loading,
    error,
    updatingStatusId,
    refresh,
    updateStatus,
  };
}
