import { useCallback, useEffect, useState } from "react";

import {
  KeyRound,
  RefreshCw,
  ShieldCheck,
  AlertCircle,
  CheckCircle2,
  Send,
  XCircle,
  Check,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";

const GRANTABLE_PERMISSIONS = {
  case: ["cases.view"],
  evidence: ["evidence.view", "evidence.download"],
};

function asArray(data, ...keys) {
  if (Array.isArray(data)) return data;
  for (const key of keys) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return [];
}

function formatDate(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

function AccessRequests({ currentUser }) {
  const canCreate = hasPermission(currentUser, "access_requests.create");
  const canReview = hasPermission(currentUser, "access_requests.review");

  const [mine, setMine] = useState([]);
  const [queue, setQueue] = useState([]);
  const [grants, setGrants] = useState([]);
  const [caseOptions, setCaseOptions] = useState([]);
  const [evidenceOptions, setEvidenceOptions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busyId, setBusyId] = useState("");
  const [comments, setComments] = useState({});

  const [form, setForm] = useState({
    permission_key: "cases.view",
    scope_type: "case",
    scope_id: "",
    reason: "",
    requested_starts_at: "",
    requested_expires_at: "",
  });

  const load = useCallback(async () => {
    try {
      const jobs = [];
      if (canCreate) {
        jobs.push(
          api.get("/access-requests/mine").then((r) => setMine(asArray(r.data)))
        );
      }
      if (canReview) {
        jobs.push(
          api
            .get("/access-requests/review-queue")
            .then((r) => setQueue(asArray(r.data, "requests", "items")))
        );
        jobs.push(
          api
            .get("/access-requests/grants")
            .then((r) => setGrants(asArray(r.data, "items", "grants")))
        );
      }
      if (hasPermission(currentUser, "cases.view")) {
        jobs.push(
          api
            .get("/cases/")
            .then((r) => setCaseOptions(asArray(r.data, "cases", "items")))
            .catch(() => {})
        );
      }
      if (hasPermission(currentUser, "evidence.view")) {
        jobs.push(
          api
            .get("/evidence/")
            .then((r) => setEvidenceOptions(asArray(r.data, "evidence", "items")))
            .catch(() => {})
        );
      }
      const results = await Promise.allSettled(jobs);
      if (results.length && results.every((r) => r.status === "rejected")) {
        setError("Unable to load access requests. Please refresh.");
      }
    } finally {
      setLoading(false);
    }
  }, [canCreate, canReview, currentUser]);

  useEffect(() => {
    load();
  }, [load]);

  async function refresh() {
    setLoading(true);
    setError("");
    await load();
  }

  async function submitRequest(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!form.scope_id.trim()) {
      setError("Select or enter a case/evidence ID.");
      return;
    }
    if (!form.requested_starts_at || !form.requested_expires_at) {
      setError("Choose both an access start and expiry date/time.");
      return;
    }
    if (new Date(form.requested_expires_at) <= new Date(form.requested_starts_at)) {
      setError("Expiry must be after the access start.");
      return;
    }

    try {
      await api.post("/access-requests/", {
        permission_key: form.permission_key,
        scope_type: form.scope_type,
        scope_id: form.scope_id.trim(),
        reason: form.reason.trim(),
        requested_starts_at: new Date(form.requested_starts_at).toISOString(),
        requested_expires_at: new Date(form.requested_expires_at).toISOString(),
      });
      setSuccess("Access request submitted for department approval.");
      setForm((prev) => ({ ...prev, scope_id: "", reason: "" }));
      await refresh();
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to submit access request.");
    }
  }

  async function act(requestId, action) {
    setBusyId(requestId);
    setError("");
    setSuccess("");
    try {
      if (action === "cancel") {
        await api.post(`/access-requests/${requestId}/cancel`);
        setSuccess("Access request cancelled.");
      } else {
        await api.post(`/access-requests/${requestId}/${action}`, {
          comments: comments[requestId] || null,
        });
        setSuccess(
          action === "approve"
            ? "Access request approved; temporary grant issued."
            : "Access request rejected."
        );
      }

      await refresh();
    } catch (err) {
      setError(
        typeof err.response?.data?.detail === "string"
          ? err.response.data.detail
          : `Unable to ${action} this request.`
      );
    } finally {
      setBusyId("");
    }
  }

  async function revokeGrant(grant) {
    const reason = window.prompt(
      `Reason for revoking access granted to ${grant.user_email}:`
    );
    if (!reason || !reason.trim()) return;
    setBusyId(grant.grant_id);
    setError("");
    setSuccess("");
    try {
      await api.post(
        `/access-requests/grants/${encodeURIComponent(grant.grant_id)}/revoke`,
        { reason: reason.trim() }
      );
      setSuccess("Temporary access grant revoked.");
      await refresh();
    } catch (err) {
      setError(
        typeof err.response?.data?.detail === "string"
          ? err.response.data.detail
          : "Unable to revoke this grant."
      );
    } finally {
      setBusyId("");
    }
  }

  const scopeOptions = form.scope_type === "case" ? caseOptions : evidenceOptions;
  const inputClass =
    "w-full border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]";

  return (
    <div className="space-y-7">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <KeyRound size={17} className="text-[#087e83]" />
            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Temporary Access
            </span>
          </div>
          <h2 className="text-2xl font-bold text-[#14243a]">Access Requests</h2>
          <p className="text-[#64748b] mt-1">
            Request scoped temporary access, or review requests waiting for
            your department approval.
          </p>
        </div>

        <button
          onClick={load}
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

      {canCreate && (
        <form
          onSubmit={submitRequest}
          className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm space-y-4"
        >
          <h3 className="text-lg font-bold text-[#14243a]">New Access Request</h3>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <label className="space-y-2">
              <span className="text-xs font-semibold text-[#64748b]">Scope type</span>
              <select
                className={inputClass}
                value={form.scope_type}
                onChange={(e) =>
                  setForm((prev) => ({
                    ...prev,
                    scope_type: e.target.value,
                    permission_key: GRANTABLE_PERMISSIONS[e.target.value][0],
                    scope_id: "",
                  }))
                }
              >
                <option value="case">Case</option>
                <option value="evidence">Evidence</option>
              </select>
            </label>

            <label className="space-y-2">
              <span className="text-xs font-semibold text-[#64748b]">Permission requested</span>
              <select
                className={inputClass}
                value={form.permission_key}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, permission_key: e.target.value }))
                }
              >
                {GRANTABLE_PERMISSIONS[form.scope_type].map((key) => (
                  <option key={key} value={key}>
                    {key}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-2">
              <span className="text-xs font-semibold text-[#64748b]">
                {form.scope_type === "case" ? "Case ID" : "Evidence ID"}
              </span>
              <input
                className={inputClass}
                list="access-scope-options"
                value={form.scope_id}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, scope_id: e.target.value }))
                }
                placeholder="Select or paste an ID"
              />
              <datalist id="access-scope-options">
                {scopeOptions.map((item) => (
                  <option
                    key={item.case_id || item.evidence_id}
                    value={item.case_id || item.evidence_id}
                  >
                    {item.case_title || item.original_filename}
                  </option>
                ))}
              </datalist>
            </label>
          </div>

          <label className="space-y-2 block">
            <span className="text-xs font-semibold text-[#64748b]">Reason</span>
            <textarea
              className={inputClass}
              rows={3}
              value={form.reason}
              onChange={(e) =>
                setForm((prev) => ({ ...prev, reason: e.target.value }))
              }
              placeholder="Why is temporary access required?"
              required
            />
          </label>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="space-y-2">
              <span className="text-xs font-semibold text-[#64748b]">Access starts</span>
              <input
                type="datetime-local"
                className={inputClass}
                value={form.requested_starts_at}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, requested_starts_at: e.target.value }))
                }
                required
              />
            </label>
            <label className="space-y-2">
              <span className="text-xs font-semibold text-[#64748b]">Access expires</span>
              <input
                type="datetime-local"
                className={inputClass}
                value={form.requested_expires_at}
                onChange={(e) =>
                  setForm((prev) => ({ ...prev, requested_expires_at: e.target.value }))
                }
                required
              />
            </label>
          </div>

          <button
            type="submit"
            className="inline-flex items-center gap-2 bg-[#087e83] hover:bg-[#06696d] text-white px-5 py-3 rounded-xl text-sm font-semibold transition"
          >
            <Send size={16} />
            Submit Request
          </button>
        </form>
      )}

      {canCreate && (
        <section className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
          <h3 className="text-lg font-bold text-[#14243a] mb-4">My Requests</h3>
          {loading ? (
            <p className="text-sm text-[#84909f]">Loading your requests…</p>
          ) : mine.length === 0 ? (
            <p className="text-sm text-[#84909f]">You have not submitted any access requests.</p>
          ) : (
            <div className="space-y-3">
              {mine.map((item) => (
                <div
                  key={item.request_id}
                  className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-4 rounded-xl border border-[#e5e1d8] bg-[#faf9f6]"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-[#14243a]">
                      {item.permission_key} · {item.scope_type} ·{" "}
                      <span className="break-all">{item.scope_id}</span>
                    </p>
                    <p className="text-xs text-[#84909f] mt-1">
                      {item.status} · expires {formatDate(item.requested_expires_at)}
                    </p>
                    <p className="text-xs text-[#64748b] mt-1">{item.reason}</p>
                  </div>
                  {item.status === "pending" && (
                    <button
                      onClick={() => act(item.request_id, "cancel")}
                      disabled={busyId === item.request_id}
                      className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#f3e7e9] hover:bg-[#ead5d9] text-[#773b45] text-xs font-semibold transition disabled:opacity-50 shrink-0"
                    >
                      <XCircle size={15} />
                      {busyId === item.request_id ? "Working…" : "Cancel"}
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {canReview && (
        <section className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
          <h3 className="text-lg font-bold text-[#14243a] mb-1">Review Queue</h3>
          <p className="text-sm text-[#84909f] mb-4">
            Only requests requiring your configured department approval are shown.
          </p>
          {loading ? (
            <p className="text-sm text-[#84909f]">Loading review queue…</p>
          ) : queue.length === 0 ? (
            <p className="text-sm text-[#84909f]">No requests are awaiting your review.</p>
          ) : (
            <div className="space-y-3">
              {queue.map((item) => (
                <div
                  key={item.request_id}
                  className="p-4 rounded-xl border border-[#e5e1d8] bg-[#faf9f6] space-y-3"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#14243a]">
                      {item.requester_email} · {item.permission_key} · {item.scope_type} ·{" "}
                      <span className="break-all">{item.scope_id}</span>
                    </p>
                    <p className="text-xs text-[#84909f] mt-1">
                      {formatDate(item.requested_starts_at)} →{" "}
                      {formatDate(item.requested_expires_at)}
                    </p>
                    <p className="text-xs text-[#64748b] mt-1">{item.reason}</p>
                  </div>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      className="flex-1 border border-[#ddd8cc] bg-white rounded-xl px-4 py-2.5 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
                      placeholder="Decision comments (optional)"
                      value={comments[item.request_id] || ""}
                      onChange={(e) =>
                        setComments((prev) => ({
                          ...prev,
                          [item.request_id]: e.target.value,
                        }))
                      }
                    />
                    <button
                      onClick={() => act(item.request_id, "approve")}
                      disabled={busyId === item.request_id}
                      className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-[#087e83] hover:bg-[#06696d] text-white text-xs font-semibold transition disabled:opacity-50"
                    >
                      <Check size={15} />
                      Approve
                    </button>
                    <button
                      onClick={() => act(item.request_id, "reject")}
                      disabled={busyId === item.request_id}
                      className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-[#f3e7e9] hover:bg-[#ead5d9] text-[#773b45] text-xs font-semibold transition disabled:opacity-50"
                    >
                      <XCircle size={15} />
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {canReview && (
        <section className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">
          <h3 className="text-lg font-bold text-[#14243a] mb-1">Issued Access Grants</h3>
          <p className="text-sm text-[#84909f] mb-4">
            Active and scheduled grants within your configured department approval scope.
          </p>
          {loading ? (
            <p className="text-sm text-[#84909f]">Loading grants…</p>
          ) : grants.length === 0 ? (
            <p className="text-sm text-[#84909f]">No revocable grants are available in your scope.</p>
          ) : (
            <div className="space-y-3">
              {grants.map((grant) => (
                <div key={grant.grant_id} className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-4 rounded-xl border border-[#e5e1d8] bg-[#faf9f6]">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-[#14243a] break-all">
                      {grant.user_email} · {grant.permission_key}
                    </p>
                    <p className="mt-1 text-xs text-[#64748b]">
                      {grant.scope_type}: {grant.scope_id} · {grant.status}
                    </p>
                    <p className="mt-1 text-xs text-[#84909f]">
                      Expires {formatDate(grant.expires_at)}
                    </p>
                  </div>
                  <button
                    onClick={() => revokeGrant(grant)}
                    disabled={busyId === grant.grant_id}
                    className="inline-flex items-center gap-2 rounded-lg bg-[#f3e7e9] px-4 py-2.5 text-xs font-semibold text-[#773b45] hover:bg-[#ead5d9] disabled:opacity-50 shrink-0"
                  >
                    <XCircle size={15} />
                    {busyId === grant.grant_id ? "Revoking…" : "Revoke"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {!canCreate && !canReview && (
        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">
          <ShieldCheck size={19} className="text-[#8b6824] shrink-0 mt-0.5" />
          <p className="text-sm text-[#786b50]">
            Your role cannot submit or review access requests. The backend
            enforces this even if this page is opened directly.
          </p>
        </div>
      )}
    </div>
  );
}

export default AccessRequests;
