
import { useEffect, useState } from "react";

import {
  ShieldCheck,
  RefreshCw,
  Search,
  FileText,
  Clock3,
  User,
  Fingerprint,
  Activity,
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  Lock,
  History,
  Send,
  Check,
  XCircle,
  UserPlus,
  Printer,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";


function formatDate(value) {
  if (!value) return "—";

  return new Date(value).toLocaleString();
}


function formatFileSize(bytes) {
  if (!bytes) return "0 Bytes";

  const units = ["Bytes", "KB", "MB", "GB"];
  const index = Math.floor(Math.log(bytes) / Math.log(1024));

  return (
    (bytes / Math.pow(1024, index)).toFixed(2) +
    " " +
    units[index]
  );
}


const ACTION_STYLES = {
  EVIDENCE_UPLOADED: {
    color: "bg-[#e1f2ef] text-[#087e83]",
    icon: FileText,
  },
  INTEGRITY_VERIFIED: {
    color: "bg-[#e1f2ef] text-[#087e83]",
    icon: ShieldCheck,
  },
  EVIDENCE_VIEWED: {
    color: "bg-[#e9eef5] text-[#14243a]",
    icon: Eye,
  },
  EVIDENCE_DOWNLOADED: {
    color: "bg-[#f8f0dc] text-[#8b6824]",
    icon: Download,
  },
  INTEGRITY_FAILED: {
    color: "bg-[#f3e7e9] text-[#773b45]",
    icon: AlertCircle,
  },
  FILE_MISSING: {
    color: "bg-[#f3e7e9] text-[#773b45]",
    icon: AlertCircle,
  },
};


function ChainOfCustody({ currentUser, initialEvidenceId = "" }) {
  const [evidence, setEvidence] = useState([]);
  const [selectedEvidence, setSelectedEvidence] = useState("");
  const [custodyData, setCustodyData] = useState(null);

  // Custody action state (P2)
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [actionSuccess, setActionSuccess] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [actionReason, setActionReason] = useState("");
  const [decisionComment, setDecisionComment] = useState("");

  const [loading, setLoading] = useState(true);
  const [timelineLoading, setTimelineLoading] = useState(false);

  const [searchTerm, setSearchTerm] = useState("");
  const [caseFilter, setCaseFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [appliedFilters, setAppliedFilters] = useState({});
  const [integrityStatus, setIntegrityStatus] = useState("UNVERIFIED");
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");

  // ---------------------------------------
  // LOAD ACCESSIBLE EVIDENCE
  // ---------------------------------------

  async function loadEvidence(filters = {}) {
    try {
      const params = {};
      if (filters.search) params.search = filters.search;
      if (filters.case_id) params.case_id = filters.case_id;
      if (filters.department_id) params.department_id = filters.department_id;
      if (filters.status) params.status = filters.status;
      if (filters.date_from) params.date_from = filters.date_from;
      if (filters.date_to) params.date_to = filters.date_to;
      const response = await api.get("/chain-of-custody/", { params });

      const records = Array.isArray(response.data?.items)
        ? response.data.items
        : [];

      setEvidence(records);

      if (records.length > 0) {
        setSelectedEvidence((previous) => {
          if (previous && records.some(
            (item) => item.evidence_id === previous
          )) {
            return previous;
          }

          return records[0].evidence_id;
        });
      } else {
        setSelectedEvidence("");
        setCustodyData(null);
      }
    } catch (err) {
      console.error("Evidence loading error:", err);

      setError(
        err.response?.data?.detail ||
        "Unable to load accessible evidence records."
      );
    } finally {
      setLoading(false);
    }
  }


  useEffect(() => {
    let active = true;
    api.get("/chain-of-custody/")
      .then((response) => {
        if (!active) return;
        const records = Array.isArray(response.data?.items)
          ? response.data.items
          : [];
        setEvidence(records);
        if (records.length > 0) {
          setTimelineLoading(true);
          setSelectedEvidence((previous) =>
            previous && records.some((item) => item.evidence_id === previous)
              ? previous
              : initialEvidenceId && records.some(
                    (item) => item.evidence_id === initialEvidenceId
                  )
                ? initialEvidenceId
                : records[0].evidence_id
          );
        } else {
          setSelectedEvidence("");
          setCustodyData(null);
          setTimelineLoading(false);
        }
      })
      .catch((err) => {
        if (!active) return;
        console.error("Evidence loading error:", err);
        setError(
          err.response?.data?.detail ||
            "Unable to load accessible evidence records."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [initialEvidenceId]);


  // ---------------------------------------
  // LOAD SELECTED EVIDENCE HISTORY
  // ---------------------------------------

  async function loadTimeline(evidenceId, filters = {}) {
    if (!evidenceId) return;
    try {
      const response = await api.get(
        `/chain-of-custody/${encodeURIComponent(evidenceId)}`,
        { params: { action: filters.action || undefined, date_from: filters.date_from || undefined, date_to: filters.date_to || undefined } }
      );

      setCustodyData(response.data);
      setIntegrityStatus("UNVERIFIED");
    } catch (err) {
      console.error("Chain of custody loading error:", err);

      setCustodyData(null);

      setError(
        err.response?.data?.detail ||
        "Unable to load the evidence activity history."
      );
    } finally {
      setTimelineLoading(false);
    }
  }


  useEffect(() => {
    if (!selectedEvidence) return undefined;
    let active = true;
    api.get(
      `/chain-of-custody/${encodeURIComponent(selectedEvidence)}`,
      {
        params: {
          action: appliedFilters.action || undefined,
          date_from: appliedFilters.date_from || undefined,
          date_to: appliedFilters.date_to || undefined,
        },
      }
    )
      .then((response) => {
        if (!active) return;
        setCustodyData(response.data);
        setIntegrityStatus("UNVERIFIED");
      })
      .catch((err) => {
        if (!active) return;
        console.error("Chain of custody loading error:", err);
        setCustodyData(null);
        setError(
          err.response?.data?.detail ||
            "Unable to load the evidence activity history."
        );
      })
      .finally(() => {
        if (active) setTimelineLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedEvidence, appliedFilters]);


  // ---------------------------------------
  // SEARCH
  // ---------------------------------------

  const filteredEvidence = evidence;


  const events = custodyData?.events || [];
  const evidenceDetails = custodyData?.evidence;
  const currentCustody = custodyData?.current_custody || null;
  const transfers = custodyData?.transfers || [];
  const pendingTransfers = transfers.filter((t) => t.status === "PENDING");
  const myEmail = (currentUser?.email || "").toLowerCase();
  const isCurrentCustodian =
    currentCustody?.current_custodian_email?.toLowerCase() === myEmail &&
    myEmail.length > 0;

  function applyFilters(event) {
    event.preventDefault();
    const filters = {
      search: searchTerm.trim(),
      case_id: caseFilter,
      department_id: departmentFilter,
      status: statusFilter,
      action: actionFilter.trim(),
      date_from: dateFrom,
      date_to: dateTo,
    };
    setAppliedFilters(filters);
    setLoading(true);
    setTimelineLoading(true);
    setError("");
    loadEvidence(filters);
  }

  function refreshEvidence(filters = {}) {
    setLoading(true);
    setError("");
    loadEvidence(filters);
  }

  function refreshTimeline(evidenceId, filters = {}) {
    if (!evidenceId) return Promise.resolve();
    setTimelineLoading(true);
    setError("");
    return loadTimeline(evidenceId, filters);
  }

  async function verifySelectedEvidence() {
    if (!selectedEvidence) return;
    setVerifying(true);
    setError("");
    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(selectedEvidence)}/verify`
      );
      await refreshTimeline(selectedEvidence, appliedFilters);
      setIntegrityStatus(response.data.integrity_status || "VERIFIED");
    } catch (err) {
      await refreshTimeline(selectedEvidence, appliedFilters);
      setIntegrityStatus(err.response?.status === 409 ? "TAMPERED" : "UNVERIFIED");
      setError(
        err.response?.status === 409
          ? "Integrity verification failed; the evidence may be tampered."
          : err.response?.data?.detail || "Unable to verify evidence integrity."
      );
    } finally {
      setVerifying(false);
    }
  }

  async function exportCustody() {
    if (!selectedEvidence) return;
    try {
      const response = await api.get(
        `/chain-of-custody/${encodeURIComponent(selectedEvidence)}/export.csv`,
        {
          params: {
            action: appliedFilters.action || undefined,
            date_from: appliedFilters.date_from || undefined,
            date_to: appliedFilters.date_to || undefined,
          },
          responseType: "blob",
        }
      );
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = "chain-of-custody.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to export custody history.");
    }
  }

  // ---------------------------------------
  // CUSTODY ACTIONS (P2)
  // ---------------------------------------

  async function runCustodyAction(endpoint, payload, successMessage) {
    setActionBusy(true);
    setActionError("");
    setActionSuccess("");
    try {
      await api.post(endpoint, payload);
      setActionSuccess(successMessage);
      setRecipientEmail("");
      setActionReason("");
      setDecisionComment("");
      await refreshTimeline(selectedEvidence);
    } catch (err) {
      setActionError(
        typeof err.response?.data?.detail === "string"
          ? err.response.data.detail
          : "The custody operation failed. The backend may have denied access for your role."
      );
    } finally {
      setActionBusy(false);
    }
  }

  function assignCustody(event) {
    event.preventDefault();
    runCustodyAction(
      `/chain-of-custody/${encodeURIComponent(selectedEvidence)}/assign`,
      { recipient_email: recipientEmail.trim(), reason: actionReason.trim() || undefined },
      "Custody assigned successfully."
    );
  }

  function transferCustody(event) {
    event.preventDefault();
    runCustodyAction(
      `/chain-of-custody/${encodeURIComponent(selectedEvidence)}/transfer`,
      { recipient_email: recipientEmail.trim(), reason: actionReason.trim() || undefined },
      "Transfer requested. Awaiting recipient acceptance."
    );
  }

  function decideTransfer(transferId, decision) {
    runCustodyAction(
      `/chain-of-custody/transfers/${transferId}/${decision}`,
      { response_comment: decisionComment.trim() || undefined },
      decision === "accept" ? "Transfer accepted." : "Transfer rejected."
    );
  }

  function cancelTransfer(transferId) {
    runCustodyAction(
      `/chain-of-custody/transfers/${transferId}/cancel`,
      { response_comment: decisionComment.trim() || undefined },
      "Transfer request cancelled."
    );
  }


  // ---------------------------------------
  // PAGE UI
  // ---------------------------------------

  return (
    <div className="space-y-7">

      {/* HEADER */}

      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">

        <div>

          <div className="flex items-center gap-2 mb-2">

            <ShieldCheck size={17} className="text-[#087e83]" />

            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Evidence Accountability
            </span>

          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Chain of Custody
          </h2>

          <p className="text-[#64748b] mt-1">
            Review the recorded history of digital evidence activities.
          </p>

        </div>


        <button
          onClick={() => {
            refreshEvidence(appliedFilters);

            if (selectedEvidence) {
              refreshTimeline(selectedEvidence, appliedFilters);
            }
          }}
          disabled={loading || timelineLoading}
          className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-[#dcd8cd] bg-white text-[#14243a] hover:bg-[#f7f6f2] text-sm font-semibold transition disabled:opacity-50"
        >

          <RefreshCw
            size={17}
            className={loading || timelineLoading ? "animate-spin" : ""}
          />

          Refresh History

        </button>

      </div>


      {/* ERROR */}

      {error && (

        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f3e7e9] border border-[#e7cdd2] text-[#773b45]">

          <AlertCircle size={19} className="shrink-0 mt-0.5" />

          <p className="text-sm font-medium">{error}</p>

        </div>

      )}


      {/* SUMMARY */}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">

        <SummaryCard
          title="Accessible Evidence"
          value={evidence.length}
          icon={FileText}
          color="navy"
        />

        <SummaryCard
          title="Recorded Events"
          value={events.length}
          icon={Activity}
          color="teal"
        />

        <SummaryCard
          title="Selected Evidence"
          value={evidenceDetails ? "Active" : "—"}
          icon={Fingerprint}
          color="gold"
        />

      </div>


      {/* EVIDENCE SELECTOR */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex items-center gap-3 mb-5">

          <div className="p-3 bg-[#e1f2ef] rounded-xl">

            <Search size={21} className="text-[#087e83]" />

          </div>

          <div>

            <h3 className="text-lg font-bold text-[#14243a]">
              Select Evidence Record
            </h3>

            <p className="text-sm text-[#84909f] mt-1">
              Choose an evidence file to inspect its recorded history.
            </p>

          </div>

        </div>


        <form onSubmit={applyFilters} className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
          <input
            type="text"
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
            placeholder="Search filename, case ID, or evidence ID"
            className="w-full border border-[#e5e1d8] bg-[#faf9f6] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]"
          />
          <input value={caseFilter} onChange={(event) => setCaseFilter(event.target.value)} placeholder="Case ID" className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm" />
          <input value={departmentFilter} onChange={(event) => setDepartmentFilter(event.target.value)} placeholder="Department ID" className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm" />
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="w-full border border-[#e5e1d8] bg-white rounded-xl px-4 py-3 text-sm">
            <option value="">All evidence statuses</option>
            <option value="Pending">Pending</option>
            <option value="Approved">Approved</option>
            <option value="Rejected">Rejected</option>
          </select>
          <input value={actionFilter} onChange={(event) => setActionFilter(event.target.value)} placeholder="Event action" className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} aria-label="Date from" className="min-w-0 border border-[#e5e1d8] rounded-xl px-2 py-3 text-sm" />
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} aria-label="Date to" className="min-w-0 border border-[#e5e1d8] rounded-xl px-2 py-3 text-sm" />
          </div>
          <div className="flex items-center gap-2 md:col-span-3">
            <button type="submit" className="inline-flex items-center gap-2 rounded-xl bg-[#087e83] px-4 py-2.5 text-sm font-semibold text-white"><Search size={15} />Apply filters</button>
            <button type="button" onClick={() => {
              setSearchTerm(""); setCaseFilter(""); setDepartmentFilter("");
              setStatusFilter(""); setActionFilter(""); setDateFrom(""); setDateTo("");
              setAppliedFilters({});
              setLoading(true); setTimelineLoading(true); setError("");
              loadEvidence({});
            }} className="rounded-xl border border-[#e5e1d8] px-4 py-2.5 text-sm font-semibold">Clear</button>
          </div>
        </form>


        {loading ? (

          <div className="text-center py-8 text-[#64748b]">
            <RefreshCw size={23} className="animate-spin mx-auto mb-3 text-[#087e83]" />
            <p className="text-sm">Loading evidence records...</p>
          </div>

        ) : filteredEvidence.length === 0 ? (

          <div className="text-center py-8 text-[#84909f]">
            <FileText size={32} className="mx-auto mb-3" />
            <p className="text-sm font-medium">
              No accessible evidence records found.
            </p>
          </div>

        ) : (

          <div className="space-y-2">

            {filteredEvidence.map((item) => (

              <button
                key={item.evidence_id}
                type="button"
                onClick={() => {
                  setTimelineLoading(true);
                  setSelectedEvidence(item.evidence_id);
                }}
                className={`w-full flex items-center justify-between gap-4 p-4 rounded-xl border text-left transition ${
                  selectedEvidence === item.evidence_id
                    ? "border-[#087e83] bg-[#eaf5f3]"
                    : "border-[#e5e1d8] bg-[#faf9f6] hover:bg-[#f1f4f5]"
                }`}
              >

                <div className="flex items-center gap-3 min-w-0">

                  <div className="p-2.5 bg-white rounded-lg shrink-0">
                    <FileText size={19} className="text-[#087e83]" />
                  </div>

                  <div className="min-w-0">

                    <p className="text-sm font-semibold text-[#14243a] truncate">
                      {item.original_filename}
                    </p>

                    <p className="text-xs text-[#84909f] mt-1 break-all">
                      {item.evidence_id}
                    </p>

                  </div>

                </div>


                <div className="text-right shrink-0">

                  <p className="text-xs font-semibold text-[#64748b]">
                    {item.case_id}
                  </p>

                  <p className="text-xs text-[#84909f] mt-1">
                    {formatFileSize(item.file_size)}
                  </p>

                </div>

              </button>

            ))}

          </div>

        )}

      </div>


      {/* SELECTED EVIDENCE DETAILS */}

      {evidenceDetails && (

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

          <div className="flex items-center gap-3 mb-6">

            <div className="p-3 bg-[#e1f2ef] rounded-xl">
              <Fingerprint size={22} className="text-[#087e83]" />
            </div>

            <div>
              <h3 className="text-lg font-bold text-[#14243a]">
                Evidence Information
              </h3>

              <p className="text-sm text-[#84909f] mt-1">
                Original evidence record and integrity reference.
              </p>
            </div>

          </div>


          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">

            <InfoItem
              label="Original Filename"
              value={evidenceDetails.original_filename}
            />

            <InfoItem
              label="Evidence ID"
              value={evidenceDetails.evidence_id}
            />

            <InfoItem
              label="Case ID"
              value={evidenceDetails.case_id}
            />

            <InfoItem
              label="Uploaded By"
              value={evidenceDetails.uploaded_by}
            />

            <InfoItem
              label="Uploaded At"
              value={formatDate(evidenceDetails.uploaded_at)}
            />

            <InfoItem
              label="Evidence Status"
              value={evidenceDetails.status}
            />

            <InfoItem
              label="File Type"
              value={evidenceDetails.file_type}
            />

            <InfoItem
              label="File Size"
              value={formatFileSize(evidenceDetails.file_size)}
            />
            <InfoItem
              label="Integrity Status"
              value={integrityStatus === "VERIFIED" ? "Verified" : integrityStatus === "TAMPERED" ? "Tampered" : "Unverified"}
            />
            <InfoItem
              label="Retention / Legal Hold"
              value={`${evidenceDetails.legal_hold ? "Legal hold active" : "No legal hold"}${evidenceDetails.retention_until ? ` · retained until ${formatDate(evidenceDetails.retention_until)}` : ""}`}
            />

          </div>

          {hasPermission(currentUser, "evidence.verify") && (
            <button
              type="button"
              onClick={verifySelectedEvidence}
              disabled={verifying}
              className="mt-4 inline-flex items-center gap-2 rounded-xl bg-[#e1f2ef] px-4 py-2.5 text-sm font-semibold text-[#087e83] disabled:opacity-50"
            >
              {verifying ? <RefreshCw size={16} className="animate-spin" /> : <ShieldCheck size={16} />}
              {verifying ? "Verifying…" : "Verify SHA-256 integrity"}
            </button>
          )}

          <div className="mt-5 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">

            <div className="flex items-center gap-2 text-[#8b6824] mb-2">

              <Lock size={17} />

              <span className="text-sm font-semibold">
                SHA-256 Integrity Hash
              </span>

            </div>

            <p className="text-xs text-[#786b50] break-all font-mono leading-relaxed">
              {evidenceDetails.sha256_hash}
            </p>

          </div>

        </div>

      )}


      {/* CUSTODY ACTIONS (P2) */}
      {selectedEvidence && evidenceDetails && (
        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm space-y-5">
          <div className="flex items-center gap-3">
            <div className="p-3 bg-[#e1f2ef] rounded-xl">
              <UserPlus size={22} className="text-[#087e83]" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-[#14243a]">Custody Actions</h3>
              <p className="text-sm text-[#84909f] mt-1">
                {currentCustody
                  ? `Current custodian: ${currentCustody.current_custodian_email} (since ${formatDate(currentCustody.assigned_at)})`
                  : "No custodian has been assigned to this evidence yet."}
              </p>
            </div>
          </div>

          {actionError && (
            <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f3e7e9] border border-[#e7cdd2] text-[#773b45]">
              <AlertCircle size={19} className="shrink-0 mt-0.5" />
              <p className="text-sm font-medium">{actionError}</p>
            </div>
          )}
          {actionSuccess && (
            <div className="flex items-start gap-3 p-4 rounded-xl bg-[#e1f2ef] border border-[#bfe0d8] text-[#065f63]">
              <CheckCircle2 size={19} className="shrink-0 mt-0.5" />
              <p className="text-sm font-medium">{actionSuccess}</p>
            </div>
          )}

          {!currentCustody && hasPermission(currentUser, "custody.create") && (
            <form onSubmit={assignCustody} className="flex flex-col md:flex-row gap-3">
              <input
                type="email"
                required
                placeholder="Recipient custodian email"
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                className="flex-1 border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              />
              <input
                placeholder="Reason (optional)"
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                className="flex-1 border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              />
              <button
                type="submit"
                disabled={actionBusy}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-[#087e83] hover:bg-[#06696d] text-white text-sm font-semibold transition disabled:opacity-50"
              >
                <Send size={16} />
                Assign Custody
              </button>
            </form>
          )}

          {isCurrentCustodian && hasPermission(currentUser, "evidence.transfer") && (
            <form onSubmit={transferCustody} className="flex flex-col md:flex-row gap-3">
              <input
                type="email"
                required
                placeholder="Recipient custodian email"
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                className="flex-1 border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              />
              <input
                placeholder="Reason (optional)"
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                className="flex-1 border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              />
              <button
                type="submit"
                disabled={actionBusy}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-[#087e83] hover:bg-[#06696d] text-white text-sm font-semibold transition disabled:opacity-50"
              >
                <Send size={16} />
                Transfer Custody
              </button>
            </form>
          )}

          {pendingTransfers.length > 0 && (
            <div className="space-y-3">
              <input
                placeholder="Response comment for accept/reject/cancel (optional)"
                value={decisionComment}
                onChange={(e) => setDecisionComment(e.target.value)}
                className="w-full border border-[#ddd8cc] bg-white rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              />
              {pendingTransfers.map((transfer) => (
                <div
                  key={transfer.transfer_id}
                  className="flex flex-col md:flex-row md:items-center justify-between gap-3 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]"
                >
                  <p className="text-sm text-[#475569]">
                    <span className="font-semibold text-[#14243a]">
                      {transfer.requested_by_email}
                    </span>{" "}
                    →{" "}
                    <span className="font-semibold text-[#14243a]">
                      {transfer.recipient_email}
                    </span>
                    <span className="block text-xs text-[#84909f] mt-1">
                      Requested {formatDate(transfer.requested_at)}
                      {transfer.reason ? ` · ${transfer.reason}` : ""}
                    </span>
                  </p>
                  <div className="flex gap-2 shrink-0">
                    {transfer.recipient_email?.toLowerCase() === myEmail &&
                      hasPermission(currentUser, "evidence.transfer") && (
                        <>
                          <button
                            onClick={() => decideTransfer(transfer.transfer_id, "accept")}
                            disabled={actionBusy}
                            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-[#087e83] hover:bg-[#06696d] text-white text-xs font-semibold transition disabled:opacity-50"
                          >
                            <Check size={14} /> Accept
                          </button>
                          <button
                            onClick={() => decideTransfer(transfer.transfer_id, "reject")}
                            disabled={actionBusy}
                            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-[#f3e7e9] hover:bg-[#ead5d9] text-[#773b45] text-xs font-semibold transition disabled:opacity-50"
                          >
                            <XCircle size={14} /> Reject
                          </button>
                        </>
                      )}
                    {transfer.requested_by_email?.toLowerCase() === myEmail && (
                      <button
                        onClick={() => cancelTransfer(transfer.transfer_id)}
                        disabled={actionBusy}
                        className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-white border border-[#e5e1d8] text-[#773b45] text-xs font-semibold hover:bg-[#f3e7e9] transition disabled:opacity-50"
                      >
                        <XCircle size={14} /> Cancel
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}


      {/* TIMELINE */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">

          <div className="flex items-center gap-3">
            <div className="p-3 bg-[#e1f2ef] rounded-xl">
              <History size={22} className="text-[#087e83]" />
            </div>
            <div>
              <h3 className="text-lg font-bold text-[#14243a]">Evidence Activity Timeline</h3>
              <p className="text-sm text-[#84909f] mt-1">Chronological record of available evidence events.</p>
            </div>
          </div>
          <div className="no-print flex gap-2">
            <button onClick={exportCustody} disabled={!selectedEvidence} className="inline-flex items-center gap-2 rounded-xl bg-[#e1f2ef] px-3 py-2 text-sm font-semibold text-[#087e83] disabled:opacity-50"><Download size={15} />CSV</button>
            <button onClick={() => window.print()} className="inline-flex items-center gap-2 rounded-xl border border-[#e5e1d8] px-3 py-2 text-sm font-semibold"><Printer size={15} />Print</button>
          </div>

        </div>


        {timelineLoading ? (

          <div className="text-center py-12 text-[#64748b]">

            <RefreshCw size={25} className="animate-spin mx-auto mb-3 text-[#087e83]" />

            <p className="text-sm">Loading activity history...</p>

          </div>

        ) : !selectedEvidence ? (

          <div className="text-center py-12 text-[#84909f]">
            Select an evidence record to view its history.
          </div>

        ) : events.length === 0 ? (

          <div className="text-center py-12 text-[#84909f]">

            <Clock3 size={34} className="mx-auto mb-3" />

            <p className="text-sm font-semibold text-[#14243a]">
              No recorded activity found
            </p>

            <p className="text-xs mt-2">
              No activity events are currently available for this evidence.
            </p>

          </div>

        ) : (

          <div className="relative ml-3">

            <div className="absolute left-[15px] top-3 bottom-3 w-px bg-[#d9e5e3]" />


            <div className="space-y-7">

              {events.map((event, index) => {

                const style = ACTION_STYLES[event.action] || {
                  color: "bg-[#e9eef5] text-[#14243a]",
                  icon: Activity,
                };

                const EventIcon = style.icon;

                return (

                  <div
                    key={`${event.event_id}-${index}`}
                    className="relative flex gap-4"
                  >

                    <div className={`relative z-10 w-8 h-8 rounded-full flex items-center justify-center shrink-0 border-4 border-white ${style.color}`}>

                      <EventIcon size={15} />

                    </div>


                    <div className="flex-1 min-w-0 pb-2">

                      <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-2">

                        <div>

                          <h4 className="text-sm font-bold text-[#14243a]">
                            {event.description}
                          </h4>

                          <p className="text-xs text-[#84909f] mt-1">
                            {event.action}
                          </p>

                        </div>

                        <span className="inline-flex items-center gap-1.5 text-xs text-[#64748b] shrink-0">

                          <Clock3 size={13} />

                          {formatDate(event.created_at)}

                        </span>

                      </div>


                      <div className="mt-3 p-4 bg-[#faf9f6] border border-[#eeeae2] rounded-xl space-y-3">

                        <div className="flex items-start gap-2">

                          <User size={15} className="text-[#087e83] mt-0.5 shrink-0" />

                          <div className="min-w-0">

                            <p className="text-xs text-[#84909f]">
                              Recorded Actor
                            </p>

                            <p className="text-sm font-medium text-[#14243a] break-all">
                              {event.actor_email || "Not recorded"}
                            </p>

                          </div>

                        </div>


                        {event.details && (

                          <div>

                            <p className="text-xs text-[#84909f] mb-1">
                              Event Details
                            </p>

                            <p className="text-sm text-[#475569] break-words">
                              {event.details}
                            </p>

                          </div>

                        )}


                        {event.ip_address && (

                          <div>

                            <p className="text-xs text-[#84909f]">
                              IP Address
                            </p>

                            <p className="text-xs font-mono text-[#475569] mt-1">
                              {event.ip_address}
                            </p>

                          </div>

                        )}


                        <div className="flex items-center justify-between gap-3 pt-2 border-t border-[#e5e1d8]">

                          <span className="text-xs text-[#84909f]">
                            Record source
                          </span>

                          <span className="text-xs font-semibold text-[#087e83]">
                            {event.source === "evidence_record"
                              ? "Evidence Record"
                              : "Audit Log"}
                          </span>

                        </div>

                      </div>

                    </div>

                  </div>

                );
              })}

            </div>

          </div>

        )}

      </div>


      <div className="print-report hidden">
        <h1>Chain of Custody Report</h1>
        <p>Generated {new Date().toLocaleString()}</p>
        <p>Evidence: {evidenceDetails?.evidence_id || "—"} · Case: {evidenceDetails?.case_id || "—"} · File: {evidenceDetails?.original_filename || "—"}</p>
        <p>Filters: {[appliedFilters.action && `action=${appliedFilters.action}`, appliedFilters.date_from && `from=${appliedFilters.date_from}`, appliedFilters.date_to && `to=${appliedFilters.date_to}`].filter(Boolean).join(" · ") || "None"}</p>
        <table>
          <thead><tr><th>Date</th><th>Action</th><th>Actor</th><th>Details</th><th>Source</th></tr></thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.event_id}>
                <td>{formatDate(event.created_at)}</td>
                <td>{event.action}</td>
                <td>{event.actor_email || "Not recorded"}</td>
                <td>{event.details || ""}</td>
                <td>{event.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* INFORMATION NOTE */}

      <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">

        <ShieldCheck size={19} className="text-[#8b6824] shrink-0 mt-0.5" />

        <div>

          <p className="text-sm font-semibold text-[#8b6824]">
            Historical Record Notice
          </p>

          <p className="text-xs text-[#786b50] mt-1 leading-relaxed">
            This timeline displays available digital evidence upload and audit events. It does not represent physical evidence handovers or custody transfers unless those events are separately recorded by the system.
          </p>

        </div>

      </div>

    </div>
  );
}


// ---------------------------------------
// INFORMATION ITEM
// ---------------------------------------

function InfoItem({ label, value }) {
  return (
    <div className="p-4 bg-[#faf9f6] border border-[#eeeae2] rounded-xl min-w-0">

      <p className="text-xs font-medium text-[#84909f] mb-2">
        {label}
      </p>

      <p className="text-sm font-semibold text-[#14243a] break-all">
        {value || "—"}
      </p>

    </div>
  );
}


// ---------------------------------------
// SUMMARY CARD
// ---------------------------------------

function SummaryCard({ title, value, icon: Icon, color }) {

  const styles = {
    navy: "bg-[#e9eef5] text-[#14243a]",
    teal: "bg-[#e1f2ef] text-[#087e83]",
    gold: "bg-[#f8f0dc] text-[#a77920]",
  };

  return (
    <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">

      <div className="flex items-center justify-between">

        <div>

          <p className="text-sm text-[#64748b] font-medium">
            {title}
          </p>

          <h3 className="text-3xl font-bold text-[#14243a] mt-3">
            {value}
          </h3>

        </div>

        <div className={`p-3 rounded-xl ${styles[color]}`}>
          <Icon size={22} />
        </div>

      </div>

    </div>
  );
}


export default ChainOfCustody;
