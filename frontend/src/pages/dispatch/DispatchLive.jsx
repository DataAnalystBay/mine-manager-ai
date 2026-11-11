import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import CloseIcon from "@mui/icons-material/Close";
import PauseCircleOutlinedIcon from "@mui/icons-material/PauseCircleOutlined";
import PostAddOutlinedIcon from "@mui/icons-material/PostAddOutlined";
import SwapHorizOutlinedIcon from "@mui/icons-material/SwapHorizOutlined";

import { getLive, moveTruck, previewMove } from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { canDispatch } from "../../utils/dispatchRoles";
import AlertList from "./components/AlertList";
import { cycleShort, cycleText } from "./components/cycleSource";
import ShiftPicker from "./components/ShiftPicker";
import { shiftLabel, useShiftChoice } from "./components/shiftChoice";
import { stageOf } from "./components/truckStages";
import usePolling from "./components/usePolling";
import { Chip, CmdButton, CommandBar, DispatchPage, Field, MessageBar } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { hm, minutesBetween } from "./siteTime";

/*
 * 02 Live shift board, read-only lanes (D5, decision T7). One lane per
 * excavator with its trucks, the trucks not working, support
 * equipment, the alert list and the event feed. Polled every 15 s;
 * the event feed asks only for what was saved since the last cursor
 * and drops repeats by id. Moving a truck is the canvas's keyboard
 * path: select the card, choose the excavator in the side panel, see
 * the forecast impact, then move. Drag and drop, the pit diagram and AI
 * suggestions come in D6.
 */

const POLL_MS = 15000;
const FEED_MAX = 120;
const VERDICT_TONE = { balanced: "ok", too_many: "warn", too_few: "warn", no_trucks: "bad", unknown: undefined };
const BLOCKED = new Set(["delay", "breakdown"]);

function mergeEvents(previous, items) {
  const byId = new Map(previous.map((item) => [item.id, item]));
  for (const item of items) byId.set(item.id, item);
  return [...byId.values()].sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0)).slice(0, FEED_MAX);
}

function duration(minutes, d) {
  const m = Math.max(0, Math.round(minutes));
  if (m < 60) return d("live.minutesShort", { m });
  return d("live.hoursShort", { h: Math.floor(m / 60), m: String(m % 60).padStart(2, "0") });
}

function LiveClock({ zone }) {
  const [now, setNow] = useState(() => new Date().toISOString());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date().toISOString()), 10000);
    return () => clearInterval(timer);
  }, []);
  return <span className="dp-live-clock">{hm(now, zone)}</span>;
}

function StageLabel({ stage, estimated }) {
  const { d } = useDispatchText();
  const { icon: Icon, tone } = stageOf(stage);
  return (
    <span className={`dp-stage${tone ? ` dp-stage--${tone}` : ""}`}>
      <Icon fontSize="inherit" aria-hidden="true" />
      {estimated ? "≈ " : ""}
      {d(`live.stages.${stage}`)}
    </span>
  );
}

function TruckCard({ truck, selected, onSelect }) {
  const { d } = useDispatchText();
  const { tone } = stageOf(truck.stage);
  return (
    <button
      type="button"
      className={`dp-truck${tone ? ` dp-truck--${tone}` : ""}`}
      aria-pressed={selected}
      onClick={() => onSelect(selected ? null : truck)}
    >
      <span className="dp-truck__top">
        <strong>{truck.truck}</strong>
        <span className="dp-muted">{d("live.tripsN", { n: truck.trips })}</span>
      </span>
      <StageLabel stage={truck.stage} estimated={truck.estimated} />
      <span className="dp-muted">
        {truck.since ? d("live.forTime", { time: duration(minutesBetween(truck.since), d) }) : d("common.none")}
        {truck.driver ? ` · ${truck.driver}` : ""}
      </span>
    </button>
  );
}

