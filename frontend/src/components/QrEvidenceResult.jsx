import { useEffect, useState } from "react";
import { Download, Eye, FileText, MapPin, ShieldAlert, ShieldCheck } from "lucide-react";

import api from "../api";

export default function QrEvidenceResult({ result, error, onClose, onOpenCustody }) {
  const [integrityStatus, setIntegrityStatus] = useState(
    result?.integrity_status || "NOT_VERIFIED"
  );
  const [verifying, setVerifying] = useState(false);
  const [verificationMessage, setVerificationMessage] = useState("");

  useEffect(() => {
    setIntegrityStatus(result?.integrity_status || "NOT_VERIFIED");
    setVerificationMessage("");
  }, [result?.evidence_id, result?.integrity_status]);

  if (error) {
    return (
      <div className="rounded-2xl border border-[#e4c5ca] bg-[#f3e7e9] p-6 text-[#773b45]">
        <h2 className="text-lg font-bold">Evidence QR access failed</h2>
        <p className="mt-2 text-sm">{error}</p>
      </div>
    );
  }

  if (!result) {
    return <div className="rounded-2xl border border-[#e5e1d8] bg-white p-6 text-sm text-[#64748b]">Resolving evidence details...</div>;
  }

  const actions = result.permitted_actions || {};

  async function download() {
    const response = await api.get(
      `/evidence/${encodeURIComponent(result.evidence_id)}/download`,
      { responseType: "blob" }
    );
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = result.name || `${result.evidence_id}.bin`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function verifyIntegrity() {
    setVerifying(true);
    setVerificationMessage("");

    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(result.evidence_id)}/verify`
      );
      const verified =
        response.data?.integrity_verified === true ||
        response.data?.integrity_status === "VERIFIED";

      setIntegrityStatus(verified ? "VERIFIED" : "TAMPERED");
      setVerificationMessage(
        verified
          ? "SHA-256 integrity verification passed. The calculated hash matches the stored hash."
          : "Integrity verification did not pass. Do not rely on this evidence until it has been investigated."
      );
    } catch (err) {
      if (err.response?.status === 409) {
        setIntegrityStatus("TAMPERED");
        setVerificationMessage(
          "Integrity verification failed. The evidence may have been modified."
        );
      } else {
        setIntegrityStatus("UNVERIFIED");
        setVerificationMessage(
          err.response?.data?.detail ||
            "Unable to verify evidence integrity. Please try again or contact an administrator."
        );
      }
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
        <p className="text-xs font-bold uppercase tracking-widest text-[#087e83]">Authorized Evidence</p>
        <h2 className="mt-1 text-2xl font-bold text-[#14243a]">{result.name}</h2>
        <dl className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div><dt className="text-xs text-[#84909f]">Evidence ID</dt><dd className="mt-1 font-semibold text-[#14243a]">{result.evidence_id}</dd></div>
          <div><dt className="text-xs text-[#84909f]">Evidence type</dt><dd className="mt-1 font-semibold text-[#14243a]">{result.file_type}</dd></div>
          <div><dt className="text-xs text-[#84909f]">Case</dt><dd className="mt-1 font-semibold text-[#14243a]">{result.case?.case_id}</dd></div>
          <div><dt className="text-xs text-[#84909f]">Collection time</dt><dd className="mt-1 font-semibold text-[#14243a]">{result.collected_at ? new Date(result.collected_at).toLocaleString() : "—"}</dd></div>
        </dl>

        {result.location_description && (
          <p className="mt-5 flex items-start gap-2 text-sm text-[#475569]"><MapPin size={17} className="mt-0.5 text-[#087e83]" />{result.location_description}</p>
        )}
      </div>

      {result.location && (
        <div className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
          <h3 className="font-bold text-[#14243a]">Location</h3>
          <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-xs text-[#84909f]">Latitude</dt><dd>{result.location.latitude ?? "—"}</dd></div>
            <div><dt className="text-xs text-[#84909f]">Longitude</dt><dd>{result.location.longitude ?? "—"}</dd></div>
            <div><dt className="text-xs text-[#84909f]">Accuracy</dt><dd>{result.location.accuracy_metres != null ? `${result.location.accuracy_metres} m` : "—"}</dd></div>
            <div><dt className="text-xs text-[#84909f]">Source</dt><dd>{result.location.source || "—"}</dd></div>
          </dl>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-[#eadbb6] bg-[#f8f3e7] p-5">
          <div className="flex items-center gap-2 text-[#8b6824]"><ShieldAlert size={18} /><h3 className="font-bold">Integrity Status</h3></div>
          <p className={`mt-2 text-sm font-semibold ${
            integrityStatus === "VERIFIED"
              ? "text-[#087e83]"
              : integrityStatus === "TAMPERED"
                ? "text-[#a12b3c]"
                : "text-[#8b6824]"
          }`}>
            {integrityStatus === "VERIFIED"
              ? "VERIFIED"
              : integrityStatus === "TAMPERED"
                ? "TAMPERED / MISMATCH"
                : "NOT VERIFIED"}
          </p>
          <p className="mt-1 text-xs text-[#786b50]">A QR scan confirms authorized resolution only; use the integrity check to verify the stored evidence file.</p>
          {verificationMessage && (
            <p className="mt-3 rounded-lg bg-white/70 p-3 text-xs leading-relaxed text-[#475569]" role="status">
              {verificationMessage}
            </p>
          )}
        </div>
        {result.sha256_hash && (
          <div className="rounded-2xl border border-[#e5e1d8] bg-white p-5">
            <div className="flex items-center gap-2 text-[#087e83]"><ShieldCheck size={18} /><h3 className="font-bold">SHA-256</h3></div>
            <code className="mt-3 block break-all text-xs text-[#475569]">{result.sha256_hash}</code>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        {actions.download && <button type="button" onClick={download} className="inline-flex items-center gap-2 rounded-xl bg-[#087e83] px-4 py-3 text-sm font-semibold text-white"><Download size={16} /> Download Evidence</button>}
        {actions.custody_history && onOpenCustody && (
          <button
            type="button"
            onClick={onOpenCustody}
            className="inline-flex items-center gap-2 rounded-xl border border-[#e5e1d8] px-4 py-3 text-sm font-semibold text-[#14243a]"
          >
            <Eye size={16} /> Chain of Custody
          </button>
        )}
        {actions.verify && (
          <button
            type="button"
            onClick={verifyIntegrity}
            disabled={verifying}
            className="inline-flex items-center gap-2 rounded-xl bg-[#f8f0dc] px-4 py-3 text-sm font-semibold text-[#8b6824] disabled:cursor-not-allowed disabled:opacity-60"
          >
            <ShieldCheck size={16} />
            {verifying ? "Verifying…" : "Verify Integrity"}
          </button>
        )}
        {onClose && <button type="button" onClick={onClose} className="inline-flex items-center gap-2 rounded-xl border border-[#e5e1d8] px-4 py-3 text-sm font-semibold text-[#64748b]"><FileText size={16} /> Return to Scanner</button>}
      </div>
    </div>
  );
}
