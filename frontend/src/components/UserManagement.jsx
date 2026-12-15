
import { useCallback, useEffect, useState } from "react";
import {
  Users,
  Search,
  RefreshCw,
  ShieldCheck,
  Building2,
  UserCheck,
  UserX,
  Settings2,
  X,
} from "lucide-react";
import api from "../api";
import { hasPermission } from "../permissions";

function UserManagement({ currentUser }) {
  const canAssignRoles = hasPermission(currentUser, "users.assign_roles");
  const canDeactivate = hasPermission(currentUser, "users.deactivate");
  const isDepartmentHead = currentUser?.roles?.includes("department_head");
  const [users, setUsers] = useState([]);
  const [availableRoles, setAvailableRoles] = useState([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [savingEmail, setSavingEmail] = useState("");
  const [editingEmail, setEditingEmail] = useState(null);
  const [selectedRoles, setSelectedRoles] = useState([]);

  const currentEmail = currentUser?.email?.toLowerCase();

  const loadData = useCallback(async () => {
    try {
      // P2: roles list requires roles.view; users list requires
      // users.view. Load independently so a role without roles.view
      // (e.g. Data Protection Officer) can still list users.
      const [usersResult, rolesResult] = await Promise.allSettled([
        api.get("/users/"),
        api.get("/users/roles"),
      ]);

      if (usersResult.status !== "fulfilled") {
        throw usersResult.reason;
      }

      setUsers(usersResult.value.data.users || []);
      setAvailableRoles(
        rolesResult.status === "fulfilled"
          ? rolesResult.value.data.roles || []
          : []
      );
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to load user management data. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      api.get("/users/"),
      api.get("/users/roles"),
    ])
      .then(([usersResult, rolesResult]) => {
        if (!active) return;
        if (usersResult.status !== "fulfilled") {
          setError(
            usersResult.reason.response?.data?.detail ||
              "Unable to load user management data. Please try again."
          );
          return;
        }
        setUsers(usersResult.value.data.users || []);
        setAvailableRoles(
          rolesResult.status === "fulfilled"
            ? rolesResult.value.data.roles || []
            : []
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function refreshData() {
    setLoading(true);
    setError("");
    loadData();
  }

  const filteredUsers = users.filter((user) => {
    const query = search.toLowerCase();

    return (
      user.full_name?.toLowerCase().includes(query) ||
      user.email?.toLowerCase().includes(query) ||
      user.roles?.some((role) =>
        role.name?.toLowerCase().includes(query)
      ) ||
      user.departments?.some((department) =>
        department.name?.toLowerCase().includes(query)
      )
    );
  });

  const activeCount = users.filter((user) => user.is_active).length;
  const inactiveCount = users.length - activeCount;

  function startRoleEditing(user) {
    setMessage("");
    setError("");
    setEditingEmail(user.email);
    setSelectedRoles(user.roles?.map((role) => role.slug) || []);
  }

  function toggleRole(slug) {
    setSelectedRoles((previous) =>
      previous.includes(slug)
        ? previous.filter((role) => role !== slug)
        : [...previous, slug]
    );
  }

  async function saveRoles(email) {
    if (selectedRoles.length === 0) {
      setError("A user must have at least one assigned role.");
      return;
    }

    setSavingEmail(email);
    setError("");
    setMessage("");

    try {
      await api.put(
        `/users/${encodeURIComponent(email)}/roles`,
        { role_slugs: selectedRoles }
      );

      setMessage(`Roles updated successfully for ${email}.`);
      setEditingEmail(null);
      setLoading(true);
      await loadData();
    } catch (err) {
      setError(
        err.response?.data?.detail?.message ||
          err.response?.data?.detail ||
          "Unable to update user roles."
      );
    } finally {
      setSavingEmail("");
    }
  }

  async function toggleUserStatus(user) {
    const action = user.is_active ? "deactivate" : "activate";

    const confirmed = window.confirm(
      `Are you sure you want to ${action} ${user.email}?`
    );

    if (!confirmed) return;

    setSavingEmail(user.email);
    setError("");
    setMessage("");

    try {
      await api.patch(
        `/users/${encodeURIComponent(user.email)}/status`,
        { is_active: !user.is_active }
      );

      setMessage(
        `${user.full_name}'s account has been ${action}d successfully.`
      );

      setLoading(true);
      await loadData();
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to update account status."
      );
    } finally {
      setSavingEmail("");
    }
  }

  if (loading) {
    return (
      <div className="bg-white rounded-2xl border border-[#e5e1d8] p-10 text-center">
        <RefreshCw className="animate-spin mx-auto text-[#087e83]" size={28} />
        <p className="text-[#64748b] mt-3">Loading user records...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <ShieldCheck className="text-[#087e83]" size={18} />
            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Administration
            </span>
          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            {isDepartmentHead
              ? "Department User / Role Management"
              : "User Management"}
          </h2>

          <p className="text-sm text-[#64748b] mt-1">
            {isDepartmentHead
              ? "Manage officer roles and account status within your assigned department."
              : "Manage registered accounts, assigned roles and account status."}
          </p>
        </div>

        <button
          onClick={refreshData}
          className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-[#dce5e8] text-[#087e83] hover:bg-[#eaf5f3] text-sm font-semibold"
        >
          <RefreshCw size={17} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-[#fbecee] border border-[#edcbd1] text-[#923c4b] text-sm">
          {typeof error === "string" ? error : JSON.stringify(error)}
        </div>
      )}

      {message && (
        <div className="p-4 rounded-xl bg-[#eaf5f0] border border-[#cce8d9] text-[#26734c] text-sm">
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm text-[#64748b]">Total Users</p>
            <Users className="text-[#416c9e]" size={21} />
          </div>
          <p className="text-3xl font-bold text-[#14243a] mt-3">
            {users.length}
          </p>
        </div>

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm text-[#64748b]">Active Accounts</p>
            <UserCheck className="text-[#087e83]" size={21} />
          </div>
          <p className="text-3xl font-bold text-[#087e83] mt-3">
            {activeCount}
          </p>
        </div>

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm text-[#64748b]">Inactive Accounts</p>
            <UserX className="text-[#a77920]" size={21} />
          </div>
          <p className="text-3xl font-bold text-[#a77920] mt-3">
            {inactiveCount}
          </p>
        </div>
      </div>

      <div className="bg-white border border-[#e5e1d8] rounded-2xl shadow-sm overflow-hidden">
        <div className="p-5 border-b border-[#eeeae2] flex flex-col sm:flex-row gap-3 sm:items-center justify-between">
          <div>
            <h3 className="font-bold text-[#14243a]">Registered Users</h3>
            <p className="text-xs text-[#84909f] mt-1">
              {filteredUsers.length} account(s) displayed
            </p>
          </div>

          <div className="relative w-full sm:max-w-xs">
            <Search
              size={17}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-[#84909f]"
            />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search name, email, role..."
              className="w-full pl-10 pr-3 py-2.5 rounded-xl border border-[#e5e1d8] bg-[#fafaf8] text-sm outline-none focus:border-[#087e83]"
            />
          </div>
        </div>

        {filteredUsers.length === 0 ? (
          <div className="p-10 text-center text-[#84909f] text-sm">
            No matching user accounts found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-[#f7f6f2] text-xs uppercase tracking-wide text-[#64748b]">
                <tr>
                  <th className="px-5 py-4">User</th>
                  <th className="px-5 py-4">Assigned Roles</th>
                  <th className="px-5 py-4">Departments</th>
                  <th className="px-5 py-4">Status</th>
                  <th className="px-5 py-4">Actions</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-[#eeeae2]">
                {filteredUsers.map((user) => {
                  const isEditing = editingEmail === user.email;
                  const isSaving = savingEmail === user.email;
                  const isOwnAccount =
                    user.email.toLowerCase() === currentEmail;
                  const canManageUser =
                    user.managed_by_current_user && !isOwnAccount;

                  return (
                    <tr key={user.email} className="align-top hover:bg-[#fcfcfa]">
                      <td className="px-5 py-5 min-w-[220px]">
                        <p className="font-semibold text-sm text-[#14243a]">
                          {user.full_name}
                        </p>
                        <p className="text-xs text-[#84909f] mt-1">
                          {user.email}
                        </p>
                        {isOwnAccount && (
                          <span className="inline-block mt-2 text-[10px] font-semibold text-[#416c9e] bg-[#e9eef5] px-2 py-1 rounded-full">
                            YOUR ACCOUNT
                          </span>
                        )}
                      </td>

                      <td className="px-5 py-5 min-w-[190px]">
                        <div className="flex flex-wrap gap-1.5">
                          {user.roles?.length ? (
                            user.roles.map((role) => (
                              <span
                                key={role.slug}
                                className="text-xs px-2 py-1 rounded-lg bg-[#e9eef5] text-[#345678]"
                              >
                                {role.name}
                              </span>
                            ))
                          ) : (
                            <span className="text-xs text-[#a77920]">
                              No RBAC role assigned
                            </span>
                          )}
                        </div>

                        {user.legacy_role && (
                          <p className="text-[10px] text-[#84909f] mt-2">
                            Legacy: {user.legacy_role}
                          </p>
                        )}
                      </td>

                      <td className="px-5 py-5 min-w-[190px]">
                        {user.departments?.length ? (
                          <div className="space-y-2">
                            {user.departments.map((department) => (
                              <div
                                key={department.department_id}
                                className="flex items-start gap-2 text-xs text-[#475569]"
                              >
                                <Building2
                                  size={14}
                                  className="text-[#087e83] mt-0.5 shrink-0"
                                />
                                <span>
                                  {department.name}
                                  {department.is_primary && (
                                    <span className="text-[#087e83] ml-1">
                                      (Primary)
                                    </span>
                                  )}
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span className="text-xs text-[#84909f]">
                            No department
                          </span>
                        )}
                      </td>

                      <td className="px-5 py-5">
                        <span
                          className={`inline-flex px-2.5 py-1 rounded-full text-xs font-semibold ${
                            user.is_active
                              ? "bg-[#e5f4eb] text-[#26734c]"
                              : "bg-[#fbecee] text-[#923c4b]"
                          }`}
                        >
                          {user.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>

                      <td className="px-5 py-5 min-w-[150px]">
                        <div className="flex flex-col items-start gap-2">
                          {canAssignRoles && canManageUser && (
                            <button
                              onClick={() =>
                                isEditing
                                  ? setEditingEmail(null)
                                  : startRoleEditing(user)
                              }
                              className="flex items-center gap-1.5 text-xs font-semibold text-[#416c9e] hover:text-[#14243a]"
                            >
                              {isEditing ? <X size={15} /> : <Settings2 size={15} />}
                              {isEditing ? "Close" : "Manage Roles"}
                            </button>
                          )}

                          {canDeactivate && canManageUser && (
                            <button
                              disabled={isSaving || isOwnAccount}
                              onClick={() => toggleUserStatus(user)}
                              className="text-xs font-semibold text-[#923c4b] hover:underline disabled:opacity-40 disabled:cursor-not-allowed"
                            >
                              {isSaving
                                ? "Please wait..."
                                : user.is_active
                                  ? "Deactivate"
                                  : "Activate"}
                            </button>
                          )}

                          {isOwnAccount && (
                            <span className="text-[10px] text-[#84909f]">
                              Cannot deactivate own account
                            </span>
                          )}
                        </div>

                        {isEditing && (
                          <div className="mt-4 p-3 rounded-xl bg-[#f7f8fa] border border-[#e5e1d8] min-w-[220px]">
                            <p className="text-xs font-bold text-[#14243a] mb-3">
                              Select user roles
                            </p>

                            <div className="space-y-2 max-h-52 overflow-y-auto">
                              {availableRoles.map((role) => {
                                const isSuperAdmin =
                                  role.slug === "super_administrator";
                                const alreadyHasSuperAdmin =
                                  user.roles?.some(
                                    (item) =>
                                      item.slug === "super_administrator"
                                  );

                                return (
                                  <label
                                    key={role.slug}
                                    className="flex items-center gap-2 text-xs text-[#475569]"
                                  >
                                    <input
                                      type="checkbox"
                                      checked={selectedRoles.includes(role.slug)}
                                      disabled={
                                        isSuperAdmin &&
                                        (!alreadyHasSuperAdmin || isSuperAdmin)
                                      }
                                      onChange={() => toggleRole(role.slug)}
                                      className="accent-[#087e83]"
                                    />
                                    {role.name}
                                    {isSuperAdmin && (
                                      <span className="text-[10px] text-[#84909f]">
                                        Protected
                                      </span>
                                    )}
                                  </label>
                                );
                              })}
                            </div>

                            <button
                              onClick={() => saveRoles(user.email)}
                              disabled={isSaving || selectedRoles.length === 0}
                              className="mt-3 w-full rounded-lg bg-[#087e83] hover:bg-[#06696d] text-white py-2 text-xs font-semibold disabled:opacity-50"
                            >
                              {isSaving ? "Saving..." : "Save Roles"}
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="flex items-start gap-3 p-4 rounded-xl bg-[#eef3f8] border border-[#dce5ee]">
        <ShieldCheck size={18} className="text-[#416c9e] shrink-0 mt-0.5" />
        <p className="text-xs text-[#536779] leading-relaxed">
          {isDepartmentHead
            ? "Only officers assigned exclusively to your department can be managed. Administrator and Department Head roles are not assignable. Every role and account-status change is recorded in the audit log."
            : "Administrative actions are limited by your role. Super Administrator appointments and department-scoped user changes are enforced by the backend and recorded in the audit log."}
        </p>
      </div>
    </div>
  );
}

export default UserManagement;
