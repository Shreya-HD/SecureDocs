
import { useCallback, useEffect, useState } from "react";
import {
  ClipboardList,
  Search,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  AlertCircle,
  Clock,
  User,
  FileText,
  Download,
  Printer,
} from "lucide-react";

import api from "../api";

const PAGE_SIZE = 10;

function formatDate(value) {
  if (!value) return "Date unavailable";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString();
}

function AuditLogs() {
  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);

  const [actor, setActor] = useState("");
  const [action, setAction] = useState("");
  const [caseId, setCaseId] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  function filterParams(currentOffset = 0) {
    const params = { limit: PAGE_SIZE, offset: currentOffset };
    if (actor.trim()) params.actor_email = actor.trim();
    if (action.trim()) params.action = action.trim();
    if (caseId.trim()) params.case_id = caseId.trim();
    if (evidenceId.trim()) params.evidence_id = evidenceId.trim();
    if (departmentId.trim()) params.department_id = departmentId.trim();
    if (search.trim()) params.search = search.trim();
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;
    return params;
  }

  const loadAuditLogs = useCallback(async (currentOffset = 0, filters = {}) => {
    try {
      const response = await api.get("/audit-logs/", {
        params: {
          limit: PAGE_SIZE,
          offset: currentOffset,
          ...filters,
        },
      });

      setRecords(response.data.items || []);
      setTotal(response.data.total || 0);
      setOffset(currentOffset);
    } catch (err) {
      setRecords([]);
      setTotal(0);

      if (err.response?.status === 403) {
        setError("You do not have permission to view audit logs.");
      } else if (err.response?.status === 401) {
        setError("Your session has expired. Please log in again.");
      } else {
        setError(
          err.response?.data?.detail ||
          "Unable to load audit records. Please check the backend connection."
        );
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/audit-logs/", {
      params: { limit: PAGE_SIZE, offset: 0 },
    })
      .then((response) => {
        if (!active) return;
        setRecords(response.data.items || []);
        setTotal(response.data.total || 0);
        setOffset(0);
      })
      .catch((err) => {
        if (!active) return;
        setRecords([]);
        setTotal(0);
        setError(
          err.response?.data?.detail ||
            "Unable to load audit records. Please check the backend connection."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function refreshAuditLogs(currentOffset = offset, filters = filterParams(currentOffset)) {
    setLoading(true);
    setError("");
    loadAuditLogs(currentOffset, filters);
  }

  function applyFilters(event) {
    event.preventDefault();
    refreshAuditLogs(0, filterParams(0));
  }

  function clearFilters() {
    setActor("");
    setAction("");
    setCaseId("");
    setEvidenceId("");
    setDepartmentId("");
    setSearch("");
    setDateFrom("");
    setDateTo("");
    setOffset(0);

    setLoading(true);
    setError("");

    api.get("/audit-logs/", {
      params: {
        limit: PAGE_SIZE,
        offset: 0,
      },
    })
      .then((response) => {
        setRecords(response.data.items || []);
        setTotal(response.data.total || 0);
      })
      .catch((err) => {
        setRecords([]);
        setTotal(0);
        setError(
          err.response?.data?.detail ||
          "Unable to load audit records."
        );
      })
      .finally(() => setLoading(false));
  }

  async function exportAuditLogs() {
    setError("");
    try {
      const response = await api.get("/audit-logs/export.csv", {
        params: filterParams(0),
        responseType: "blob",
      });
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = "audit-logs.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to export audit logs.");
    }
  }

  const firstRecord = total === 0 ? 0 : offset + 1;
  const lastRecord = Math.min(offset + PAGE_SIZE, total);

  return (
    <div className="space-y-7">

      {/* PAGE HEADER */}

      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <ShieldCheck size={17} className="text-[#087e83]" />
            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Security and Accountability
            </span>
          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Audit Logs
          </h2>

          <p className="text-[#64748b] mt-1">
            Review recorded activities and maintain investigation accountability.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button onClick={exportAuditLogs} className="inline-flex items-center gap-2 bg-[#e1f2ef] text-[#087e83] px-4 py-3 rounded-xl text-sm font-semibold">
            <Download size={16} /> Export CSV
          </button>
          <button onClick={() => window.print()} className="inline-flex items-center gap-2 border border-[#dcd8cd] bg-white px-4 py-3 rounded-xl text-sm font-semibold">
            <Printer size={16} /> Print report
          </button>
          <button
            onClick={() => refreshAuditLogs(offset)}
            disabled={loading}
            className="flex items-center justify-center gap-2 bg-[#087e83] hover:bg-[#06696d] disabled:opacity-50 text-white px-5 py-3 rounded-xl text-sm font-semibold shadow-md transition"
          >
            <RefreshCw size={17} className={loading ? "animate-spin" : ""} />
            Refresh Records
          </button>
        </div>
      </div>

      {/* SUMMARY */}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">
          <div className="flex justify-between items-center">
            <div>
              <p className="text-sm text-[#64748b] font-medium">
                Matching Records
              </p>

              <h3 className="text-3xl font-bold text-[#14243a] mt-3">
                {loading ? "..." : total}
              </h3>
            </div>

            <div className="p-3 rounded-xl bg-[#e1f2ef] text-[#087e83]">
              <ClipboardList size={23} />
            </div>
          </div>
        </div>

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">
          <div className="flex justify-between items-center">
            <div>
              <p className="text-sm text-[#64748b] font-medium">
                Records on This Page
              </p>

              <h3 className="text-3xl font-bold text-[#14243a] mt-3">
                {loading ? "..." : records.length}
              </h3>
            </div>

            <div className="p-3 rounded-xl bg-[#e9eef5] text-[#416c9e]">
              <FileText size={23} />
            </div>
          </div>
        </div>

        <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">
          <div className="flex justify-between items-center">
            <div>
              <p className="text-sm text-[#64748b] font-medium">
                Current Page
              </p>

              <h3 className="text-3xl font-bold text-[#14243a] mt-3">
                {loading ? "..." : total === 0 ? 0 : Math.floor(offset / PAGE_SIZE) + 1}
              </h3>
            </div>

            <div className="p-3 rounded-xl bg-[#f8f0dc] text-[#a77920]">
              <Clock size={23} />
            </div>
          </div>
        </div>

      </div>

      {/* FILTERS */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex items-center gap-2 mb-5">
          <Search size={19} className="text-[#087e83]" />

          <h3 className="font-bold text-[#14243a]">
            Search Audit Records
          </h3>
        </div>

        <form onSubmit={applyFilters}>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">

            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">
                Actor Email
              </label>

              <input
                value={actor}
                onChange={(e) => setActor(e.target.value)}
                placeholder="Search user email"
                className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">
                Action
              </label>

              <input
                value={action}
                onChange={(e) => setAction(e.target.value)}
                placeholder="e.g. EVIDENCE_UPLOADED"
                className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">
                Case ID
              </label>

              <input
                value={caseId}
                onChange={(e) => setCaseId(e.target.value)}
                placeholder="Enter case ID"
                className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">
                Evidence ID
              </label>

              <input
                value={evidenceId}
                onChange={(e) => setEvidenceId(e.target.value)}
                placeholder="Enter evidence ID"
                className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">Department ID</label>
              <input value={departmentId} onChange={(e) => setDepartmentId(e.target.value)} placeholder="Filter department" className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">Search details</label>
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search action/details/IDs" className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">Date from</label>
              <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#64748b] mb-2">Date to</label>
              <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="w-full border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm outline-none focus:border-[#087e83]" />
            </div>

          </div>

          <div className="flex flex-wrap gap-3 mt-5">
            <button
              type="submit"
              disabled={loading}
              className="flex items-center gap-2 bg-[#087e83] hover:bg-[#06696d] text-white px-5 py-2.5 rounded-xl text-sm font-semibold transition disabled:opacity-50"
            >
              <Search size={16} />
              Apply Filters
            </button>

            <button
              type="button"
              onClick={clearFilters}
              className="border border-[#e5e1d8] hover:bg-[#f7f6f2] text-[#475569] px-5 py-2.5 rounded-xl text-sm font-semibold transition"
            >
              Clear Filters
            </button>
          </div>
        </form>
      </div>

      <div className="print-report hidden">
        <h1>Audit Activity Report</h1>
        <p>Generated {new Date().toLocaleString()} · Showing {firstRecord}–{lastRecord} of {total} matching record(s)</p>
        <p>Filters: {[actor && `actor=${actor}`, action && `action=${action}`, caseId && `case=${caseId}`, departmentId && `department=${departmentId}`, dateFrom && `from=${dateFrom}`, dateTo && `to=${dateTo}`].filter(Boolean).join(" · ") || "None"}</p>
        <table>
          <thead><tr><th>Date</th><th>Actor</th><th>Action</th><th>Case</th><th>Evidence</th><th>Details</th></tr></thead>
          <tbody>
            {records.map((record) => (
              <tr key={record.audit_id}>
                <td>{formatDate(record.created_at)}</td>
                <td>{record.actor_email || "System / Unknown"}</td>
                <td>{record.action}</td>
                <td>{record.case_id || "—"}</td>
                <td>{record.evidence_id || "—"}</td>
                <td>{record.details || ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* ERROR */}

      {error && (
        <div className="bg-[#f3e7e9] border border-[#e5cbd0] text-[#773b45] rounded-xl p-4 flex items-start gap-3">
          <AlertCircle size={20} className="shrink-0 mt-0.5" />

          <p className="text-sm">{error}</p>
        </div>
      )}

      {/* AUDIT TABLE */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl shadow-sm overflow-hidden">

        <div className="p-6 border-b border-[#e5e1d8]">
          <h3 className="text-lg font-bold text-[#14243a]">
            Audit Activity History
          </h3>

          <p className="text-sm text-[#84909f] mt-1">
            Recorded system activities in chronological order.
          </p>
        </div>

        {loading ? (
          <div className="p-12 text-center">
            <RefreshCw size={28} className="animate-spin text-[#087e83] mx-auto mb-3" />

            <p className="text-sm text-[#64748b]">
              Loading audit records...
            </p>
          </div>
        ) : records.length === 0 ? (
          <div className="p-12 text-center">
            <ClipboardList size={35} className="text-[#a0a8b3] mx-auto mb-3" />

            <h4 className="font-semibold text-[#14243a]">
              No Audit Records Found
            </h4>

            <p className="text-sm text-[#84909f] mt-2">
              No records match the selected filters.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="bg-[#f7f6f2] text-[#64748b] text-xs uppercase tracking-wider">
                  <th className="px-5 py-4">Record ID</th>
                  <th className="px-5 py-4">Activity</th>
                  <th className="px-5 py-4">Actor</th>
                  <th className="px-5 py-4">Case / Evidence</th>
                  <th className="px-5 py-4">Date and Time</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-[#eeeae2]">
                {records.map((record) => (
                  <tr
                    key={record.audit_id}
                    className="hover:bg-[#faf9f6] transition"
                  >
                    <td className="px-5 py-4 text-sm font-semibold text-[#14243a]">
                      #{record.audit_id}
                    </td>

                    <td className="px-5 py-4">
                      <span className="inline-flex items-center px-3 py-1.5 rounded-lg bg-[#e1f2ef] text-[#087e83] text-xs font-bold">
                        {record.action}
                      </span>

                      {record.details && (
                        <p className="text-xs text-[#84909f] mt-2 max-w-xs break-words">
                          {record.details}
                        </p>
                      )}
                    </td>

                    <td className="px-5 py-4 text-sm text-[#475569]">
                      <div className="flex items-center gap-2">
                        <User size={15} className="text-[#84909f] shrink-0" />
                        <span className="break-all">
                          {record.actor_email || "System / Unknown"}
                        </span>
                      </div>

                      {record.ip_address && (
                        <p className="text-xs text-[#84909f] mt-2">
                          IP: {record.ip_address}
                        </p>
                      )}
                    </td>

                    <td className="px-5 py-4 text-xs text-[#64748b]">
                      <p>
                        <span className="font-semibold">Case:</span>{" "}
                        {record.case_id || "—"}
                      </p>

                      <p className="mt-2">
                        <span className="font-semibold">Evidence:</span>{" "}
                        {record.evidence_id || "—"}
                      </p>
                    </td>

                    <td className="px-5 py-4 text-xs text-[#64748b] whitespace-nowrap">
                      {formatDate(record.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* PAGINATION */}

        {!loading && total > 0 && (
          <div className="px-5 py-4 border-t border-[#e5e1d8] flex flex-col sm:flex-row items-center justify-between gap-4">

            <p className="text-xs text-[#64748b]">
              Showing {firstRecord}–{lastRecord} of {total} records
            </p>

            <div className="flex items-center gap-3">
              <button
                onClick={() => refreshAuditLogs(Math.max(0, offset - PAGE_SIZE))}
                disabled={offset === 0 || loading}
                className="flex items-center gap-1 px-4 py-2 rounded-lg border border-[#e5e1d8] text-sm text-[#475569] hover:bg-[#f7f6f2] disabled:opacity-40"
              >
                <ChevronLeft size={16} />
                Previous
              </button>

              <button
                onClick={() => refreshAuditLogs(offset + PAGE_SIZE)}
                disabled={offset + PAGE_SIZE >= total || loading}
                className="flex items-center gap-1 px-4 py-2 rounded-lg border border-[#e5e1d8] text-sm text-[#475569] hover:bg-[#f7f6f2] disabled:opacity-40"
              >
                Next
                <ChevronRight size={16} />
              </button>
            </div>
          </div>
        )}

      </div>

      <div className="flex items-center gap-2 text-xs text-[#84909f]">
        <ShieldCheck size={15} className="text-[#087e83]" />
        Audit records are displayed in read-only mode.
      </div>

    </div>
  );
}

export default AuditLogs;
