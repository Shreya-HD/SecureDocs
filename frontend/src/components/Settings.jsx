import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  Server,
  ShieldCheck,
  UserRound,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";

const inputClass =
  "mt-1 w-full rounded-xl border border-[#e5e1d8] bg-white px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]";

function Settings({ currentUser }) {
  const canViewSystem = hasPermission(currentUser, "settings.view");
  const [activeTab, setActiveTab] = useState("account");
  const [profile, setProfile] = useState(currentUser || {});
  const [systemStatus, setSystemStatus] = useState(null);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [loadingSystem, setLoadingSystem] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [revokeBusy, setRevokeBusy] = useState(false);
  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });

  useEffect(() => {
    let active = true;
    api.get("/profile")
      .then((response) => {
        if (active) setProfile(response.data.user || {});
      })
      .catch((err) => {
        if (active) {
          setError(err.response?.data?.detail || "Unable to load your profile.");
        }
      })
      .finally(() => {
        if (active) setLoadingProfile(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!canViewSystem || activeTab !== "system") return undefined;
    let active = true;
    api.get("/settings/system-status")
      .then((response) => {
        if (active) setSystemStatus(response.data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err.response?.data?.detail ||
              "Unable to load system configuration status."
          );
        }
      })
      .finally(() => {
        if (active) setLoadingSystem(false);
      });
    return () => {
      active = false;
    };
  }, [activeTab, canViewSystem]);

  async function changePassword(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setError("New password and confirmation do not match.");
      return;
    }
    setPasswordBusy(true);
    try {
      const response = await api.post("/auth/change-password", {
        current_password: passwordForm.current_password,
        new_password: passwordForm.new_password,
      });
      if (response.data.access_token) {
        localStorage.setItem("access_token", response.data.access_token);
      }
      setSuccess(response.data.message || "Password changed successfully.");
      setPasswordForm({
        current_password: "",
        new_password: "",
        confirm_password: "",
      });
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to change your password.");
    } finally {
      setPasswordBusy(false);
    }
  }

  async function revokeSessions() {
    if (!window.confirm(
      "Sign out all devices? You will need to sign in again on this device."
    )) {
      return;
    }

    setError("");
    setSuccess("");
    setRevokeBusy(true);
    try {
      const response = await api.post("/auth/revoke-sessions");
      window.dispatchEvent(
        new CustomEvent("sdems:session-expired", {
          detail: {
            message:
              response.data.message ||
              "All sessions were revoked. Please sign in again.",
          },
        })
      );
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to revoke sessions. Please try again."
      );
    } finally {
      setRevokeBusy(false);
    }
  }

  const roles = profile.role_details?.length
    ? profile.role_details
    : (profile.roles || []).map((slug) => ({ slug, name: slug }));
  const departments = profile.departments || [];
  const permissions = profile.permissions || [];

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
          Account preferences
        </p>
        <h1 className="mt-2 text-2xl font-bold text-[#14243a]">Settings</h1>
        <p className="mt-1 text-sm text-[#64748b]">
          Manage your account security and review your access.
        </p>
      </header>

      {(error || success) && (
        <div
          className={`flex items-start gap-3 rounded-xl border p-4 ${
            error
              ? "border-[#e7cdd2] bg-[#f3e7e9] text-[#773b45]"
              : "border-[#bfe0d8] bg-[#e1f2ef] text-[#065f63]"
          }`}
        >
          {error ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}
          <p className="text-sm">{error || success}</p>
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-[#e5e1d8]">
        <button
          type="button"
          onClick={() => setActiveTab("account")}
          className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold ${
            activeTab === "account"
              ? "border-[#087e83] text-[#087e83]"
              : "border-transparent text-[#64748b]"
          }`}
        >
          <UserRound size={16} /> Account & Security
        </button>
        {canViewSystem && (
          <button
            type="button"
            disabled={activeTab === "system"}
            onClick={() => {
              setLoadingSystem(true);
              setError("");
              setActiveTab("system");
            }}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold ${
              activeTab === "system"
                ? "border-[#087e83] text-[#087e83]"
                : "border-transparent text-[#64748b]"
            } disabled:cursor-default`}
          >
            <Server size={16} /> System Configuration
          </button>
        )}
      </div>

      {activeTab === "account" ? (
        <div className="grid gap-6 xl:grid-cols-2">
          <section className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
            <div className="mb-5 flex items-center gap-3">
              <div className="rounded-xl bg-[#e1f2ef] p-3 text-[#087e83]">
                <UserRound size={21} />
              </div>
              <div>
                <h2 className="font-bold text-[#14243a]">Profile & access</h2>
                <p className="text-xs text-[#84909f]">Your account information</p>
              </div>
            </div>
            {loadingProfile ? (
              <LoaderCircle className="animate-spin text-[#087e83]" size={22} />
            ) : (
              <div className="space-y-5">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Info label="Name" value={profile.full_name} />
                  <Info label="Email" value={profile.email} />
                  <Info label="Account status" value={profile.is_active ? "Active" : "Inactive"} />
                  <Info label="Assigned roles" value={roles.map((role) => role.name).join(", ") || "None"} />
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-semibold text-[#14243a]">Departments</h3>
                  {departments.length ? (
                    <ul className="space-y-2">
                      {departments.map((department) => (
                        <li key={department.department_id} className="rounded-lg bg-[#faf9f6] px-3 py-2 text-sm text-[#475569]">
                          {department.name} <span className="text-xs text-[#84909f]">({department.code}){department.is_primary ? " · Primary" : ""}</span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-sm text-[#84909f]">No department assignments.</p>}
                </div>
                <div>
                  <h3 className="mb-2 text-sm font-semibold text-[#14243a]">Effective permissions ({permissions.length})</h3>
                  {permissions.length ? (
                    <div className="flex flex-wrap gap-2">
                      {permissions.map((permission) => (
                        <span key={permission} className="rounded-full bg-[#e9eef5] px-2.5 py-1 text-xs text-[#416c9e]">{permission}</span>
                      ))}
                    </div>
                  ) : <p className="text-sm text-[#84909f]">No active role permissions.</p>}
                </div>
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
            <div className="mb-5 flex items-center gap-3">
              <div className="rounded-xl bg-[#f8f0dc] p-3 text-[#8b6824]">
                <LockKeyhole size={21} />
              </div>
              <div>
                <h2 className="font-bold text-[#14243a]">Change password</h2>
                <p className="text-xs text-[#84909f]">Confirm your current password first</p>
              </div>
            </div>
            <form onSubmit={changePassword} className="space-y-4">
              <label className="block text-sm font-medium text-[#475569]">
                Current password
                <input
                  type="password"
                  autoComplete="current-password"
                  required
                  value={passwordForm.current_password}
                  onChange={(event) => setPasswordForm({ ...passwordForm, current_password: event.target.value })}
                  className={inputClass}
                />
              </label>
              <label className="block text-sm font-medium text-[#475569]">
                New password
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  required
                  value={passwordForm.new_password}
                  onChange={(event) => setPasswordForm({ ...passwordForm, new_password: event.target.value })}
                  className={inputClass}
                />
              </label>
              <label className="block text-sm font-medium text-[#475569]">
                Confirm new password
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  required
                  value={passwordForm.confirm_password}
                  onChange={(event) => setPasswordForm({ ...passwordForm, confirm_password: event.target.value })}
                  className={inputClass}
                />
              </label>
              <p className="text-xs text-[#84909f]">
                Use at least 12 characters with uppercase and lowercase letters, a number, and a special character.
              </p>
              <button
                type="submit"
                disabled={passwordBusy}
                className="inline-flex items-center gap-2 rounded-xl bg-[#087e83] px-5 py-3 text-sm font-semibold text-white disabled:opacity-50"
              >
                <KeyRound size={16} />
                {passwordBusy ? "Updating…" : "Update password"}
              </button>
            </form>
            <div className="mt-7 border-t border-[#e5e1d8] pt-5">
              <h3 className="font-bold text-[#14243a]">Active sessions</h3>
              <p className="mt-1 text-sm text-[#64748b]">
                Revoke all previously issued sessions and sign in again here.
              </p>
              <button
                type="button"
                onClick={revokeSessions}
                disabled={revokeBusy}
                className="mt-4 inline-flex items-center gap-2 rounded-xl border border-[#e7cdd2] bg-[#f3e7e9] px-4 py-2.5 text-sm font-semibold text-[#773b45] transition hover:bg-[#ead5d9] disabled:opacity-50"
              >
                <ShieldCheck size={16} />
                {revokeBusy ? "Revoking sessions…" : "Sign Out All Devices"}
              </button>
            </div>
          </section>
        </div>
      ) : (
        <section className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
          <div className="mb-5 flex items-center gap-3">
            <div className="rounded-xl bg-[#e1f2ef] p-3 text-[#087e83]"><ShieldCheck size={21} /></div>
            <div>
              <h2 className="font-bold text-[#14243a]">Live system status</h2>
              <p className="text-xs text-[#84909f]">Non-secret operational configuration</p>
            </div>
          </div>
          {loadingSystem ? (
            <LoaderCircle className="animate-spin text-[#087e83]" size={22} />
          ) : systemStatus && (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <Info label="Environment" value={systemStatus.app_environment} />
              <Info label="Encryption" value={systemStatus.encryption_enabled ? "Enabled" : "Unavailable"} />
              <Info label="Storage backend" value={systemStatus.storage?.backend} />
              <Info label="Storage status" value={systemStatus.storage?.available ? "Available" : "Unavailable"} />
              <Info label="Storage path" value={systemStatus.storage?.path} />
              <Info label="Email provider mode" value={systemStatus.email_provider_mode} />
              <Info label="Retention enforcement" value={systemStatus.retention_enforcement_active ? "Active" : "Inactive"} />
              <Info label="Departments" value={systemStatus.counts?.departments} />
              <Info label="Roles" value={systemStatus.counts?.roles} />
              <Info label="Users" value={systemStatus.counts?.users} />
            </div>
          )}
        </section>
      )}
    </div>
  );
}

function Info({ label, value }) {
  return (
    <div className="min-w-0 rounded-xl bg-[#faf9f6] p-3">
      <p className="text-xs font-medium text-[#84909f]">{label}</p>
      <p className="mt-1 break-all text-sm font-semibold text-[#14243a]">
        {value === null || value === undefined || value === "" ? "—" : value}
      </p>
    </div>
  );
}

export default Settings;
