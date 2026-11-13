import { Navigate } from "react-router-dom";

import { useDataAccess } from "./dataHelpers";

/*
 * /app/data: Superintendents land on My work (the reports they own);
 * Mine Managers and above on Data health (the whole site).
 */
function DataHome() {
  const { canUse, canManage } = useDataAccess();
  return <Navigate to={canUse && !canManage ? "/app/data/my-work" : "/app/data/health"} replace />;
}

export default DataHome;
