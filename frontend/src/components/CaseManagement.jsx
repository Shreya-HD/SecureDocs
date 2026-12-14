
import { useCallback, useState, useEffect } from "react";
import {
  Search,
  Plus,
  Eye,
  Filter,
  FolderKanban,
  X,
  RefreshCw,
  Building2,
  Save,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";

const CASE_STATUS_TRANSITIONS = {
  Open: ["Active", "Under Investigation", "Closed"],
  Active: ["Under Investigation", "Closed"],
  "Under Investigation": ["Active", "Closed"],
  Closed: ["Active", "Archived"],
  Archived: [],
};

function CaseManagement({ currentUser }) {
  const [cases, setCases] = useState([]);
  const [selectedCase, setSelectedCase] = useState(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [showForm, setShowForm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savingStatus, setSavingStatus] = useState(false);
  const [statusDraft, setStatusDraft] = useState("");
  const [statusError, setStatusError] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [form, setForm] = useState({
    case_title: "",
    case_type: "",
    description: "",
    incident_date: "",
  });

  // Load accessible cases from FastAPI/PostgreSQL
  const fetchCases = useCallback(async () => {
    try {
      const response = await api.get("/cases/");
      setCases(response.data.cases || []);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Unable to load cases. Please check your login and backend server."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/cases/")
      .then((response) => {
        if (active) setCases(response.data.cases || []);
      })
      .catch((err) => {
        if (active) {
          setError(
            err.response?.data?.detail ||
              "Unable to load cases. Please check your login and backend server."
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

  // Search and status filtering
  const filteredCases = cases.filter((item) => {
    const searchValue = search.toLowerCase();

    const matchesSearch =
      (item.case_id || "").toLowerCase().includes(searchValue) ||
      (item.case_title || "").toLowerCase().includes(searchValue) ||
      (item.department_name || "").toLowerCase().includes(searchValue);

    const matchesStatus =
      statusFilter === "All" || item.status === statusFilter;

    return matchesSearch && matchesStatus;
  });

  // Create a new investigation case
  async function handleCreateCase(e) {
    e.preventDefault();

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const payload = {
        case_title: form.case_title.trim(),
        case_type: form.case_type,
        description: form.description.trim(),
        incident_date: form.incident_date || null,
        assigned_users: [],
      };

      const response = await api.post("/cases/", payload);

      setSuccess(
        `Case ${response.data.case_id} created successfully.`
      );

      setForm({
        case_title: "",
        case_type: "",
        description: "",
        incident_date: "",
      });

      setShowForm(false);

      await fetchCases();
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Unable to create case. Please try again."
      );
    } finally {
      setSaving(false);
    }
  }

  // Summary counts
  const totalCases = cases.length;

  const openCases = cases.filter(
    (item) => item.status === "Open"
  ).length;

  const closedCases = cases.filter(
    (item) => item.status === "Closed"
  ).length;

  const statusStyle = {
    Open: "bg-[#e9eef5] text-[#31577e] border border-[#d4dfeb]",
    Active: "bg-[#e1f2ef] text-[#087e83] border border-[#c7e6df]",
    "Under Investigation":
      "bg-[#f8f0dc] text-[#947020] border border-[#eadbb6]",
    Closed:
      "bg-[#e1f2ef] text-[#087e83] border border-[#c7e6df]",
    Archived: "bg-[#e8e7e2] text-[#64748b] border border-[#d8d6cf]",
  };

  function formatDate(value) {
    if (!value) return "Not available";

    return new Date(value).toLocaleDateString("en-IN");
  }

  // Retrieve and display individual case details in a modal (P2:
  // replaces the previous alert() dialog).
  async function viewCase(caseId) {
    setError("");

    try {
      const response = await api.get(
        `/cases/${encodeURIComponent(caseId)}`
      );

      setSelectedCase(response.data);
      setStatusDraft(response.data.status);
      setStatusError("");
    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Unable to retrieve case details."
      );
    }
  }

  async function handleStatusUpdate(event) {
    event.preventDefault();
    if (!selectedCase || !statusDraft) return;
    setSavingStatus(true);
    setStatusError("");
    try {
      const response = await api.patch(
        `/cases/${encodeURIComponent(selectedCase.case_id)}/status`,
        { status: statusDraft }
      );
      const updatedCase = response.data.case;
      setSelectedCase(updatedCase);
      setStatusDraft(updatedCase.status);
      setCases((currentCases) =>
        currentCases.map((item) =>
          item.case_id === updatedCase.case_id ? updatedCase : item
        )
      );
      setSuccess(`Case status updated to ${updatedCase.status}.`);
    } catch (err) {
      setStatusError(
        err.response?.data?.detail || "Unable to update case status."
      );
    } finally {
      setSavingStatus(false);
    }
  }

  return (
    <div className="space-y-7">

      {/* Heading */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <FolderKanban size={17} className="text-[#087e83]" />

            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Investigation Records
            </span>
          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Case Management
          </h2>

          <p className="text-[#64748b] mt-1">
            Create, monitor and manage investigation cases.
          </p>
        </div>

        <div className="flex gap-3">
          <button
            onClick={() => {
              setLoading(true);
              setError("");
              fetchCases();
            }}
            disabled={loading}
            className="flex items-center justify-center gap-2 bg-white border border-[#e5e1d8] hover:bg-[#f7f6f2] px-4 py-3 rounded-xl text-[#14243a] text-sm disabled:opacity-50"
          >
            <RefreshCw size={17} />
            Refresh
          </button>

          {hasPermission(currentUser, "cases.create") && (
            <button
              onClick={() => {
                setError("");
                setSuccess("");
                setShowForm(true);
              }}
              className="flex items-center justify-center gap-2 bg-[#087e83] hover:bg-[#06696d] px-5 py-3 rounded-xl text-white text-sm font-semibold shadow-md transition"
            >
              <Plus size={18} />
              Create New Case
            </button>
          )}
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div className="bg-[#f3e7e9] border border-[#e4c5ca] text-[#773b45] rounded-xl p-4 text-sm">
          {error}
        </div>
      )}

      {success && (
        <div className="bg-[#e1f2ef] border border-[#c7e6df] text-[#087e83] rounded-xl p-4 text-sm">
          {success}
        </div>
      )}

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">
        {[
          {
            label: "Total Cases",
            value: totalCases,
            accent: "border-l-[#14243a]",
            text: "text-[#14243a]",
          },
          {
            label: "Open Cases",
            value: openCases,
            accent: "border-l-[#087e83]",
            text: "text-[#087e83]",
          },
          {
            label: "Closed Cases",
            value: closedCases,
            accent: "border-l-[#773b45]",
            text: "text-[#773b45]",
          },
        ].map((item) => (
          <div
            key={item.label}
            className={`bg-white border border-[#e5e1d8] border-l-4 ${item.accent} rounded-2xl p-5 shadow-sm`}
          >
            <p className="text-[#64748b] text-sm font-medium">
              {item.label}
            </p>

            <h3 className={`text-3xl font-bold ${item.text} mt-3`}>
              {item.value}
            </h3>
          </div>
        ))}
      </div>

      {/* Case Table */}
      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-5 shadow-sm">

        <div className="flex flex-col md:flex-row gap-4 justify-between mb-6">

          {/* Search */}
          <div className="relative w-full md:max-w-sm">
            <Search
              size={18}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-[#84909f]"
            />

            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by case ID, title or department..."
              className="w-full bg-[#f7f6f2] border border-[#e5e1d8] rounded-xl py-3 pl-10 pr-4 text-sm text-[#14243a] placeholder:text-[#84909f] outline-none focus:border-[#087e83]"
            />
          </div>

          {/* Status Filter */}
          <div className="flex items-center gap-2">
            <Filter size={18} className="text-[#817653]" />

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-[#f7f6f2] border border-[#e5e1d8] rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
            >
              <option value="All">All Statuses</option>
              <option value="Open">Open</option>
              <option value="Active">Active</option>
              <option value="Under Investigation">
                Under Investigation
              </option>
              <option value="Closed">Closed</option>
              <option value="Archived">Archived</option>
            </select>
          </div>
        </div>

        {/* Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left min-w-[950px]">

            <thead>
              <tr className="border-b border-[#e5e1d8] bg-[#f7f6f2] text-[#817653] text-xs uppercase tracking-wider">
                <th className="py-4 px-3">Case ID</th>
                <th className="py-4 px-3">Case Details</th>
                <th className="py-4 px-3">Department</th>
                <th className="py-4 px-3">Investigator</th>
                <th className="py-4 px-3">Status</th>
                <th className="py-4 px-3">Created Date</th>
                <th className="py-4 px-3">Action</th>
              </tr>
            </thead>

            <tbody>
              {loading ? (
                <tr>
                  <td
                    colSpan="7"
                    className="py-12 text-center text-[#64748b]"
                  >
                    Loading cases from database...
                  </td>
                </tr>
              ) : (
                filteredCases.map((item) => (
                  <tr
                    key={item.case_id}
                    className="border-b border-[#eeeae1] hover:bg-[#faf9f5] transition"
                  >
                    <td className="py-5 px-3 text-[#087e83] text-sm font-semibold">
                      {item.case_id}
                    </td>

                    <td className="py-5 px-3">
                      <p className="text-[#14243a] text-sm font-semibold">
                        {item.case_title}
                      </p>

                      <p className="text-[#84909f] text-xs mt-1">
                        {item.case_type}
                      </p>
                    </td>

                    <td className="py-5 px-3">
                      <div className="flex items-center gap-2 text-[#475569] text-sm">
                        <Building2
                          size={15}
                          className="text-[#087e83]"
                        />

                        <div>
                          <p className="font-medium">
                            {item.department_name || "Not available"}
                          </p>

                          {item.department_code && (
                            <p className="text-xs text-[#84909f] mt-1">
                              {item.department_code}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>

                    <td className="py-5 px-3 text-[#475569] text-sm">
                      {item.created_by}
                    </td>

                    <td className="py-5 px-3">
                      <span
                        className={`inline-block px-3 py-1 rounded-full text-xs font-semibold ${
                          statusStyle[item.status] ||
                          "bg-gray-100 text-gray-600"
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>

                    <td className="py-5 px-3 text-[#64748b] text-sm">
                      {formatDate(item.created_at)}
                    </td>

                    <td className="py-5 px-3">
                      <button
                        title="View case"
                        onClick={() => viewCase(item.case_id)}
                        className="text-[#087e83] hover:text-[#14243a] transition"
                      >
                        <Eye size={18} />
                      </button>
                    </td>
                  </tr>
                ))
              )}

              {!loading && filteredCases.length === 0 && (
                <tr>
                  <td
                    colSpan="7"
                    className="py-10 text-center text-[#84909f]"
                  >
                    No matching cases found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Case Modal */}
      {showForm && (
        <div className="fixed inset-0 z-50 bg-[#14243a]/60 backdrop-blur-sm flex items-center justify-center p-4">

          <div className="bg-[#faf9f5] border border-[#e5e1d8] rounded-2xl p-6 w-full max-w-lg shadow-2xl max-h-[90vh] overflow-y-auto">

            <div className="flex justify-between items-center mb-6">
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <FolderKanban
                    size={17}
                    className="text-[#087e83]"
                  />

                  <span className="text-xs text-[#087e83] font-semibold uppercase tracking-wider">
                    New Investigation
                  </span>
                </div>

                <h3 className="text-xl font-bold text-[#14243a]">
                  Create New Case
                </h3>

                <p className="text-[#64748b] text-sm mt-1">
                  Enter the investigation details.
                </p>
              </div>

              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="text-[#64748b] hover:text-[#773b45]"
              >
                <X size={22} />
              </button>
            </div>

            <form
              onSubmit={handleCreateCase}
              className="space-y-4"
            >

              <div>
                <label className="block text-sm font-medium text-[#475569] mb-2">
                  Case Title
                </label>

                <input
                  required
                  minLength={3}
                  maxLength={150}
                  value={form.case_title}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      case_title: e.target.value,
                    })
                  }
                  placeholder="Enter case title"
                  className="w-full bg-white border border-[#ddd8cc] rounded-xl p-3 text-[#14243a] placeholder:text-[#9aa3ad] outline-none focus:border-[#087e83]"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-[#475569] mb-2">
                  Case Type
                </label>

                <select
                  required
                  value={form.case_type}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      case_type: e.target.value,
                    })
                  }
                  className="w-full bg-white border border-[#ddd8cc] rounded-xl p-3 text-[#14243a] outline-none focus:border-[#087e83]"
                >
                  <option value="">Select case type</option>
                  <option value="Cyber Crime">Cyber Crime</option>
                  <option value="Financial Crime">Financial Crime</option>
                  <option value="Document Fraud">Document Fraud</option>
                  <option value="Other">Other</option>
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-[#475569] mb-2">
                  Description
                </label>

                <textarea
                  required
                  minLength={10}
                  maxLength={2000}
                  rows="3"
                  value={form.description}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      description: e.target.value,
                    })
                  }
                  placeholder="Describe the case (at least 10 characters)..."
                  className="w-full bg-white border border-[#ddd8cc] rounded-xl p-3 text-[#14243a] placeholder:text-[#9aa3ad] outline-none focus:border-[#087e83] resize-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-[#475569] mb-2">
                  Incident Date
                </label>

                <input
                  type="date"
                  value={form.incident_date}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      incident_date: e.target.value,
                    })
                  }
                  className="w-full bg-white border border-[#ddd8cc] rounded-xl p-3 text-[#14243a] outline-none focus:border-[#087e83]"
                />
              </div>

              <div className="flex justify-end gap-3 pt-3">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  disabled={saving}
                  className="px-5 py-3 rounded-xl border border-[#ddd8cc] text-[#64748b] hover:bg-[#f0eee7]"
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  disabled={saving}
                  className="px-5 py-3 rounded-xl bg-[#087e83] hover:bg-[#06696d] disabled:opacity-60 text-white font-semibold transition"
                >
                  {saving ? "Saving..." : "Save Case"}
                </button>
              </div>

            </form>
          </div>
        </div>
      )}

      {/* CASE DETAILS MODAL */}
      {selectedCase && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#101b2b]/60 p-4">
          <div className="w-full max-w-2xl max-h-[92vh] overflow-y-auto rounded-2xl bg-[#faf9f6] shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-[#e5e1d8] bg-white p-5 sm:p-6">
              <div className="min-w-0">
                <h3 className="text-lg font-bold text-[#14243a] truncate">
                  {selectedCase.case_title}
                </h3>
                <p className="text-sm text-[#84909f] mt-1 break-all">
                  {selectedCase.case_id}
                </p>
              </div>
              <button
                onClick={() => setSelectedCase(null)}
                className="p-2 rounded-lg border border-[#e5e1d8] bg-white text-[#64748b] hover:bg-[#f7f6f2] shrink-0"
                aria-label="Close case details"
              >
                <X size={18} />
              </button>
            </div>

            <div className="p-5 sm:p-6 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {[
                  ["Type", selectedCase.case_type],
                  ["Status", selectedCase.status],
                  ["Department", selectedCase.department_name || selectedCase.department_code || "Not available"],
                  ["Created By", selectedCase.created_by],
                  ["Incident Date", formatDate(selectedCase.incident_date)],
                  ["Created Date", formatDate(selectedCase.created_at)],
                ].map(([label, value]) => (
                  <div key={label} className="p-4 bg-white border border-[#eeeae2] rounded-xl min-w-0">
                    <p className="text-xs font-medium text-[#84909f] mb-1">{label}</p>
                    <p className="text-sm font-semibold text-[#14243a] break-all">
                      {value || "Not available"}
                    </p>
                  </div>
                ))}
              </div>

              {hasPermission(currentUser, "cases.update") && (
                <form
                  onSubmit={handleStatusUpdate}
                  className="rounded-xl border border-[#eeeae2] bg-white p-4"
                >
                  <label className="block text-xs font-medium text-[#84909f] mb-2">
                    Update case status
                  </label>
                  {(() => {
                    const canClose = hasPermission(currentUser, "cases.close");
                    const nextStatuses = (
                      CASE_STATUS_TRANSITIONS[selectedCase.status] || []
                    ).filter(
                      (status) =>
                        canClose || !["Closed", "Archived"].includes(status)
                    );
                    return nextStatuses.length ? (
                      <div className="flex flex-col gap-3 sm:flex-row">
                        <select
                          value={statusDraft}
                          onChange={(event) => setStatusDraft(event.target.value)}
                          className="min-w-0 flex-1 rounded-lg border border-[#dedbd3] bg-[#faf9f6] px-3 py-2.5 text-sm text-[#14243a]"
                        >
                          <option value={selectedCase.status}>
                            Current: {selectedCase.status}
                          </option>
                          {nextStatuses.map((status) => (
                            <option key={status} value={status}>
                              {status}
                            </option>
                          ))}
                        </select>
                        <button
                          type="submit"
                          disabled={savingStatus || statusDraft === selectedCase.status}
                          className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#087e83] px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <Save size={16} />
                          {savingStatus ? "Updating..." : "Update status"}
                        </button>
                      </div>
                    ) : (
                      <p className="text-sm text-[#84909f]">
                        {selectedCase.status === "Archived"
                          ? "Archived cases are read-only."
                          : "No further status transitions are available for your role."}
                      </p>
                    );
                  })()}
                  {statusError && (
                    <p className="mt-2 text-sm text-[#a12b3c]">{statusError}</p>
                  )}
                  {["Closed", "Archived"].includes(selectedCase.status) && (
                    <p className="mt-2 text-xs text-[#84909f]">
                      New evidence and versions are blocked until the case is reopened.
                    </p>
                  )}
                </form>
              )}

              <div className="p-4 bg-white border border-[#eeeae2] rounded-xl">
                <p className="text-xs font-medium text-[#84909f] mb-1">Description</p>
                <p className="text-sm text-[#475569] leading-relaxed">
                  {selectedCase.description || "Not available"}
                </p>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default CaseManagement;
