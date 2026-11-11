import ArchiveOutlinedIcon from "@mui/icons-material/ArchiveOutlined";
import AssignmentIndOutlinedIcon from "@mui/icons-material/AssignmentIndOutlined";
import BuildOutlinedIcon from "@mui/icons-material/BuildOutlined";
import HourglassEmptyOutlinedIcon from "@mui/icons-material/HourglassEmptyOutlined";
import KeyboardReturnOutlinedIcon from "@mui/icons-material/KeyboardReturnOutlined";
import LocalShippingOutlinedIcon from "@mui/icons-material/LocalShippingOutlined";
import MoreHorizOutlinedIcon from "@mui/icons-material/MoreHorizOutlined";
import PauseCircleOutlinedIcon from "@mui/icons-material/PauseCircleOutlined";
import SwapHorizOutlinedIcon from "@mui/icons-material/SwapHorizOutlined";
import TimerOutlinedIcon from "@mui/icons-material/TimerOutlined";
import UnarchiveOutlinedIcon from "@mui/icons-material/UnarchiveOutlined";

/*
 * Truck states on 02 (canvas: each state has a name, an icon and a
 * colour, so colour is never the only signal). Without GPS every
 * moving state is an estimate from the last load and the route's cycle.
 */
export const STAGES = {
  loading: { icon: ArchiveOutlinedIcon, tone: "info" },
  hauling: { icon: LocalShippingOutlinedIcon, tone: "ok" },
  dumping: { icon: UnarchiveOutlinedIcon, tone: "ok" },
  returning: { icon: KeyboardReturnOutlinedIcon, tone: undefined },
  queue: { icon: HourglassEmptyOutlinedIcon, tone: "warn" },
  overdue: { icon: TimerOutlinedIcon, tone: "warn" },
  delay: { icon: PauseCircleOutlinedIcon, tone: "warn" },
  breakdown: { icon: BuildOutlinedIcon, tone: "bad" },
  assigned: { icon: AssignmentIndOutlinedIcon, tone: undefined },
  moving: { icon: SwapHorizOutlinedIcon, tone: "info" },
  away: { icon: MoreHorizOutlinedIcon, tone: undefined },
  not_planned: { icon: MoreHorizOutlinedIcon, tone: undefined },
  unassigned: { icon: AssignmentIndOutlinedIcon, tone: "warn" },
};

export const stageOf = (key) => STAGES[key] || STAGES.away;
