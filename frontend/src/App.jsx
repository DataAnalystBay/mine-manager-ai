import {
  Suspense,
} from "react";

import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
} from "react-router-dom";

import ProtectedRoute
  from "./components/ProtectedRoute";

import MainLayout
  from "./layout/MainLayout";

import WebsiteLayout
  from "./website/layout/WebsiteLayout";

import useAuth
  from "./hooks/useAuth";

import {
  FUEL_PHONE_HOME,
  canUseFuel,
  isFuelAttendant,
} from "./utils/fuelRoles";

import {
  DISPATCH_HOME,
} from "./utils/dispatchRoles";

import useModules
  from "./hooks/useModules";

import {
  homePathForRole,
} from "./utils/roleHome";

import {
  firstModuleHome,
} from "./layout/moduleAreas";

import {
  dispatchAppRoutes,
} from "./pages/dispatch/routes";
import { dataAppRoutes, dataPhoneRoutes } from "./pages/data/routes";
import lazyPage from "./utils/lazyPage";


/* ============================================================
   Lazy-loaded Pages
   ============================================================ */

const Login = lazyPage(
  () =>
    import(
      "./pages/Login"
    )
);

const HomePage = lazyPage(
  () => import("./website/pages/HomePage")
);

const ProductPage = lazyPage(
  () => import("./website/pages/ProductPage")
);

const ContactPage = lazyPage(
  () => import("./website/pages/ContactPage")
);


/* Fuel Management (Target Design canvas v17) */

const FuelFirstDay = lazyPage(
  () => import("./pages/fuel/FuelFirstDay")
);

const FuelTransactions = lazyPage(
  () => import("./pages/fuel/FuelTransactions")
);

const FuelSetup = lazyPage(
  () => import("./pages/fuel/FuelSetup")
);

const PhoneLayout = lazyPage(
  () => import("./pages/fuel/phone/PhoneLayout")
);

const PhoneNewFill = lazyPage(
  () => import("./pages/fuel/phone/PhoneNewFill")
);

const PhoneToday = lazyPage(
  () => import("./pages/fuel/phone/PhoneToday")
);

const PhoneDip = lazyPage(
  () => import("./pages/fuel/phone/PhoneDip")
);

const FuelTanks = lazyPage(
  () => import("./pages/fuel/FuelTanks")
);

const FuelHome = lazyPage(
  () => import("./pages/fuel/FuelHome")
);

const FuelOverview = lazyPage(
  () => import("./pages/fuel/FuelOverview")
);

const FuelConsumption = lazyPage(
  () => import("./pages/fuel/FuelConsumption")
);

const FuelAnomalies = lazyPage(
  () => import("./pages/fuel/FuelAnomalies")
);

const FuelActions = lazyPage(
  () => import("./pages/fuel/FuelActions")
);

const FuelReport = lazyPage(
  () => import("./pages/fuel/FuelReport")
);

const FuelPlanning = lazyPage(
  () => import("./pages/fuel/FuelPlanning")
);

const FuelImport = lazyPage(
  () => import("./pages/fuel/FuelImport")
);

const PhoneDelivery = lazyPage(
  () => import("./pages/fuel/phone/PhoneDelivery")
);

const PhoneShiftClose = lazyPage(
  () => import("./pages/fuel/phone/PhoneShiftClose")
);


const Dashboard = lazyPage(
  () =>
    import(
      "./pages/Dashboard"
    )
);


const UploadReports = lazyPage(
  () =>
    import(
      "./pages/UploadReports"
    )
);


const Production = lazyPage(
  () =>
    import(
      "./pages/Production"
    )
);


const Fleet = lazyPage(
  () =>
    import(
      "./pages/Fleet"
    )
);


const Plant = lazyPage(
  () =>
    import(
      "./pages/Plant"
    )
);


const Safety = lazyPage(
  () =>
    import(
      "./pages/Safety"
    )
);


const Settings = lazyPage(
  () =>
    import(
      "./pages/Settings"
    )
);


const ExecutiveReports = lazyPage(
  () =>
    import(
      "./pages/ExecutiveReports"
    )
);


const ExecutiveActions = lazyPage(
  () =>
    import(
      "./pages/ExecutiveActions"
    )
);


const SystemHealth = lazyPage(
  () =>
    import(
      "./pages/SystemHealth"
    )
);


const SupportDiagnostics = lazyPage(
  () =>
    import(
      "./pages/SupportDiagnostics"
    )
);


const UserManagement = lazyPage(
  () =>
    import(
      "./pages/UserManagement"
    )
);


