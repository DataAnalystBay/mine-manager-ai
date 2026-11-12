import { useState } from "react";
import { Box, Menu, MenuItem, Typography } from "@mui/material";
import { useLocation, useNavigate } from "react-router-dom";

import UnfoldMoreIcon from "@mui/icons-material/UnfoldMore";
import CheckIcon from "@mui/icons-material/Check";

import { useLanguage } from "../context/LanguageContext";
import useAuth from "../hooks/useAuth";
import { fmt } from "../i18n/fuelTranslations";
import useModules from "../hooks/useModules";
import { ADMIN_AREA, areaKeyForPath, availableAreas } from "./moduleAreas";

/*
 * Target Design: shared sidebar with a module switcher.
 * Lists only the modules the site has licensed; shown when there is
 * more than one place to go.
 */

function ModuleSwitcher({ onNavigate }) {
  const { t } = useLanguage();
  const { user } = useAuth();
  const { modules } = useModules();
  const location = useLocation();
  const navigate = useNavigate();
  const [anchor, setAnchor] = useState(null);

  const isAdministrator = user?.role === "Administrator";
  const available = availableAreas(modules, isAdministrator, user?.role);
  if (available.length < 2) {
    return null;
  }

  const areaKey = areaKeyForPath(location.pathname);
  const current =
    available.find((area) => area.key === areaKey) ||
    (areaKey === "core" && !modules.core ? ADMIN_AREA : available[0]);
  const CurrentIcon = current.icon;
  const currentLabel = t(current.labelKey);

  const choose = (area) => {
    setAnchor(null);
    if (area.key !== current.key) {
      navigate(area.path);
      onNavigate?.();
    }
  };

  return (
    <>
      <Box
        component="button"
        type="button"
        aria-haspopup="menu"
        aria-expanded={Boolean(anchor)}
        aria-label={fmt(t("fuel.module.switch"), { name: currentLabel })}
        onClick={(event) => setAnchor(event.currentTarget)}
        sx={{
          display: "flex",
          alignItems: "center",
          gap: 1.25,
          width: "100%",
          minHeight: 52,
          mb: 2,
          px: 1.5,
          py: 1,
          borderRadius: "14px",
          border: "1px solid #3f3a36",
          bgcolor: "#26221f",
          color: "#F8FAFC",
          fontFamily: "inherit",
          textAlign: "left",
          cursor: "pointer",
          "&:hover": { bgcolor: "#2f2a26" },
          "&:focus-visible": { outline: "2px solid #F97316", outlineOffset: 2 },
        }}
      >
        <Box
          component="span"
          sx={{
            width: 32,
            height: 32,
            borderRadius: "10px",
            bgcolor: "#F97316",
            color: "#1B1917",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <CurrentIcon sx={{ fontSize: 19 }} aria-hidden="true" />
        </Box>
        <Box component="span" sx={{ flex: 1, minWidth: 0 }}>
          <Typography component="span" sx={{ display: "block", fontSize: 11, fontWeight: 800, letterSpacing: "0.08em", color: "#94A3B8" }}>
            {t("fuel.module.label")}
          </Typography>
          <Typography component="span" sx={{ display: "block", fontSize: 14, fontWeight: 800, lineHeight: 1.25, overflowWrap: "anywhere" }}>
            {currentLabel}
          </Typography>
        </Box>
        <UnfoldMoreIcon sx={{ fontSize: 18, color: "#CBD5E1" }} aria-hidden="true" />
      </Box>

      <Menu
        anchorEl={anchor}
        open={Boolean(anchor)}
        onClose={() => setAnchor(null)}
        slotProps={{ paper: { sx: { minWidth: 230, borderRadius: "12px" } } }}
      >
        {available.map((area) => {
          const Icon = area.icon;
          const selected = area.key === current.key;
          return (
            <MenuItem
              key={area.key}
              selected={selected}
              onClick={() => choose(area)}
              sx={{ gap: 1.25, minHeight: 44, fontWeight: 700 }}
            >
              <Icon sx={{ fontSize: 20, color: "#475569" }} aria-hidden="true" />
              <Box component="span" sx={{ flex: 1 }}>{t(area.labelKey)}</Box>
              {selected ? <CheckIcon sx={{ fontSize: 18, color: "#1d4ed8" }} aria-hidden="true" /> : null}
            </MenuItem>
          );
        })}
      </Menu>
    </>
  );
}

export default ModuleSwitcher;
