import WifiOffIcon from "@mui/icons-material/WifiOff";
import useFuelText from "../useFuelText";

/* Dark phone header with the signal state (Target Design M1–M4). */

function PhoneHeader({ title, sub, online, children }) {
  const { t } = useFuelText();

  return (
    <header className="fuel-phone__header">
      <div className="fuel-phone__header-row">
        <div>
          <h1 className="fuel-phone__title">{title}</h1>
          {sub ? <div className="fuel-phone__sub">{sub}</div> : null}
        </div>
        <span className={`fuel-phone__signal${online ? "" : " is-offline"}`} role="status">
          {online ? null : <WifiOffIcon sx={{ fontSize: 14 }} aria-hidden="true" />}
          {online ? t("phone.online") : t("phone.offline")}
        </span>
      </div>
      {children}
    </header>
  );
}

export default PhoneHeader;
