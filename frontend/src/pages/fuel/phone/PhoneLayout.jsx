import { useCallback, useEffect, useRef, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import AddIcon from "@mui/icons-material/Add";
import PropaneTankOutlinedIcon from "@mui/icons-material/PropaneTankOutlined";
import ListIcon from "@mui/icons-material/FormatListBulleted";
import LocalShippingOutlinedIcon from "@mui/icons-material/LocalShippingOutlined";

import { createFill, getSettings, listEquipment, listTanks, listTransactions } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import useFuelText from "../useFuelText";
import useOnline from "../useOnline";
import { lastFillsFrom, phoneUserKey, writeCache } from "./fuelCache";
import { QUEUE_EVENT, flush, readMeta, readQueue } from "./offlineQueue";
import "../fuel.css";

/*
 * Phone shell for M1–M6 (Target Design): full screen, big touch
 * targets, bottom menu. Fills saved without signal wait on the phone and
 * are sent here as soon as the signal returns.
 */

function PhoneLayout() {
  const { t } = useFuelText();
  const { user } = useAuth();
  const online = useOnline();
  const userId = phoneUserKey(user);
  const [queue, setQueue] = useState(() => ({ items: readQueue(userId), meta: readMeta(userId) }));
  const [flushing, setFlushing] = useState(false);
  const busy = useRef(false);

  useEffect(() => {
    const refresh = () => setQueue({ items: readQueue(userId), meta: readMeta(userId) });
    window.addEventListener(QUEUE_EVENT, refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener(QUEUE_EVENT, refresh);
      window.removeEventListener("storage", refresh);
    };
  }, [userId]);

  const flushNow = useCallback(async () => {
    if (busy.current || !navigator.onLine) return null;
    busy.current = true;
    setFlushing(true);
    try {
      return await flush(userId, (body) => createFill(body));
    } finally {
      busy.current = false;
      setFlushing(false);
      setQueue({ items: readQueue(userId), meta: readMeta(userId) });
    }
  }, [userId]);

  // Back online (or app opened online): send what waits, refresh the cache.
  useEffect(() => {
    if (!online) return undefined;
    let active = true;
    const timer = setTimeout(() => {
      flushNow();
      // Load the screens used without signal now, so they open later.
      import("./PhoneNewFill").catch(() => undefined);
      import("./PhoneToday").catch(() => undefined);
      Promise.all([
        listEquipment({ active_only: true }),
        listTanks({ active_only: true }),
        getSettings(),
        listTransactions({ page_size: 200 }),
      ])
        .then(([equipment, tanks, settings, fills]) => {
          if (active) writeCache(userId, { equipment, tanks, settings, lastFills: lastFillsFrom(fills.items) });
        })
        .catch(() => undefined);
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [online, flushNow, userId]);

  return (
    <div className="fuel-phone">
      <Outlet context={{ online, queue: queue.items, lastSentAt: queue.meta.lastSentAt || null, flushNow, flushing }} />
      <nav className="fuel-phone__nav" aria-label={t("phone.menu")}>
        <NavLink to="/app/fuel/phone/new">
          <AddIcon aria-hidden="true" />
          {t("phone.newFill")}
        </NavLink>
        <NavLink to="/app/fuel/phone/dip">
          <PropaneTankOutlinedIcon aria-hidden="true" />
          {t("phone.dip")}
        </NavLink>
        <NavLink to="/app/fuel/phone/delivery">
          <LocalShippingOutlinedIcon aria-hidden="true" />
          {t("phone.delivery")}
        </NavLink>
        <NavLink to="/app/fuel/phone/today">
          <ListIcon aria-hidden="true" />
          {t("phone.today")}
          {queue.items.length ? <span className="fuel-phone__badge" aria-label={t("off.onlineWaiting", { n: queue.items.length })}>{queue.items.length}</span> : null}
        </NavLink>
      </nav>
    </div>
  );
}

export default PhoneLayout;
