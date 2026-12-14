
import { useEffect, useState } from "react";

import {
  BriefcaseBusiness,
  FolderCheck,
  Clock,
  FileWarning,
  Search,
  Bell,
  Plus,
  ArrowUpRight,
  ShieldCheck,
  FileText,
  Upload,
  UserCheck,
} from "lucide-react";

import api from "./api";
import Sidebar from "./components/Sidebar";
import CaseManagement from "./components/CaseManagement";
import EvidenceManagement from "./components/EvidenceManagement";
import ChainOfCustody from "./components/ChainOfCustody";
import AuditLogs from "./components/AuditLogs";
import AccessRequests from "./components/AccessRequests";
import DepartmentManagement from "./components/DepartmentManagement";
import RegistrationApprovals from "./components/RegistrationApprovals";
import UserManagement from "./components/UserManagement";
import Login from "./components/Login";
import Registration from "./components/Registration";
import { hasAnyPermission, hasPermission } from "./permissions";

// ---------------------------------------
// LIVE DASHBOARD HELPERS (P2)
// ---------------------------------------

function timeAgo(value) {
  if (!value) return "—";
  const seconds = Math.floor((Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function asArray(data, ...keys) {
  if (Array.isArray(data)) return data;
  for (const key of keys) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return [];
}

// ---------------------------------------
// DASHBOARD
// ---------------------------------------

function Dashboard({ onNavigate, user }) {
  const colorClasses = {
    navy: "bg-[#e9eef5] text-[#14243a]",
    teal: "bg-[#e1f2ef] text-[#087e83]",
    gold: "bg-[#f8f0dc] text-[#a77920]",
    burgundy: "bg-[#f3e7e9] text-[#773b45]",
  };

  // P2: live, permission-scoped dashboard data. Each widget only calls
  // endpoints the current role may use; failures degrade to "—".
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [cases, setCases] = useState(null);
  const [evidence, setEvidence] = useState(null);
  const [pendingRegistrations, setPendingRegistrations] = useState(null);
  const [reviewQueue, setReviewQueue] = useState(null);
  const [auditItems, setAuditItems] = useState([]);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      const jobs = [];

      if (hasPermission(user, "cases.view")) {
        jobs.push(
          api.get("/cases/").then((r) => {
            if (!cancelled) setCases(asArray(r.data, "cases", "items"));
          }).catch(() => { if (!cancelled) setCases([]); })
        );
      }
      if (hasAnyPermission(user, ["evidence.view", "evidence.upload"])) {
        jobs.push(
          api.get("/evidence/").then((r) => {
            if (!cancelled) setEvidence(asArray(r.data, "evidence", "items"));
          }).catch(() => { if (!cancelled) setEvidence([]); })
        );
      }
      if (hasPermission(user, "users.view")) {
        jobs.push(
          api.get("/registration-requests/pending").then((r) => {
            if (!cancelled) {
              setPendingRegistrations(r.data?.total ?? asArray(r.data, "requests").length);
            }
          }).catch(() => { if (!cancelled) setPendingRegistrations(null); })
        );
      }
      if (hasPermission(user, "access_requests.review")) {
        jobs.push(
          api.get("/access-requests/review-queue").then((r) => {
            if (!cancelled) setReviewQueue(asArray(r.data, "requests", "items").length);
          }).catch(() => { if (!cancelled) setReviewQueue(null); })
        );
      }
      if (hasPermission(user, "audit.view")) {
        jobs.push(
          api.get("/audit-logs/", { params: { limit: 5 } }).then((r) => {
            if (!cancelled) setAuditItems(asArray(r.data, "items", "logs"));
          }).catch(() => { if (!cancelled) setAuditItems([]); })
        );
      }

      const results = await Promise.allSettled(jobs);
      if (!cancelled) {
        if (results.every((r) => r.status === "rejected")) {
          setLoadError("Unable to load dashboard data. Check your connection and refresh.");
        }
        setLoading(false);
      }
    }

    load();
    return () => { cancelled = true; };
  }, [user]);

  const openCases = (cases || []).filter((c) => c.status === "Open").length;
  const closedCases = (cases || []).filter((c) => c.status === "Closed").length;

  const stats = [
    {
      title: "Visible Cases",
      value: loading ? "…" : cases === null ? "—" : cases.length,
      change: cases === null ? "Not available for your role" : `${openCases} open · ${closedCases} closed`,
      icon: BriefcaseBusiness,
      color: "navy",
    },
    {
      title: "Evidence Records",
      value: loading ? "…" : evidence === null ? "—" : evidence.length,
      change: evidence === null ? "Not available for your role" : "Accessible to you now",
      icon: FileText,
      color: "teal",
    },
    {
      title: "Pending Registrations",
      value: loading ? "…" : pendingRegistrations === null ? "—" : pendingRegistrations,
      change: pendingRegistrations === null ? "Requires users.view" : "Awaiting review",
      icon: Clock,
      color: "gold",
    },
    {
      title: "Access Reviews Pending",
      value: loading ? "…" : reviewQueue === null ? "—" : reviewQueue,
      change: reviewQueue === null ? "Requires access_requests.review" : "Awaiting your decision",
      icon: FileWarning,
      color: "burgundy",
    },
  ];

  const activities = auditItems.slice(0, 5).map((item) => ({
    title: item.action?.replaceAll("_", " ") || "Activity",
    description: [item.case_id, item.actor_email].filter(Boolean).join(" · "),
    time: timeAgo(item.created_at),
    icon: Upload,
    color: "teal",
  }));

  const totalForBars = Math.max((cases || []).length, 1);
  const statusBars = [
    {
      label: "Open Cases",
      value: Math.round((openCases / totalForBars) * 100),
      color: "bg-[#087e83]",
      text: "text-[#087e83]",
    },
    {
      label: "Closed Cases",
      value: Math.round((closedCases / totalForBars) * 100),
      color: "bg-[#416c9e]",
      text: "text-[#416c9e]",
    },
    {
      label: "Other / In Progress",
      value: Math.max(0, 100 - Math.round((openCases / totalForBars) * 100) - Math.round((closedCases / totalForBars) * 100)),
      color: "bg-[#b68a36]",
      text: "text-[#a77920]",
    },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <ShieldCheck size={17} className="text-[#087e83]" />
            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Investigation Control Centre
            </span>
          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Dashboard Overview
          </h2>

          <p className="text-[#64748b] mt-1">
            Monitor cases, evidence and investigation activities.
          </p>
        </div>

        {hasPermission(user, "cases.create") && (
          <button
            onClick={() => onNavigate("Case Management")}
            className="flex items-center justify-center gap-2 bg-[#087e83] hover:bg-[#06696d] text-white px-5 py-3 rounded-xl text-sm font-semibold shadow-md shadow-teal-900/10 transition"
          >
            <Plus size={18} />
            Create New Case
          </button>
        )}
      </div>

      {loadError && (
        <div className="bg-[#f3e7e9] border border-[#e4c5ca] text-[#773b45] rounded-xl p-4 text-sm">
          {loadError}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">
        {stats.map((stat) => {
          const Icon = stat.icon;

          return (
            <div
              key={stat.title}
              className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm hover:shadow-md transition"
            >
              <div className="flex justify-between items-start">
                <div>
                  <p className="text-[#64748b] text-sm font-medium">
                    {stat.title}
                  </p>

                  <h3 className="text-3xl font-bold text-[#14243a] mt-3">
                    {stat.value}
                  </h3>
                </div>

                <div className={`p-3 rounded-xl ${colorClasses[stat.color]}`}>
                  <Icon size={22} />
                </div>
              </div>

              <p className="text-[#84909f] text-xs mt-4">
                {stat.change}
              </p>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-lg font-bold text-[#14243a]">
                Recent Activities
              </h3>

              <p className="text-[#84909f] text-sm mt-1">
                Latest actions across the system
              </p>
            </div>

            <div className="p-2 bg-[#e1f2ef] rounded-lg">
              <ClipboardIcon />
            </div>
          </div>

          <div className="space-y-5 mt-7">
            {loading && activities.length === 0 && (
              <p className="text-[#84909f] text-sm">Loading recent activity…</p>
            )}
            {!loading && activities.length === 0 && (
              <p className="text-[#84909f] text-sm">
                No recent activity is visible for your role.
              </p>
            )}
            {activities.map((activity, index) => {
              const Icon = activity.icon;

              return (
                <div key={index} className="flex items-center gap-4">
                  <div
                    className={`p-3 rounded-xl ${colorClasses[activity.color]}`}
                  >
                    <Icon size={19} />
                  </div>

                  <div className="flex-1 min-w-0">
                    <p className="text-[#14243a] text-sm font-semibold">
                      {activity.title}
                    </p>

                    <p className="text-[#84909f] text-xs mt-1">
                      {activity.description}
                    </p>
                  </div>

                  <p className="text-[#84909f] text-xs whitespace-nowrap">
                    {activity.time}
                  </p>
                </div>
              );
            })}
          </div>
        </div>

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
          <div className="flex items-center gap-2">
            <FileWarning size={20} className="text-[#087e83]" />

            <h3 className="text-lg font-bold text-[#14243a]">
              Case Status
            </h3>
          </div>

          <p className="text-[#84909f] text-sm mt-2">
            Distribution of cases visible to you
          </p>

          <div className="mt-7 space-y-6">
            {statusBars.map((item) => (
              <div key={item.label}>
                <div className="flex justify-between text-sm mb-2">
                  <span className="text-[#475569] font-medium">
                    {item.label}
                  </span>

                  <span className={`${item.text} font-semibold`}>
                    {item.value}%
                  </span>
                </div>

                <div className="h-2 bg-[#e9e6df] rounded-full overflow-hidden">
                  <div
                    className={`h-full ${item.color} rounded-full`}
                    style={{ width: `${item.value}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          <div className="mt-8 p-4 bg-[#f8f3e7] border border-[#eadbb6] rounded-xl">
            <div className="flex items-center gap-2 text-[#8b6824]">
              <ShieldCheck size={18} />

              <span className="text-sm font-semibold">
                Evidence Protection
              </span>
            </div>

            <p className="text-[#786b50] text-xs mt-2 leading-relaxed">
              Evidence integrity and access activities should be monitored
              through the system.
            </p>
          </div>
        </div>
      </div>

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 flex items-center justify-between gap-4 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="p-3 bg-[#e1f2ef] rounded-xl">
            <ShieldCheck className="text-[#087e83]" size={22} />
          </div>

          <div>
            <h3 className="text-[#14243a] font-semibold text-sm">
              Secure Evidence Management
            </h3>

            <p className="text-[#84909f] text-xs mt-1">
              Centralized monitoring of legal and investigation documents.
            </p>
          </div>
        </div>

        <ArrowUpRight className="text-[#84909f]" size={20} />
      </div>
    </div>
  );
}

// ---------------------------------------
// SMALL DECORATIVE ICON
// ---------------------------------------

function ClipboardIcon() {
  return <FileText size={20} className="text-[#087e83]" />;
}

// ---------------------------------------
// MAIN APPLICATION
// ---------------------------------------

function App() {
  const [activePage, setActivePage] = useState("Dashboard");
  const [user, setUser] = useState(null);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [showRegistration, setShowRegistration] = useState(false);

  // SESSION EXPIRED OR TOKEN INVALIDATED BY THE API

  useEffect(() => {
    function handleSessionExpired() {
      setUser(null);
      setIsLoggedIn(false);
      setShowRegistration(false);
      setActivePage("Dashboard");
    }

    window.addEventListener(
      "sdems:session-expired",
      handleSessionExpired
    );

    return () => {
      window.removeEventListener(
        "sdems:session-expired",
        handleSessionExpired
      );
    };
  }, []);

  // RESTORE EXISTING SESSION

  useEffect(() => {
    async function restoreSession() {
      const token = localStorage.getItem("access_token");

      if (!token) {
        setIsCheckingSession(false);
        return;
      }

      try {
        const response = await api.get("/profile");

        setUser(response.data.user);
        setIsLoggedIn(true);
      } catch {
        localStorage.removeItem("access_token");
        setUser(null);
        setIsLoggedIn(false);
      } finally {
        setIsCheckingSession(false);
      }
    }

    restoreSession();
  }, []);

  // LOGIN SUCCESS

  function handleLogin(profile) {
    setUser(profile);
    setIsLoggedIn(true);
    setShowRegistration(false);
    setActivePage("Dashboard");
  }

  // LOGOUT

  function handleLogout() {
    localStorage.removeItem("access_token");

    setUser(null);
    setIsLoggedIn(false);
    setShowRegistration(false);
    setActivePage("Dashboard");
  }

  // LOADING SESSION

  if (isCheckingSession) {
    return (
      <div className="min-h-screen bg-[#F1F5FB] flex items-center justify-center">
        <div className="text-center">
          <ShieldCheck size={36} className="text-[#789EAE] mx-auto mb-3" />
          <p className="text-[#536779] font-medium">
            Checking secure session...
          </p>
        </div>
      </div>
    );
  }

  // REGISTRATION PAGE

  if (!isLoggedIn && showRegistration) {
    return (
      <Registration
        onBackToLogin={() => setShowRegistration(false)}
      />
    );
  }

  // LOGIN PAGE

  if (!isLoggedIn) {
    return (
      <Login
        onLogin={handleLogin}
        onRegister={() => setShowRegistration(true)}
      />
    );
  }

  // USER ROLE INFORMATION

  const userRoles = Array.isArray(user?.roles) ? user.roles : [];
  const isSuperAdministrator = userRoles.includes("super_administrator");

  const displayName = user?.full_name || user?.email || "Authorized User";

  const displayRole = isSuperAdministrator
    ? "Super Administrator"
    : userRoles.length > 0
      ? userRoles
          .map((role) =>
            role
              .split("_")
              .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
              .join(" ")
          )
          .join(", ")
      : "Authorized User";

  // APPLICATION LAYOUT

  return (
    <div className="min-h-screen w-full bg-[#f2f0e9] flex overflow-hidden">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        user={user}
      />

      <main className="flex-1 min-w-0 overflow-x-hidden bg-[#f2f0e9]">
        <header className="min-h-20 bg-white border-b border-[#e5e1d8] px-5 md:px-8 py-3 flex items-center justify-between gap-4">
          <div className="relative w-full max-w-md">
            <Search
              className="absolute left-4 top-1/2 -translate-y-1/2 text-[#84909f]"
              size={18}
            />

            <input
              type="text"
              placeholder="Search cases, evidence..."
              className="w-full bg-[#f7f6f2] border border-[#e5e1d8] rounded-xl py-3 pl-11 pr-4 text-sm text-[#14243a] placeholder:text-[#84909f] outline-none focus:border-[#087e83]"
            />
          </div>

          <div className="flex items-center gap-4 shrink-0">
            <button className="relative text-[#64748b] hover:text-[#087e83]">
              <Bell size={21} />
              <span className="absolute -top-1 -right-1 w-2 h-2 bg-[#773b45] rounded-full" />
            </button>

            <div className="hidden sm:block w-px h-8 bg-[#e5e1d8]" />

            <div className="hidden sm:block text-right">
              <p className="text-[#14243a] text-sm font-semibold">
                {displayName}
              </p>

              <p className="text-[#84909f] text-xs">
                {displayRole}
              </p>
            </div>

            <button
              onClick={handleLogout}
              className="bg-[#f3e7e9] hover:bg-[#ead5d9] text-[#773b45] px-3 py-2 rounded-lg text-sm font-semibold transition"
            >
              Logout
            </button>
          </div>
        </header>

        <div className="p-5 md:p-8 min-w-0">
          {activePage === "Dashboard" ? (
            <Dashboard onNavigate={setActivePage} user={user} />
          ) : activePage === "Case Management" && hasPermission(user, "cases.view") ? (
            <CaseManagement currentUser={user} />
          ) : activePage === "Evidence Management" &&
            hasAnyPermission(user, ["evidence.view", "evidence.upload"]) ? (
            <EvidenceManagement currentUser={user} />
          ) : activePage === "Chain of Custody" && hasPermission(user, "custody.view") ? (
            <ChainOfCustody currentUser={user} />
          ) : activePage === "Access Requests" &&
            hasAnyPermission(user, ["access_requests.create", "access_requests.review"]) ? (
            <AccessRequests currentUser={user} />
          ) : activePage === "Audit Logs" && hasPermission(user, "audit.view") ? (
            <AuditLogs />
          ) : activePage === "Departments" && hasPermission(user, "departments.view") ? (
            <DepartmentManagement currentUser={user} />
          ) : activePage === "User Management" && hasPermission(user, "users.view") ? (
            <UserManagement currentUser={user} />
          ) : activePage === "Registration Approvals" && hasPermission(user, "users.view") ? (
            <RegistrationApprovals />
          ) : (
            <div className="bg-white border border-[#e5e1d8] rounded-2xl p-8 shadow-sm">
              <h2 className="text-2xl font-bold text-[#14243a]">
                {activePage}
              </h2>

              <p className="text-[#64748b] mt-2">
                {activePage === "Settings"
                  ? "Settings are not available in this build yet. All other modules are permission-gated and enforced by the backend."
                  : "You do not have permission to access this module, or it is not available for your role."}
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
