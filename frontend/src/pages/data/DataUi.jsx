import { Link } from "react-router-dom";

import { useConfig } from "../../context/ConfigContext";
import { useLanguage } from "../../context/LanguageContext";
import { resolveCompanyDisplayName, resolveMineDisplayName } from "../../utils/customerIdentity";
import { Chip, MessageBar } from "../dispatch/components/ui";
import { useDispatchTheme } from "../dispatch/theme/dispatchTheme";
import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";
import "./data.css";

/*
 * Shared pieces for the Data Management pages (Target Design v1).
 * They sit on Mine Dispatch's Fluent 2 kit (dispatch.css tokens and the
 * dp-* classes) and follow the same Light / Dark choice.
 */

export {
  Check,
  Chip,
  CmdButton,
  CommandBar,
  DetailPanel,
  Field,
  MessageBar,
  PivotTabs,
} from "../dispatch/components/ui";

export function DataPage({ title, subtitle, layer, layerTone, badge, actions, children }) {
  const [theme] = useDispatchTheme();
  const { company, mine } = useConfig();
  const { language } = useLanguage();
  const { t } = useDataText();
  const { canUse } = useDataAccess();

  return (
    <div className="dispatch-root data-root" data-theme={theme}>
      <div className="dp-main">
        <header className="data-header">
          <div className="dp-header">
            <nav aria-label={t("common.breadcrumb")} className="dp-breadcrumb">
              {resolveCompanyDisplayName(company, language, "Mine Manager AI")}
              {" › "}
              {resolveMineDisplayName(mine, language, "")}
              {" › "}
              {t("module.data")}
            </nav>
            {layer ? <span className={`data-layer data-layer--${layerTone || "sources"}`}>{layer}</span> : null}
            <div className="data-title-row">
              <h1 className="dp-title">{title}</h1>
              {badge || null}
            </div>
            {subtitle ? <p className="dp-subtitle">{subtitle}</p> : null}
          </div>
          {actions && canUse ? <div className="data-header__actions">{actions}</div> : null}
        </header>
        {canUse ? children : <MessageBar tone="info">{t("common.noAccess")}</MessageBar>}
      </div>
    </div>
  );
}

/* "Whole site / My work" switch between Data health and My work. */
export function ViewTabs({ current }) {
  const { t } = useDataText();
  return (
    <div className="dp-segmented" role="tablist" aria-label={t("myWork.title")}>
      <Link role="tab" aria-selected={current === "site"} className="dp-segmented__item" to="/app/data/health">{t("myWork.site")}</Link>
      <Link role="tab" aria-selected={current === "mine"} className="dp-segmented__item" to="/app/data/my-work">{t("myWork.mine")}</Link>
    </div>
  );
}

/* A Fluent card: a heading row (title, optional actions) and a body. */
export function Card({ title, actions, note, flush = false, children, className = "" }) {
  return (
    <section className={`dp-card ${className}`.trim()}>
      {title || actions ? (
        <div className="dp-card__head">
          {title ? <h2 className="dp-h2">{title}</h2> : <span />}
          {actions || null}
        </div>
      ) : null}
      {flush ? children : <div className="dp-card__body">{children}</div>}
      {note ? <div className="dp-card__note">{note}</div> : null}
    </section>
  );
}

export function Loading() {
  const { t } = useDataText();
  return <p role="status" className="dp-muted">{t("common.loading")}</p>;
}

export function ErrorBar({ error }) {
  const { errorText } = useDataText();
  return error ? <MessageBar tone="error">{errorText(error)}</MessageBar> : null;
}

const MESSAGE_TONE = { error: "error", warn: "warning", ok: "success", info: "info" };

export function Message({ message }) {
  if (!message) return null;
  return <MessageBar tone={MESSAGE_TONE[message.kind] || "info"}>{message.text}</MessageBar>;
}

