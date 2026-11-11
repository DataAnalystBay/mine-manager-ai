import { useId } from "react";

import CloseIcon from "@mui/icons-material/Close";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import WarningAmberOutlinedIcon from "@mui/icons-material/WarningAmberOutlined";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutlined";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutlined";

import { useConfig } from "../../../context/ConfigContext";
import { useLanguage } from "../../../context/LanguageContext";
import { resolveCompanyDisplayName, resolveMineDisplayName } from "../../../utils/customerIdentity";
import { useDispatchTheme } from "../theme/dispatchTheme";
import "../theme/dispatch.css";

/*
 * Mine Dispatch building blocks (Fluent 2 patterns, Target Design v1):
 * page frame with breadcrumb, command bar, message bar, pivot tabs,
 * right-hand detail panel with Save / Cancel, form field, chip.
 */

export function DispatchPage({ title, subtitle, children }) {
  const [theme] = useDispatchTheme();
  const { company, mine } = useConfig();
  const { t, language } = useLanguage();

  return (
    <div className="dispatch-root" data-theme={theme}>
      <div className="dp-main">
        <header className="dp-header">
          <nav aria-label={t("dispatch.shell.breadcrumb")} className="dp-breadcrumb">
            {resolveCompanyDisplayName(company, language, "Mine Manager AI")}
            {" › "}
            {resolveMineDisplayName(mine, language, "")}
            {" › "}
            {t("dispatch.module.dispatch")}
          </nav>
          <h1 className="dp-title">{title}</h1>
          {subtitle ? <p className="dp-subtitle">{subtitle}</p> : null}
        </header>
        {children}
      </div>
    </div>
  );
}

export function CommandBar({ label, children, meta }) {
  return (
    <div role="toolbar" aria-label={label} className="dp-commandbar">
      {children}
      <span className="dp-commandbar__spacer" />
      {meta ? <span className="dp-commandbar__meta">{meta}</span> : null}
    </div>
  );
}

export function CmdButton({ icon: Icon, primary = false, variant, children, ...props }) {
  const classes = ["dp-btn"];
  if (primary) classes.push("dp-btn--primary");
  if (variant) classes.push(`dp-btn--${variant}`);
  return (
    <button type="button" className={classes.join(" ")} {...props}>
      {Icon ? <Icon fontSize="inherit" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

const MESSAGE_ICONS = {
  info: InfoOutlinedIcon,
  warning: WarningAmberOutlinedIcon,
  success: CheckCircleOutlineIcon,
  error: ErrorOutlineIcon,
};

export function MessageBar({ tone = "info", children, action }) {
  const Icon = MESSAGE_ICONS[tone] || InfoOutlinedIcon;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`dp-message${tone === "info" ? "" : ` dp-message--${tone}`}`}
    >
      <Icon fontSize="inherit" aria-hidden="true" />
      <div className="dp-message__body">{children}</div>
      {action || null}
    </div>
  );
}

export function PivotTabs({ label, tabs, value, onChange }) {
  return (
    <div role="tablist" aria-label={label} className="dp-tabs">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          role="tab"
          id={`dp-tab-${tab.key}`}
          aria-selected={tab.key === value}
          aria-controls={`dp-tabpanel-${tab.key}`}
          className="dp-tab"
          onClick={() => onChange(tab.key)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

export function DetailPanel({ title, children, onSave, onCancel, saving = false, error, saveLabel, cancelLabel, closeLabel, extra }) {
  return (
    <aside className="dp-panel" aria-label={title}>
      <div className="dp-panel__head">
        <h2 className="dp-panel__title">{title}</h2>
        <button type="button" className="dp-icon-btn" aria-label={closeLabel} onClick={onCancel}>
          <CloseIcon fontSize="small" aria-hidden="true" />
        </button>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          onSave?.();
        }}
      >
        <div className="dp-panel__body">
          {children}
          {error ? <MessageBar tone="error">{error}</MessageBar> : null}
        </div>
        <div className="dp-panel__foot">
          {onSave ? (
            <button type="submit" className="dp-btn dp-btn--primary" disabled={saving}>
              {saveLabel}
            </button>
          ) : null}
          <button type="button" className="dp-btn dp-btn--outline" onClick={onCancel}>
            {cancelLabel}
          </button>
          {extra || null}
        </div>
      </form>
    </aside>
  );
}

export function Field({ label, hint, children }) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  return (
    <div className="dp-field">
      <label className="dp-field__label" htmlFor={id}>
        {label}
      </label>
      {typeof children === "function" ? children({ id, "aria-describedby": hintId }) : children}
      {hint ? (
        <span className="dp-field__hint" id={hintId}>
          {hint}
        </span>
      ) : null}
    </div>
  );
}

export function Check({ label, checked, onChange, disabled }) {
  return (
    <label className="dp-check">
      <input type="checkbox" checked={Boolean(checked)} onChange={(event) => onChange(event.target.checked)} disabled={disabled} />
      {label}
    </label>
  );
}

export function Chip({ tone, children }) {
  return <span className={`dp-chip${tone ? ` dp-chip--${tone}` : ""}`}>{children}</span>;
}
