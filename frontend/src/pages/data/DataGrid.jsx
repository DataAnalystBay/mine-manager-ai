import { Link } from "react-router-dom";

import { Chip } from "./DataUi";
import { monthLabel } from "./dataHelpers";
import useDataText from "./useDataText";

/*
 * Data health v2 building blocks: the ranked to-do list, the all-sources
 * grid (day by day), the monthly grid, the arrival strip and the legend.
 * Cell states come from GET /api/data/grid.
 */

const MODULE_ORDER = ["core", "fuel", "dispatch"];
const TODO_TONE = { late: "warn", errors: "bad", warnings: "warn", missing: "bad", dips: "warn", unowned: undefined };
const LEGEND = ["ok", "late", "partial", "missing", "waiting", "not_started", "data", "future"];

function usePeriod() {
  const { day, isMongolian } = useDataText();
  return (value) => (!value ? "" : value.length === 7 ? monthLabel(value, isMongolian) : day(value));
}

export function TodoList({ items, emptyText }) {
  const { t, dateTime, sourceName } = useDataText();
  const period = usePeriod();
  if (!items.length) return <div className="dp-empty">{emptyText || t("overview.todoNone")}</div>;
  return (
    <ol className="data-todo">
      {items.map((item, index) => {
        const base = `overview.todo.${item.kind}`;
        const values = {
          source: item.source ? sourceName(item.source) : "",
          period: period(item.period),
          file: item.filename,
          days: (item.days || []).map(period).join(", "),
          count: item.count,
          due: item.due_at ? dateTime(item.due_at) : "—",
          errors: item.errors,
          warnings: item.warnings,
        };
        return (
          <li key={`${item.kind}-${item.source || ""}-${item.batch_id || index}`} className="data-todo__item">
            <span className={`data-todo__rank${index === 0 ? " is-first" : ""}`} aria-hidden="true">{index + 1}</span>
            <div className="data-todo__body">
              <div className="dp-statusline">
                <Chip tone={TODO_TONE[item.kind]}>{t(`${base}.chip`)}</Chip>
                <strong>{t(`${base}.title`, values)}</strong>
              </div>
              <span className="dp-muted">{t(`${base}.line`, values)}</span>
            </div>
            <div className="data-todo__owner">
              {item.owner_name || <span className="dp-muted">{t("sources.noOwner")}</span>}
              {item.kind === "late" && item.days_late ? <div className="data-todo__late">{t("sources.lateBy", { n: item.days_late })}</div> : null}
            </div>
            <Link className={`dp-btn ${index === 0 ? "dp-btn--primary" : "dp-btn--outline"}`} to={item.href}>{t(`${base}.action`)}</Link>
          </li>
        );
      })}
    </ol>
  );
}

function Cell({ state, label }) {
  return <span className={`data-cell data-cell--${state}`} role="img" aria-label={label} title={label} />;
}

export function GridLegend() {
  const { t } = useDataText();
  return (
    <ul className="data-legend" aria-label={t("overview.legend")}>
      {LEGEND.map((state) => (
        <li key={state}><span className={`data-cell data-cell--${state}`} aria-hidden="true" />{t(`overview.cells.${state}`)}</li>
      ))}
    </ul>
  );
}

function RowLabel({ row }) {
  const { t, sourceName } = useDataText();
  return (
    <div className="data-grid__label">
      <strong>{sourceName(row.key)}</strong>
      <span className="dp-muted">{row.owner_name || t("sources.noOwner")}</span>
    </div>
  );
}

function completeness(t, row) {
  if (row.expected === "none") return t("overview.gridWhenNeeded");
  if (!row.expected_count) return "—";
  return `${row.present}/${row.expected_count}`;
}

