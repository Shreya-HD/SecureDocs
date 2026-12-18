
import { useEffect, useState } from "react";

import {
  BriefcaseBusiness,
  Clock,
  FileWarning,
  Search,
  Bell,
  Plus,
  ArrowUpRight,
  ShieldCheck,
  FileText,
  Upload,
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
import SettingsPage from "./components/Settings";
import Login from "./components/Login";
import Registration from "./components/Registration";
import QrScanner from "./components/QrScanner";
import QrEvidenceResult from "./components/QrEvidenceResult";
import { hasAnyPermission, hasPermission } from "./permissions";

// ---------------------------------------
// LIVE DASHBOARD HELPERS (P2)
// ---------------------------------------

function timeAgo(value) {
  if (!value) return "—";
  const seconds = Math.floor((Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 0) {
    const minutes = Math.ceil(Math.abs(seconds) / 60);
    if (minutes < 60) return `in ${minutes}m`;
    const hours = Math.ceil(minutes / 60);
    if (hours < 24) return `in ${hours}h`;
    return `in ${Math.ceil(hours / 24)}d`;
  }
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
  const [pendingQrToken, setPendingQrToken] = useState(() => {
    const match = window.location.pathname.match(/^\/evidence\/qr\/([A-Za-z0-9_-]{43})\/?$/);
    return match ? match[1] : "";
  });
  const [activePage, setActivePage] = useState(
    pendingQrToken ? "QR Result" : "Dashboard"
  );
  const [qrResult, setQrResult] = useState(null);
  const [qrResultError, setQrResultError] = useState("");
  const [custodyEvidenceFocus, setCustodyEvidenceFocus] = useState("");
  const [user, setUser] = useState(null);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [showRegistration, setShowRegistration] = useState(false);
  const [sessionMessage, setSessionMessage] = useState("");
  const [notifications, setNotifications] = useState([]);
  const [notificationCount, setNotificationCount] = useState(0);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [notificationsError, setNotificationsError] = useState("");

  useEffect(() => {
    if (!isLoggedIn) return undefined;

    let cancelled = false;
    function loadNotifications() {
      api.get("/notifications/summary")
        .then((response) => {
          if (cancelled) return;
          setNotifications(Array.isArray(response.data?.items) ? response.data.items : []);
          setNotificationCount(Number(response.data?.actionable_count) || 0);
          setNotificationsError("");
        })
        .catch(() => {
          if (!cancelled) {
            setNotificationsError("Notifications could not be loaded.");
          }
        });
    }

    loadNotifications();
    const intervalId = window.setInterval(loadNotifications, 60000);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [isLoggedIn]);

  // SESSION EXPIRED OR TOKEN INVALIDATED BY THE API

  useEffect(() => {
    function handleSessionExpired(event) {
      localStorage.removeItem("access_token");
      setUser(null);
      setIsLoggedIn(false);
      setShowRegistration(false);
      setActivePage("Dashboard");
      setSessionMessage(event.detail?.message || "");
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
        if (pendingQrToken) setActivePage("QR Result");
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
  }, [pendingQrToken]);

  // LOGIN SUCCESS

  function handleLogin(profile) {
    setUser(profile);
    setIsLoggedIn(true);
    setShowRegistration(false);
    setActivePage(pendingQrToken ? "QR Result" : "Dashboard");
    setSessionMessage("");
  }

  function navigatePage(page) {
    setActivePage(page);
    if (page === "QR Scanner") {
      window.history.pushState({}, "", "/evidence/scan");
    } else if (window.location.pathname !== "/") {
      window.history.replaceState({}, "", "/");
    }
  }

  // LOGOUT

  function handleLogout() {
    const token = localStorage.getItem("access_token");
    if (token) {
      api.post(
        "/auth/logout",
        {},
        { headers: { Authorization: `Bearer ${token}` } }
      ).catch((error) => {
        console.warn("Could not record server-side logout:", error.message);
      });
    }
    localStorage.removeItem("access_token");

    setUser(null);
    setIsLoggedIn(false);
    setShowRegistration(false);
    setActivePage("Dashboard");
    setSessionMessage("");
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
        sessionMessage={sessionMessage}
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
        onNavigate={navigatePage}
        user={user}
      />

      <main className="flex-1 min-w-0 overflow-x-hidden bg-[#f2f0e9]">
        <header className="relative min-h-20 bg-white border-b border-[#e5e1d8] px-5 md:px-8 py-3 flex items-center justify-between gap-4">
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
            <div className="relative">
              <button
                type="button"
                onClick={() => setNotificationsOpen((open) => !open)}
                aria-label={`Notifications${notificationCount ? `, ${notificationCount} actionable` : ""}`}
                aria-expanded={notificationsOpen}
                aria-controls="notifications-panel"
                className="relative rounded-lg p-2 text-[#64748b] transition hover:bg-[#f1f4f5] hover:text-[#087e83]"
              >
              <Bell size={21} />
                {notificationCount > 0 && (
                  <span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-[#773b45] px-1 text-center text-[10px] font-bold leading-4 text-white">
                    {notificationCount > 9 ? "9+" : notificationCount}
                  </span>
                )}
              </button>
              {notificationsOpen && (
                <section
                  id="notifications-panel"
                  aria-label="Notifications"
                  className="absolute right-0 top-full z-50 mt-3 w-[min(24rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-[#e5e1d8] bg-white shadow-xl"
                >
                  <div className="flex items-center justify-between border-b border-[#e5e1d8] px-4 py-3">
                    <div>
                      <h2 className="text-sm font-bold text-[#14243a]">Notifications</h2>
                      <p className="text-xs text-[#84909f]">
                        {notificationCount} actionable
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setNotificationsOpen(false)}
                      aria-label="Close notifications"
                      className="rounded-lg px-2 py-1 text-xs text-[#64748b] hover:bg-[#f1f4f5]"
                    >
                      Close
                    </button>
                  </div>
                  {notificationsError ? (
                    <p role="status" className="p-4 text-sm text-[#773b45]">
                      {notificationsError}
                    </p>
                  ) : notifications.length === 0 ? (
                    <p className="p-5 text-sm text-[#64748b]">No recent notifications.</p>
                  ) : (
                    <ul className="max-h-[min(70vh,28rem)] overflow-y-auto">
                      {notifications.map((item) => (
                        <li key={item.id} className="border-b border-[#f1f0eb] last:border-0">
                          <button
                            type="button"
                            onClick={() => {
                              setActivePage(item.target);
                              setNotificationsOpen(false);
                            }}
                            className="w-full px-4 py-3 text-left transition hover:bg-[#f7f6f2]"
                          >
                            <span className="flex items-start justify-between gap-3">
                              <span className="text-sm font-semibold text-[#14243a]">
                                {item.title}
                              </span>
                              {item.actionable && (
                                <span className="shrink-0 rounded-full bg-[#e1f2ef] px-2 py-0.5 text-[10px] font-bold uppercase text-[#087e83]">
                                  Action
                                </span>
                              )}
                            </span>
                            <span className="mt-1 block text-xs leading-relaxed text-[#64748b]">
                              {item.message}
                            </span>
                            <span className="mt-2 block text-[11px] text-[#84909f]">
                              {timeAgo(item.created_at)} · Open {item.target}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )}
            </div>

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
            <Dashboard onNavigate={navigatePage} user={user} />
          ) : activePage === "Case Management" && hasPermission(user, "cases.view") ? (
            <CaseManagement currentUser={user} />
          ) : activePage === "Evidence Management" &&
            hasAnyPermission(user, ["evidence.view", "evidence.upload"]) ? (
            <EvidenceManagement currentUser={user} />
          ) : activePage === "QR Scanner" ? (
            <QrScanner
              onResolved={(result) => {
                setQrResult(result);
                setQrResultError("");
                setActivePage("QR Result");
              }}
              onRequireLogin={(token) => {
                setPendingQrToken(token);
                setQrResult(null);
                setQrResultError("");
                localStorage.removeItem("access_token");
                setUser(null);
                setIsLoggedIn(false);
              }}
            />
          ) : activePage === "QR Result" ? (
            <div className="space-y-6">
              {qrResult ? (
                <QrEvidenceResult
                  result={qrResult}
                  error={qrResultError}
                  onClose={() => navigatePage("QR Scanner")}
                  onOpenCustody={() => {
                    setCustodyEvidenceFocus(qrResult.evidence_id);
                    navigatePage("Chain of Custody");
                  }}
                />
              ) : (
                <QrScanner
                  initialToken={pendingQrToken}
                  onResolved={(result) => {
                    setQrResult(result);
                    setQrResultError("");
                  }}
                  onError={(message) => setQrResultError(message)}
                  onRequireLogin={(token) => {
                    setPendingQrToken(token);
                    localStorage.removeItem("access_token");
                    setUser(null);
                    setIsLoggedIn(false);
                  }}
                />
              )}
            </div>
          ) : activePage === "Chain of Custody" && hasPermission(user, "custody.view") ? (
            <ChainOfCustody
              currentUser={user}
              initialEvidenceId={custodyEvidenceFocus}
            />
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
            <RegistrationApprovals currentUser={user} />
          ) : activePage === "Settings" ? (
            <SettingsPage currentUser={user} />
          ) : (
            <div className="bg-white border border-[#e5e1d8] rounded-2xl p-8 shadow-sm">
              <h2 className="text-2xl font-bold text-[#14243a]">
                {activePage}
              </h2>

              <p className="text-[#64748b] mt-2">
                You do not have permission to access this module, or it is not available for your role.
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
