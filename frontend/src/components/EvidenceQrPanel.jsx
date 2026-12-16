import { useCallback, useEffect, useRef, useState } from "react";
import { Download, RefreshCw, RotateCcw, ShieldCheck, Trash2, X } from "lucide-react";

import api from "../api";
import { hasPermission } from "../permissions";

function formatDate(value) {
  return value ? new Date(value).toLocaleString() : "—";
}

export default function EvidenceQrPanel({ evidence, currentUser, onClose }) {
  const [status, setStatus] = useState(null);
  const [imageUrl, setImageUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const imageUrlRef = useRef("");

  function replaceImage(blob) {
    if (imageUrlRef.current) URL.revokeObjectURL(imageUrlRef.current);
    const nextUrl = URL.createObjectURL(blob);
    imageUrlRef.current = nextUrl;
    setImageUrl(nextUrl);
  }

  useEffect(() => {
    return () => {
      if (imageUrlRef.current) URL.revokeObjectURL(imageUrlRef.current);
    };
  }, []);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get(
        `/evidence/${encodeURIComponent(evidence.evidence_id)}/qr/status`
      );
      setStatus(response.data);
    } catch (err) {
      if (err.response?.status === 404) {
        setStatus(null);
      } else {
        setError(err.response?.data?.detail || "Unable to load QR status.");
      }
    } finally {
      setLoading(false);
    }
  }, [evidence.evidence_id]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadStatus();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadStatus]);

  async function createOrRegenerate(action) {
    setBusy(action);
    setError("");
    setSuccess("");
    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(evidence.evidence_id)}/qr/${action}`,
        {},
        { responseType: "blob" }
      );
      replaceImage(response.data);
      setStatus({
        qr_id: response.headers["x-qr-id"] || "",
        evidence_id: evidence.evidence_id,
        status: response.headers["x-qr-status"] || "Active",
        created_at: new Date().toISOString(),
        expires_at: null,
        revoked_at: null,
      });
      setSuccess(action === "generate"
        ? "QR code generated."
        : "QR code regenerated. The previous QR is no longer valid.");
    } catch (err) {
      setError(
        err.response?.status === 409
          ? "An active QR code already exists."
          : err.response?.data?.detail ||
            `Unable to ${action === "generate" ? "generate" : "regenerate"} the QR code.`
      );
    } finally {
      setBusy("");
    }
  }

  async function revoke() {
    if (!window.confirm("Revoke this QR code? It will immediately stop being usable.")) return;
    setBusy("revoke");
    setError("");
    setSuccess("");
    try {
      const response = await api.post(
        `/evidence/${encodeURIComponent(evidence.evidence_id)}/qr/revoke`,
        {}
      );
      setStatus(response.data);
      if (imageUrlRef.current) {
        URL.revokeObjectURL(imageUrlRef.current);
        imageUrlRef.current = "";
        setImageUrl("");
      }
      setSuccess("QR code revoked.");
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to revoke the QR code.");
    } finally {
      setBusy("");
    }
  }

  function downloadQr() {
    if (!imageUrlRef.current) return;
    const link = document.createElement("a");
    link.href = imageUrlRef.current;
    link.download = `${evidence.evidence_id}-qr.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  const canManageQr = hasPermission(currentUser, "evidence.qr.manage");
  const canGenerate = canManageQr;
  const canRevoke = canManageQr;

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-[#101b2b]/70 p-4">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="qr-panel-title"
        className="w-full max-w-xl rounded-2xl border border-[#e5e1d8] bg-white shadow-xl"
      >
        <header className="flex items-start justify-between border-b border-[#e5e1d8] p-5">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-[#087e83]">Secure QR</p>
            <h2 id="qr-panel-title" className="mt-1 text-xl font-bold text-[#14243a]">
              Evidence QR Code
            </h2>
            <p className="mt-1 break-all text-sm text-[#64748b]">{evidence.evidence_id}</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close QR panel" className="rounded-lg p-2 text-[#64748b] hover:bg-[#f1f4f5]">
            <X size={20} />
          </button>
        </header>

        <div className="space-y-5 p-5">
          {error && <p role="alert" className="rounded-xl border border-[#e4c5ca] bg-[#f3e7e9] p-3 text-sm text-[#773b45]">{error}</p>}
          {success && <p role="status" className="rounded-xl border border-[#bddbd5] bg-[#e1f2ef] p-3 text-sm text-[#087e83]">{success}</p>}

          {loading ? (
            <div className="flex items-center justify-center py-10 text-[#64748b]">
              <RefreshCw className="mr-2 animate-spin" size={18} /> Loading QR status...
            </div>
          ) : (
            <>
              <div className="grid min-h-72 place-items-center rounded-2xl border border-[#e5e1d8] bg-[#faf9f6] p-6">
                {imageUrl ? (
                  <img src={imageUrl} alt={`QR code for ${evidence.evidence_id}`} className="h-64 w-64 object-contain" />
                ) : (
                  <div className="text-center">
                    <ShieldCheck size={42} className="mx-auto mb-3 text-[#b3ad9f]" />
                    <p className="text-sm font-semibold text-[#475569]">
                      {status ? `QR status: ${status.status}` : "No active QR code"}
                    </p>
                    <p className="mt-1 text-xs text-[#84909f]">Generate a secure QR when needed.</p>
                  </div>
                )}
              </div>

              {status && (
                <dl className="grid grid-cols-1 gap-3 rounded-xl bg-[#f7f6f2] p-4 text-sm sm:grid-cols-2">
                  <div><dt className="text-xs text-[#84909f]">Status</dt><dd className="font-semibold text-[#14243a]">{status.status}</dd></div>
                  <div><dt className="text-xs text-[#84909f]">Created</dt><dd className="font-semibold text-[#14243a]">{formatDate(status.created_at)}</dd></div>
                  <div><dt className="text-xs text-[#84909f]">Expires</dt><dd className="font-semibold text-[#14243a]">{formatDate(status.expires_at)}</dd></div>
                  <div><dt className="text-xs text-[#84909f]">Revoked</dt><dd className="font-semibold text-[#14243a]">{formatDate(status.revoked_at)}</dd></div>
                </dl>
              )}
            </>
          )}

          <div className="flex flex-wrap justify-end gap-2">
            {imageUrl && (
              <button type="button" onClick={downloadQr} className="inline-flex items-center gap-2 rounded-xl bg-[#087e83] px-4 py-2.5 text-sm font-semibold text-white">
                <Download size={16} /> Download PNG
              </button>
            )}
            {canGenerate && (
              <button
                type="button"
                onClick={() => createOrRegenerate(status?.status === "Active" ? "regenerate" : "generate")}
                disabled={Boolean(busy)}
                className="inline-flex items-center gap-2 rounded-xl bg-[#f8f0dc] px-4 py-2.5 text-sm font-semibold text-[#8b6824] disabled:opacity-50"
              >
                {busy ? <RefreshCw className="animate-spin" size={16} /> : <RotateCcw size={16} />}
                {status?.status === "Active" ? "Regenerate" : "Generate"}
              </button>
            )}
            {canRevoke && status?.status === "Active" && (
              <button type="button" onClick={revoke} disabled={Boolean(busy)} className="inline-flex items-center gap-2 rounded-xl bg-[#f3e7e9] px-4 py-2.5 text-sm font-semibold text-[#773b45] disabled:opacity-50">
                <Trash2 size={16} /> Revoke
              </button>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
