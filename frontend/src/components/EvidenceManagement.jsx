import { useEffect, useRef, useState } from "react";

import {
  UploadCloud,
  FileText,
  Download,
  ShieldCheck,
  RefreshCw,
  FolderOpen,
  Clock3,
  HardDrive,
  Search,
  AlertCircle,
  CheckCircle2,
  FileWarning,
  History,
  ShieldAlert,
  X,
  Upload,
  LockKeyhole,
  Archive,
  Trash2,
  Eye,
  PenLine,
  QrCode,
} from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";
import EvidenceQrPanel from "./EvidenceQrPanel";


const MAX_FILE_SIZE = 50 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [
  ".pdf", ".jpg", ".jpeg", ".png", ".webp", ".gif",
  ".mp4", ".mov", ".avi", ".doc", ".docx",
  ".txt", ".log", ".json", ".xlsx", ".csv", ".zip"
];

const EVIDENCE_OPEN_CASE_STATUSES = new Set([
  "Open",
  "Active",
  "Under Investigation",
]);

function caseAcceptsEvidence(caseRecord) {
  return Boolean(caseRecord && EVIDENCE_OPEN_CASE_STATUSES.has(caseRecord.status));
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


function formatDate(value) {
  if (!value) return "—";

  return new Date(value).toLocaleString();
}


function getFileExtension(filename = "") {
  const dotIndex = filename.lastIndexOf(".");
  return dotIndex >= 0 ? filename.substring(dotIndex).toLowerCase() : "";
}


// ---------------------------------------
// EVIDENCE MANAGEMENT
// ---------------------------------------

function EvidenceManagement({ currentUser }) {

  const [cases, setCases] = useState([]);
  const [evidence, setEvidence] = useState([]);

  const [selectedCase, setSelectedCase] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);

  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [downloadingId, setDownloadingId] = useState("");
const [verifyingId, setVerifyingId] = useState("");

  // Version history state
  const [versionEvidence, setVersionEvidence] = useState(null);
  const [versions, setVersions] = useState([]);
  const [versionsLoading, setVersionsLoading] = useState(false);
  const [versionError, setVersionError] = useState("");
  const [versionSuccess, setVersionSuccess] = useState("");
  const [versionFile, setVersionFile] = useState(null);
  const [changeDescription, setChangeDescription] = useState("");
  const [versionUploading, setVersionUploading] = useState(false);
  const [versionBusyId, setVersionBusyId] = useState("");
  const [versionIntegrityStatuses, setVersionIntegrityStatuses] = useState({});
  const [previewEvidence, setPreviewEvidence] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewText, setPreviewText] = useState("");
  const [previewType, setPreviewType] = useState("");
  const previewRequestId = useRef(0);
  const [signatureTarget, setSignatureTarget] = useState(null);
  const [documentSignatures, setDocumentSignatures] = useState([]);
  const [signatureLoading, setSignatureLoading] = useState(false);
  const [signatureBusy, setSignatureBusy] = useState(false);
  const [signatureVerifyId, setSignatureVerifyId] = useState("");
  const [signatureError, setSignatureError] = useState("");
  const [signatureSuccess, setSignatureSuccess] = useState("");
  const [signatureNote, setSignatureNote] = useState("");
  const [signaturePurpose, setSignaturePurpose] = useState("");
  const [qrEvidence, setQrEvidence] = useState(null);

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [searchTerm, setSearchTerm] = useState("");
  const [caseFilter, setCaseFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [integrityStatuses, setIntegrityStatuses] = useState({});
  const [retentionEvidence, setRetentionEvidence] = useState(null);
  const [retentionUntil, setRetentionUntil] = useState("");
  const [legalHold, setLegalHold] = useState(false);
  const [retentionBusy, setRetentionBusy] = useState(false);
  const [dispositionBusyId, setDispositionBusyId] = useState("");
  const canVerify = hasPermission(currentUser, "evidence.verify");
  const canSign = hasPermission(currentUser, "evidence.sign");
  const canManageRetention = hasPermission(currentUser, "evidence.manage_retention");
  const selectedUploadCase = cases.find((item) => item.case_id === selectedCase);
  const versionCase = versionEvidence
    ? cases.find((item) => item.case_id === versionEvidence.case_id)
    : null;
  const versionCaseAcceptsEvidence = caseAcceptsEvidence(versionCase);
  const versionCanBeUpdated = Boolean(
    versionEvidence &&
      versionCaseAcceptsEvidence &&
      !["Archived", "Disposal Pending", "Disposed"].includes(versionEvidence.status)
  );

  useEffect(() => {
    if (!previewUrl) return undefined;
    return () => URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  // ---------------------------------------
  // LOAD CASES AND EVIDENCE
  // ---------------------------------------

  async function loadData(filters = {}) {

    setLoading(true);
    setError("");

    try {

      const evidenceParams = {};
      if (filters.search?.trim()) evidenceParams.search = filters.search.trim();
      if (filters.case_id) evidenceParams.case_id = filters.case_id;
      if (filters.department_id) evidenceParams.department_id = filters.department_id;
      if (filters.status) evidenceParams.status = filters.status;
      if (filters.date_from) evidenceParams.date_from = filters.date_from;
      if (filters.date_to) evidenceParams.date_to = filters.date_to;
      const [caseResponse, evidenceResponse] = await Promise.all([
        api.get("/cases/"),
        api.get("/evidence/", { params: evidenceParams })
      ]);

      setCases(
        Array.isArray(caseResponse.data?.cases)
          ? caseResponse.data.cases
          : []
      );

      setEvidence(
        Array.isArray(evidenceResponse.data?.evidence)
          ? evidenceResponse.data.evidence
          : []
      );

    } catch (err) {

      console.error("Evidence loading error:", err);

      setError(
        err.response?.data?.detail ||
        "Unable to load evidence. Please check your server connection."
      );

    } finally {
      setLoading(false);
    }
  }


  useEffect(() => {
    loadData();
  }, []);


  // ---------------------------------------
  // UPLOAD EVIDENCE
  // ---------------------------------------

  async function handleUpload(event) {

    event.preventDefault();

    setError("");
    setSuccess("");

    if (!selectedCase) {
      setError("Please select an investigation case.");
      return;
    }

    if (!selectedFile) {
      setError("Please choose a file to upload.");
      return;
    }

    if (selectedFile.size === 0) {
      setError("Empty files cannot be uploaded.");
      return;
    }

    if (selectedFile.size > MAX_FILE_SIZE) {
      setError("File size must not exceed 50 MB.");
      return;
    }

    const extension = getFileExtension(selectedFile.name);

    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError("This file type is not supported.");
      return;
    }

    const formData = new FormData();

    formData.append("case_id", selectedCase);
    formData.append("file", selectedFile);

    setUploading(true);

    try {

      const response = await api.post(
        "/evidence/upload",
        formData
        // No manual Content-Type: the browser must set the multipart
        // boundary, otherwise FastAPI rejects the upload (P0 fix).
      );

      setSuccess(
        `Evidence uploaded successfully! Evidence ID: ${response.data.evidence_id}`
      );

      setSelectedFile(null);

      event.target.reset();

      await loadData();

    } catch (err) {

      console.error("Evidence upload error:", err);

      setError(
        err.response?.data?.detail ||
        "Evidence upload failed. Please try again."
      );

    } finally {
      setUploading(false);
    }
  }


  // ---------------------------------------
  // VERIFY MAIN EVIDENCE INTEGRITY (P2)
  // ---------------------------------------

  async function handleVerify(item) {
    setError("");
    setSuccess("");
    setVerifyingId(item.evidence_id);

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(item.evidence_id)}/verify`
      );

      const data = response.data;
      const ok = data.integrity_verified ?? data.verified ?? data.hash_match;
      setIntegrityStatuses((previous) => ({
        ...previous,
        [item.evidence_id]: ok === false ? "TAMPERED" : "VERIFIED",
      }));

      setSuccess(
        ok === false
          ? `Integrity check completed with a mismatch: ${item.original_filename}`
          : `Integrity verified (SHA-256 match): ${item.original_filename}`
      );
    } catch (err) {
      console.error("Evidence verify error:", err);
      setIntegrityStatuses((previous) => ({
        ...previous,
        [item.evidence_id]: err.response?.status === 409 ? "TAMPERED" : "UNVERIFIED",
      }));

      if (err.response?.status === 409) {
        setError("Integrity verification failed. The stored file may have been modified.");
      } else {
        setError(
          err.response?.data?.detail ||
          "Unable to verify evidence integrity. Please try again."
        );
      }
    } finally {
      setVerifyingId("");
    }
  }

  async function loadDocumentSignatures(target) {
    setSignatureLoading(true);
    setSignatureError("");
    try {
      const params = target.version_id
        ? { version_id: target.version_id }
        : {};
      const response = await api.get(
        `/evidence/${encodeURIComponent(target.evidence.evidence_id)}/signatures`,
        { params }
      );
      setDocumentSignatures(
        Array.isArray(response.data?.signatures)
          ? response.data.signatures
          : []
      );
    } catch (err) {
      setSignatureError(
        err.response?.data?.detail ||
          "Unable to load document signatures."
      );
    } finally {
      setSignatureLoading(false);
    }
  }

  function openDocumentSignatures(item, version = null) {
    const target = {
      evidence: item,
      version_id: version?.version_id || null,
      version_number: version?.version_number || null,
    };
    setSignatureTarget(target);
    setSignatureSuccess("");
    setSignatureNote("");
    setSignaturePurpose("");
    setDocumentSignatures([]);
    loadDocumentSignatures(target);
  }

  async function handleSignDocument(event) {
    event.preventDefault();
    if (!signatureTarget) return;
    setSignatureBusy(true);
    setSignatureError("");
    setSignatureSuccess("");
    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(signatureTarget.evidence.evidence_id)}/signatures`,
        {
          version_id: signatureTarget.version_id,
          approval_note: signatureNote.trim() || null,
          purpose: signaturePurpose.trim() || null,
        }
      );
      setSignatureSuccess(
        `Document signed successfully (${response.data.signature.signature_algorithm}).`
      );
      setSignatureNote("");
      await loadDocumentSignatures(signatureTarget);
    } catch (err) {
      setSignatureError(
        err.response?.data?.detail || "Unable to sign this document."
      );
    } finally {
      setSignatureBusy(false);
    }
  }

  async function handleVerifyDocumentSignature(signature) {
    if (!signatureTarget) return;
    setSignatureVerifyId(signature.signature_id);
    setSignatureError("");
    setSignatureSuccess("");
    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(signatureTarget.evidence.evidence_id)}/signatures/${encodeURIComponent(signature.signature_id)}/verify`
      );
      setDocumentSignatures((previous) =>
        previous.map((item) =>
          item.signature_id === signature.signature_id
            ? {
                ...item,
                is_valid: response.data.is_valid,
                verification_status: response.data.verification_status,
                last_verified_at: new Date().toISOString(),
              }
            : item
        )
      );
      if (response.data.is_valid) {
        setSignatureSuccess(response.data.message);
      } else {
        setSignatureError(response.data.message);
      }
    } catch (err) {
      setSignatureError(
        err.response?.data?.detail ||
          "Unable to verify this document signature."
      );
    } finally {
      setSignatureVerifyId("");
    }
  }

  function applyEvidenceFilters(event) {
    event.preventDefault();
    loadData({
      search: searchTerm,
      case_id: caseFilter,
      department_id: departmentFilter,
      status: statusFilter,
      date_from: dateFrom,
      date_to: dateTo,
    });
  }

  function openRetention(item) {
    setRetentionEvidence(item);
    setLegalHold(Boolean(item.legal_hold));
    setRetentionUntil(item.retention_until ? item.retention_until.slice(0, 10) : "");
  }

  async function saveRetention(event) {
    event.preventDefault();
    if (!retentionEvidence) return;
    setRetentionBusy(true);
    setError("");
    setSuccess("");
    try {
      await api.patch(
        `/evidence/${encodeURIComponent(retentionEvidence.evidence_id)}/retention`,
        {
          legal_hold: legalHold,
          retention_until: retentionUntil
            ? new Date(`${retentionUntil}T23:59:59.000Z`).toISOString()
            : null,
        }
      );
      setSuccess("Retention and legal-hold settings updated.");
      setRetentionEvidence(null);
      await loadData({
        search: searchTerm,
        case_id: caseFilter,
        department_id: departmentFilter,
        status: statusFilter,
        date_from: dateFrom,
        date_to: dateTo,
      });
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to update retention settings.");
    } finally {
      setRetentionBusy(false);
    }
  }

  async function applyDisposition(item, action) {
    if (!item.retention_expired || item.legal_hold) return;
    if (action === "dispose" && !window.confirm(
      "Permanently remove the stored evidence files and versions? Audit and metadata records will remain."
    )) {
      return;
    }

    setDispositionBusyId(item.evidence_id);
    setError("");
    setSuccess("");
    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(item.evidence_id)}/disposition`,
        { action }
      );
      setSuccess(response.data.message || `Evidence ${action} completed.`);
      await loadData({
        search: searchTerm,
        case_id: caseFilter,
        department_id: departmentFilter,
        status: statusFilter,
        date_from: dateFrom,
        date_to: dateTo,
      });
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          `Unable to ${action} evidence. Please try again.`
      );
    } finally {
      setDispositionBusyId("");
    }
  }

  // ---------------------------------------
  // DOWNLOAD EVIDENCE
  // ---------------------------------------

  async function handleDownload(item) {

    setError("");
    setSuccess("");

    setDownloadingId(item.evidence_id);

    try {

      const response = await api.get(
        `/evidence/${encodeURIComponent(item.evidence_id)}/download`,
        {
          responseType: "blob"
        }
      );

      const blobUrl = URL.createObjectURL(response.data);

      const link = document.createElement("a");

      link.href = blobUrl;
      link.download = item.original_filename;

      document.body.appendChild(link);
      link.click();

      link.remove();

      URL.revokeObjectURL(blobUrl);

      setSuccess(
        `Evidence downloaded and integrity verification passed: ${item.original_filename}`
      );

    } catch (err) {

      console.error("Evidence download error:", err);

      if (err.response?.status === 409) {
        setError("Integrity verification failed. The file may have been modified.");
      } else {
        setError("Unable to download evidence. Please try again.");
      }

    } finally {
      setDownloadingId("");
    }
  }

  async function handlePreview(item) {
    previewRequestId.current += 1;
    const requestId = previewRequestId.current;
    setPreviewEvidence(item);
    setPreviewLoading(true);
    setPreviewError("");
    setPreviewUrl("");
    setPreviewText("");
    setPreviewType("");

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(item.evidence_id)}/preview`,
        { responseType: "blob" }
      );
      if (requestId !== previewRequestId.current) return;

      const blob = response.data;
      const contentType = (
        response.headers["content-type"] ||
        blob.type ||
        ""
      ).split(";")[0].toLowerCase();
      setPreviewType(contentType);

      if (
        contentType === "application/pdf" ||
        contentType.startsWith("image/")
      ) {
        setPreviewUrl(URL.createObjectURL(blob));
      } else if (
        contentType.startsWith("text/") ||
        contentType === "application/json"
      ) {
        const content = await blob.text();
        if (requestId !== previewRequestId.current) return;
        if (contentType === "application/json") {
          try {
            setPreviewText(JSON.stringify(JSON.parse(content), null, 2));
          } catch {
            setPreviewText(content);
          }
        } else {
          setPreviewText(content);
        }
      } else {
        setPreviewError(
          "In-browser preview is not supported for this file format. Close this panel and use Download if available."
        );
      }
    } catch (err) {
      if (requestId !== previewRequestId.current) return;
      if (err.response?.status === 415) {
        setPreviewError(
          "In-browser preview is not supported for this file format. Close this panel and use Download if available."
        );
      } else if (err.response?.status === 410) {
        setPreviewError("This evidence has been disposed and is no longer available.");
      } else if (err.response?.status === 409) {
        setPreviewError("Integrity verification failed; this evidence cannot be previewed.");
      } else {
        setPreviewError(
          err.response?.data?.detail || "Unable to load this evidence preview."
        );
      }
    } finally {
      if (requestId === previewRequestId.current) {
        setPreviewLoading(false);
      }
    }
  }

  function closePreview() {
    previewRequestId.current += 1;
    setPreviewEvidence(null);
    setPreviewLoading(false);
    setPreviewUrl("");
    setPreviewText("");
    setPreviewType("");
    setPreviewError("");
  }


  // ---------------------------------------
  // EVIDENCE VERSION HISTORY
  // ---------------------------------------

  async function loadVersionHistory(item) {
    setVersionEvidence(item);
    setVersions([]);
    setVersionError("");
    setVersionSuccess("");
    setVersionFile(null);
    setChangeDescription("");
    setVersionsLoading(true);

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(item.evidence_id)}/versions`
      );
      setVersions(Array.isArray(response.data?.versions) ? response.data.versions : []);
    } catch (err) {
      console.error("Version history loading error:", err);
      setVersionError(
        err.response?.data?.detail || "Unable to load version history."
      );
    } finally {
      setVersionsLoading(false);
    }
  }

  async function handleVersionUpload(event) {
    event.preventDefault();
    if (!versionEvidence || !versionFile) {
      setVersionError("Please select a file for the new version.");
      return;
    }

    if (versionFile.size === 0 || versionFile.size > MAX_FILE_SIZE) {
      setVersionError("Choose a non-empty file no larger than 50 MB.");
      return;
    }

    if (!ALLOWED_EXTENSIONS.includes(getFileExtension(versionFile.name))) {
      setVersionError("This file type is not supported.");
      return;
    }

    const formData = new FormData();
    formData.append("file", versionFile);
    formData.append("change_description", changeDescription);
    setVersionUploading(true);
    setVersionError("");
    setVersionSuccess("");

    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(versionEvidence.evidence_id)}/versions`,
        formData
        // No manual Content-Type (multipart boundary must be set by the browser).
      );
      setVersionIntegrityStatuses((previous) => ({
        ...previous,
        [response.data.version_id]: "UNVERIFIED",
      }));
      setVersionSuccess(
        `Version ${response.data.version_number} uploaded successfully.`
      );
      setVersionFile(null);
      setChangeDescription("");
      await loadVersionHistory(versionEvidence);
      setVersionSuccess(
        `Version ${response.data.version_number} uploaded successfully.`
      );
    } catch (err) {
      console.error("Version upload error:", err);
      setVersionError(err.response?.data?.detail || "Unable to upload the new version.");
    } finally {
      setVersionUploading(false);
    }
  }

  async function handleVerifyVersion(version) {
    if (!versionEvidence) return;
    setVersionBusyId(`verify-${version.version_id}`);
    setVersionError("");
    setVersionSuccess("");

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(versionEvidence.evidence_id)}/versions/${encodeURIComponent(version.version_id)}/verify`
      );
      setVersionIntegrityStatuses((previous) => ({
        ...previous,
        [version.version_id]: "VERIFIED",
      }));
      setVersionSuccess(
        `Version ${response.data.version_number}: SHA-256 integrity VERIFIED.`
      );
    } catch (err) {
      console.error("Version verification error:", err);
      setVersionIntegrityStatuses((previous) => ({
        ...previous,
        [version.version_id]: err.response?.status === 409 ? "TAMPERED" : "UNVERIFIED",
      }));
      setVersionError(err.response?.data?.detail || "Version integrity verification failed.");
    } finally {
      setVersionBusyId("");
    }
  }

  async function handleVersionDownload(version) {
    if (!versionEvidence) return;
    setVersionBusyId(`download-${version.version_id}`);
    setVersionError("");
    setVersionSuccess("");

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(versionEvidence.evidence_id)}/versions/${encodeURIComponent(version.version_id)}/download`,
        { responseType: "blob" }
      );
      const blobUrl = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = version.original_filename || `evidence-version-${version.version_number}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(blobUrl);
      setVersionSuccess(`Version ${version.version_number} downloaded after integrity verification.`);
    } catch (err) {
      console.error("Version download error:", err);
      setVersionError(
        err.response?.status === 409
          ? "Integrity verification failed. This version was not downloaded."
          : err.response?.data?.detail || "Unable to download this version."
      );
    } finally {
      setVersionBusyId("");
    }
  }

  // ---------------------------------------
  // SEARCH FILTER
  // ---------------------------------------

  const filteredEvidence = evidence;


  const pendingCount = evidence.filter(
    (item) => item.status === "Pending"
  ).length;


  // ---------------------------------------
  // PAGE UI
  // ---------------------------------------

  return (

    <div className="space-y-7">

      {/* PAGE HEADER */}

      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">

        <div>

          <div className="flex items-center gap-2 mb-2">

            <ShieldCheck size={17} className="text-[#087e83]" />

            <span className="text-xs font-semibold uppercase tracking-widest text-[#087e83]">
              Secure Evidence Repository
            </span>

          </div>

          <h2 className="text-2xl font-bold text-[#14243a]">
            Evidence Management
          </h2>

          <p className="text-[#64748b] mt-1">
            Upload, organize and securely retrieve investigation evidence.
          </p>

        </div>

        <button
          onClick={loadData}
          disabled={loading}
          className="flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-[#dcd8cd] bg-white text-[#14243a] hover:bg-[#f7f6f2] text-sm font-semibold transition disabled:opacity-50"
        >

          <RefreshCw size={17} className={loading ? "animate-spin" : ""} />

          Refresh Records

        </button>

      </div>


      {/* ALERT MESSAGES */}

      {error && (

        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#f3e7e9] border border-[#e7cdd2] text-[#773b45]">

          <AlertCircle size={19} className="shrink-0 mt-0.5" />

          <p className="text-sm font-medium">{error}</p>

        </div>

      )}


      {success && (

        <div className="flex items-start gap-3 p-4 rounded-xl bg-[#e1f2ef] border border-[#b9ded8] text-[#087e83]">

          <CheckCircle2 size={19} className="shrink-0 mt-0.5" />

          <p className="text-sm font-medium break-all">{success}</p>

        </div>

      )}


      {/* SUMMARY CARDS */}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-5">

        <SummaryCard
          title="Total Evidence"
          value={evidence.length}
          icon={FileText}
          color="navy"
        />

        <SummaryCard
          title="Pending Evidence"
          value={pendingCount}
          icon={Clock3}
          color="gold"
        />

        <SummaryCard
          title="Accessible Cases"
          value={cases.length}
          icon={FolderOpen}
          color="teal"
        />

      </div>


      {/* UPLOAD SECTION */}

      {hasPermission(currentUser, "evidence.upload") && (
      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="flex items-center gap-3 mb-6">

          <div className="p-3 bg-[#e1f2ef] rounded-xl">

            <UploadCloud size={22} className="text-[#087e83]" />

          </div>

          <div>

            <h3 className="text-lg font-bold text-[#14243a]">
              Upload New Evidence
            </h3>

            <p className="text-sm text-[#84909f] mt-1">
              Attach a digital file to an investigation case.
            </p>

          </div>

        </div>


        <form onSubmit={handleUpload} className="space-y-5">

          {/* CASE SELECTION */}

          <div>

            <label className="block text-sm font-semibold text-[#475569] mb-2">
              Select Investigation Case
            </label>

            <select
              value={selectedCase}
              onChange={(event) => setSelectedCase(event.target.value)}
              className="w-full border border-[#dedbd3] bg-[#faf9f6] rounded-xl px-4 py-3 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
              required
            >

              <option value="">Choose a case</option>

              {cases.map((item) => {
                const acceptsEvidence = caseAcceptsEvidence(item);
                return (
                  <option
                    key={item.case_id}
                    value={item.case_id}
                    disabled={!acceptsEvidence}
                  >
                    {item.case_id} — {item.case_title}
                    {!acceptsEvidence ? ` (${item.status}; uploads disabled)` : ""}
                  </option>
                );
              })}

            </select>

            {selectedUploadCase && !caseAcceptsEvidence(selectedUploadCase) && (
              <p className="mt-2 text-xs text-[#a12b3c]">
                This case is {selectedUploadCase.status.toLowerCase()}. Reopen it in Case Management before adding evidence.
              </p>
            )}
            {cases.length === 0 && !loading && (

              <p className="text-xs text-[#a77920] mt-2">
                No accessible cases found. Create a case or check your case permissions.
              </p>

            )}

          </div>


          {/* FILE SELECTION */}

          <div>

            <label className="block text-sm font-semibold text-[#475569] mb-2">
              Select Evidence File
            </label>

            <label className={`flex flex-col items-center justify-center gap-3 min-h-40 border-2 border-dashed border-[#d5d2c9] bg-[#faf9f6] rounded-2xl p-6 transition ${caseAcceptsEvidence(selectedUploadCase) ? "hover:border-[#087e83] cursor-pointer" : "cursor-not-allowed opacity-60"}`}>

              <div className="p-3 bg-[#e1f2ef] rounded-full">

                <UploadCloud size={27} className="text-[#087e83]" />

              </div>

              <div className="text-center">

                <p className="text-sm font-semibold text-[#14243a]">
                  Click to select an evidence file
                </p>

                <p className="text-xs text-[#84909f] mt-2">
                  PDF, images, videos, documents, CSV or ZIP
                </p>

                <p className="text-xs text-[#84909f] mt-1">
                  Maximum file size: 50 MB
                </p>

              </div>

              <input
                type="file"
                className="hidden"
                disabled={!caseAcceptsEvidence(selectedUploadCase)}
                accept={ALLOWED_EXTENSIONS.join(",")}
                onChange={(event) => {
                  setSelectedFile(event.target.files?.[0] || null);
                  setError("");
                  setSuccess("");
                }}
              />

            </label>


            {selectedFile && (

              <div className="flex items-center justify-between gap-3 mt-3 p-3 bg-[#f1f4f5] rounded-xl">

                <div className="flex items-center gap-3 min-w-0">

                  <FileText size={20} className="text-[#087e83] shrink-0" />

                  <div className="min-w-0">

                    <p className="text-sm font-semibold text-[#14243a] truncate">
                      {selectedFile.name}
                    </p>

                    <p className="text-xs text-[#84909f]">
                      {formatFileSize(selectedFile.size)}
                    </p>

                  </div>

                </div>

                <button
                  type="button"
                  onClick={() => setSelectedFile(null)}
                  className="text-sm font-semibold text-[#773b45] hover:underline"
                >
                  Remove
                </button>

              </div>

            )}

          </div>


          {/* SUBMIT */}

          <div className="flex justify-end">

            <button
              type="submit"
              disabled={
                uploading ||
                loading ||
                cases.length === 0 ||
                !caseAcceptsEvidence(selectedUploadCase)
              }
              className="flex items-center justify-center gap-2 bg-[#087e83] hover:bg-[#06696d] disabled:opacity-50 disabled:cursor-not-allowed text-white px-6 py-3 rounded-xl text-sm font-semibold shadow-md shadow-teal-900/10 transition"
            >

              <UploadCloud size={18} />

              {uploading ? "Uploading Evidence..." : "Upload Evidence"}

            </button>

          </div>

        </form>


        <div className="mt-6 p-4 rounded-xl bg-[#f8f3e7] border border-[#eadbb6]">

          <div className="flex items-center gap-2 text-[#8b6824]">

            <ShieldCheck size={18} />

            <span className="text-sm font-semibold">
              Evidence Integrity Protection
            </span>

          </div>

          <p className="text-xs text-[#786b50] mt-2 leading-relaxed">
            The backend calculates a SHA-256 hash during upload and checks the stored file against that hash before download.
          </p>

        </div>

      </div>
      )}


      {/* EVIDENCE RECORDS */}

      <div className="bg-white border border-[#e5e1d8] rounded-2xl p-6 shadow-sm">

        <div className="mb-6">
          <h3 className="text-lg font-bold text-[#14243a]">Evidence Records</h3>
          <p className="text-sm text-[#84909f] mt-1">
            Search and filter records on the server by case, department, status, and upload date.
          </p>
        </div>

        <form onSubmit={applyEvidenceFilters} className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-3 mb-6">
          <label className="relative md:col-span-2">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#84909f]" />
            <input
              value={searchTerm}
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Filename, case, or evidence ID"
              className="w-full border border-[#e5e1d8] bg-[#faf9f6] rounded-xl py-2.5 pl-9 pr-3 text-sm outline-none focus:border-[#087e83]"
            />
          </label>
          <select value={caseFilter} onChange={(event) => setCaseFilter(event.target.value)} className="border border-[#e5e1d8] bg-white rounded-xl px-3 py-2.5 text-sm">
            <option value="">All accessible cases</option>
            {cases.map((item) => <option key={item.case_id} value={item.case_id}>{item.case_id}</option>)}
          </select>
          <select value={departmentFilter} onChange={(event) => setDepartmentFilter(event.target.value)} className="border border-[#e5e1d8] bg-white rounded-xl px-3 py-2.5 text-sm">
            <option value="">All departments</option>
            {[...new Map(cases.filter((item) => item.department_id).map((item) => [item.department_id, item.department_name || item.department_id])).entries()].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="border border-[#e5e1d8] bg-white rounded-xl px-3 py-2.5 text-sm">
            <option value="">All statuses</option>
            <option value="Pending">Pending</option>
            <option value="Approved">Approved</option>
            <option value="Rejected">Rejected</option>
            <option value="Archived">Archived</option>
            <option value="Disposal Pending">Disposal Pending</option>
            <option value="Disposed">Disposed</option>
          </select>
          <label className="text-xs text-[#64748b]">
            From
            <input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} className="block w-full mt-1 border border-[#e5e1d8] rounded-xl px-3 py-2 text-sm" />
          </label>
          <label className="text-xs text-[#64748b]">
            To
            <input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} className="block w-full mt-1 border border-[#e5e1d8] rounded-xl px-3 py-2 text-sm" />
          </label>
          <div className="flex gap-2 md:col-span-3 xl:col-span-6">
            <button type="submit" disabled={loading} className="inline-flex items-center gap-2 bg-[#087e83] text-white px-4 py-2.5 rounded-xl text-sm font-semibold disabled:opacity-50">
              <Search size={15} /> Apply filters
            </button>
            <button
              type="button"
              onClick={() => {
                setSearchTerm(""); setCaseFilter(""); setDepartmentFilter("");
                setStatusFilter(""); setDateFrom(""); setDateTo("");
                loadData();
              }}
              className="border border-[#e5e1d8] px-4 py-2.5 rounded-xl text-sm font-semibold"
            >
              Clear
            </button>
          </div>
        </form>


        {loading ? (

          <div className="text-center py-12 text-[#64748b]">

            <RefreshCw size={25} className="animate-spin mx-auto mb-3 text-[#087e83]" />

            <p className="text-sm">Loading evidence records...</p>

          </div>

        ) : filteredEvidence.length === 0 ? (

          <div className="text-center py-12">

            <FileWarning size={36} className="mx-auto text-[#b3ad9f] mb-3" />

            <h4 className="text-[#14243a] font-semibold">
              No evidence records found
            </h4>

            <p className="text-[#84909f] text-sm mt-2">
              Upload your first evidence file or try another search.
            </p>

          </div>

        ) : (

          <div className="overflow-x-auto">

            <table className="w-full min-w-[850px] text-left">

              <thead>

                <tr className="border-b border-[#e5e1d8] text-xs uppercase tracking-wide text-[#84909f]">

                  <th className="py-4 px-3 font-semibold">Evidence</th>

                  <th className="py-4 px-3 font-semibold">Case ID</th>

                  <th className="py-4 px-3 font-semibold">File Size</th>

                  <th className="py-4 px-3 font-semibold">Uploaded At</th>

                  <th className="py-4 px-3 font-semibold">Status</th>

                  <th className="py-4 px-3 font-semibold text-right">Action</th>

                </tr>

              </thead>


              <tbody>

                {filteredEvidence.map((item) => (

                  <tr
                    key={item.evidence_id}
                    className="border-b border-[#eeeae2] last:border-0 hover:bg-[#faf9f6] transition"
                  >

                    <td className="py-4 px-3">

                      <div className="flex items-center gap-3">

                        <div className="p-2.5 bg-[#e1f2ef] rounded-lg shrink-0">

                          <FileText size={19} className="text-[#087e83]" />

                        </div>

                        <div className="min-w-0">

                          <p className="text-sm font-semibold text-[#14243a] truncate max-w-52">
                            {item.original_filename}
                          </p>

                          <p className="text-xs text-[#84909f] mt-1">
                            {item.evidence_id}
                          </p>

                        </div>

                      </div>

                    </td>


                    <td className="py-4 px-3 text-sm text-[#475569]">
                      {item.case_id}
                    </td>


                    <td className="py-4 px-3 text-sm text-[#475569]">

                      <span className="flex items-center gap-1.5">
                        <HardDrive size={14} />
                        {formatFileSize(item.file_size)}
                      </span>

                    </td>


                    <td className="py-4 px-3 text-xs text-[#64748b]">
                      {formatDate(item.uploaded_at)}
                    </td>


                    <td className="py-4 px-3">

                      <span className="inline-flex items-center gap-1.5 bg-[#f8f0dc] text-[#8b6824] px-3 py-1.5 rounded-full text-xs font-semibold">
                        <Clock3 size={13} />
                        {item.status}
                      </span>
                      <p className="mt-2 text-xs font-semibold">
                        {integrityStatuses[item.evidence_id] === "VERIFIED" ? (
                          <span className="text-[#087e83]">Integrity: Verified</span>
                        ) : integrityStatuses[item.evidence_id] === "TAMPERED" ? (
                          <span className="text-[#a12b3c]">Integrity: Tampered</span>
                        ) : (
                          <span className="text-[#84909f]">Integrity: Unverified</span>
                        )}
                      </p>
                      {item.legal_hold && <p className="mt-1 text-xs font-semibold text-[#a12b3c]">Legal hold active</p>}
                      {item.retention_active && <p className="mt-1 text-xs text-[#8b6824]">Retained until {formatDate(item.retention_until)}</p>}
                      {canManageRetention && item.legal_hold && <p className="mt-1 text-xs text-[#a12b3c]">Disposition blocked by legal hold.</p>}
                      {canManageRetention && item.retention_active && <p className="mt-1 text-xs text-[#8b6824]">Disposition available after retention expires.</p>}
                      {canManageRetention && !item.legal_hold && !item.retention_until && <p className="mt-1 text-xs text-[#84909f]">Set a retention date before archive or disposal.</p>}

                    </td>


                    <td className="py-4 px-3 text-right">

                      <div className="inline-flex items-center gap-2">
                        {hasPermission(currentUser, "evidence.qr.manage") && <button
                          type="button"
                          onClick={() => setQrEvidence(item)}
                          className="inline-flex items-center gap-2 rounded-lg bg-[#edf0e7] px-3 py-2 text-xs font-semibold text-[#46573e] transition hover:bg-[#e2e8d7]"
                          aria-label={`Manage QR code for ${item.original_filename}`}
                        >
                          <QrCode size={15} />
                          QR
                        </button>}
                        <button
                          onClick={() => handlePreview(item)}
                          className="inline-flex items-center gap-2 rounded-lg bg-[#e9eef5] px-3 py-2 text-xs font-semibold text-[#14243a] transition hover:bg-[#dce5ef]"
                          aria-label={`Preview ${item.original_filename}`}
                        >
                          <Eye size={15} />
                          Preview
                        </button>

                        <button
                          onClick={() => openDocumentSignatures(item)}
                          className="inline-flex items-center gap-2 rounded-lg bg-[#edf0e7] px-3 py-2 text-xs font-semibold text-[#46573e] transition hover:bg-[#e2e8d7]"
                          aria-label={`View signatures for ${item.original_filename}`}
                        >
                          <PenLine size={15} />
                          Signatures
                        </button>

                        {canVerify && <button
                          onClick={() => handleVerify(item)}
                          disabled={verifyingId === item.evidence_id}
                          className="inline-flex items-center gap-2 bg-[#f8f0dc] hover:bg-[#f1e5c3] text-[#8b6824] px-3 py-2 rounded-lg text-xs font-semibold transition disabled:opacity-50"
                        >
                          {verifyingId === item.evidence_id ? (
                            <RefreshCw size={15} className="animate-spin" />
                          ) : (
                            <ShieldCheck size={15} />
                          )}
                          {verifyingId === item.evidence_id ? "Checking..." : "Verify"}
                        </button>}

                        {canManageRetention && <button
                          onClick={() => openRetention(item)}
                          className="inline-flex items-center gap-2 bg-[#f3e7e9] hover:bg-[#ead5d9] text-[#773b45] px-3 py-2 rounded-lg text-xs font-semibold transition"
                        >
                          <LockKeyhole size={15} />
                          Retention
                        </button>}

                        {canManageRetention &&
                          item.retention_expired &&
                          !item.legal_hold &&
                          !["Archived", "Disposal Pending", "Disposed"].includes(item.status) && (
                            <button
                              onClick={() => applyDisposition(item, "archive")}
                              disabled={dispositionBusyId === item.evidence_id}
                              className="inline-flex items-center gap-1.5 rounded-lg bg-[#e8e7e2] px-3 py-2 text-xs font-semibold text-[#475569] transition hover:bg-[#d8d6cf] disabled:opacity-50"
                            >
                              <Archive size={14} />
                              Archive
                            </button>
                          )}

                        {canManageRetention &&
                          item.retention_expired &&
                          !item.legal_hold &&
                          item.status !== "Disposed" && (
                            <button
                              onClick={() => applyDisposition(item, "dispose")}
                              disabled={dispositionBusyId === item.evidence_id}
                              className="inline-flex items-center gap-1.5 rounded-lg bg-[#f3e7e9] px-3 py-2 text-xs font-semibold text-[#773b45] transition hover:bg-[#ead5d9] disabled:opacity-50"
                            >
                              <Trash2 size={14} />
                              {item.status === "Disposal Pending" ? "Retry dispose" : "Dispose"}
                            </button>
                          )}

                        <button
                          onClick={() => loadVersionHistory(item)}
                          className="inline-flex items-center gap-2 bg-[#f1f4f5] hover:bg-[#e4eaec] text-[#14243a] px-3 py-2 rounded-lg text-xs font-semibold transition"
                        >
                          <History size={15} />
                          Versions
                        </button>

                        {hasPermission(currentUser, "evidence.download") && <button
                          onClick={() => handleDownload(item)}
                          disabled={downloadingId === item.evidence_id}
                          className="inline-flex items-center gap-2 bg-[#e1f2ef] hover:bg-[#cce9e4] text-[#087e83] px-3 py-2 rounded-lg text-xs font-semibold transition disabled:opacity-50"
                        >
                          {downloadingId === item.evidence_id ? (
                            <RefreshCw size={15} className="animate-spin" />
                          ) : (
                            <Download size={15} />
                          )}
                          {downloadingId === item.evidence_id ? "Checking..." : "Download"}
                        </button>}
                      </div>

                    </td>

                  </tr>

                ))}

              </tbody>

            </table>

          </div>

        )}

      </div>

      {qrEvidence && (
        <EvidenceQrPanel
          evidence={qrEvidence}
          currentUser={currentUser}
          onClose={() => setQrEvidence(null)}
        />
      )}

      {previewEvidence && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-[#101b2b]/70 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="evidence-preview-title"
            className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
          >
            <header className="flex items-start justify-between gap-4 border-b border-[#e5e1d8] p-5">
              <div className="min-w-0">
                <h3 id="evidence-preview-title" className="truncate text-lg font-bold text-[#14243a]">
                  Evidence Preview
                </h3>
                <p className="mt-1 break-all text-sm text-[#64748b]">
                  {previewEvidence.original_filename}
                </p>
              </div>
              <button
                type="button"
                onClick={closePreview}
                aria-label="Close evidence preview"
                className="rounded-lg p-2 text-[#64748b] hover:bg-[#f1f4f5] hover:text-[#14243a]"
              >
                <X size={19} />
              </button>
            </header>
            <div className="min-h-64 flex-1 overflow-auto bg-[#f7f6f2] p-4">
              {previewLoading ? (
                <div className="flex min-h-64 items-center justify-center gap-3 text-sm text-[#64748b]">
                  <RefreshCw size={18} className="animate-spin" />
                  Verifying and loading preview...
                </div>
              ) : previewError ? (
                <div className="flex min-h-64 items-center justify-center">
                  <p role="status" className="max-w-xl rounded-xl border border-[#eadbb6] bg-[#f8f3e7] p-5 text-center text-sm text-[#786b50]">
                    {previewError}
                  </p>
                </div>
              ) : previewUrl && previewType.startsWith("image/") ? (
                <div className="flex min-h-64 items-center justify-center">
                  <img
                    src={previewUrl}
                    alt={`Preview of ${previewEvidence.original_filename}`}
                    className="max-h-[72vh] max-w-full rounded-lg object-contain"
                  />
                </div>
              ) : previewUrl && previewType === "application/pdf" ? (
                <iframe
                  title={`Preview of ${previewEvidence.original_filename}`}
                  src={previewUrl}
                  sandbox="allow-same-origin"
                  referrerPolicy="no-referrer"
                  className="h-[72vh] w-full rounded-lg border border-[#e5e1d8] bg-white"
                />
              ) : previewText ? (
                <pre className="max-h-[72vh] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-[#e5e1d8] bg-white p-5 font-mono text-sm leading-relaxed text-[#14243a]">
                  {previewText}
                </pre>
              ) : null}
            </div>
          </section>
        </div>
      )}

      {signatureTarget && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-[#101b2b]/70 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="document-signatures-title"
            className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-[#faf9f6] shadow-2xl"
          >
            <header className="flex items-start justify-between gap-4 border-b border-[#e5e1d8] bg-white p-5">
              <div className="min-w-0">
                <h3 id="document-signatures-title" className="text-lg font-bold text-[#14243a]">
                  Digital Signatures
                  {signatureTarget.version_number
                    ? ` · Version ${signatureTarget.version_number}`
                    : ""}
                </h3>
                <p className="mt-1 break-all text-sm text-[#64748b]">
                  {signatureTarget.evidence.original_filename}
                </p>
                <p className="mt-1 text-xs text-[#84909f]">
                  {signatureTarget.evidence.evidence_id}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSignatureTarget(null)}
                aria-label="Close digital signatures"
                className="rounded-lg p-2 text-[#64748b] hover:bg-[#f1f4f5] hover:text-[#14243a]"
              >
                <X size={19} />
              </button>
            </header>

            <div className="space-y-5 overflow-y-auto p-5">
              {signatureError && (
                <div role="alert" className="rounded-xl border border-[#e7cdd2] bg-[#f3e7e9] p-3 text-sm text-[#773b45]">
                  {signatureError}
                </div>
              )}
              {signatureSuccess && (
                <div role="status" className="rounded-xl border border-[#b9ded8] bg-[#e1f2ef] p-3 text-sm text-[#087e83]">
                  {signatureSuccess}
                </div>
              )}

              {canSign && (
                <form onSubmit={handleSignDocument} className="space-y-3 rounded-xl border border-[#d6dec9] bg-white p-4">
                  <h4 className="font-semibold text-[#14243a]">Sign / Approve</h4>
                  <label className="block text-xs font-semibold text-[#475569]" htmlFor="signature-purpose">
                    Purpose (optional)
                  </label>
                  <input
                    id="signature-purpose"
                    value={signaturePurpose}
                    onChange={(event) => setSignaturePurpose(event.target.value)}
                    maxLength={160}
                    className="w-full rounded-lg border border-[#dedbd3] bg-[#faf9f6] px-3 py-2.5 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
                    placeholder="Forensic review, approval, or custody acknowledgement"
                  />
                  <label className="block text-xs font-semibold text-[#475569]" htmlFor="signature-note">
                    Approval note (optional)
                  </label>
                  <textarea
                    id="signature-note"
                    value={signatureNote}
                    onChange={(event) => setSignatureNote(event.target.value)}
                    maxLength={2000}
                    rows={3}
                    className="w-full resize-y rounded-lg border border-[#dedbd3] bg-[#faf9f6] px-3 py-2.5 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
                    placeholder="Add a concise review or approval note"
                  />
                  <button
                    type="submit"
                    disabled={signatureBusy}
                    className="inline-flex items-center gap-2 rounded-lg bg-[#14243a] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#203a5b] disabled:opacity-50"
                  >
                    {signatureBusy ? <RefreshCw size={15} className="animate-spin" /> : <PenLine size={15} />}
                    {signatureBusy ? "Signing..." : "Sign document"}
                  </button>
                </form>
              )}

              <section className="rounded-xl border border-[#e5e1d8] bg-white p-4">
                <div className="mb-4 flex items-center justify-between gap-3">
                  <div>
                    <h4 className="font-semibold text-[#14243a]">Signature history</h4>
                    <p className="mt-1 text-xs text-[#84909f]">
                      Signatures cover the stored SHA-256 hash and signer details.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => loadDocumentSignatures(signatureTarget)}
                    disabled={signatureLoading}
                    className="inline-flex items-center gap-2 rounded-lg border border-[#dedbd3] px-3 py-2 text-xs font-semibold text-[#475569] hover:bg-[#faf9f6] disabled:opacity-50"
                  >
                    <RefreshCw size={14} className={signatureLoading ? "animate-spin" : ""} />
                    Refresh
                  </button>
                </div>

                {signatureLoading ? (
                  <p className="py-6 text-center text-sm text-[#64748b]">Loading signature history...</p>
                ) : documentSignatures.length === 0 ? (
                  <p className="py-6 text-center text-sm text-[#84909f]">No signatures have been recorded for this document.</p>
                ) : (
                  <div className="space-y-3">
                    {documentSignatures.map((signature) => {
                      const status = signature.verification_status || "UNVERIFIED";
                      const statusStyle = status === "VALID"
                        ? "bg-[#e1f2ef] text-[#087e83]"
                        : status === "INVALID"
                          ? "bg-[#f3e7e9] text-[#773b45]"
                          : "bg-[#f1f4f5] text-[#64748b]";
                      return (
                        <article key={signature.signature_id} className="rounded-xl border border-[#e5e1d8] bg-[#faf9f6] p-4">
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="min-w-0">
                              <p className="break-all text-sm font-semibold text-[#14243a]">{signature.signer_email}</p>
                              <p className="mt-1 text-xs text-[#64748b]">
                                {signature.signer_role} · {formatDate(signature.signed_at)}
                              </p>
                            </div>
                            <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${statusStyle}`}>
                              {status}
                            </span>
                          </div>
                          {signature.purpose && <p className="mt-3 text-sm text-[#475569]"><strong>Purpose:</strong> {signature.purpose}</p>}
                          {signature.approval_note && <p className="mt-2 whitespace-pre-wrap text-sm text-[#475569]"><strong>Note:</strong> {signature.approval_note}</p>}
                          <p className="mt-3 text-xs text-[#64748b]">Algorithm: {signature.signature_algorithm}</p>
                          <div className="mt-3 rounded-lg bg-white p-3">
                            <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-[#84909f]">Signed document SHA-256</p>
                            <p className="break-all font-mono text-[11px] text-[#475569]">{signature.document_sha256}</p>
                          </div>
                          <details className="mt-3">
                            <summary className="cursor-pointer text-xs font-semibold text-[#475569]">Signature digest</summary>
                            <p className="mt-2 break-all font-mono text-[11px] text-[#64748b]" title={signature.signature_value}>
                              {signature.signature_value}
                            </p>
                          </details>
                          <p className="mt-2 text-xs text-[#84909f]">
                            Last checked: {signature.last_verified_at ? formatDate(signature.last_verified_at) : "Not verified"}
                          </p>
                          {canVerify && (
                            <button
                              type="button"
                              onClick={() => handleVerifyDocumentSignature(signature)}
                              disabled={Boolean(signatureVerifyId)}
                              className="mt-3 inline-flex items-center gap-2 rounded-lg border border-[#b9ded8] bg-white px-3 py-2 text-xs font-semibold text-[#087e83] hover:bg-[#e1f2ef] disabled:opacity-50"
                            >
                              {signatureVerifyId === signature.signature_id
                                ? <RefreshCw size={14} className="animate-spin" />
                                : <ShieldCheck size={14} />}
                              Verify Signature
                            </button>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>
          </section>
        </div>
      )}

      {/* EVIDENCE VERSION HISTORY MODAL */}
      {versionEvidence && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#101b2b]/60 p-4">
          <div className="w-full max-w-5xl max-h-[92vh] overflow-y-auto rounded-2xl bg-[#faf9f6] shadow-2xl">
            <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-[#e5e1d8] bg-white p-5 sm:p-6">
              <div className="min-w-0">
                <div className="mb-2 flex items-center gap-2 text-[#087e83]">
                  <History size={18} />
                  <span className="text-xs font-bold uppercase tracking-widest">Evidence version history</span>
                </div>
                <h3 className="break-all text-lg font-bold text-[#14243a] sm:text-xl">
                  {versionEvidence.original_filename}
                </h3>
                <p className="mt-1 text-xs text-[#84909f]">{versionEvidence.evidence_id}</p>
              </div>
              <button
                type="button"
                onClick={() => setVersionEvidence(null)}
                className="rounded-lg p-2 text-[#64748b] transition hover:bg-[#f1f4f5] hover:text-[#14243a]"
                aria-label="Close version history"
              >
                <X size={21} />
              </button>
            </div>

            <div className="space-y-5 p-5 sm:p-6">
              {versionError && (
                <div className="flex items-start gap-2 rounded-xl border border-[#e7cdd2] bg-[#f3e7e9] p-3 text-sm text-[#773b45]">
                  <AlertCircle size={17} className="mt-0.5 shrink-0" />
                  <span>{versionError}</span>
                </div>
              )}
              {versionSuccess && (
                <div className="flex items-start gap-2 rounded-xl border border-[#b9ded8] bg-[#e1f2ef] p-3 text-sm text-[#087e83]">
                  <CheckCircle2 size={17} className="mt-0.5 shrink-0" />
                  <span>{versionSuccess}</span>
                </div>
              )}

              <div className="rounded-xl border border-[#e5e1d8] bg-white p-4">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="font-bold text-[#14243a]">Version timeline</h4>
                    <p className="mt-1 text-xs text-[#84909f]">{versions.length} preserved version{versions.length === 1 ? "" : "s"}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => loadVersionHistory(versionEvidence)}
                    disabled={versionsLoading}
                    className="inline-flex items-center gap-2 rounded-lg border border-[#dedbd3] px-3 py-2 text-xs font-semibold text-[#475569] hover:bg-[#faf9f6] disabled:opacity-50"
                  >
                    <RefreshCw size={14} className={versionsLoading ? "animate-spin" : ""} />
                    Refresh
                  </button>
                </div>

                {versionsLoading ? (
                  <div className="py-8 text-center text-sm text-[#64748b]">
                    <RefreshCw size={22} className="mx-auto mb-2 animate-spin text-[#087e83]" />
                    Loading version history...
                  </div>
                ) : versions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-[#84909f]">No version records were returned.</p>
                ) : (
                  <div className="space-y-3">
                    {versions.map((version) => (
                      <div key={version.version_id} className="rounded-xl border border-[#e5e1d8] bg-[#faf9f6] p-4">
                        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                          <div className="flex min-w-0 gap-3">
                            <div className="rounded-lg bg-[#e1f2ef] p-2.5 text-[#087e83]">
                              <FileText size={20} />
                            </div>
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="rounded-full bg-[#e9eef5] px-2.5 py-1 text-xs font-bold text-[#14243a]">Version {version.version_number}</span>
                                {version.version_number === versions[0]?.version_number && (
                                  <span className="rounded-full bg-[#e1f2ef] px-2.5 py-1 text-xs font-semibold text-[#087e83]">Latest</span>
                                )}
                              </div>
                              <p className="mt-2 break-all text-sm font-semibold text-[#14243a]">{version.original_filename}</p>
                              <p className="mt-1 text-xs text-[#64748b]">Uploaded by {version.uploaded_by || "—"}</p>
                              <p className="mt-1 text-xs text-[#84909f]">{formatDate(version.uploaded_at)} · {formatFileSize(version.file_size)}</p>
                              <p className="mt-1 text-xs font-semibold">
                                {versionIntegrityStatuses[version.version_id] === "VERIFIED" ? (
                                  <span className="text-[#087e83]">Integrity: Verified</span>
                                ) : versionIntegrityStatuses[version.version_id] === "TAMPERED" ? (
                                  <span className="text-[#a12b3c]">Integrity: Tampered</span>
                                ) : (
                                  <span className="text-[#84909f]">Integrity: Unverified</span>
                                )}
                              </p>
                              {version.change_description && (
                                <p className="mt-2 whitespace-pre-wrap break-words text-sm text-[#475569]">{version.change_description}</p>
                              )}
                            </div>
                          </div>
                          <div className="flex shrink-0 flex-wrap gap-2">
                            <button
                              type="button"
                              onClick={() => openDocumentSignatures(versionEvidence, version)}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-[#d6dec9] bg-white px-3 py-2 text-xs font-semibold text-[#46573e] hover:bg-[#edf0e7]"
                            >
                              <PenLine size={14} />
                              Signatures
                            </button>
                            {canVerify && <button
                              type="button"
                              onClick={() => handleVerifyVersion(version)}
                              disabled={Boolean(versionBusyId)}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-[#b9ded8] bg-white px-3 py-2 text-xs font-semibold text-[#087e83] hover:bg-[#e1f2ef] disabled:opacity-50"
                            >
                              {versionBusyId === `verify-${version.version_id}` ? <RefreshCw size={14} className="animate-spin" /> : <ShieldCheck size={14} />}
                              Verify
                            </button>}
                            <button
                              type="button"
                              onClick={() => handleVersionDownload(version)}
                              disabled={Boolean(versionBusyId)}
                              className="inline-flex items-center gap-1.5 rounded-lg bg-[#14243a] px-3 py-2 text-xs font-semibold text-white hover:bg-[#203a5b] disabled:opacity-50"
                            >
                              {versionBusyId === `download-${version.version_id}` ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}
                              Download
                            </button>
                          </div>
                        </div>
                        <div className="mt-3 rounded-lg bg-white p-3">
                          <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-[#84909f]">SHA-256 checksum</p>
                          <p className="break-all font-mono text-[11px] leading-relaxed text-[#475569]">{version.sha256_hash || "Not available"}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {hasPermission(currentUser, "evidence.upload") && <form onSubmit={handleVersionUpload} className="rounded-xl border border-[#d5e7e3] bg-white p-4 sm:p-5">
                <div className="mb-4 flex items-center gap-3">
                  <div className="rounded-lg bg-[#e1f2ef] p-2.5 text-[#087e83]"><Upload size={19} /></div>
                  <div>
                    <h4 className="font-bold text-[#14243a]">Upload a new version</h4>
                    <p className="mt-1 text-xs text-[#84909f]">The existing versions remain preserved.</p>
                  </div>
                </div>
                {!versionCanBeUpdated && (
                  <p className="mb-3 rounded-lg bg-[#f3e7e9] p-3 text-xs text-[#773b45]">
                    {["Archived", "Disposal Pending", "Disposed"].includes(versionEvidence.status)
                      ? `This evidence is ${versionEvidence.status.toLowerCase()} and cannot receive new versions.`
                      : "This case is closed or archived. Reopen it in Case Management before adding a new version."}
                  </p>
                )}
                <label className="mb-2 block text-xs font-semibold text-[#475569]">New version file</label>
                <input
                  type="file"
                  disabled={!versionCanBeUpdated}
                  accept={ALLOWED_EXTENSIONS.join(",")}
                  onChange={(event) => setVersionFile(event.target.files?.[0] || null)}
                  className="block w-full rounded-lg border border-[#dedbd3] bg-[#faf9f6] p-2.5 text-sm text-[#475569] file:mr-3 file:rounded-md file:border-0 file:bg-[#e1f2ef] file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-[#087e83]"
                />
                {versionFile && <p className="mt-2 text-xs text-[#64748b]">{versionFile.name} · {formatFileSize(versionFile.size)}</p>}
                <label className="mb-2 mt-4 block text-xs font-semibold text-[#475569]">Change description (optional)</label>
                <textarea
                  value={changeDescription}
                  disabled={!versionCanBeUpdated}
                  onChange={(event) => setChangeDescription(event.target.value)}
                  maxLength={5000}
                  rows={3}
                  placeholder="Describe what changed in this version..."
                  className="w-full resize-y rounded-lg border border-[#dedbd3] bg-[#faf9f6] px-3 py-2.5 text-sm text-[#14243a] outline-none focus:border-[#087e83]"
                />
                <div className="mt-4 flex flex-col-reverse justify-between gap-3 sm:flex-row sm:items-center">
                  <p className="text-xs text-[#84909f]">Maximum file size: 50 MB</p>
                  <button
                    type="submit"
                    disabled={versionUploading || !versionFile || !versionCanBeUpdated}
                    className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#087e83] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#06696d] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {versionUploading ? <RefreshCw size={16} className="animate-spin" /> : <UploadCloud size={16} />}
                    {versionUploading ? "Uploading version..." : "Upload new version"}
                  </button>
                </div>
              </form>}

              <div className="flex items-start gap-2 rounded-xl border border-[#eadbb6] bg-[#f8f3e7] p-3 text-xs leading-relaxed text-[#786b50]">
                <ShieldAlert size={16} className="mt-0.5 shrink-0" />
                Each version is stored separately. Downloads are served only after the backend verifies the stored content against its SHA-256 checksum.
              </div>
            </div>
          </div>
        </div>
      )}

      {retentionEvidence && canManageRetention && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#101b2b]/60 p-4">
          <form onSubmit={saveRetention} className="w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h3 className="text-lg font-bold text-[#14243a]">Retention & Legal Hold</h3>
                <p className="mt-1 text-sm text-[#64748b]">{retentionEvidence.original_filename}</p>
              </div>
              <button type="button" onClick={() => setRetentionEvidence(null)} className="text-sm text-[#64748b] hover:text-[#14243a]">Close</button>
            </div>
            <label className="block text-sm text-[#475569]">
              Retain through
              <input
                type="date"
                value={retentionUntil}
                onChange={(event) => setRetentionUntil(event.target.value)}
                className="mt-2 block w-full rounded-xl border border-[#e5e1d8] px-3 py-2.5"
              />
              <span className="mt-1 block text-xs text-[#84909f]">Leave blank to remove the retention date.</span>
            </label>
            <label className="flex items-center gap-3 rounded-xl border border-[#e5e1d8] p-4 text-sm font-semibold text-[#14243a]">
              <input type="checkbox" checked={legalHold} onChange={(event) => setLegalHold(event.target.checked)} />
              Active legal hold
            </label>
            <p className="text-xs text-[#84909f]">
              Active retention or a legal hold blocks new evidence versions on the server.
            </p>
            <div className="flex justify-end gap-3">
              <button type="button" onClick={() => setRetentionEvidence(null)} className="rounded-xl border border-[#e5e1d8] px-4 py-2.5 text-sm">Cancel</button>
              <button type="submit" disabled={retentionBusy} className="rounded-xl bg-[#087e83] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50">
                {retentionBusy ? "Saving..." : "Save controls"}
              </button>
            </div>
          </form>
        </div>
      )}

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
    gold: "bg-[#f8f0dc] text-[#a77920]"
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


export default EvidenceManagement;