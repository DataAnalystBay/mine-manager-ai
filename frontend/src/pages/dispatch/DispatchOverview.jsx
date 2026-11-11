import { useCallback } from "react";
import { Link } from "react-router-dom";

import RefreshIcon from "@mui/icons-material/Refresh";
import DashboardOutlinedIcon from "@mui/icons-material/DashboardOutlined";

import { getOverview, getSetupSummary } from "../../api/dispatchApi";
import { cycleText } from "./components/cycleSource";
import ShiftPicker from "./components/ShiftPicker";
import { shiftLabel, useShiftChoice } from "./components/shiftChoice";
import usePolling from "./components/usePolling";
import { Chip, CmdButton, CommandBar, DispatchPage, MessageBar } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import { hm, mdhm } from "./siteTime";

/*
 * 01 Dispatch overview (D5, read only; not classified on the canvas,
 * decision T6). The shift so far against the plan so far, KPI cards
 * with their source, each excavator, where time is lost, open delays,
 * the last 7 shifts and how far the numbers can be trusted.
 * Tonnes are always nominal (trips × load factor).
 */

const STATE_TONE = { ok: "ok", watch: "warn", behind: "bad" };
const VERDICT_TONE = { balanced: "ok", too_many: "warn", too_few: "warn", no_trucks: "bad", unknown: undefined };
const CATEGORIES = ["planned", "operating", "technical"];
const MISSING_TAB = {
  shift_patterns: "shifts",
  materials: "materials",
  load_factors: "materials",
  load_points: "points",
  dump_points: "points",
  routes: "points",
  delay_reasons: "reasons",
  haul_trucks: "equipment",
  loading_units: "equipment",
};

