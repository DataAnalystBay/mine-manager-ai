import { useCallback, useMemo, useState } from "react";

import RefreshIcon from "@mui/icons-material/Refresh";

import { getProductivity } from "../../api/dispatchApi";
import useModules from "../../hooks/useModules";
import ShiftPicker from "./components/ShiftPicker";
import { shiftLabel, useShiftChoice } from "./components/shiftChoice";
import usePolling from "./components/usePolling";
import { Chip, CmdButton, CommandBar, DispatchPage, MessageBar, PivotTabs } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { siteToday } from "./setup/helpers";

/*
 * 06 Productivity and cycles (D5, read only; not classified on the
 * canvas, decision T6). Fleet tonnes per working hour, cycles, queue
 * and waiting for a shift, the last 7 days or this month, compared with
 * the 14 shifts before the period. Trucks are compared only with trucks
 * on the same route. Cycle splits need driver-phone or GPS events, so
 * until D6 every route uses load to load.
 */

const PERIODS = ["shift", "week", "month"];
const VERDICT_TONE = { balanced: "ok", too_many: "warn", too_few: "warn", no_trucks: "bad", unknown: undefined };

function addDays(text, days) {
  const date = new Date(`${text}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/* Change against the baseline, worded so that "better" reads the same way for every figure. */
function Delta({ now, before, lowerIsBetter = false, unit = "" }) {
  const { d, number } = useDispatchText();
  if (now === null || now === undefined || before === null || before === undefined || before === 0) return null;
  const change = ((now - before) / before) * 100;
  if (Math.abs(change) < 0.5) return <span className="dp-muted">{d("prod.same")}</span>;
  const better = lowerIsBetter ? change < 0 : change > 0;
  return (
    <span>
      <Chip tone={better ? "ok" : "warn"}>{change > 0 ? "▲" : "▼"} {number(Math.abs(change))}%</Chip>{" "}
      <span className="dp-muted">{d("prod.before", { value: `${number(before, 1)}${unit}` })}</span>
    </span>
  );
}

function FleetKpis({ data }) {
  const { d, number } = useDispatchText();
  const f = data.fleet;
  const b = data.baseline;
  const min = ` ${d("common.minutes")}`;
  const cards = [
    { key: "tph", value: f.tph === null ? d("common.none") : `${number(f.tph, 1)} ${d("common.tph")}`, delta: <Delta now={f.tph} before={b?.tph} />, source: d("prod.source.tph", { t: f.tonnes === null ? d("common.none") : number(f.tonnes), h: number(f.worked_h, 1) }) },
    { key: "cycle", value: f.avg_cycle === null ? d("common.none") : `${number(f.avg_cycle, 1)}${min}`, delta: <Delta now={f.avg_cycle} before={b?.avg_cycle} lowerIsBetter unit={min} />, source: d("prod.source.cycle") },
    { key: "queue", value: f.queue_per_trip === null ? d("common.none") : `${number(f.queue_per_trip, 1)}${min}`, delta: <Delta now={f.queue_per_trip} before={b?.queue_per_trip} lowerIsBetter unit={min} />, source: d("prod.source.queue") },
    { key: "waiting", value: `${number(f.waiting_min)}${min}`, delta: null, source: d("prod.source.waiting") },
    { key: "split", value: number(f.trips_with_split), delta: null, source: d("prod.source.split") },
  ];
  return (
    <div className="dp-kpis">
      {cards.map((card) => (
        <div key={card.key} className="dp-kpi">
          <span className="dp-kpi__label">{d(`prod.kpi.${card.key}`)}</span>
          <strong className="dp-kpi__value">{card.value}</strong>
          {card.delta}
          <span className="dp-kpi__source">{card.source}</span>
        </div>
      ))}
    </div>
  );
}

function TrucksTable({ rows }) {
  const { d, number } = useDispatchText();
  const groups = useMemo(() => {
    const out = new Map();
    for (const row of rows) {
      const key = row.route || "";
      if (!out.has(key)) out.set(key, []);
      out.get(key).push(row);
    }
    return [...out.entries()];
  }, [rows]);
  if (!rows.length) return <div className="dp-empty">{d("prod.noTrips")}</div>;
  return (
    <div className="dp-table-wrap">
      <table className="dp-table" style={{ minWidth: 640 }}>
        <caption className="dp-sr-only">{d("prod.tabs.trucks")}</caption>
        <thead>
          <tr>
            <th scope="col">{d("prod.truck")}</th>
            <th scope="col">{d("plan.loader")}</th>
            <th scope="col" className="num">{d("plan.trips")}</th>
            <th scope="col" className="num">{d("plan.tonnes")}</th>
            <th scope="col" className="num">{d("prod.workedH")}</th>
            <th scope="col" className="num">{d("common.tph")}</th>
            <th scope="col" className="num">{d("trips.cycle")}</th>
            <th scope="col" className="num">{d("prod.vsRoute")}</th>
          </tr>
        </thead>
        {groups.map(([route, list]) => (
          <tbody key={route || "none"}>
            <tr className="dp-group-row">
              <th scope="colgroup" colSpan={8}>{route || d("prod.noRoute")}</th>
            </tr>
            {list.map((row) => (
              <tr key={row.truck_equipment_id}>
                <th scope="row"><strong>{row.truck}</strong></th>
                <td>{row.loader || d("common.none")}</td>
                <td className="num">{row.trips}</td>
                <td className="num">{row.tonnes === null ? d("common.none") : number(row.tonnes)}</td>
                <td className="num">{number(row.worked_h, 1)}</td>
                <td className="num">{row.tph === null ? d("common.none") : number(row.tph, 1)}</td>
                <td className="num">{row.avg_cycle === null ? d("common.none") : `${number(row.avg_cycle, 1)} ${d("common.minutes")}`}</td>
                <td className="num">
                  {row.vs_route_pct === null ? d("common.none") : row.vs_route_pct === 0 ? <span className="dp-muted">{d("prod.same")}</span> : (
                    <Chip tone={row.vs_route_pct >= 0 ? "ok" : row.vs_route_pct <= -10 ? "warn" : undefined}>
                      {row.vs_route_pct >= 0 ? d("prod.faster", { n: number(row.vs_route_pct) }) : d("prod.slower", { n: number(-row.vs_route_pct) })}
                    </Chip>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}

function LoadersTable({ rows }) {
  const { d, number } = useDispatchText();
  if (!rows.length) return <div className="dp-empty">{d("prod.noTrips")}</div>;
  return (
    <div className="dp-table-wrap">
      <table className="dp-table" style={{ minWidth: 600 }}>
        <caption className="dp-sr-only">{d("prod.tabs.loaders")}</caption>
        <thead>
          <tr>
            <th scope="col">{d("plan.loader")}</th>
            <th scope="col">{d("prod.material")}</th>
            <th scope="col" className="num">{d("prod.loads")}</th>
            <th scope="col" className="num">{d("plan.tonnes")}</th>
            <th scope="col" className="num">{d("prod.loadTime")}</th>
            <th scope="col" className="num">{d("prod.waiting")}</th>
            <th scope="col" className="num">{d("overview.match")}</th>
            <th scope="col">{d("overview.verdictLabel")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.loader_equipment_id}>
              <th scope="row"><strong>{row.loader}</strong></th>
              <td>{row.material || d("common.none")}</td>
              <td className="num">{row.loads}</td>
              <td className="num">{row.tonnes === null ? d("common.none") : number(row.tonnes)}</td>
              <td className="num">{row.load_time_min === null ? d("common.none") : `${number(row.load_time_min, 1)} ${d("common.minutes")}`}</td>
              <td className="num">{number(row.waiting_min)} {d("common.minutes")}</td>
              <td className="num">{row.match_factor === null ? d("common.none") : number(row.match_factor, 2)}</td>
              <td><Chip tone={VERDICT_TONE[row.verdict]}>{d(`overview.verdict.${row.verdict}`)}</Chip></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RoutesTable({ rows }) {
  const { d, number } = useDispatchText();
  if (!rows.length) return <div className="dp-empty">{d("prod.noRoutes")}</div>;
  return (
    <div className="dp-table-wrap">
      <table className="dp-table" style={{ minWidth: 520 }}>
        <caption className="dp-sr-only">{d("prod.tabs.routes")}</caption>
        <thead>
          <tr>
            <th scope="col">{d("prod.route")}</th>
            <th scope="col" className="num">{d("plan.trips")}</th>
            <th scope="col" className="num">{d("prod.avgCycle")}</th>
            <th scope="col">{d("prod.split")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.route_id}>
              <th scope="row">{row.route || d("prod.noRoute")}</th>
              <td className="num">{row.trips}</td>
              <td className="num">{row.avg_cycle === null ? d("common.none") : `${number(row.avg_cycle, 1)} ${d("common.minutes")}`}</td>
              <td className="dp-muted">{d("prod.noSplit")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function DispatchProductivity() {
  const { d, errorText } = useDispatchText();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("current");
  const { shift, zone, params, setParams } = choice;
  const period = PERIODS.includes(params.get("period")) ? params.get("period") : "week";
  const [tab, setTab] = useState("trucks");

  const setPeriod = (value) => {
    const next = new URLSearchParams(params);
    next.set("period", value);
    setParams(next, { replace: true });
  };

  // Only the one-shift period depends on the chosen shift.
  const shiftKey = period === "shift" ? shift?.id ?? null : null;
  const query = useMemo(() => {
    if (period === "shift") return shiftKey ? { shift_id: shiftKey } : null;
    const today = siteToday(zone);
    if (period === "month") return { from: `${today.slice(0, 8)}01`, to: today };
    return { from: addDays(today, -6), to: today };
  }, [period, shiftKey, zone]);

  const loader = useCallback(() => (query ? getProductivity(query) : Promise.resolve(null)), [query]);
  const result = usePolling(loader, null);
  const data = result.data;

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("prod.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  const subtitle = period === "shift" && shift
    ? shiftLabel(shift, zone, d)
    : data?.from
      ? d("prod.range", { from: data.from, to: data.to, n: data.shifts })
      : null;

  return (
    <DispatchPage title={d("prod.title")} subtitle={subtitle}>
      <CommandBar label={d("prod.commands")} meta={period === "shift" ? <ShiftPicker choice={choice} /> : null}>
        <div className="dp-segmented" role="radiogroup" aria-label={d("prod.period")}>
          {PERIODS.map((key) => (
            <button key={key} type="button" role="radio" aria-checked={period === key} className="dp-segmented__item" onClick={() => setPeriod(key)}>
              {d(`prod.periods.${key}`)}
            </button>
          ))}
        </div>
        <CmdButton icon={RefreshIcon} onClick={result.reload}>{d("overview.refresh")}</CmdButton>
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {result.error ? <MessageBar tone="error">{errorText(result.error)}</MessageBar> : null}
      {!data && !result.error ? <div className="dp-empty">{d("common.loading")}</div> : null}

      {data ? (
        <>
          <p className="dp-muted">
            {data.baseline
              ? d("prod.baseline", { n: data.baseline.shifts })
              : d("prod.noBaseline")}
          </p>
          <FleetKpis data={data} />
          <div className="dp-split">
            <div className="dp-split__main">
              <section className="dp-card">
                <PivotTabs
                  label={d("prod.tabsLabel")}
                  value={tab}
                  onChange={setTab}
                  tabs={[
                    { key: "trucks", label: `${d("prod.tabs.trucks")} (${data.trucks.length})` },
                    { key: "loaders", label: `${d("prod.tabs.loaders")} (${data.loaders.length})` },
                    { key: "routes", label: `${d("prod.tabs.routes")} (${data.routes.length})` },
                  ]}
                />
                <div role="tabpanel" id={`dp-tabpanel-${tab}`} aria-labelledby={`dp-tab-${tab}`}>
                  {tab === "trucks" ? <TrucksTable rows={data.trucks} /> : null}
                  {tab === "loaders" ? <LoadersTable rows={data.loaders} /> : null}
                  {tab === "routes" ? <RoutesTable rows={data.routes} /> : null}
                </div>
                <div className="dp-card__note">{d(`prod.note.${tab}`)}</div>
              </section>
            </div>
            <div className="dp-split__side">
              <section className="dp-card">
                <div className="dp-card__head"><h2 className="dp-h2">{d("prod.splitTitle")}</h2></div>
                <div className="dp-card__body">{d("prod.splitText")}</div>
              </section>
              <section className="dp-card">
                <div className="dp-card__head"><h2 className="dp-h2">{d("prod.fuelTitle")}</h2></div>
                <div className="dp-card__body">{modules.fuel ? d("prod.fuelLater") : d("prod.fuelOff")}</div>
              </section>
            </div>
          </div>
        </>
      ) : null}
    </DispatchPage>
  );
}