const AuditTrail = lazyPage(
  () =>
    import(
      "./pages/AuditTrail"
    )
);


const SecurityConfiguration = lazyPage(
  () =>
    import(
      "./pages/SecurityConfiguration"
    )
);


/* ============================================================
   Loading Screen
   ============================================================ */

function PageLoader() {
  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        justifyContent:
          "center",
        alignItems:
          "center",
        background:
          "#f4f7fb",
      }}
    >
      <div
        style={{
          textAlign:
            "center",
        }}
      >
        <div
          style={{
            width: 48,
            height: 48,
            margin:
              "0 auto 16px",
            border:
              "4px solid #dbeafe",
            borderTop:
              "4px solid #2563eb",
            borderRadius:
              "50%",
            animation:
              "spin 1s linear infinite",
          }}
        />

        <div
          style={{
            fontSize: 16,
            fontWeight: 700,
            color:
              "#1e3a8a",
          }}
        >
          Loading Mine Manager AI...
        </div>

        <style>
          {`
            @keyframes spin {
              from {
                transform: rotate(0deg);
              }

              to {
                transform: rotate(360deg);
              }
            }
          `}
        </style>
      </div>
    </div>
  );
}


/* ============================================================
   Administrator Route Helper
   ============================================================ */

function AdminRoute({
  children,
}) {
  return (
    <ProtectedRoute
      allowedRoles={[
        "Administrator",
      ]}
    >
      {children}
    </ProtectedRoute>
  );
}


/* ============================================================
   Fuel pages refuse Load Checkers (a phone-only Dispatch role);
   the API refuses them too. They go to their Dispatch home.
   ============================================================ */

function FuelAccess({ children }) {
  const { user } = useAuth();

  if (!canUseFuel(user?.role)) {
    return <Navigate to={DISPATCH_HOME} replace />;
  }

  return children;
}


/* ============================================================
   App home: Fuel Attendants go straight to phone entry
   ============================================================ */

function AppHome() {
  const { user } = useAuth();
  const { modules, loading } = useModules();

  if (isFuelAttendant(user?.role)) {
    return (
      <Navigate
        to={FUEL_PHONE_HOME}
        replace
      />
    );
  }

  // Dispatchers and load checkers land in Mine Dispatch.
  const roleHome = homePathForRole(user?.role);
  if (roleHome !== "/app") {
    return <Navigate to={roleHome} replace />;
  }

  if (loading) {
    return <PageLoader />;
  }

  // A Fuel-only or Dispatch-only site has Core switched off: go to
  // the licensed module (administrators fall back to user management).
  if (!modules.core) {
    const target =
      firstModuleHome(modules) ||
      (user?.role === "Administrator" ? "/app/users" : "/app/dispatch");
    return <Navigate to={target} replace />;
  }

  return <Dashboard />;
}


/* ============================================================
   Application
   ============================================================ */