export function SetupProgress({ hideWhenDone = false }) {
  const { d } = useDispatchText();
  const { data } = useLoad(getSetupSummary, 0);
  if (!data || (hideWhenDone && !data.missing.length)) return null;
  return (
    <section className="dp-card" aria-labelledby="dp-progress-title">
      <div className="dp-card__head">
        <h2 className="dp-h2" id="dp-progress-title">{d("home.progressTitle")}</h2>
        <Link to="/app/dispatch/setup">{d("home.openSetup")}</Link>
      </div>
      {data.missing.length ? (
        <ul className="dp-sources">
          {data.missing.map((key) => (
            <li key={key}>
              <span>{d(`home.missing.${key}`)}</span>
              <Link to={`/app/dispatch/setup?tab=${MISSING_TAB[key] || "equipment"}`}>{d("common.edit")}</Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="dp-card__body">{d("home.progressDone")}</div>
      )}
    </section>
  );
}

/* The one thing most worth fixing now, in one line. */
function topIssue(data, d, number, zone) {
  const crowded = data.loaders.filter((l) => l.verdict === "too_many").sort((a, b) => (b.queue_min || 0) - (a.queue_min || 0))[0];
  const short = data.loaders.filter((l) => l.verdict === "too_few" || l.verdict === "no_trucks")[0];
  const breakdown = data.delays.open.find((x) => x.category === "technical");
  const mf = (row) => (row.match_factor === null ? d("common.none") : number(row.match_factor, 2));
  if (crowded && short) {
    return d("overview.issue.rebalance", { from: crowded.loader, mfFrom: mf(crowded), to: short.loader, mfTo: mf(short) });
  }
  if (crowded) {
    return crowded.queue_min > 0
      ? d("overview.issue.queue", { loader: crowded.loader, queue: number(crowded.queue_min), match: mf(crowded) })
      : d("overview.issue.crowded", { loader: crowded.loader, match: mf(crowded) });
  }
  if (short) return d(`overview.issue.${short.verdict === "no_trucks" ? "noTrucks" : "short"}`, { loader: short.loader, match: number(short.match_factor, 2) });
  if (breakdown) return d("overview.issue.breakdown", { unit: breakdown.equipment, reason: breakdown.reason || "", time: hm(breakdown.started_at, zone) });
  const top = data.delays.top[0];
  if (top && top.minutes > 0) return d("overview.issue.delay", { reason: top.reason || top.reason_code, min: number(top.minutes) });
  return null;
}

const pctText = (number, value, digits = 0) => (value === null || value === undefined ? "—" : `${number(value, digits)}%`);

function Band({ data, zone }) {
  const { d, number } = useDispatchText();
  const t = data.totals;
  const issue = topIssue(data, d, number, zone);
  return (
    <section className="dp-band" aria-label={d("overview.bandLabel")}>
      <div className="dp-band__figs">
        <div className="dp-band__fig">
          <span>{d("overview.tonnesSoFar")}</span>
          <strong>{t.done_t === null ? d("common.none") : `${number(t.done_t)} ${d("common.t")}`}</strong>
          <small>
            {t.so_far_t === null
              ? d("overview.noPlan")
              : d("overview.vsPlanSoFar", { plan: number(t.so_far_t), pct: pctText(number, t.pct, 1) })}
          </small>
        </div>
        <div className="dp-band__fig">
          <span>{d("overview.trips")}</span>
          <strong>{number(t.trips)}</strong>
          <small>{t.so_far_trips === null ? d("overview.noPlan") : d("overview.vsPlanSoFar", { plan: number(t.so_far_trips), pct: pctText(number, t.trips_pct, 1) })}</small>
        </div>
        <div className="dp-band__fig">
          <span>{d("overview.forecast")}</span>
          <strong>{t.forecast_t === null ? d("common.none") : `≈ ${number(t.forecast_t)} ${d("common.t")}`}</strong>
          <small>{t.forecast_t === null ? d("overview.forecastLater") : t.planned_t ? d("overview.forecastVsPlan", { plan: number(t.planned_t) }) : d("overview.forecastRule")}</small>
        </div>
        {t.state ? (
          <div className="dp-band__state">
            <Chip tone={STATE_TONE[t.state]}>{d(`overview.state.${t.state}`)}</Chip>
            <small>{d("overview.elapsed", { pct: number(data.elapsed_pct), left: number(data.remaining_min) })}</small>
          </div>
        ) : null}
      </div>
      {t.done_t === null && t.trips_without_factor ? (
        <p className="dp-band__issue">{d("overview.missingFactor", { n: t.trips_without_factor, known: number(t.known_t) })}</p>
      ) : null}
      {issue ? (
        <p className="dp-band__issue">
          <strong>{d("overview.topIssue")}</strong> {issue}{" "}
          <Link to={`/app/dispatch/live?shift=${data.shift.id}`}>{d("overview.resolveLive")}</Link>
        </p>
      ) : null}
    </section>
  );
}

function Kpi({ label, value, sub, source, tone, toneText }) {
  return (
    <div className="dp-kpi">
      <span className="dp-kpi__label">{label}</span>
      <strong className="dp-kpi__value">{value}</strong>
      {sub ? <span className="dp-muted">{sub}</span> : null}
      {toneText ? <span><Chip tone={tone}>{toneText}</Chip></span> : null}
      <span className="dp-kpi__source">{source}</span>
    </div>
  );
}

function KpiCards({ data }) {
  const { d, number } = useDispatchText();
  const t = data.totals;
  const a = data.availability;
  const u = data.utilisation;
  return (
    <div className="dp-kpis">
      <Kpi
        label={d("overview.trips")}
        value={number(t.trips)}
        sub={t.so_far_trips === null ? d("overview.noPlan") : d("overview.planSoFar", { plan: number(t.so_far_trips), pct: pctText(number, t.trips_pct, 1) })}
        tone={STATE_TONE[t.trips_state]}
        toneText={t.trips_state ? d(`overview.state.${t.trips_state}`) : null}
        source={d("overview.source.trips")}
      />
      {data.materials.map((m) => (
        <Kpi
          key={m.material_id || m.name}
          label={m.name || d("common.none")}
          value={m.done_t === null ? d("common.none") : `${number(m.done_t)} ${d("common.t")}`}
          sub={m.so_far_t === null ? d("overview.materialTrips", { n: m.trips }) : d("overview.planSoFar", { plan: number(m.so_far_t), pct: pctText(number, m.pct, 1) })}
          tone={STATE_TONE[m.state]}
          toneText={m.state ? d(`overview.state.${m.state}`) : null}
          source={m.dump_point ? d("overview.source.materialTo", { point: m.dump_point }) : d("overview.source.material")}
        />
      ))}
      <Kpi
        label={d("delays.availability")}
        value={a.value === null ? d("common.none") : pctText(number, a.value * 100, 1)}
        sub={d("overview.targetRepair", { target: number(a.target * 100), n: a.trucks_in_repair })}
        tone={a.state === "ok" ? "ok" : "warn"}
        toneText={a.state ? d(`overview.target.${a.state}`) : null}
        source={d("delays.availabilityRule")}
      />
      <Kpi
        label={d("delays.utilisation")}
        value={u.value === null ? d("common.none") : pctText(number, u.value * 100, 1)}
        sub={d("overview.targetQueue", { target: number(u.target * 100), queue: number(u.queue_min) })}
        tone={u.state === "ok" ? "ok" : "warn"}
        toneText={u.state ? d(`overview.target.${u.state}`) : null}
        source={d("delays.utilisationRule")}
      />
      <Kpi
        label={d("overview.avgCycle")}
        value={data.cycle.avg === null ? d("common.none") : `${number(data.cycle.avg, 1)} ${d("common.minutes")}`}
        sub={data.cycle.by_material.map((c) => `${c.name || ""} ${number(c.avg, 1)}`).join(" · ") || null}
        source={d("overview.source.cycle")}
      />
    </div>
  );
}

function LoadersCard({ data }) {
  const { d, number } = useDispatchText();
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("overview.byLoader")}</h2></div>
      {!data.loaders.length ? <div className="dp-empty">{data.has_plan ? d("overview.noLoaders") : d("overview.noPlanYet")}</div> : (
        <div className="dp-table-wrap">
          <table className="dp-table dp-table--wrap-head" style={{ minWidth: 560 }}>
            <caption className="dp-sr-only">{d("overview.byLoader")}</caption>
            <thead>
              <tr>
                <th scope="col">{d("plan.loader")}</th>
                <th scope="col">{d("trips.materialPoint")}</th>
                <th scope="col" className="num">{d("overview.trucks")}</th>
                <th scope="col" className="num">{d("overview.tripsVsSoFar")}</th>
                <th scope="col">{d("overview.match")}</th>
                <th scope="col" className="num">{d("overview.queueWaiting")}</th>
              </tr>
            </thead>
            <tbody>
              {data.loaders.map((row) => (
                <tr key={row.loader_equipment_id}>
                  <td><strong>{row.loader}</strong></td>
                  <td>{row.material || d("common.none")}{row.route ? <div className="dp-muted">{row.route}</div> : null}</td>
                  <td className="num">{row.trucks}</td>
                  <td className="num">
                    {row.trips} / {row.so_far_trips === null ? d("common.none") : number(row.so_far_trips)}
                    {row.pct !== null ? <div className="dp-muted">{pctText(number, row.pct, 1)}</div> : null}
                  </td>
                  <td>
                    <div className="dp-match">{row.match_factor === null ? d("common.none") : number(row.match_factor, 2)}</div>
                    <Chip tone={VERDICT_TONE[row.verdict]}>{d(`overview.verdict.${row.verdict}`)}</Chip>
                    {cycleText(d, number, row.reference_cycle_min, row.reference_source) ? (
                      <div className="dp-muted">{cycleText(d, number, row.reference_cycle_min, row.reference_source)}</div>
                    ) : null}
                  </td>
                  <td className="num">
                    {d("overview.queueValue", { min: number(row.queue_min) })}
                    {row.waiting_min !== null ? <div className="dp-muted">{d("overview.waitingValue", { min: number(row.waiting_min) })}</div> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="dp-card__note">{d("overview.matchRule")}</div>
    </section>
  );
}

function TimeLostCard({ data }) {
  const { d, number } = useDispatchText();
  const cats = data.delays.by_category;
  const max = Math.max(1, ...CATEGORIES.map((c) => cats[c] || 0));
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("overview.timeLost")}</h2>
        <span className="dp-muted">{d("delays.byReasonSum", { min: number(data.delays.total_min) })}</span>
      </div>
      <ul className="dp-bars">
        {CATEGORIES.map((category) => (
          <li key={category} title={`${d(`delays.categories.${category}`)}: ${number(cats[category] || 0)} ${d("common.minutes")}`}>
            <span className="dp-bars__label">{d(`delays.categories.${category}`)}</span>
            <span className="dp-bars__track"><span className={`dp-bars__bar dp-bars__bar--${category}`} style={{ width: `${((cats[category] || 0) / max) * 100}%` }} /></span>
            <span className="dp-bars__value">{number(cats[category] || 0)}</span>
          </li>
        ))}
      </ul>
      {data.delays.top.length ? (
        <>
          <h3 className="dp-h3 dp-card__subhead">{d("overview.topLosses")}</h3>
          <ol className="dp-sources">
            {data.delays.top.map((row) => (
              <li key={row.reason_code}>
                <span>
                  <strong>{row.reason || row.reason_code}</strong>
                  {row.equipment ? ` · ${row.equipment}` : row.machines > 1 ? ` · ${d("report.machines", { n: row.machines })}` : ""}
                  {row.computed ? ` · ${d("delays.auto")}` : ""}
                </span>
                <strong>{number(row.minutes)} {d("common.minutes")}</strong>
              </li>
            ))}
          </ol>
        </>
      ) : <div className="dp-empty">{d("delays.none")}</div>}
      <div className="dp-card__note">{d("overview.controllable", { min: number(data.delays.controllable_min) })}</div>
    </section>
  );
}

function OpenDelaysCard({ data, zone }) {
  const { d } = useDispatchText();
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("overview.openDelays")}</h2>
        <Link to={`/app/dispatch/delays?shift=${data.shift.id}`}>{d("overview.openDelaysPage")}</Link>
      </div>
      {!data.delays.open.length ? <div className="dp-empty">{d("overview.noOpenDelays")}</div> : (
        <ul className="dp-sources">
          {data.delays.open.map((row) => (
            <li key={row.id}>
              <span>
                <strong>{row.equipment}</strong> · {row.reason || row.reason_code}
                <div className="dp-muted">{d("overview.since", { time: hm(row.started_at, zone) })}</div>
              </span>
              <Chip tone={row.category === "technical" ? "bad" : row.category === "operating" ? "warn" : "info"}>
                {d(`delays.categories.${row.category}`)}
              </Chip>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function HistoryCard({ data, zone }) {
  const { d, number } = useDispatchText();
  const rows = data.history;
  // Bars on one scale up to 120 % of plan; the 100 % mark is drawn.
  const width = (pct) => `${Math.min(pct || 0, 120) / 1.2}%`;
  const state = (pct) => (pct === null ? null : pct >= 95 ? "ok" : pct >= 90 ? "watch" : "behind");
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("overview.history")}</h2></div>
      {!rows.length ? <div className="dp-empty">{d("overview.noHistory")}</div> : (
        <ul className="dp-bars dp-bars--attain">
          {rows.map((row) => {
            const s = state(row.pct);
            const name = (d("common.lang") === "en" && row.pattern_name_en) || row.pattern_name || row.pattern_code || "";
            const label = `${name} ${mdhm(row.starts_at, zone).split(" ")[0]}`;
            return (
              <li key={row.shift_id} title={`${label}: ${row.done_t === null ? d("common.none") : number(row.done_t)} / ${row.planned_t === null ? d("common.none") : number(row.planned_t)} ${d("common.t")}`}>
                <span className="dp-bars__label">
                  {label}{row.current ? ` · ${d("shift.now")}` : ""}{row.approved ? " ✓" : ""}
                </span>
                <span className="dp-bars__track dp-bars__track--marked">
                  {row.pct !== null ? <span className={`dp-bars__bar dp-bars__bar--${s}`} style={{ width: width(row.pct) }} /> : null}
                </span>
                <span className="dp-bars__value">{row.pct === null ? d("common.none") : `${number(row.pct)}%`}</span>
              </li>
            );
          })}
        </ul>
      )}
      <div className="dp-card__note">{d("overview.historyNote")}</div>
    </section>
  );
}

function TrustCard({ data }) {
  const { d, number } = useDispatchText();
  const r = data.reliability;
  const rows = [
    ["phone", r.phone],
    ["radio", r.radio],
    ["excel", r.excel],
    ["open", r.open],
  ];
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("overview.trust")}</h2></div>
      <div className="dp-card__body">
        <dl className="dp-kv">
          {rows.map(([key, value]) => (
            <div key={key} style={{ display: "contents" }}>
              <dt>{d(`overview.trustRows.${key}`)}</dt>
              <dd>{number(value)}</dd>
            </div>
          ))}
          <dt>{d("overview.trustRows.weighed")}</dt>
          <dd><Chip>{d("overview.notConnected")}</Chip></dd>
        </dl>
      </div>
      <div className="dp-card__note">{d("trips.tonnesRule")}</div>
    </section>
  );
}

export default function DispatchOverview() {
  const { d, errorText } = useDispatchText();
  const choice = useShiftChoice("current");
  const { shift, zone } = choice;
  const loader = useCallback(() => (shift ? getOverview(shift.id) : Promise.resolve(null)), [shift]);
  const overview = usePolling(loader, shift?.is_current ? 60000 : null);
  const data = overview.data && shift && overview.data.shift.id === shift.id ? overview.data : null;

  return (
    <DispatchPage title={d("overview.title")} subtitle={shift ? shiftLabel(shift, zone, d) : d("home.lead")}>
      <CommandBar
        label={d("overview.commands")}
        meta={<ShiftPicker choice={choice} />}
      >
        <Link className="dp-btn dp-btn--primary" to={shift ? `/app/dispatch/live?shift=${shift.id}` : "/app/dispatch/live"}>
          <DashboardOutlinedIcon fontSize="inherit" aria-hidden="true" /> {d("overview.openLive")}
        </Link>
        <CmdButton icon={RefreshIcon} onClick={overview.reload} disabled={!shift}>{d("overview.refresh")}</CmdButton>
      </CommandBar>

      <SetupProgress hideWhenDone />
      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {overview.error ? <MessageBar tone="error">{errorText(overview.error)}</MessageBar> : null}
      {choice.loaded && !choice.shifts.length && !choice.error ? <MessageBar>{d("overview.noShifts")}</MessageBar> : null}
      {!data && shift && !overview.error ? <div className="dp-empty">{d("common.loading")}</div> : null}

      {data ? (
        <>
          {!data.has_plan ? (
            <MessageBar tone="warning" action={<Link to={`/app/dispatch/plan?shift=${data.shift.id}`}>{d("overview.openPlan")}</Link>}>
              {d("overview.noPlanText")}
            </MessageBar>
          ) : null}
          <Band data={data} zone={zone} />
          <KpiCards data={data} />
          <div className="dp-split">
            <div className="dp-split__main">
              <LoadersCard data={data} />
              <div className="dp-grid2">
                <TimeLostCard data={data} />
                <OpenDelaysCard data={data} zone={zone} />
              </div>
            </div>
            <div className="dp-split__side">
              <HistoryCard data={data} zone={zone} />
              <TrustCard data={data} />
              <p className="dp-muted">
                {d("overview.asOf", { time: hm(data.as_of, zone) })}
                {data.alerts_open ? <> · <Link to={`/app/dispatch/live?shift=${data.shift.id}`}>{d("overview.alertsOpen", { n: data.alerts_open })}</Link></> : null}
              </p>
            </div>
          </div>
        </>
      ) : null}
    </DispatchPage>
  );
}
