import { useCallback, useEffect, useState } from "react";

import {
  createFeedKey,
  getWialon,
  listFeedEvents,
  listFeedKeys,
  revokeFeedKey,
  saveWialon,
  testWialon,
} from "../../api/fuelApi";
import { API_URL } from "../../config/apiConfig";
import useFuelText from "./useFuelText";

/*
 * Fuel Setup → Connectors (Phase 5): the open data feed (keys and what
 * was received) and the Wialon telematics connector. Administrators set
 * them up; Mine Managers see what was received.
 */

const FEED_ENDPOINTS = [
  ["fills", "external_id, unit, tank, litres, hour_meter | odometer, time, attendant, note"],
  ["tank-levels", "external_id, tank, cm | litres, time"],
  ["telematics", "external_id, unit, engine_hours, odometer_km, fuel_level_l, time"],
];

const row = { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, fontSize: 13, padding: "6px 0", borderBottom: "1px solid #eef2f7" };
const code = { fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace", fontSize: 12, wordBreak: "break-all" };

function Message({ message }) {
  if (!message) return null;
  return (
    <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}>
      <span>{message.text}</span>
    </div>
  );
}

/* ---------------- Sources ---------------- */

function SourcesCard({ keys, wialon }) {
  const { t } = useFuelText();
  const feedOn = (keys || []).some((key) => !key.revoked_at);
  const wialonState = wialon?.exists && wialon.enabled ? wialon.status : null;
  const sources = [
    ["manual", true],
    ["excel", true],
    ["feed", feedOn],
    ["wialon", Boolean(wialonState)],
  ];
  return (
    <div className="fuel-card">
      <h2 className="fuel-section-title">{t("con.sourcesTitle")}</h2>
      {sources.map(([key, on]) => (
        <div key={key} style={row}>
          <span>{t(`con.sources.${key}`)}</span>
          {key === "wialon" && wialonState ? (
            <span className={`fuel-pill ${wialonState === "ok" ? "is-green" : wialonState === "error" ? "is-red" : "is-gray"}`}>
              {t(`con.wialon.statuses.${wialonState}`)}
            </span>
          ) : (
            <span className={`fuel-pill ${on ? "is-green" : "is-gray"}`}>{on ? t("con.on") : t("con.off")}</span>
          )}
        </div>
      ))}
    </div>
  );
}

/* ---------------- Open data feed ---------------- */