function Lane({ lane, selectedId, onSelect }) {
  const { d, number } = useDispatchText();
  return (
    <section className="dp-lane" aria-label={d("live.laneLabel", { loader: lane.loader })}>
      <div className="dp-lane__head">
        <h2 className="dp-h2">{lane.loader}</h2>
        <span>{lane.material || d("common.none")}{lane.route ? ` · ${lane.route}` : ""}</span>
        {lane.operator ? <span className="dp-muted">{lane.operator}</span> : null}
        <span className="dp-lane__spacer" />
        <span>
          {d("live.laneTrips", { n: lane.trips, plan: lane.so_far_trips === null ? d("common.none") : number(lane.so_far_trips) })}
          {lane.pct !== null ? ` · ${number(lane.pct)}%` : ""}
        </span>
        <span>{d("live.laneMatch", { mf: lane.match_factor === null ? d("common.none") : number(lane.match_factor, 2), n: lane.trucks.length })}</span>
        <Chip tone={VERDICT_TONE[lane.verdict]}>{d(`overview.verdict.${lane.verdict}`)}</Chip>
        {cycleText(d, number, lane.reference_cycle_min, lane.reference_source) ? (
          <span className="dp-muted">{cycleText(d, number, lane.reference_cycle_min, lane.reference_source)}</span>
        ) : null}
        {lane.in_delay ? <Chip tone="bad">{d("live.loaderDelay")}</Chip> : null}
      </div>
      {lane.trucks.length ? (
        <div className="dp-lane__trucks">
          {lane.trucks.map((truck) => (
            <TruckCard key={truck.truck_equipment_id} truck={{ ...truck, loader_equipment_id: lane.loader_equipment_id, loader: lane.loader }}
              selected={selectedId === truck.truck_equipment_id} onSelect={onSelect} />
          ))}
        </div>
      ) : (
        <div className="dp-empty">{d("live.laneEmpty")}</div>
      )}
    </section>
  );
}

