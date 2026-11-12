import { useDataAccess } from "./dataHelpers";
import useDataText from "./useDataText";
import "../fuel/fuel.css";
import "./data.css";

/* Shared pieces for the Data Management pages. */

export function DataPage({ title, subtitle, actions, children }) {
  const { t } = useDataText();
  const { canUse } = useDataAccess();
  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <div className="fuel-header__row">
            <h1 className="fuel-title">{title}</h1>
            <span className="fuel-pill is-blue">{t("module.data")}</span>
          </div>
          {subtitle ? <p className="fuel-subtitle">{subtitle}</p> : null}
        </div>
        {actions && canUse ? <div className="fuel-header__actions">{actions}</div> : null}
      </header>
      {canUse ? children : <div role="alert" className="fuel-alert is-blue"><span>{t("common.noAccess")}</span></div>}
    </div>
  );
}

export function Message({ message }) {
  if (!message) return null;
  const tone = message.kind === "error" ? "is-red" : message.kind === "warn" ? "is-orange" : "is-green";
  return (
    <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${tone}`}>
      <span>{message.text}</span>
    </div>
  );
}

export function Kpi({ label, value, line, tone }) {
  return (
    <div className={`fuel-card data-kpi${tone === "warn" ? " is-warning" : ""}`}>
      <div className="fuel-card-label">{label}</div>
      <div className="fuel-big-number">{value}</div>
      {line ? <div className="data-kpi__line">{line}</div> : null}
    </div>
  );
}

export function Bar({ pct }) {
  if (pct === null || pct === undefined) return <span className="fuel-row-sub">—</span>;
  const tone = pct >= 95 ? "" : pct >= 80 ? " is-warn" : " is-bad";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <div className={`data-bar${tone}`} aria-hidden="true"><span style={{ width: `${Math.max(0, Math.min(100, pct))}%` }} /></div>
      <strong style={{ fontSize: 13 }}>{pct}%</strong>
    </div>
  );
}

const SOURCE_TONE = { ok: "is-green", late: "is-orange", never: "is-gray", error: "is-red", off: "is-gray" };
const BATCH_TONE = { draft: "is-gray", checked: "is-blue", published: "is-green", undone: "is-orange", discarded: "is-gray" };
const ISSUE_TONE = { open: "is-orange", accepted: "is-blue", fixed: "is-green", ignored: "is-gray" };

export function SourceStatus({ source }) {
  const { t } = useDataText();
  const label = source.status === "late" ? t("sources.lateBy", { n: source.days_late }) : t(`sources.statuses.${source.status}`);
  return <span className={`fuel-pill ${SOURCE_TONE[source.status] || "is-gray"}`}>{label}</span>;
}

export function BatchStatus({ status }) {
  const { t } = useDataText();
  return <span className={`fuel-pill ${BATCH_TONE[status] || "is-gray"}`}>{t(`batchStatus.${status}`)}</span>;
}

export function IssueStatus({ status }) {
  const { t } = useDataText();
  return <span className={`fuel-pill ${ISSUE_TONE[status] || "is-gray"}`}>{t(`quality.statuses.${status}`)}</span>;
}

export function Severity({ severity }) {
  const { t } = useDataText();
  return <span className={`fuel-pill ${severity === "error" ? "is-red" : "is-orange"}`}>{t(`severity.${severity}`)}</span>;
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
    <div style={{ display: "grid", gap: 2 }}>
      <strong style={{ fontSize: 13 }}>{t(`rules.${issue.rule}`)}</strong>
      {issue.rule === "replaces_published" ? <ValueChange before={p.old} after={p.new} /> : null}
      {detail ? <span className="fuel-row-sub" style={{ fontSize: 12 }}>{detail}</span> : null}
    </div>
  );
}
