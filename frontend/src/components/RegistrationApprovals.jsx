
import { useEffect, useState } from "react";
import api from "../api";
import {
  UserCheck,
  CheckCircle,
  XCircle,
  RefreshCw,
  Clock,
  Building2,
  ShieldCheck,
  AlertCircle,
  Fingerprint,
  FileCheck2,
} from "lucide-react";

function RegistrationApprovals({ currentUser }) {
  const isDepartmentHead = currentUser?.roles?.includes("department_head");
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [processingId, setProcessingId] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [rejectingId, setRejectingId] = useState(null);
  const [comments, setComments] = useState("");

  useEffect(() => {
    let active = true;
    api.get("/registration-requests/pending")
      .then((response) => {
        if (active) setRequests(response.data.requests || []);
      })
      .catch((err) => {
        if (active) {
          setError(
            err.response?.data?.detail ||
              "Unable to load pending registration requests."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function loadRequests() {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/registration-requests/pending");
      setRequests(response.data.requests || []);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to load pending registration requests."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleApprove(requestId) {
    const confirmed = window.confirm(
      "Are you sure you want to approve this registration?"
    );

    if (!confirmed) return;

    setProcessingId(requestId);
    setError("");
    setSuccess("");

    try {
      await api.post(
        `/registration-requests/${requestId}/approve`
      );

      setSuccess("Registration approved successfully.");
      setRequests((previous) =>
        previous.filter((request) => request.request_id !== requestId)
      );
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to approve registration."
      );
    } finally {
      setProcessingId(null);
    }
  }

  async function handleReject(requestId) {
    if (comments.trim().length < 3) {
      setError("Please enter a rejection reason (at least 3 characters).");
      return;
    }

    setProcessingId(requestId);
    setError("");
    setSuccess("");

    try {
      await api.post(
        `/registration-requests/${requestId}/reject`,
        { comments: comments.trim() }
      );

      setSuccess("Registration request rejected.");
      setRequests((previous) =>
        previous.filter((request) => request.request_id !== requestId)
      );
      setRejectingId(null);
      setComments("");
    } catch (err) {
      setError(
        err.response?.data?.detail || "Unable to reject registration."
      );
    } finally {
      setProcessingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-violet-100 p-3 text-violet-700">
              <UserCheck size={25} />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-800">
                Registration Approvals
              </h1>
              <p className="mt-1 text-sm text-slate-500">
                {isDepartmentHead
                  ? "Review verified requests for your assigned department. Department Head and administrator roles are reserved for the Super Administrator."
                  : "Review verified registration requests within your administrative authority."}
              </p>
            </div>
          </div>
        </div>

        <button
          onClick={loadRequests}
          disabled={loading}
          className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="rounded-2xl border border-violet-100 bg-violet-50 p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium text-violet-700">
              Pending Requests
            </p>
            <Clock className="text-violet-600" size={22} />
          </div>
          <p className="mt-2 text-3xl font-bold text-violet-900">
            {requests.length}
          </p>
        </div>

        <div className="rounded-2xl border border-teal-100 bg-teal-50 p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium text-teal-700">
              Approval Authority
            </p>
            <ShieldCheck className="text-teal-600" size={22} />
          </div>
          <p className="mt-2 text-lg font-bold text-teal-900">
            {isDepartmentHead ? "Department Head" : "Administrative Review"}
          </p>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          {error}
        </div>
      )}

      {success && (
        <div className="flex items-start gap-2 rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-700">
          <CheckCircle size={18} className="mt-0.5 shrink-0" />
          {success}
        </div>
      )}

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center text-slate-500">
          <RefreshCw className="mx-auto mb-3 animate-spin" size={28} />
          Loading registration requests...
        </div>
      ) : requests.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <CheckCircle className="mx-auto mb-3 text-teal-500" size={38} />
          <h2 className="text-lg font-semibold text-slate-800">
            No pending requests
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            New registration requests will appear here for review.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {requests.map((request) => (
            <div
              key={request.request_id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h2 className="text-lg font-bold text-slate-800">
                    {request.full_name}
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    {request.email}
                  </p>
                </div>

                <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
                  Pending
                </span>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
                  <Fingerprint className="mt-0.5 text-indigo-600" size={19} />
                  <div>
                    <p className="text-xs text-slate-500">Employee ID</p>
                    <p className="text-sm font-semibold text-slate-800 break-all">
                      {request.employee_id || "Not provided"}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
                  <FileCheck2 className="mt-0.5 text-sky-600" size={19} />
                  <div>
                    <p className="text-xs text-slate-500">Proof Reference</p>
                    <p className="text-sm font-semibold text-slate-800 whitespace-pre-wrap break-words">
                      {request.proof_reference || "Not provided"}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
                  <ShieldCheck className="mt-0.5 text-violet-600" size={19} />
                  <div>
                    <p className="text-xs text-slate-500">Requested Role</p>
                    <p className="text-sm font-semibold text-slate-800">
                      {request.requested_role?.name || "Not specified"}
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3 rounded-xl bg-slate-50 p-3">
                  <Building2 className="mt-0.5 text-teal-600" size={19} />
                  <div>
                    <p className="text-xs text-slate-500">Department</p>
                    <p className="text-sm font-semibold text-slate-800">
                      {request.requested_department?.name || "Not specified"}
                    </p>
                  </div>
                </div>
              </div>

              <p className="mt-3 text-xs text-slate-400">
                Submitted:{" "}
                {request.created_at
                  ? new Date(request.created_at).toLocaleString()
                  : "Date unavailable"}
              </p>

              <div
                className={`mt-3 inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold ${
                  request.email_verified
                    ? "bg-teal-50 text-teal-700"
                    : "bg-amber-50 text-amber-700"
                }`}
              >
                {request.email_verified ? (
                  <CheckCircle size={17} />
                ) : (
                  <AlertCircle size={17} />
                )}
                {request.email_verified
                  ? "Email Verified"
                  : "Email Not Verified"}
              </div>

              {!request.email_verified && (
                <p className="mt-2 text-xs text-amber-700">
                  Email verification is required before this registration can be approved.
                </p>
              )}

              {rejectingId === request.request_id && (
                <div className="mt-5 rounded-xl border border-red-100 bg-red-50 p-4">
                  <label className="mb-2 block text-sm font-semibold text-slate-700">
                    Reason for rejection
                  </label>
                  <textarea
                    value={comments}
                    onChange={(event) => setComments(event.target.value)}
                    placeholder="Enter the reason for rejecting this request..."
                    rows={3}
                    className="w-full rounded-xl border border-slate-200 bg-white p-3 text-sm outline-none focus:border-red-300 focus:ring-2 focus:ring-red-100"
                  />

                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      onClick={() => handleReject(request.request_id)}
                      disabled={processingId === request.request_id}
                      className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                    >
                      {processingId === request.request_id
                        ? "Processing..."
                        : "Confirm Rejection"}
                    </button>
                    <button
                      onClick={() => {
                        setRejectingId(null);
                        setComments("");
                        setError("");
                      }}
                      className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-50"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              <div className="mt-5 flex flex-wrap gap-3">
                <button
                  onClick={() => handleApprove(request.request_id)}
                  disabled={
                    processingId === request.request_id ||
                    !request.email_verified
                  }
                  title={
                    !request.email_verified
                      ? "Email verification is required before approval."
                      : "Approve registration"
                  }
                  className="flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <CheckCircle size={17} />
                  Approve
                </button>

                <button
                  onClick={() => {
                    setRejectingId(request.request_id);
                    setComments("");
                    setError("");
                  }}
                  disabled={processingId === request.request_id}
                  className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50"
                >
                  <XCircle size={17} />
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default RegistrationApprovals;