function FeedCard({ keys, onChanged }) {
  const { t, dateTime, errorText } = useFuelText();
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState(null);
  const [copied, setCopied] = useState(false);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  const create = async (event) => {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      const created = await createFeedKey(name.trim());
      setFresh(created);
      setCopied(false);
      setName("");
      onChanged();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (key) => {
    if (!window.confirm(t("con.feed.revokeConfirm"))) return;
    setMessage(null);
    try {
      await revokeFeedKey(key.id);
      if (fresh?.id === key.id) setFresh(null);
      onChanged();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    }
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(fresh.key);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="fuel-card" style={{ gap: 12 }}>
      <h2 className="fuel-section-title">{t("con.feed.title")}</h2>
      <p className="fuel-note" style={{ margin: 0 }}>{t("con.feed.text")}</p>
      <Message message={message} />

      <form onSubmit={create} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
        <label className="fuel-field" style={{ flex: "1 1 220px" }}>{t("con.feed.keyName")}
          <input className="fuel-input" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        </label>
        <button type="submit" className="fuel-btn is-primary" disabled={busy || !name.trim()}>{t("con.feed.newKey")}</button>
      </form>

      {fresh ? (
        <div className="fuel-alert is-orange" role="status" style={{ display: "grid", gap: 8 }}>
          <strong>{t("con.feed.shownOnce")}</strong>
          <span style={code}>{fresh.key}</span>
          <div>
            <button type="button" className="fuel-btn" onClick={copy}>{copied ? t("con.feed.copied") : t("con.feed.copy")}</button>
          </div>
        </div>
      ) : null}

      {keys && keys.length ? (
        <div className="fuel-table-wrap">
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("con.feed.cols.name")}</th>
                <th>{t("con.feed.cols.prefix")}</th>
                <th>{t("con.feed.cols.created")}</th>
                <th>{t("con.feed.cols.used")}</th>
                <th>{t("con.feed.cols.status")}</th>
                <th aria-label={t("con.feed.revoke")} />
              </tr>
            </thead>
            <tbody>
              {keys.map((key) => (
                <tr key={key.id}>
                  <td>{key.name}<div className="fuel-row-sub">{key.created_by_name || ""}</div></td>
                  <td style={code}>{key.key_prefix}…</td>
                  <td>{dateTime(key.created_at)}</td>
                  <td>{key.last_used_at ? dateTime(key.last_used_at) : t("con.feed.never")}</td>
                  <td>
                    <span className={`fuel-pill ${key.revoked_at ? "is-gray" : "is-green"}`}>
                      {key.revoked_at ? t("con.feed.revoked") : t("con.feed.active")}
                    </span>
                  </td>
                  <td>
                    {!key.revoked_at ? (
                      <button type="button" className="fuel-btn" onClick={() => revoke(key)}>{t("con.feed.revoke")}</button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="fuel-note" style={{ margin: 0 }}>{keys ? t("con.feed.noKeys") : t("common.loading")}</p>
      )}

      <div>
        <h3 className="fuel-section-title" style={{ fontSize: 13 }}>{t("con.feed.endpoints")}</h3>
        <p className="fuel-note" style={{ marginTop: 0 }}>{t("con.feed.docs")}</p>
        {FEED_ENDPOINTS.map(([path, fields]) => (
          <div key={path} style={{ ...row, display: "grid", gap: 2, justifyContent: "stretch" }}>
            <span style={code}>POST {API_URL}/fuel/feed/v1/{path}</span>
            <span className="fuel-row-sub">{t("con.feed.fields")}: <span style={code}>{fields}</span></span>
          </div>
        ))}
        <p className="fuel-note">{t("con.feed.time")}</p>
      </div>
    </div>
  );
}

/* ---------------- Wialon ---------------- */

function WialonCard({ wialon, onSaved }) {
  const { t, n, dateTime, errorText } = useFuelText();
  const [form, setForm] = useState(() => ({
    host: wialon.host || "",
    token: "",
    match_by: wialon.match_by || "name",
    fuel_sensor: wialon.fuel_sensor || "",
    enabled: wialon.exists ? wialon.enabled : true,
  }));
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const saved = await saveWialon({ ...form, token: form.token.trim() || null, fuel_sensor: form.fuel_sensor.trim() || null });
      setForm({ ...form, token: "" });
      setMessage({ kind: "ok", text: t("con.wialon.saved") });
      onSaved(saved);
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const result = await testWialon();
      const lines = [t("con.wialon.testOk", { units: result.units, matched: result.matched })];
      if (result.unmatched?.length) lines.push(t("con.wialon.unmatched", { names: result.unmatched.join(", ") }));
      setMessage({ kind: "ok", text: lines.join(" ") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
      getWialon().then(onSaved).catch(() => undefined);
    }
  };

  const status = wialon.status || "new";
  return (
    <form className="fuel-card" onSubmit={save} style={{ gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <h2 className="fuel-section-title" style={{ margin: 0 }}>{t("con.wialon.title")}</h2>
        {wialon.exists ? (
          <span className={`fuel-pill ${status === "ok" ? "is-green" : status === "error" ? "is-red" : "is-gray"}`}>
            {t(`con.wialon.statuses.${status}`)}
          </span>
        ) : null}
      </div>
      <p className="fuel-note" style={{ margin: 0 }}>{t("con.wialon.text")}</p>
      {!wialon.key_configured ? <div className="fuel-alert is-orange"><span>{t("con.wialon.noKey")}</span></div> : null}
      {wialon.exists && wialon.last_error ? (
        <div className="fuel-alert is-red"><span>{errorText({ fuelCode: wialon.last_error, userMessage: wialon.last_error })}</span></div>
      ) : null}
      <Message message={message} />

      <div className="fuel-form-grid">
        <label className="fuel-field">{t("con.wialon.host")}
          <input className="fuel-input" value={form.host} placeholder={wialon.default_host} onChange={set("host")} maxLength={255} />
        </label>
        <label className="fuel-field">{t("con.wialon.token")}
          <input
            className="fuel-input"
            type="password"
            autoComplete="off"
            value={form.token}
            placeholder={wialon.token_set ? t("con.wialon.tokenNew") : ""}
            onChange={set("token")}
            maxLength={200}
          />
          {wialon.token_set ? <span className="fuel-row-sub">{t("con.wialon.tokenSet")}</span> : null}
        </label>
        <label className="fuel-field">{t("con.wialon.matchBy")}
          <select className="fuel-input" value={form.match_by} onChange={set("match_by")}>
            <option value="name">{t("con.wialon.matchName")}</option>
            <option value="id">{t("con.wialon.matchId")}</option>
          </select>
        </label>
        <label className="fuel-field">{t("con.wialon.sensor")}
          <input className="fuel-input" value={form.fuel_sensor} onChange={set("fuel_sensor")} maxLength={120} />
        </label>
      </div>
      <label className="fuel-check">
        <input type="checkbox" checked={form.enabled} onChange={set("enabled")} />
        {t("con.wialon.enabled")}
      </label>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button type="submit" className="fuel-btn is-primary" disabled={busy || !wialon.key_configured}>{t("con.wialon.save")}</button>
        <button type="button" className="fuel-btn" onClick={test} disabled={busy || !wialon.exists}>{t("con.wialon.test")}</button>
      </div>
      <div className="fuel-note" style={{ display: "grid", gap: 4 }}>
        <span>{wialon.last_sync_at ? t("con.wialon.lastSync", { at: dateTime(wialon.last_sync_at) }) : t("con.wialon.never")}</span>
        {wialon.readings_24h ? <span>{t("con.wialon.recent", { n: n(wialon.readings_24h, 0), units: wialon.units_24h })}</span> : null}
        <span style={code}>{t("con.wialon.syncNote")}</span>
      </div>
    </form>
  );
}

/* ---------------- Received ---------------- */

function EventsCard({ events }) {
  const { t, raw, dateTime, errorText } = useFuelText();
  const reasons = raw("con.events.reasons") || {};
  const reasonText = (reason) =>
    reason ? (typeof reasons === "object" && reasons[reason]) || errorText({ fuelCode: reason, userMessage: reason }) : "";
  return (
    <div className="fuel-card">
      <h2 className="fuel-section-title">{t("con.events.title")}</h2>
      {events && events.length ? (
        <div className="fuel-table-wrap">
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("con.events.cols.at")}</th>
                <th>{t("con.events.cols.kind")}</th>
                <th>{t("con.events.cols.id")}</th>
                <th>{t("con.events.cols.status")}</th>
                <th>{t("con.events.cols.reason")}</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id}>
                  <td>{dateTime(event.received_at)}</td>
                  <td>{t(`con.events.kinds.${event.kind}`)}</td>
                  <td style={code}>{event.external_id}</td>
                  <td>
                    <span className={`fuel-pill ${event.status === "accepted" ? "is-green" : "is-red"}`}>
                      {t(`con.events.statuses.${event.status}`)}
                    </span>
                  </td>
                  <td>{reasonText(event.reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="fuel-note" style={{ margin: 0 }}>{events ? t("con.events.none") : t("common.loading")}</p>
      )}
    </div>
  );
}

/* ---------------- Tab ---------------- */

function ConnectorsTab({ isAdmin }) {
  const { t, errorText } = useFuelText();
  const [keys, setKeys] = useState(null);
  const [wialon, setWialon] = useState(null);
  const [events, setEvents] = useState(null);
  const [error, setError] = useState(null);

  const loadKeys = useCallback(() => listFeedKeys().then(setKeys).catch((err) => setError(errorText(err))), [errorText]);
  const loadEvents = useCallback(() => listFeedEvents().then(setEvents).catch(() => setEvents([])), []);

  useEffect(() => {
    loadEvents();
    if (!isAdmin) return;
    loadKeys();
    getWialon().then(setWialon).catch((err) => setError(errorText(err)));
  }, [isAdmin, loadKeys, loadEvents, errorText]);

  return (
    <div className="fuel-stack">
      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}
      {!isAdmin ? <div className="fuel-alert is-blue"><span>{t("con.readOnly")}</span></div> : null}
      {isAdmin ? (
        <div className="fuel-grid">
          <SourcesCard keys={keys} wialon={wialon} />
          <FeedCard keys={keys} onChanged={() => { loadKeys(); loadEvents(); }} />
        </div>
      ) : null}
      {isAdmin && wialon ? <WialonCard key={wialon.exists ? "saved" : "new"} wialon={wialon} onSaved={setWialon} /> : null}
      <EventsCard events={events} />
    </div>
  );
}

export default ConnectorsTab;
