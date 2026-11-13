import MonitorHeartOutlinedIcon from "@mui/icons-material/MonitorHeartOutlined";
import AssignmentTurnedInOutlinedIcon from "@mui/icons-material/AssignmentTurnedInOutlined";
import SourceOutlinedIcon from "@mui/icons-material/SourceOutlined";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import HistoryOutlinedIcon from "@mui/icons-material/HistoryOutlined";
import CategoryOutlinedIcon from "@mui/icons-material/CategoryOutlined";
import MenuBookOutlinedIcon from "@mui/icons-material/MenuBookOutlined";

/*
 * Data Management navigation (Target Design v1). Groups: Monitor, Work
 * with data, Reference. Only a group's first item carries its sectionKey.
 * /app/data itself sends people to My work or Data health by role.
 */
const dataNavItems = [
  {
    labelKey: "data.nav.myWork",
    path: "/app/data/my-work",
    icon: AssignmentTurnedInOutlinedIcon,
    sectionKey: "data.nav.monitor",
  },
  {
    labelKey: "data.nav.overview",
    path: "/app/data/health",
    icon: MonitorHeartOutlinedIcon,
  },
  {
    labelKey: "data.nav.sources",
    path: "/app/data/sources",
    icon: SourceOutlinedIcon,
  },
  {
    labelKey: "data.nav.imports",
    path: "/app/data/imports",
    icon: UploadFileOutlinedIcon,
    sectionKey: "data.nav.work",
  },
  {
    labelKey: "data.nav.quality",
    path: "/app/data/quality",
    icon: FactCheckOutlinedIcon,
  },
  {
    labelKey: "data.nav.history",
    path: "/app/data/history",
    icon: HistoryOutlinedIcon,
  },
  {
    labelKey: "data.nav.masterData",
    path: "/app/data/master-data",
    icon: CategoryOutlinedIcon,
    sectionKey: "data.nav.reference",
  },
  {
    labelKey: "data.nav.kpis",
    path: "/app/data/kpis",
    icon: MenuBookOutlinedIcon,
  },
];

export default dataNavItems;
