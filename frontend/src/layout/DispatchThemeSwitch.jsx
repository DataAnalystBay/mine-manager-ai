import { Box } from "@mui/material";

import LightModeOutlinedIcon from "@mui/icons-material/LightModeOutlined";
import DarkModeOutlinedIcon from "@mui/icons-material/DarkModeOutlined";

import { useLanguage } from "../context/LanguageContext";
import { useDispatchTheme } from "../pages/dispatch/theme/dispatchTheme";

/*
 * Light / dark switch for Mine Dispatch pages (decision T12). Shown in
 * the sidebar only in the Dispatch area; styled like the EN / МОН
 * switch next to it.
 */

const ACCENT = "#F97316";

function DispatchThemeSwitch() {
  const { t } = useLanguage();
  const [theme, setTheme] = useDispatchTheme();

  const options = [
    { value: "light", label: t("dispatch.shell.light"), Icon: LightModeOutlinedIcon },
    { value: "dark", label: t("dispatch.shell.dark"), Icon: DarkModeOutlinedIcon },
  ];

  return (
    <Box
      role="group"
      aria-label={t("dispatch.shell.theme")}
      sx={{ mt: 1.25, display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)", gap: 0.85 }}
    >
      {options.map(({ value, label, Icon }) => {
        const on = theme === value;
        return (
          <Box
            key={value}
            component="button"
            type="button"
            aria-pressed={on}
            onClick={() => setTheme(value)}
            sx={{
              width: "100%",
              minWidth: 0,
              height: 38,
              px: 0.8,
              border: on ? `1px solid ${ACCENT}` : "1px solid rgba(255, 255, 255, 0.10)",
              borderRadius: "10px",
              bgcolor: on ? "rgba(249, 115, 22, 0.07)" : "rgba(255, 255, 255, 0.018)",
              color: on ? ACCENT : "#A5ABB5",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 0.6,
              fontFamily: "inherit",
              fontSize: 11,
              fontWeight: 800,
              cursor: "pointer",
              boxSizing: "border-box",
              "&:hover": { bgcolor: on ? "rgba(249, 115, 22, 0.11)" : "rgba(255, 255, 255, 0.05)" },
              "&:focus-visible": { outline: `2px solid ${ACCENT}`, outlineOffset: "2px" },
            }}
          >
            <Icon sx={{ fontSize: 16 }} aria-hidden="true" />
            {label}
          </Box>
        );
      })}
    </Box>
  );
}

export default DispatchThemeSwitch;
