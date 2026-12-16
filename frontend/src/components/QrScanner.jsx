import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, ScanLine, Square } from "lucide-react";
import { Html5Qrcode } from "html5-qrcode";

import api from "../api";
import { extractSecureQrToken } from "../qrUrl";

export default function QrScanner({ initialToken = "", onResolved, onRequireLogin, onError }) {
  const scannerId = "securedocs-qr-scanner";
  const scannerRef = useRef(null);
  const stoppingRef = useRef(false);
  const [manualUrl, setManualUrl] = useState("");
  const [error, setError] = useState("");
  const [scanning, setScanning] = useState(false);
  const [loadingResult, setLoadingResult] = useState(false);

  const showError = useCallback((message) => {
    setError(message);
    if (onError) onError(message);
  }, [onError]);

  const resolveToken = useCallback(async (token) => {
    if (!token) return;
    setError("");
    setLoadingResult(true);
    if (!localStorage.getItem("access_token")) {
      if (onRequireLogin) onRequireLogin(token);
      setLoadingResult(false);
      return;
    }

    try {
      const response = await api.get(`/evidence/qr/${encodeURIComponent(token)}`);
      if (onResolved) onResolved(response.data);
    } catch (err) {
      const status = err.response?.status;
      if (status === 401) {
        if (onRequireLogin) onRequireLogin(token);
      } else if (status === 404) {
        showError("This QR code is invalid, revoked, expired, or inaccessible.");
      } else if (status === 403) {
        showError("You do not have permission to access this evidence.");
      } else {
        showError(err.response?.data?.detail || "Unable to resolve this QR code.");
      }
    } finally {
      setLoadingResult(false);
    }
  }, [onResolved, onRequireLogin, showError]);

  async function stopScanning() {
    if (!scannerRef.current || stoppingRef.current) return;
    stoppingRef.current = true;
    try {
      await scannerRef.current.stop();
      await scannerRef.current.clear();
    } catch {
      // The camera may already have stopped.
    } finally {
      scannerRef.current = null;
      stoppingRef.current = false;
      setScanning(false);
    }
  }

  async function startScanning() {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Camera scanning is unavailable in this browser.");
      return;
    }

    try {
      const scanner = new Html5Qrcode(scannerId, { verbose: false });
      scannerRef.current = scanner;
      await scanner.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 260, height: 260 }, aspectRatio: 1 },
        async (decodedText) => {
          await stopScanning();
          const token = extractSecureQrToken(decodedText, api.defaults.baseURL);
          if (!token) {
            showError("The detected QR code is not a valid SecureDocs evidence QR URL.");
            return;
          }
          await resolveToken(token);
        },
        () => {}
      );
      setScanning(true);
    } catch (err) {
      scannerRef.current = null;
      setScanning(false);
      setError(
        err?.name === "NotAllowedError"
          ? "Camera permission was denied."
          : "Unable to start the camera. Check camera availability and permissions."
      );
      if (onError) onError(
        err?.name === "NotAllowedError"
          ? "Camera permission was denied."
          : "Unable to start the camera. Check camera availability and permissions."
      );
    }
  }

  useEffect(() => {
    if (!initialToken) return undefined;
    const timer = window.setTimeout(() => {
      resolveToken(initialToken);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [initialToken, resolveToken]);

  useEffect(() => () => {
    if (scannerRef.current) {
      scannerRef.current.stop().catch(() => {}).finally(async () => {
        try {
          await scannerRef.current?.clear();
        } catch {
          // Cleanup is best-effort when the scanner has already stopped.
        }
        scannerRef.current = null;
      });
    }
  }, []);

  function submitManual(event) {
    event.preventDefault();
    const token = extractSecureQrToken(manualUrl, api.defaults.baseURL);
    if (!token) {
      showError("Enter only a valid SecureDocs evidence QR URL.");
      return;
    }
    resolveToken(token);
  }

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-[#e1f2ef] p-3 text-[#087e83]"><ScanLine size={22} /></div>
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-[#087e83]">Evidence Access</p>
            <h2 className="text-xl font-bold text-[#14243a]">Scan Evidence QR</h2>
          </div>
        </div>

        {error && <p role="alert" className="mt-5 rounded-xl border border-[#e4c5ca] bg-[#f3e7e9] p-3 text-sm text-[#773b45]">{error}</p>}
        {loadingResult && <p role="status" className="mt-5 text-sm text-[#64748b]">Resolving evidence securely...</p>}

        <div id={scannerId} className="mt-5 min-h-20 overflow-hidden rounded-2xl border border-[#e5e1d8] bg-[#101b2b]" />

        <div className="mt-4 flex flex-wrap gap-2">
          {!scanning ? (
            <button type="button" onClick={startScanning} className="inline-flex items-center gap-2 rounded-xl bg-[#087e83] px-4 py-3 text-sm font-semibold text-white">
              <Camera size={17} /> Start Camera Scan
            </button>
          ) : (
            <button type="button" onClick={stopScanning} className="inline-flex items-center gap-2 rounded-xl bg-[#773b45] px-4 py-3 text-sm font-semibold text-white">
              <Square size={16} /> Stop Scanning
            </button>
          )}
        </div>
      </div>

      <form onSubmit={submitManual} className="rounded-2xl border border-[#e5e1d8] bg-white p-6 shadow-sm">
        <label className="block text-sm font-semibold text-[#14243a]" htmlFor="qr-manual-url">Or paste a SecureDocs QR URL</label>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            id="qr-manual-url"
            type="url"
            value={manualUrl}
            onChange={(event) => setManualUrl(event.target.value)}
            placeholder="https://secure.example/evidence/qr/..."
            className="min-w-0 flex-1 rounded-xl border border-[#e5e1d8] px-4 py-3 text-sm outline-none focus:border-[#087e83]"
          />
          <button type="submit" className="rounded-xl bg-[#14243a] px-4 py-3 text-sm font-semibold text-white">Resolve QR</button>
        </div>
      </form>
    </div>
  );
}
