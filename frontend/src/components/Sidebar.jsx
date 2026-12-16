
import {
  LayoutDashboard,
  FolderKanban,
  FileSearch,
  GitBranch,
  ClipboardList,
  Users,
  Settings,
  ShieldCheck,
  Scale,
  UserCheck,
  KeyRound,
  Building2,
  ScanLine,
} from "lucide-react";

import { hasAnyPermission, hasPermission } from "../permissions";

// `permissions` = ANY of these seeded RBAC permissions must be present
// for the item to be shown. Backend routes enforce the same checks.
const menuItems = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Case Management", icon: FolderKanban, permissions: ["cases.view"] },
  {
    name: "Evidence Management",
    icon: FileSearch,
    permissions: ["evidence.view", "evidence.upload"],
  },
  { name: "QR Scanner", icon: ScanLine, permissions: ["evidence.view"] },
  { name: "Chain of Custody", icon: GitBranch, permissions: ["custody.view"] },
  {
    name: "Access Requests",
    icon: KeyRound,
    permissions: ["access_requests.create", "access_requests.review"],
  },
  { name: "Audit Logs", icon: ClipboardList, permissions: ["audit.view"] },
  { name: "Departments", icon: Building2, permissions: ["departments.view"] },
  { name: "User Management", icon: Users, permissions: ["users.view"] },
];

function Sidebar({ activePage, onNavigate, user }) {
  const userRoles = Array.isArray(user?.roles) ? user.roles : [];

  const isSuperAdministrator = userRoles.includes(
    "super_administrator"
  );

  const displayName =
    user?.full_name || user?.email || "Authorized User";

  const displayRole = isSuperAdministrator
    ? "Super Administrator"
    : userRoles.length > 0
      ? userRoles[0]
          .split("_")
          .map(
            (word) =>
              word.charAt(0).toUpperCase() + word.slice(1)
          )
          .join(" ")
      : "Authorized User";

  return (
    <aside className="w-64 shrink-0 min-h-screen bg-[#817653] border-r border-[#a39775] flex flex-col">

      {/* Branding */}
      <div className="p-6 border-b border-[#a39775]">
        <div className="flex items-center gap-3">
          <div className="bg-[#087e83] p-2.5 rounded-xl shadow-md">
            <ShieldCheck size={27} className="text-white" />
          </div>

          <div>
            <h1 className="text-white font-bold text-xl tracking-wide">
              SecureDocs
            </h1>
            <p className="text-[#eee7d5] text-xs mt-1">
              Digital Evidence System
            </p>
          </div>
        </div>

        <div className="mt-5 flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-[#f0c45b]" />
          <p className="text-[#fff0bd] text-[10px] font-semibold uppercase tracking-[2px]">
            Secure Investigation Portal
          </p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 p-4 overflow-y-auto">
        <p className="text-[#eee2c2] text-[11px] font-bold uppercase tracking-[2px] mb-4 px-3">
          Investigation
        </p>

        <div className="space-y-2">
          {menuItems
            .filter(
              (item) =>
                !item.permissions ||
                hasAnyPermission(user, item.permissions)
            )
            .map((item) => {
            const Icon = item.icon;
            const isActive = activePage === item.name;

            return (
              <button
                key={item.name}
                onClick={() => onNavigate(item.name)}
                className={`w-full flex items-center gap-3 px-4 py-3.5 rounded-xl text-sm font-medium transition-all duration-200 ${
                  isActive
                    ? "bg-[#087e83] text-white shadow-lg border-l-4 border-[#f0c45b]"
                    : "text-white hover:bg-[#706748] hover:text-white"
                }`}
              >
                <Icon size={19} />
                <span>{item.name}</span>
              </button>
            );
          })}
        </div>

        {/* Administration (users.view — backend enforces users.*) */}
        {hasPermission(user, "users.view") && (
          <>
            <p className="text-[#eee2c2] text-[11px] font-bold uppercase tracking-[2px] mt-10 mb-4 px-3">
              Administration
            </p>

            <button
              onClick={() => onNavigate("Registration Approvals")}
              className={`w-full flex items-center gap-3 px-4 py-3.5 rounded-xl text-sm font-medium transition-all duration-200 ${
                activePage === "Registration Approvals"
                  ? "bg-[#087e83] text-white shadow-lg border-l-4 border-[#f0c45b]"
                  : "text-white hover:bg-[#706748] hover:text-white"
              }`}
            >
              <UserCheck size={19} />
              <span>Registration Approvals</span>
            </button>
          </>
        )}

        <p className="text-[#eee2c2] text-[11px] font-bold uppercase tracking-[2px] mt-10 mb-4 px-3">
          System
        </p>

        <button
          onClick={() => onNavigate("Settings")}
          className={`w-full flex items-center gap-3 px-4 py-3.5 rounded-xl text-sm font-medium transition-all ${
            activePage === "Settings"
              ? "bg-[#087e83] text-white border-l-4 border-[#f0c45b]"
              : "text-white hover:bg-[#706748] hover:text-white"
          }`}
        >
          <Settings size={19} />
          Settings
        </button>
      </nav>

      {/* User Profile */}
      <div className="p-4 border-t border-[#a39775]">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-10 h-10 rounded-full bg-[#773b45] flex items-center justify-center border border-[#a45c68]">
            <Scale className="text-white" size={20} />
          </div>

          <div className="min-w-0">
            <p className="text-white text-sm font-semibold truncate">
              {displayName}
            </p>
            <p className="text-[#eee7d5] text-xs truncate">
              {displayRole}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 px-2 py-2 text-[#fff0bd] text-xs">
          <ShieldCheck size={15} className="text-[#f0c45b]" />
          Authorized Access
        </div>
      </div>
    </aside>
  );
}

export default Sidebar;
