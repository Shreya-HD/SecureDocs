import { useCallback, useEffect, useState } from "react";

import {
  Building2,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  Plus,
  ShieldCheck,
  UserPlus,
  KeyRound,
  Ban,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";

function asArray(data, ...keys) {
  if (Array.isArray(data)) return data;
  for (const key of keys) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return [];
}

function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleDateString();
}

function DepartmentManagement({ currentUser }) {
  const canManage = hasPermission(currentUser, "departments.manage");
  const canViewUsers = hasPermission(currentUser, "users.view");

  const [departments, setDepartments] = useState([]);
  const [users, setUsers] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busy, setBusy] = useState(false);

  const [newDept, setNewDept] = useState({ name: "", code: "", description: "" });
  const [memberEmail, setMemberEmail] = useState("");
  const [memberPrimary, setMemberPrimary] = useState(false);
  const [approverEmail, setApproverEmail] = useState("");
  const [approverResource, setApproverResource] = useState("case");
  const [approverFrom, setApproverFrom] = useState("");
  const [approverUntil, setApproverUntil] = useState("");

  const load = useCallback(async () => {
    try {
      const jobs = [
        api.get("/departments/").then((r) => setDepartments(asArray(r.data, "departments", "items"))),
      ];
      if (canViewUsers) {
        jobs.push(
          api
            .get("/users/")
            .then((r) => setUsers(asArray(r.data, "users", "items")))
            .catch(() => setUsers([]))
        );
      }
      const results = await Promise.allSettled(jobs);
      if (results[0].status === "rejected") {
        setError("Unable to load departments. Please refresh.");
      }
    } finally {
      setLoading(false);
    }
  }, [canViewUsers]);

  const loadDetail = useCallback(async (id) => {
    if (!id) return;
    try {
      const response = await api.get(`/departments/${id}`);
      setDetail(response.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to load department detail.");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const jobs = [
      api.get("/departments/").then((response) => {
        if (active) {
          setDepartments(asArray(response.data, "departments", "items"));
        }
      }),
    ];
    if (canViewUsers) {
      jobs.push(
        api
          .get("/users/")
          .then((response) => {
            if (active) setUsers(asArray(response.data, "users", "items"));
          })
          .catch(() => {
            if (active) setUsers([]);
          })
      );
    }
    Promise.allSettled(jobs).then((results) => {
      if (!active) return;
      if (results[0].status === "rejected") {
        setError("Unable to load departments. Please refresh.");
      }
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [canViewUsers]);

  useEffect(() => {
    if (!selectedId) return undefined;
    let active = true;
    api.get(`/departments/${selectedId}`)
      .then((response) => {
        if (active) setDetail(response.data);
      })
      .catch((err) => {
        if (active) {
          setError(err.response?.data?.detail || "Unable to load department detail.");
        }
      })
      .finally(() => {
        if (active) setDetailLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  function refreshDepartments() {
    setLoading(true);
    setError("");
    load();
  }

  async function run(action, successMessage) {
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await action();
      setSuccess(successMessage);
      setLoading(true);
      await load();
      if (selectedId) {
        setDetailLoading(true);
        await loadDetail(selectedId);
      }
    } catch (err) {
      setError(
        typeof err.response?.data?.detail === "string"
          ? err.response.data.detail
          : "The operation failed. Please try again."
      );
    } finally {
      setBusy(false);
    }
  }

  async function createDepartment(event) {
    event.preventDefault();
    await run(
      () =>
        api.post("/departments/", {
          name: newDept.name.trim(),
          code: newDept.code.trim().toUpperCase(),
          description: newDept.description.trim() || null,
        }),
      "Department created."
    );
    setNewDept({ name: "", code: "", description: "" });
  }

  async function toggleActive(department) {
    await run(
      () =>
        api.put(`/departments/${department.department_id}`, {
          is_active: !department.is_active,
        }),
      `Department ${department.is_active ? "deactivated" : "activated"}.`
    );
  }

  async function addMember(event) {
    event.preventDefault();
    await run(
      () =>
        api.post(`/departments/${selectedId}/members`, {
          user_email: memberEmail,
          is_primary: memberPrimary,
        }),
      "Member added to department."
    );
    setMemberEmail("");
    setMemberPrimary(false);
  }

  async function removeMember(email) {
    await run(
      () => api.delete(`/departments/${selectedId}/members/${encodeURIComponent(email)}`),
      "Member removed from department."
    );
  }

  async function addApprover(event) {
    event.preventDefault();
    await run(
      () =>
        api.post(`/departments/${selectedId}/approvers`, {
          user_email: approverEmail,
          resource_type: approverResource,
          valid_from: approverFrom ? new Date(approverFrom).toISOString() : null,
          valid_until: approverUntil ? new Date(approverUntil).toISOString() : null,
        }),
      "Approval authority added."
    );
    setApproverEmail("");
  }

  async function removeApprover(authorityId) {
    await run(
      () => api.delete(`/departments/${selectedId}/approvers/${authorityId}`),
      "Approval authority removed."
    );
  }

  const inputClass =
    "w-full border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]";
  const members = detail?.members || [];
  const authorities = detail?.approval_authorities || [];

  return (
    <div className="space-y-7">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <Building2 size={17} className="text-[#087e83]" />
            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Organization
            </span>
          </div>
          <h2 className="text-2xl font-bold text-[#14243a]">Departments</h2>
          <p className="text-[#64748b] mt-1">
            Department memberships and approval authorities that drive
            scoped access across the system.
          </p>
        </div>

        <button
          onClick={refreshDepartments}
          disabled={loading}
          className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-[#dcd8cd] bg-white text-[#14243a] hover:bg-[#f7f6f2] text-sm font-semibold transition disabled:opacity-50"
        >
          <RefreshCw size={17} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f3e7e9] border border-[#e7cdd2] text-[#773b45]">
          <AlertCircle size={19} className="shrink-0 mt-0.5" />
          <p className="text-sm font-medium">{error}</p>
        </div>
      )}
      {success && (
        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#e1f2ef] border border-[#bfe0d8] text-[#065f63]">
          <CheckCircle2 size={19} className="shrink-0 mt-0.5" />
          <p className="text-sm font-medium">{success}</p>
        </div>
      )}

      {canManage && (
        <form
          onSubmit={createDepartment}
          className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm space-y-4"
        >
          <h3 className="text-lg font-bold text-[#14243a]">Create Department</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <input
              className={inputClass}
              placeholder="Department name"
              value={newDept.name}
              onChange={(e) => setNewDept({ ...newDept, name: e.target.value })}
              required
            />
            <input
              className={inputClass}
              placeholder="Code (e.g. INV)"
              value={newDept.code}
              onChange={(e) => setNewDept({ ...newDept, code: e.target.value })}
              required
            />
            <input
              className={inputClass}
              placeholder="Description (optional)"
              value={newDept.description}
              onChange={(e) => setNewDept({ ...newDept, description: e.target.value })}
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-2 bg-[#087e83] hover:bg-[#06696d] text-white px-5 py-3 rounded-xl text-sm font-semibold transition disabled:opacity-50"
          >
            <Plus size={16} />
            Create Department
          </button>
        </form>
      )}

      <section className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
        <h3 className="text-lg font-bold text-[#14243a] mb-4">
          All Departments {departments.length > 0 && `(${departments.length})`}
        </h3>
        {loading ? (
          <p className="text-sm text-[#84909f]">Loading departments…</p>
        ) : departments.length === 0 ? (
          <p className="text-sm text-[#84909f]">No departments found.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {departments.map((dept) => (
              <div
                key={dept.department_id}
                className={`p-4 rounded-xl border text-left transition ${
                  selectedId === dept.department_id
                    ? "border-[#087e83] bg-[#eaf5f3]"
                    : "border-[#e5e1d8] bg-[#faf9f6]"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    setDetailLoading(true);
                    setSelectedId(dept.department_id);
                  }}
                  className="w-full text-left"
                >
                  <p className="text-sm font-bold text-[#14243a]">
                    {dept.name} <span className="text-[#087e83]">({dept.code})</span>
                  </p>
                  <p className="text-xs text-[#84909f] mt-1">
                    {dept.is_active ? "Active" : "Inactive"}
                    {dept.description ? ` · ${dept.description}` : ""}
                  </p>
                </button>
                {canManage && (
                  <button
                    onClick={() => toggleActive(dept)}
                    disabled={busy}
                    className="mt-3 inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-[#e5e1d8] text-xs font-semibold text-[#773b45] hover:bg-[#f3e7e9] transition disabled:opacity-50"
                  >
                    <Ban size={13} />
                    {dept.is_active ? "Deactivate" : "Activate"}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {selectedId && (
        <section className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm space-y-6">
          <h3 className="text-lg font-bold text-[#14243a]">
            {detail?.department?.name || "Department Detail"}
          </h3>

          {detailLoading ? (
            <p className="text-sm text-[#84909f]">Loading members and approvers…</p>
          ) : (
            <>
              <div>
                <h4 className="text-sm font-bold text-[#14243a] mb-3">
                  Members ({members.length})
                </h4>
                {members.length === 0 ? (
                  <p className="text-sm text-[#84909f]">No members yet.</p>
                ) : (
                  <div className="space-y-2">
                    {members.map((member) => (
                      <div
                        key={member.email}
                        className="flex items-center justify-between gap-3 p-3 rounded-xl bg-[#faf9f6] border border-[#e5e1d8]"
                      >
                        <p className="text-sm text-[#14243a]">
                          {member.full_name} · {member.email}
                          {member.is_primary && (
                            <span className="ml-2 text-xs font-semibold text-[#087e83]">
                              (primary)
                            </span>
                          )}
                          <span className="block text-xs text-[#84909f]">
                            Since {formatDate(member.assigned_at)}
                          </span>
                        </p>
                        {canManage && (
                          <button
                            onClick={() => removeMember(member.email)}
                            disabled={busy}
                            className="px-3 py-2 rounded-lg bg-[#f3e7e9] text-[#773b45] text-xs font-semibold hover:bg-[#ead5d9] transition disabled:opacity-50 shrink-0"
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {canManage && (
                  <form onSubmit={addMember} className="flex flex-col sm:flex-row gap-2 mt-4">
                    {canViewUsers ? (
                      <select
                        className={inputClass}
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                        required
                      >
                        <option value="">Select a user…</option>
                        {users.map((u) => (
                          <option key={u.email} value={u.email}>
                            {u.full_name} ({u.email})
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        className={inputClass}
                        type="email"
                        placeholder="User email"
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                        required
                      />
                    )}
                    <label className="inline-flex items-center gap-2 text-sm text-[#475569] shrink-0">
                      <input
                        type="checkbox"
                        checked={memberPrimary}
                        onChange={(e) => setMemberPrimary(e.target.checked)}
                      />
                      Primary department
                    </label>
                    <button
                      type="submit"
                      disabled={busy}
                      className="inline-flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-[#087e83] hover:bg-[#06696d] text-white text-sm font-semibold transition disabled:opacity-50 shrink-0"
                    >
                      <UserPlus size={16} />
                      Add Member
                    </button>
                  </form>
                )}
              </div>

              <div>
                <h4 className="text-sm font-bold text-[#14243a] mb-3 inline-flex items-center gap-2">
                  <KeyRound size={15} className="text-[#087e83]" />
                  Approval Authorities ({authorities.length})
                </h4>
                {authorities.length === 0 ? (
                  <p className="text-sm text-[#84909f]">No approvers configured.</p>
                ) : (
                  <div className="space-y-2">
                    {authorities.map((authority) => (
                      <div
                        key={authority.authority_id}
                        className="flex items-center justify-between gap-3 p-3 rounded-xl bg-[#faf9f6] border border-[#e5e1d8]"
                      >
                        <p className="text-sm text-[#14243a]">
                          {authority.user_email} ·{" "}
                          <span className="font-semibold">{authority.resource_type}</span>
                          <span className="block text-xs text-[#84909f]">
                            {authority.is_active ? "Active" : "Inactive"} · from{" "}
                            {formatDate(authority.valid_from)}
                            {authority.valid_until
                              ? ` · until ${formatDate(authority.valid_until)}`
                              : ""}
                          </span>
                        </p>
                        {canManage && (
                          <button
                            onClick={() => removeApprover(authority.authority_id)}
                            disabled={busy}
                            className="px-3 py-2 rounded-lg bg-[#f3e7e9] text-[#773b45] text-xs font-semibold hover:bg-[#ead5d9] transition disabled:opacity-50 shrink-0"
                          >
                            Revoke
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {canManage && (
                  <form onSubmit={addApprover} className="grid grid-cols-1 md:grid-cols-4 gap-2 mt-4">
                    {canViewUsers ? (
                      <select
                        className={inputClass}
                        value={approverEmail}
                        onChange={(e) => setApproverEmail(e.target.value)}
                        required
                      >
                        <option value="">Select approver…</option>
                        {users.map((u) => (
                          <option key={u.email} value={u.email}>
                            {u.full_name} ({u.email})
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        className={inputClass}
                        type="email"
                        placeholder="Approver email"
                        value={approverEmail}
                        onChange={(e) => setApproverEmail(e.target.value)}
                        required
                      />
                    )}
                    <select
                      className={inputClass}
                      value={approverResource}
                      onChange={(e) => setApproverResource(e.target.value)}
                    >
                      <option value="case">Case approvals</option>
                      <option value="evidence">Evidence approvals</option>
                    </select>
                    <input
                      type="datetime-local"
                      className={inputClass}
                      value={approverFrom}
                      onChange={(e) => setApproverFrom(e.target.value)}
                      title="Valid from (optional)"
                    />
                    <input
                      type="datetime-local"
                      className={inputClass}
                      value={approverUntil}
                      onChange={(e) => setApproverUntil(e.target.value)}
                      title="Valid until (optional)"
                    />
                    <button
                      type="submit"
                      disabled={busy}
                      className="inline-flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-[#087e83] hover:bg-[#06696d] text-white text-sm font-semibold transition disabled:opacity-50 md:col-span-4"
                    >
                      <ShieldCheck size={16} />
                      Add Approver
                    </button>
                  </form>
                )}
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}

export default DepartmentManagement;
