import LocalShippingIcon from "@mui/icons-material/LocalShipping";
import DashboardOutlinedIcon from "@mui/icons-material/DashboardOutlined";
import SpeedOutlinedIcon from "@mui/icons-material/SpeedOutlined";
import AssignmentOutlinedIcon from "@mui/icons-material/AssignmentOutlined";
import ReceiptLongOutlinedIcon from "@mui/icons-material/ReceiptLongOutlined";
import PauseCircleOutlinedIcon from "@mui/icons-material/PauseCircleOutlined";
import SummarizeOutlinedIcon from "@mui/icons-material/SummarizeOutlined";
import TuneIcon from "@mui/icons-material/Tune";

/*
 * Mine Dispatch navigation (Target Design v1, shared sidebar).
 * Groups from the canvas: Operations, Records, Analysis and reports,
 * Setup. Only pages that exist are listed; later phases add the rest
 * (docs/dispatch/DISPATCH_TECH_PLAN_V1.md, section 7). Excel import has
 * no menu entry: it opens from the plan, trip and delay pages.
 * As in Fuel's menu, only a group's first item carries its sectionKey.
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
    labelKey: "dispatch.nav.live",
    path: "/app/dispatch/live",
    icon: DashboardOutlinedIcon,
  },
  {
    labelKey: "dispatch.nav.plan",
    path: "/app/dispatch/plan",
    icon: AssignmentOutlinedIcon,
  },
  {
    labelKey: "dispatch.nav.trips",
    path: "/app/dispatch/trips",
    icon: ReceiptLongOutlinedIcon,
    sectionKey: "dispatch.nav.records",
  },
  {
    labelKey: "dispatch.nav.delays",
    path: "/app/dispatch/delays",
    icon: PauseCircleOutlinedIcon,
  },
  {
    labelKey: "dispatch.nav.productivity",
    path: "/app/dispatch/productivity",
    icon: SpeedOutlinedIcon,
    sectionKey: "dispatch.nav.analysis",
  },
  {
    labelKey: "dispatch.nav.report",
    path: "/app/dispatch/report",
    icon: SummarizeOutlinedIcon,
  },
  {
    labelKey: "dispatch.nav.setupPage",
    path: "/app/dispatch/setup",
    icon: TuneIcon,
    sectionKey: "dispatch.nav.setup",
  },
];

export default dispatchNavItems;