export function Kpi({ label, value, line, chip, chipTone }) {
  return (
    <div className="dp-kpi data-kpi">
      <div className="data-kpi__top">
        <span className="dp-kpi__label">{label}</span>
        {chip ? <Chip tone={chipTone}>{chip}</Chip> : null}
      </div>
      <span className="data-kpi__value">{value}</span>
      {line ? <span className="dp-muted">{line}</span> : null}
    </div>
  );
}

export function Bar({ pct }) {
  if (pct === null || pct === undefined) return <span className="dp-muted">—</span>;
  const tone = pct >= 95 ? "" : pct >= 80 ? " is-warn" : " is-bad";
  return (
    <div className="data-bar-row">
      <div className={`data-bar${tone}`} aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(100, pct))}%` }} /></div>
      <strong>{pct}%</strong>
    </div>
  );
}

const SOURCE_TONE = { ok: "ok", late: "warn", never: undefined, error: "bad", off: undefined };
const BATCH_TONE = { draft: undefined, checked: "info", published: "ok", undone: "warn", discarded: undefined };
const ISSUE_TONE = { open: "warn", accepted: "info", fixed: "ok", ignored: undefined };

export function SourceStatus({ source }) {
  const { t } = useDataText();
  const label = source.status === "late" ? t("sources.lateBy", { n: source.days_late }) : t(`sources.statuses.${source.status}`);
  return <Chip tone={SOURCE_TONE[source.status]}>{label}</Chip>;
}

export function BatchStatus({ status }) {
  const { t } = useDataText();
  return <Chip tone={BATCH_TONE[status]}>{t(`batchStatus.${status}`)}</Chip>;
}

export function IssueStatus({ status }) {
  const { t } = useDataText();
  return <Chip tone={ISSUE_TONE[status]}>{t(`quality.statuses.${status}`)}</Chip>;
}

export function Severity({ severity }) {
  const { t } = useDataText();
  return <Chip tone={severity === "error" ? "bad" : "warn"}>{t(`severity.${severity}`)}</Chip>;
}

/* Old -> new values of a changed day, only the fields that differ. */
export function ValueChange({ before, after }) {
  const { fieldName, n } = useDataText();
  const keys = Object.keys({ ...(before || {}), ...(after || {}) });
  const changed = keys.filter((key) => (before || {})[key] !== (after || {})[key]);
  const shown = before && after ? changed : keys;
  return (
    <div className="data-change">
      {shown.map((key) => (
        <span key={key}>
          {fieldName(key)}:{" "}
          {before && key in before ? <del>{n(before[key], 2)}</del> : null}
          {before && after ? " → " : null}
          {after && key in after ? <ins>{n(after[key], 2)}</ins> : null}
        </span>
      ))}
    </div>
  );
}

/* What a check found, in words. */
export function RuleText({ issue }) {
  const { t, n, day, dateTime } = useDataText();
  const p = issue.params || {};
  let detail = null;
  if (issue.rule === "out_of_range") {
    detail = p.max === null || p.max === undefined
      ? t("ruleDetail.rangeMin", { value: n(p.value, 2), min: n(p.min, 0) })
      : t("ruleDetail.range", { value: n(p.value, 2), min: n(p.min, 0), max: n(p.max, 0) });
  } else if (issue.rule === "far_from_plan") {
    detail = t("ruleDetail.plan", { pct: n(p.pct, 0), actual: n(p.actual, 0), plan: n(p.plan, 0) });
  } else if (issue.rule === "same_file") {
    detail = t("ruleDetail.sameFile", { file: p.filename, when: dateTime(p.published_at) });
  } else if (issue.rule === "duplicate_date") {
    detail = t("ruleDetail.rows", { rows: (p.rows || []).join(", ") });
  } else if (p.value !== undefined && p.value !== null && issue.rule !== "date_in_future") {
    detail = String(p.value);
  } else if (issue.rule === "date_in_future") {
    detail = day(p.value);
  }
  return (
    <div className="data-rule">
      <strong>{t(`rules.${issue.rule}`)}</strong>
      {issue.rule === "replaces_published" ? <ValueChange before={p.old} after={p.new} /> : null}
      {detail ? <span className="dp-muted">{detail}</span> : null}
    </div>
  );
}
