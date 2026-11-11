import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import AddIcon from "@mui/icons-material/Add";
import UploadFileOutlinedIcon from "@mui/icons-material/UploadFileOutlined";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";

import {
  createDefaults,
  getDataSources,
  getSettings,
  getSetupSummary,
  listDispatchEquipment,
  listMaterials,
} from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { isAdministratorRole } from "../../utils/fuelRoles";
import { CmdButton, CommandBar, DispatchPage, MessageBar, PivotTabs } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";
import AlertsTab from "./setup/AlertsTab";
import EquipmentTab from "./setup/EquipmentTab";
import MaterialsTab from "./setup/MaterialsTab";
import PointsTab from "./setup/PointsTab";
import ReasonsTab from "./setup/ReasonsTab";
import ShiftsTab from "./setup/ShiftsTab";
import SideCards from "./setup/SideCards";

/*
 * 08 Dispatch setup (Target Design v1, stable board).
 * Tabs: equipment, points and routes, materials and factors, shifts and
 * crews, delay reasons, alert rules; data sources and licence on the
 * right. Everyone with a desktop role can read it; only administrators
 * change it.
 */

const TABS = ["equipment", "points", "materials", "shifts", "reasons", "alerts"];

// The panel the command bar's "Add" opens on each tab.
const ADD_PANEL = {
  equipment: "equipment",
  points: "point",
  materials: "material",
  shifts: "crew",
  reasons: "reason",
  alerts: null,
};

const TAB_COMPONENTS = {
  equipment: EquipmentTab,
  points: PointsTab,
  materials: MaterialsTab,
  shifts: ShiftsTab,
  reasons: ReasonsTab,
  alerts: AlertsTab,
};

function DispatchSetup() {
  const { d, errorText } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading: modulesLoading } = useModules();
  const [params, setParams] = useSearchParams();
  const [panel, setPanel] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [notice, setNotice] = useState(null);
  const [creating, setCreating] = useState(false);

  const isAdmin = isAdministratorRole(user?.role);
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "equipment";

  const summary = useLoad(getSetupSummary, reloadKey);
  const sources = useLoad(getDataSources, reloadKey);
  const materials = useLoad(listMaterials, reloadKey);
  const equipment = useLoad(listDispatchEquipment, reloadKey);
  const settings = useLoad(getSettings, reloadKey);

  const changeTab = (key) => {
    setPanel(null);
    setNotice(null);
    setParams({ tab: key }, { replace: true });
  };

  const saved = (message) => {
    setPanel(null);
    setNotice({ tone: "success", text: message || d("common.saved") });
    setReloadKey((key) => key + 1);
  };

  const addDefaults = async () => {
    setCreating(true);
    try {
      await createDefaults();
      saved(d("setup.defaultsCreated"));
    } catch (failure) {
      setNotice({ tone: "error", text: errorText(failure) });
    } finally {
      setCreating(false);
    }
  };

  if (!modulesLoading && !modules.dispatch) {
    return (
      <DispatchPage title={d("setup.title")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }

  const needsDefaults =
    summary.data &&
    summary.data.shift_patterns === 0 &&
    summary.data.delay_reasons === 0 &&
    summary.data.alert_rules === 0;

  const addPanel = ADD_PANEL[tab];
  const TabComponent = TAB_COMPONENTS[tab];
  const side = <SideCards sources={sources.data} coreOn={modules.core} />;

  return (
    <DispatchPage title={d("setup.title")}>
      <CommandBar label={d("setup.commands")} meta={!isAdmin ? d("common.adminOnly") : null}>
        {isAdmin && addPanel ? (
          <CmdButton primary icon={AddIcon} onClick={() => { setNotice(null); setPanel({ type: addPanel, row: null }); }}>
            {d(`setup.add.${tab}`)}
          </CmdButton>
        ) : null}
        <CmdButton icon={UploadFileOutlinedIcon} disabled title={d("setup.importLater")}>
          {d("setup.importExcel")}
        </CmdButton>
        <CmdButton icon={FileDownloadOutlinedIcon} disabled title={d("setup.importLater")}>
          {d("setup.template")}
        </CmdButton>
      </CommandBar>

      {needsDefaults ? (
        <MessageBar
          tone="warning"
          action={
            isAdmin ? (
              <CmdButton primary onClick={addDefaults} disabled={creating}>
                {d("setup.createDefaults")}
              </CmdButton>
            ) : null
          }
        >
          <strong>{d("setup.defaultsMissing")}</strong> {d("setup.defaultsMissingText")}
        </MessageBar>
      ) : null}

      {notice ? <MessageBar tone={notice.tone}>{notice.text}</MessageBar> : null}

      {tab === "equipment" ? (
        <MessageBar>
          <strong>{d("setup.sharedRegistry")}</strong> {d("setup.sharedRegistryText")}
        </MessageBar>
      ) : null}

      <PivotTabs
        label={d("setup.tabs.label")}
        tabs={TABS.map((key) => ({ key, label: d(`setup.tabs.${key}`) }))}
        value={tab}
        onChange={changeTab}
      />

      <TabComponent
        reloadKey={reloadKey}
        isAdmin={isAdmin}
        panel={panel}
        setPanel={(next) => { setNotice(null); setPanel(next); }}
        onSaved={() => saved()}
        side={side}
        materials={materials.data || []}
        equipment={equipment.data || []}
        settings={settings.data}
      />
    </DispatchPage>
  );
}

export default DispatchSetup;
