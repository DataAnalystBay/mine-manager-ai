import { useState } from "react";
import { Box, Menu, MenuItem, Typography } from "@mui/material";
import { useLocation, useNavigate } from "react-router-dom";

import LocalGasStationIcon from "@mui/icons-material/LocalGasStation";
import InsightsIcon from "@mui/icons-material/Insights";
import UnfoldMoreIcon from "@mui/icons-material/UnfoldMore";
import CheckIcon from "@mui/icons-material/Check";

import { useLanguage } from "../context/LanguageContext";
import { fmt } from "../i18n/fuelTranslations";
import useModules from "../hooks/useModules";

/*
 * Target Design: shared sidebar with a module switcher.
 * Shown only when the site has more than Core licensed.
 */

const MODULES = [
  { key: "core", labelKey: "fuel.module.core", path: "/app", icon: InsightsIcon },
  { key: "fuel", labelKey: "fuel.module.fuel", path: "/app/fuel", icon: LocalGasStationIcon },
];

function ModuleSwitcher({ onNavigate }) {
  const { t } = useLanguage();
  const { modules } = useModules();
  const location = useLocation();
  const navigate = useNavigate();
  const [anchor, setAnchor] = useState(null);

  const available = MODULES.filter((module) => modules[module.key]);
  if (available.length < 2) {
    return null;
  }

  const current = location.pathname.startsWith("/app/fuel") ? MODULES[1] : MODULES[0];
  const CurrentIcon = current.icon;
  const currentLabel = t(current.labelKey);

  const choose = (module) => {
    setAnchor(null);
    if (module.key !== current.key) {
      navigate(module.path);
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
          <Typography component="span" sx={{ display: "block", fontSize: 14, fontWeight: 800, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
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
        {available.map((module) => {
          const Icon = module.icon;
          const selected = module.key === current.key;
          return (
            <MenuItem
              key={module.key}
              selected={selected}
              onClick={() => choose(module)}
              sx={{ gap: 1.25, minHeight: 44, fontWeight: 700 }}
            >
              <Icon sx={{ fontSize: 20, color: "#475569" }} aria-hidden="true" />
              <Box component="span" sx={{ flex: 1 }}>{t(module.labelKey)}</Box>
              {selected ? <CheckIcon sx={{ fontSize: 18, color: "#1d4ed8" }} aria-hidden="true" /> : null}
            </MenuItem>
          );
        })}
      </Menu>
    </>
  );
}

export default ModuleSwitcher;
