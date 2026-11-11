import { useOutletContext } from "react-router-dom";
import WifiOffIcon from "@mui/icons-material/WifiOff";
import useFuelText from "../useFuelText";

/* Dark phone header with the signal state and fills waiting to send (M1–M6). */

function PhoneHeader({ title, sub, online, children }) {
  const { t } = useFuelText();
  const context = useOutletContext() || {};
  const waiting = context.queue?.length || 0;

  let label = online ? t("phone.online") : t("phone.offline");
  if (waiting) label = online ? t("off.onlineWaiting", { n: waiting }) : t("off.offlineWaiting", { n: waiting });

  return (
    <header className="fuel-phone__header">
      <div className="fuel-phone__header-row">
        <div>
          <h1 className="fuel-phone__title">{title}</h1>
          {sub ? <div className="fuel-phone__sub">{sub}</div> : null}
        </div>
        <span className={`fuel-phone__signal${online ? "" : " is-offline"}${waiting ? " is-waiting" : ""}`} role="status">
          {online ? null : <WifiOffIcon sx={{ fontSize: 14 }} aria-hidden="true" />}
          {label}
        </span>
      </div>
      {children}
    </header>
  );
}

export default PhoneHeader;
