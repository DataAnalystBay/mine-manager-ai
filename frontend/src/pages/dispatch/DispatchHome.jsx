import { Box, Typography } from "@mui/material";

import { useLanguage } from "../../context/LanguageContext";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { isLoadChecker } from "../../utils/dispatchRoles";

/*
 * Mine Dispatch home (Phase D0 placeholder).
 * The licensed area exists so the module switcher, the sidebar and
 * role landing work end to end; the Target Design pages arrive from
 * D1b onwards (docs/dispatch/DISPATCH_TECH_PLAN_V1.md, section 9).
 */
function DispatchHome() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const { modules, loading } = useModules();

  if (loading) {
    return null;
  }

  return (
    <Box component="main" sx={{ p: { xs: 2, md: 4 }, maxWidth: 960 }}>
      <Box
        sx={{
          p: { xs: 2.5, md: 3.5 },
          borderRadius: "8px",
          border: "1px solid #e1e5ec",
          bgcolor: "#ffffff",
          display: "flex",
          flexDirection: "column",
          gap: 1.5,
        }}
      >
        <Typography sx={{ fontSize: 12, fontWeight: 600, letterSpacing: "0.06em", color: "#616161" }}>
          {t("dispatch.home.eyebrow")}
        </Typography>
        <Typography component="h1" sx={{ m: 0, fontSize: 28, fontWeight: 600, color: "#242424" }}>
          {t("dispatch.home.title")}
        </Typography>
        <Typography sx={{ fontSize: 14, lineHeight: 1.6, color: "#424242" }}>
          {t("dispatch.home.lead")}
        </Typography>
        <Box
          role="status"
          sx={{
            p: 1.5,
            borderRadius: "6px",
            border: "1px solid",
            borderColor: modules.dispatch ? "#bfdbfe" : "#fdba74",
            bgcolor: modules.dispatch ? "#eff6ff" : "#fff7ed",
            color: modules.dispatch ? "#1e3a8a" : "#7c2d12",
            fontSize: 14,
            lineHeight: 1.5,
          }}
        >
          {modules.dispatch ? t("dispatch.home.building") : t("dispatch.home.notLicensed")}
        </Box>
        {modules.dispatch && isLoadChecker(user?.role) ? (
          <Typography sx={{ fontSize: 14, lineHeight: 1.6, color: "#424242" }}>
            {t("dispatch.home.phoneLater")}
          </Typography>
        ) : null}
      </Box>
    </Box>
  );
}

export default DispatchHome;