function App() {
  return (
      <BrowserRouter>
        <Suspense
          fallback={
            <PageLoader />
          }
        >
          <Routes>

            {/* Website V2 public routes. */}
            <Route element={<WebsiteLayout />}>
              <Route index element={<HomePage />} />
              <Route path="/product" element={<ProductPage />} />
              <Route path="/contact" element={<ContactPage />} />
            </Route>

            <Route
              path="/login"
              element={
                <Login />
              }
            />


            {/* ===============================================
                Authenticated Application
                =============================================== */}

            <Route
              path="/app"
              element={
                <ProtectedRoute>
                  <MainLayout />
                </ProtectedRoute>
              }
            >

              {/* =============================================
                  Main Dashboard
                  ============================================= */}

              <Route
                index
                element={
                  <AppHome />
                }
              />


              {/* =============================================
                  Operational Data
                  ============================================= */}

              <Route
                path="upload"
                element={
                  <UploadReports />
                }
              />


              <Route
                path="production"
                element={
                  <Production />
                }
              />


              <Route
                path="fleet"
                element={
                  <Fleet />
                }
              />


              <Route
                path="plant"
                element={
                  <Plant />
                }
              />


              <Route
                path="safety"
                element={
                  <Safety />
                }
              />


              {/* =============================================
                  Executive Intelligence
                  ============================================= */}

              <Route
                path="reports"
                element={
                  <ExecutiveReports />
                }
              />


              <Route
                path="executive-actions"
                element={
                  <ExecutiveActions />
                }
              />


              {/* =============================================
                  Fuel Management
                  ============================================= */}

              <Route
                element={
                  <FuelAccess>
                    <Outlet />
                  </FuelAccess>
                }
              >

              <Route
                path="fuel"
                element={
                  <FuelHome />
                }
              />


              <Route
                path="fuel/first-day"
                element={
                  <FuelFirstDay />
                }
              />


              <Route
                path="fuel/overview"
                element={
                  <FuelOverview />
                }
              />


              <Route
                path="fuel/consumption"
                element={
                  <FuelConsumption />
                }
              />


              <Route
                path="fuel/anomalies"
                element={
                  <FuelAnomalies />
                }
              />


              <Route
                path="fuel/actions"
                element={
                  <FuelActions />
                }
              />


              <Route
                path="fuel/report"
                element={
                  <FuelReport />
                }
              />


              <Route
                path="fuel/planning"
                element={
                  <FuelPlanning />
                }
              />


              <Route
                path="fuel/transactions"
                element={
                  <FuelTransactions />
                }
              />


              <Route
                path="fuel/setup"
                element={
                  <FuelSetup />
                }
              />


              <Route
                path="fuel/tanks"
                element={
                  <FuelTanks />
                }
              />


              <Route
                path="fuel/import"
                element={
                  <FuelImport />
                }
              />

              </Route>


              {/* Mine Dispatch (pages/dispatch/routes.jsx) */}
              {dispatchAppRoutes()}

              {/* Data Management (pages/data/routes.jsx) */}
              {dataAppRoutes()}


              {/* =============================================
                  Administrator Routes
                  ============================================= */}

              <Route
                path="users"
                element={
                  <AdminRoute>
                    <UserManagement />
                  </AdminRoute>
                }
              />


              <Route
                path="audit-trail"
                element={
                  <AdminRoute>
                    <AuditTrail />
                  </AdminRoute>
                }
              />


              <Route
                path="system-health"
                element={
                  <AdminRoute>
                    <SystemHealth />
                  </AdminRoute>
                }
              />


              <Route
                path="support-diagnostics"
                element={
                  <AdminRoute>
                    <SupportDiagnostics />
                  </AdminRoute>
                }
              />


              <Route
                path="security-configuration"
                element={
                  <AdminRoute>
                    <SecurityConfiguration />
                  </AdminRoute>
                }
              />


              <Route
                path="settings"
                element={
                  <AdminRoute>
                    <Settings />
                  </AdminRoute>
                }
              />

              <Route
                path="*"
                element={
                  <Navigate
                    to="/app"
                    replace
                  />
                }
              />

            </Route>

            {/* ===============================================
                Fuel phone screens (M1–M6): full screen, no sidebar
                =============================================== */}

            <Route
              path="/app/fuel/phone"
              element={
                <ProtectedRoute>
                  <FuelAccess>
                    <PhoneLayout />
                  </FuelAccess>
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="new" replace />} />
              <Route path="new" element={<PhoneNewFill />} />
              <Route path="today" element={<PhoneToday />} />
              <Route path="dip" element={<PhoneDip />} />
              <Route path="delivery" element={<PhoneDelivery />} />
              <Route path="shift" element={<PhoneShiftClose />} />
            </Route>


            {/* Data Management phone screen (pages/data/routes.jsx): full screen, no sidebar */}
            {dataPhoneRoutes()}


            {/* Legacy root routes retained for existing bookmarks. */}
            <Route path="/upload" element={<Navigate to="/app/upload" replace />} />
            <Route path="/production" element={<Navigate to="/app/production" replace />} />
            <Route path="/fleet" element={<Navigate to="/app/fleet" replace />} />
            <Route path="/plant" element={<Navigate to="/app/plant" replace />} />
            <Route path="/safety" element={<Navigate to="/app/safety" replace />} />
            <Route path="/reports" element={<Navigate to="/app/reports" replace />} />
            <Route path="/executive-actions" element={<Navigate to="/app/executive-actions" replace />} />
            <Route path="/users" element={<Navigate to="/app/users" replace />} />
            <Route path="/audit-trail" element={<Navigate to="/app/audit-trail" replace />} />
            <Route path="/system-health" element={<Navigate to="/app/system-health" replace />} />
            <Route path="/support-diagnostics" element={<Navigate to="/app/support-diagnostics" replace />} />
            <Route path="/security-configuration" element={<Navigate to="/app/security-configuration" replace />} />
            <Route path="/settings" element={<Navigate to="/app/settings" replace />} />

          </Routes>
        </Suspense>
      </BrowserRouter>
  );
}


export default App;
