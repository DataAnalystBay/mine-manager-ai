import LocalShippingIcon from "@mui/icons-material/LocalShipping";
import TuneIcon from "@mui/icons-material/Tune";

/*
 * Mine Dispatch navigation (Target Design v1, shared sidebar).
 * Groups from the canvas: Operations, Records, Analysis and reports,
 * Setup. Only pages that exist are listed; later phases add the rest
 * (docs/dispatch/DISPATCH_TECH_PLAN_V1.md, section 7).
 */
const dispatchNavItems = [
  {
    labelKey: "dispatch.nav.home",
    path: "/app/dispatch",
    icon: LocalShippingIcon,
    end: true,
    sectionKey: "dispatch.nav.operations",
  },
  {
    labelKey: "dispatch.nav.setupPage",
    path: "/app/dispatch/setup",
    icon: TuneIcon,
    sectionKey: "dispatch.nav.setup",
  },
];

export default dispatchNavItems;