export function DailyGrid({ grid }) {
  const { t, sourceName } = useDataText();
  const days = grid.days || [];
  const columns = { gridTemplateColumns: `minmax(150px, 210px) repeat(${days.length}, minmax(9px, 1fr)) 96px` };
  const groups = MODULE_ORDER.map((module) => ({ module, rows: grid.daily.filter((r) => r.module === module) })).filter((g) => g.rows.length);
  return (
    <div className="data-grid-wrap">
      <div className="data-grid" style={{ minWidth: 260 + days.length * 18 }}>
        <div className="data-grid__row data-grid__head" style={columns} aria-hidden="true">
          <span />
          {days.map((d) => <span key={d} className={d === grid.today ? "is-today" : ""}>{Number(d.slice(8, 10))}</span>)}
          <span className="data-grid__num">{t("overview.gridComplete")}</span>
        </div>
        {groups.map((group) => (
          <div key={group.module} className="data-grid__group">
            <div className="data-grid__grouphead">{t(`sources.modules.${group.module}`)}</div>
            {group.rows.map((row) => (
              <div key={row.key} className="data-grid__row" style={columns}>
                <RowLabel row={row} />
                {row.mode === "off" ? (
                  <span className="data-grid__off" style={{ gridColumn: `2 / span ${days.length}` }}>
                    {t("overview.gridOff")} · <Link to="/app/data/sources">{t("nav.sources")}</Link>
                  </span>
                ) : (
                  row.cells.map((state, i) => <Cell key={days[i]} state={state} label={`${sourceName(row.key)} · ${days[i]}: ${t(`overview.cells.${state}`)}`} />)
                )}
                <span className={`data-grid__num${row.present < (row.expected_count || 0) ? " is-short" : ""}`}>{completeness(t, row)}</span>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function MonthGrid({ grid }) {
  const { t, sourceName, isMongolian } = useDataText();
  const months = grid.months || [];
  const columns = { gridTemplateColumns: `minmax(150px, 210px) repeat(${months.length}, minmax(22px, 1fr)) 96px` };
  return (
    <div className="data-grid-wrap">
      <div className="data-grid" style={{ minWidth: 560 }}>
        <div className="data-grid__row data-grid__head" style={columns} aria-hidden="true">
          <span />
          {months.map((m) => <span key={m} title={monthLabel(m, isMongolian)}>{Number(m.slice(5, 7))}</span>)}
          <span className="data-grid__num">{t("overview.gridComplete")}</span>
        </div>
        {grid.monthly.map((row) => (
          <div key={row.key} className="data-grid__row" style={columns}>
            <RowLabel row={row} />
            {row.cells.map((state, i) => (
              <Cell key={months[i]} state={state} label={`${sourceName(row.key)} · ${monthLabel(months[i], isMongolian)}: ${t(`overview.cells.${state}`)}`} />
            ))}
            <span className={`data-grid__num${row.present < (row.expected_count || 0) ? " is-short" : ""}`}>{completeness(t, row)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* One source's last 14 days (or 12 months) on the Sources panel. */
export function Strip({ row, labels }) {
  const { t } = useDataText();
  if (!row || row.mode === "off") return null;
  return (
    <div className="data-strip-block">
      <div className="data-strip" role="img" aria-label={row.cells.map((state, i) => `${labels[i]}: ${t(`overview.cells.${state}`)}`).join(", ")}>
        {row.cells.map((state, i) => <span key={labels[i]} className={`data-cell data-cell--${state}`} title={`${labels[i]}: ${t(`overview.cells.${state}`)}`} />)}
      </div>
      <div className="data-strip__axis dp-muted"><span>{labels[0]}</span><span>{labels[labels.length - 1]}</span></div>
    </div>
  );
}

/* Bars for the navy band: how many Core daily reports arrived each day. */
export function BandBars({ grid }) {
  const { t } = useDataText();
  const core = grid.daily.filter((r) => r.module === "core" && r.mode !== "off" && r.expected === "daily");
  if (core.length) {
    const days = grid.days;
    return (
      <div className="data-bandbars" role="img" aria-label={t("overview.bandChart")}>
        <span className="data-bandbars__title">{t("overview.bandChart")}</span>
        <div className="data-bandbars__bars">
          {days.map((d, i) => {
            const states = core.map((r) => r.cells[i]);
            const got = states.filter((s) => s === "ok" || s === "late" || s === "partial").length;
            const pending = states.every((s) => s === "waiting" || s === "future" || s === "not_started");
            const height = pending ? 100 : Math.round((got / core.length) * 100);
            const tone = pending ? " is-pending" : got < core.length ? " is-short" : "";
            return <span key={d} className={`data-bandbars__bar${tone}`} style={{ height: `${Math.max(height, 4)}%` }} />;
          })}
        </div>
      </div>
    );
  }
  const monthly = grid.monthly.filter((r) => r.module === "core");
  if (!monthly.length) return null;
  return (
    <div className="data-bandbars" role="img" aria-label={t("overview.bandChartMonthly")}>
      <span className="data-bandbars__title">{t("overview.bandChartMonthly")}</span>
      <div className="data-bandbars__bars">
        {grid.months.map((m, i) => {
          const states = monthly.map((r) => r.cells[i]);
          const got = states.filter((s) => s === "ok" || s === "late").length;
          const pending = states.every((s) => s === "waiting" || s === "future" || s === "not_started");
          const height = pending ? 100 : Math.round((got / monthly.length) * 100);
          const tone = pending ? " is-pending" : got < monthly.length ? " is-short" : "";
          return <span key={m} className={`data-bandbars__bar${tone}`} style={{ height: `${Math.max(height, 4)}%` }} />;
        })}
      </div>
    </div>
  );
}
