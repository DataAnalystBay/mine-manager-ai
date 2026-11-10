import { NavLink, Outlet } from "react-router-dom";
import AddIcon from "@mui/icons-material/Add";
import PropaneTankOutlinedIcon from "@mui/icons-material/PropaneTankOutlined";
import ListIcon from "@mui/icons-material/FormatListBulleted";
import LocalShippingOutlinedIcon from "@mui/icons-material/LocalShippingOutlined";

import useFuelText from "../useFuelText";
import useOnline from "../useOnline";
import "../fuel.css";

/*
 * Phone shell for M1–M6 (Target Design): full screen, big touch
 * targets, bottom menu. End of shift opens from Today.
 */

function PhoneLayout() {
  const { t } = useFuelText();
  const online = useOnline();

  return (
    <div className="fuel-phone">
      <Outlet context={{ online }} />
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
        </NavLink>
      </nav>
    </div>
  );
}

export default PhoneLayout;