function IdleArea({ idle, selectedId, onSelect }) {
  const { d } = useDispatchText();
  return (
    <section className="dp-card">
      <div className="dp-card__head">
        <h2 className="dp-h2">{d("live.notWorking")}</h2>
        <span className="dp-muted">{d("live.notWorkingCount", { n: idle.length })}</span>
      </div>
      {!idle.length ? <div className="dp-empty">{d("live.allWorking")}</div> : (
        <div className="dp-lane__trucks">
          {idle.map((row) => (
            <TruckCard
              key={row.truck_equipment_id}
              truck={{ ...row, stage: row.state, estimated: false, trips: 0, loader_equipment_id: null, loader: null }}
              selected={selectedId === row.truck_equipment_id}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
      <div className="dp-card__note">{d("live.estimatedNote")}</div>
    </section>
  );
}

function Impact({ preview, lanes }) {
  const { d, number } = useDispatchText();
  const name = (id) => lanes.find((lane) => lane.loader_equipment_id === id)?.loader || d("common.none");
  const mf = (value) => (value === null || value === undefined ? d("common.none") : number(value, 2));
  const missing = (value) => value === null || value === undefined;
  const before = preview.forecast_before;
  const after = preview.forecast_after;
  // The preview's forecast uses the D2 rate model, which differs from the
  // overview's "at the current rate" forecast; only the change is shown
  // (T6/T7), split by excavator so the dispatcher can see where it comes from.
  const change = (a, b) => (missing(a) || missing(b) ? null : b - a);
  const signed = (value) =>
    missing(value) ? d("common.none") : `${value > 0 ? "+" : value < 0 ? "−" : "±"}${number(Math.abs(value))} ${d("common.t")}`;
  // The total is the sum of the per-excavator lines, so they always add up.
  const total = missing(preview.change_total_t) ? change(before.total_t, after.total_t) : preview.change_total_t;
  const loss = total !== null && total < 0 ? -total : null;
  const effects = preview.effects || [];
  const full = effects.find((e) => e.loader_id === preview.to_loader_id && e.at_limit_before);
  const cycles = effects.filter((e) => !missing(e.cycle_min));
  const anyMinimum = effects.some((e) => e.cycle_source === "route_min");
  return (
    <div className="dp-impact">
      <h3 className="dp-h3">{d("live.impactTitle")}</h3>
      <dl className="dp-kv">
        {effects.map((e) => (
          <Fragment key={e.loader_id}>
            <dt>
              {d("live.impactLoader", { kind: d(`materials.kinds.${e.kind || "other"}`), loader: name(e.loader_id) })}
              {missing(e.loads_per_hour_before) || missing(e.loads_per_hour_after) ? null : (
                <span className="dp-impact__rate">
                  {d("live.impactRate", { before: number(e.loads_per_hour_before, 1), after: number(e.loads_per_hour_after, 1) })}
                </span>
              )}
            </dt>
            <dd><strong>{signed(e.change_t)}</strong></dd>
          </Fragment>
        ))}
        <dt>{d("live.impactTotal", { h: number(preview.remaining_hours, 1) })}</dt>
        <dd><strong>{signed(total)}</strong></dd>
        {preview.from_loader_id ? (
          <>
            <dt>{d("live.impactMatch", { loader: name(preview.from_loader_id) })}</dt>
            <dd>{mf(preview.from_match_before)} → <strong>{mf(preview.from_match_after)}</strong></dd>
          </>
        ) : null}
        <dt>{d("live.impactMatch", { loader: name(preview.to_loader_id) })}</dt>
        <dd>{mf(preview.to_match_before)} → <strong>{mf(preview.to_match_after)}</strong></dd>
      </dl>
      {full ? (
        <p className="dp-muted">{d("live.impactAtLimit", { loader: name(full.loader_id), limit: number(full.loading_limit_per_hour, 1) })}</p>
      ) : null}
      {loss ? <MessageBar tone="warning">{d("live.impactWorse", { t: number(loss) })}</MessageBar> : null}
      {cycles.length ? (
        <p className="dp-muted">
          {d("live.impactCycles", {
            list: cycles.map((e) => `${name(e.loader_id)} ${cycleShort(d, number, e.cycle_min, e.cycle_source)}`).join("; "),
          })}
          {anyMinimum ? ` ${d("live.impactRouteMin")}` : ""}
        </p>
      ) : null}
      <p className="dp-muted">{d("live.impactNote")}</p>
    </div>
  );
}

function MovePanel({ shiftId, truck, lanes, canDispatchRole, isCurrent, zone, onClose, onMoved }) {
  const { d, errorText } = useDispatchText();
  const [target, setTarget] = useState("");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const asked = useRef(null);
  const first = useRef(null);
  const blocked = BLOCKED.has(truck.stage);
  const canMove = canDispatchRole && isCurrent;
  const choices = lanes.filter((lane) => lane.loader_equipment_id !== truck.loader_equipment_id);

  useEffect(() => {
    first.current?.focus();
  }, [truck.truck_equipment_id]);

  const choose = async (value) => {
    setTarget(value);
    setPreview(null);
    setError(null);
    asked.current = value;
    if (!value || value === "off") return;
    try {
      const result = await previewMove(shiftId, { truck_equipment_id: truck.truck_equipment_id, loader_equipment_id: Number(value) });
      if (asked.current === value) setPreview(result);
    } catch (failure) {
      if (asked.current === value) setError(errorText(failure));
    }
  };

  const move = async (event) => {
    event.preventDefault();
    if (!target) return;
    setSaving(true);
    setError(null);
    const to = target === "off" ? null : Number(target);
    try {
      await moveTruck(shiftId, { truck_equipment_id: truck.truck_equipment_id, loader_equipment_id: to, reason: reason.trim() || null });
      onMoved({
        truckId: truck.truck_equipment_id,
        truck: truck.truck,
        from: truck.loader_equipment_id ?? null,
        fromName: truck.loader,
        to,
        toName: to === null ? null : lanes.find((lane) => lane.loader_equipment_id === to)?.loader,
      });
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  const toName = target && target !== "off" ? lanes.find((lane) => String(lane.loader_equipment_id) === target)?.loader : null;

  return (
    <aside className="dp-panel" aria-label={d("live.panelTitle", { truck: truck.truck })}
      onKeyDown={(event) => { if (event.key === "Escape") onClose(); }}>
      <div className="dp-panel__head">
        <h2 className="dp-panel__title">{d("live.panelTitle", { truck: truck.truck })}</h2>
        <button type="button" className="dp-icon-btn" aria-label={d("common.close")} onClick={onClose} ref={canMove && !blocked ? undefined : first}>
          <CloseIcon fontSize="small" aria-hidden="true" />
        </button>
      </div>
      <form onSubmit={move}>
        <div className="dp-panel__body">
          <dl className="dp-kv">
            <dt>{d("live.now")}</dt>
            <dd><StageLabel stage={truck.stage} estimated={truck.estimated} /></dd>
            <dt>{d("plan.loader")}</dt>
            <dd>{truck.loader || d("live.noLoader")}</dd>
            {truck.driver ? (<><dt>{d("live.driver")}</dt><dd>{truck.driver}</dd></>) : null}
            {truck.last_load_at ? (<><dt>{d("live.lastLoad")}</dt><dd>{hm(truck.last_load_at, zone)} · {d("live.tripsN", { n: truck.trips })}</dd></>) : null}
            {truck.reason ? (<><dt>{d("delays.reason")}</dt><dd>{truck.reason}{truck.note ? ` · ${truck.note}` : ""}</dd></>) : null}
          </dl>
          {!canMove ? <MessageBar>{d(canDispatchRole ? "live.pastShift" : "live.readOnly")}</MessageBar> : blocked ? (
            <MessageBar tone="warning" action={<Link to={`/app/dispatch/delays?shift=${shiftId}`}>{d("live.openDelays")}</Link>}>
              {d("live.blocked")}
            </MessageBar>
          ) : (
            <>
              <Field label={d("live.moveTo")}>
                {(props) => (
                  <select {...props} ref={first} className="dp-select" value={target} onChange={(event) => choose(event.target.value)} required>
                    <option value="">{d("live.chooseLoader")}</option>
                    {choices.map((lane) => (
                      <option key={lane.loader_equipment_id} value={String(lane.loader_equipment_id)}>
                        {lane.loader} · {lane.material || d("common.none")} · {d("live.trucksN", { n: lane.trucks.length })}
                      </option>
                    ))}
                    {truck.loader_equipment_id ? <option value="off">{d("live.takeOff")}</option> : null}
                  </select>
                )}
              </Field>
              <Field label={d("live.reason")} hint={d("live.reasonHint")}>
                {(props) => (
                  <textarea {...props} className="dp-textarea" maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} />
                )}
              </Field>
              {target && target !== "off" && !preview && !error ? <div className="dp-empty">{d("common.loading")}</div> : null}
              {preview ? <Impact preview={preview} lanes={lanes} /> : null}
              {toName ? <MessageBar>{d("live.driverMessage", { truck: truck.truck, loader: toName })}</MessageBar> : null}
            </>
          )}
          {error ? <MessageBar tone="error">{error}</MessageBar> : null}
        </div>
        <div className="dp-panel__foot">
          {canMove && !blocked ? (
            <button type="submit" className="dp-btn dp-btn--primary" disabled={saving || !target || (target !== "off" && !preview)}>
              <SwapHorizOutlinedIcon fontSize="inherit" aria-hidden="true" /> {target === "off" ? d("live.takeOffButton") : d("live.moveButton")}
            </button>
          ) : null}
          <button type="button" className="dp-btn dp-btn--outline" onClick={onClose}>{d("common.cancel")}</button>
        </div>
      </form>
    </aside>
  );
}

function feedText(item, d) {
  switch (item.kind) {
    case "load":
      return d("live.feed.load", { truck: item.truck || "", loader: item.loader || "", material: item.material || "" });
    case "dump":
      return d("live.feed.dump", { truck: item.truck || "" });
    case "delay_start":
      return d("live.feed.delayStart", { unit: item.equipment || "", reason: item.reason || "" });
    case "delay_end":
      return d("live.feed.delayEnd", { unit: item.equipment || "", reason: item.reason || "" });
    case "move":
      return item.loader
        ? d("live.feed.move", { truck: item.truck || "", loader: item.loader })
        : d("live.feed.moveOff", { truck: item.truck || "" });
    case "note":
      return d("live.feed.note", { text: item.text || "" });
    case "alert":
      return d("live.feed.alert", { rule: d(`alerts.names.${item.rule_key}`), label: item.subject || "" });
    default:
      return item.kind;
  }
}

function EventFeed({ items, zone }) {
  const { d } = useDispatchText();
  return (
    <section className="dp-card">
      <div className="dp-card__head"><h2 className="dp-h2">{d("live.feedTitle")}</h2></div>
      {!items.length ? <div className="dp-empty">{d("live.feedEmpty")}</div> : (
        <ol className="dp-feed" aria-live="polite" aria-relevant="additions">
          {items.map((item) => (
            <li key={item.id} className={item.void ? "dp-feed__void" : undefined}>
              <time dateTime={item.at}>{hm(item.at, zone)}</time>
              <span>
                {feedText(item, d)}
                {item.void ? <> <Chip tone="bad">{d("live.voided")}</Chip></> : null}
                <span className="dp-feed__meta">
                  {item.source ? d(`trips.sources.${item.source}`) : ""}
                  {item.source && item.who ? " · " : ""}
                  {item.who || ""}
                  {item.reason && item.kind === "move" ? ` · ${item.reason}` : ""}
                </span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function DispatchLive() {
  const { d, errorText, number } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const choice = useShiftChoice("current");
  const { shift, zone } = choice;
  const shiftId = shift?.id || null;
  const canMove = canDispatch(user?.role);

  const [feed, setFeed] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [moved, setMoved] = useState(null);
  const [notice, setNotice] = useState(null);
  const [alertKey, setAlertKey] = useState(0);
  const cursor = useRef(null);
  const feedShift = useRef(null);
  const wanted = useRef(null);
  const lastAlerts = useRef(null);

  useEffect(() => {
    wanted.current = shiftId;
  }, [shiftId]);

  const loader = useCallback(async () => {
    if (!shiftId) return null;
    const fresh = feedShift.current !== shiftId;
    const result = await getLive(shiftId, fresh ? null : cursor.current);
    if (wanted.current !== null && wanted.current !== shiftId) return result;
    feedShift.current = shiftId;
    cursor.current = result.events.cursor;
    setFeed((previous) => mergeEvents(fresh ? [] : previous, result.events.items));
    if (lastAlerts.current !== result.kpis.alerts_active) {
      lastAlerts.current = result.kpis.alerts_active;
      setAlertKey((key) => key + 1);
    }
    return result;
  }, [shiftId]);

  const live = usePolling(loader, shift?.is_current ? POLL_MS : null);
  const data = live.data && live.data.shift.id === shiftId ? live.data : null;

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("live.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  const lanes = data?.lanes || [];
  const idle = data?.idle || [];
  let selected = null;
  for (const lane of lanes) {
    const found = lane.trucks.find((truck) => truck.truck_equipment_id === selectedId);
    if (found) selected = { ...found, loader_equipment_id: lane.loader_equipment_id, loader: lane.loader };
  }
  if (!selected) {
    const row = idle.find((truck) => truck.truck_equipment_id === selectedId);
    if (row) selected = { ...row, stage: row.state, estimated: false, trips: 0, loader_equipment_id: null, loader: null };
  }

  const select = (truck) => {
    setNotice(null);
    setSelectedId(truck ? truck.truck_equipment_id : null);
  };

  const afterMove = (info) => {
    setSelectedId(null);
    setMoved(info);
    setNotice(null);
    live.reload();
  };

  const undo = async () => {
    const info = moved;
    setMoved(null);
    try {
      await moveTruck(shiftId, { truck_equipment_id: info.truckId, loader_equipment_id: info.from, reason: d("live.undoReason") });
      setNotice({ tone: "success", text: d("live.undone", { truck: info.truck }) });
      live.reload();
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    }
  };

  const k = data?.kpis;
  const pair = (done, plan, unit = "") =>
    `${done === null || done === undefined ? d("common.none") : number(done)}${unit} / ${plan === null || plan === undefined ? d("common.none") : number(plan)}${unit}`;

  return (
    <DispatchPage
      title={d("live.title")}
      subtitle={shift ? shiftLabel(shift, zone, d) : null}
    >
      <CommandBar
        label={d("live.commands")}
        meta={
          <span className="dp-live-meta">
            <LiveClock zone={zone} />
            {data && shift?.is_current ? <span>{d("live.left", { time: duration(data.remaining_min, d) })}</span> : null}
            <ShiftPicker choice={choice} />
          </span>
        }
      >
        {canMove ? (
          <>
            <CmdButton primary icon={SwapHorizOutlinedIcon} disabled={!selected} onClick={() => document.getElementById("dp-live-side")?.querySelector("select, button")?.focus()}>
              {d("live.moveTruck")}
            </CmdButton>
            <Link className="dp-btn" to={shiftId ? `/app/dispatch/delays?shift=${shiftId}` : "/app/dispatch/delays"}>
              <PauseCircleOutlinedIcon fontSize="inherit" aria-hidden="true" /> {d("live.recordDelay")}
            </Link>
            <Link className="dp-btn" to={shiftId ? `/app/dispatch/trips?shift=${shiftId}` : "/app/dispatch/trips"}>
              <PostAddOutlinedIcon fontSize="inherit" aria-hidden="true" /> {d("live.addTrip")}
            </Link>
          </>
        ) : null}
      </CommandBar>

      {choice.error ? <MessageBar tone="error">{errorText(choice.error)}</MessageBar> : null}
      {live.error ? <MessageBar tone={data ? "warning" : "error"}>{data ? d("live.stale", { time: live.at ? hm(live.at.toISOString(), zone) : "" }) : errorText(live.error)}</MessageBar> : null}
      {moved ? (
        <MessageBar tone="success" action={<CmdButton variant="outline" onClick={undo}>{d("live.undo")}</CmdButton>}>
          {moved.to === null ? d("live.takenOff", { truck: moved.truck }) : d("live.movedText", { truck: moved.truck, loader: moved.toName || "" })}
        </MessageBar>
      ) : null}
      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}
      {shift && !shift.is_current ? <MessageBar>{d("live.notCurrent")}</MessageBar> : null}
      {!data && shiftId && !live.error ? <div className="dp-empty">{d("common.loading")}</div> : null}

      {data ? (
        <>
          <div className="dp-kpis">
            <div className="dp-kpi"><span className="dp-kpi__label">{d("live.kpi.trips")}</span><strong className="dp-kpi__value">{pair(k.trips, k.so_far_trips)}</strong><span className="dp-kpi__source">{d("live.kpi.soFar")}</span></div>
            <div className="dp-kpi"><span className="dp-kpi__label">{d("live.kpi.tonnes")}</span><strong className="dp-kpi__value">{pair(k.done_t, k.so_far_t)}</strong><span className="dp-kpi__source">{d("live.kpi.nominal")}</span></div>
            <div className="dp-kpi"><span className="dp-kpi__label">{d("live.kpi.trucks")}</span><strong className="dp-kpi__value">{k.trucks_working} / {k.trucks_total}</strong><span className="dp-kpi__source">{d("live.kpi.trucksNote")}</span></div>
            <div className="dp-kpi"><span className="dp-kpi__label">{d("live.kpi.alerts")}</span><strong className="dp-kpi__value">{k.alerts_active ? <Chip tone="bad">{k.alerts_active}</Chip> : 0}</strong><span className="dp-kpi__source">{d("live.kpi.alertsNote")}</span></div>
            <div className="dp-kpi"><span className="dp-kpi__label">{d("overview.avgCycle")}</span><strong className="dp-kpi__value">{k.avg_cycle === null ? d("common.none") : `${number(k.avg_cycle, 1)} ${d("common.minutes")}`}</strong><span className="dp-kpi__source">{d("overview.source.cycle")}</span></div>
            <div className="dp-kpi"><span className="dp-kpi__label">{d("overview.forecast")}</span><strong className="dp-kpi__value">{k.forecast_t === null ? d("common.none") : `≈ ${number(k.forecast_t)} ${d("common.t")}`}</strong><span className="dp-kpi__source">{k.planned_t ? d("overview.forecastVsPlan", { plan: number(k.planned_t) }) : d("overview.forecastRule")}</span></div>
          </div>

          <div className="dp-split">
            <div className="dp-split__main">
              {!lanes.length ? (
                <MessageBar tone="warning" action={<Link to={`/app/dispatch/plan?shift=${shiftId}`}>{d("overview.openPlan")}</Link>}>{d("live.noLanes")}</MessageBar>
              ) : (
                <div className="dp-lanes">
                  {lanes.map((lane) => (
                    <Lane key={lane.loader_equipment_id} lane={lane} selectedId={selectedId} onSelect={select} />
                  ))}
                </div>
              )}
              <IdleArea idle={idle} selectedId={selectedId} onSelect={select} />
              {data.support.length ? (
                <section className="dp-card">
                  <div className="dp-card__head"><h2 className="dp-h2">{d("live.support")}</h2></div>
                  <div className="dp-card__body dp-chips">
                    {data.support.map((unit) => (
                      <Chip key={unit.equipment_id} tone={unit.in_delay ? "warn" : undefined}>
                        {unit.code} · {d(`classes.${unit.equipment_class}`)}{unit.in_delay ? ` · ${d("live.stages.delay")}` : ""}
                      </Chip>
                    ))}
                  </div>
                </section>
              ) : null}
            </div>
            <div className="dp-split__side" id="dp-live-side">
              {selected ? (
                <MovePanel
                  key={selected.truck_equipment_id}
                  shiftId={shiftId}
                  truck={selected}
                  lanes={lanes}
                  canDispatchRole={canMove}
                  isCurrent={Boolean(shift?.is_current)}
                  zone={zone}
                  onClose={() => setSelectedId(null)}
                  onMoved={afterMove}
                />
              ) : (
                <>
                  <AlertList shiftId={shiftId} zone={zone} canAck={canMove} reloadKey={alertKey} />
                  <EventFeed items={feed} zone={zone} />
                </>
              )}
            </div>
          </div>
        </>
      ) : null}
    </DispatchPage>
  );
}
