export function extractSecureQrToken(scannedValue, apiBaseUrl = "") {
  if (typeof scannedValue !== "string") return null;

  let scanned;
  try {
    scanned = new URL(scannedValue.trim());
  } catch {
    return null;
  }

  if (
    scanned.username ||
    scanned.password ||
    scanned.search ||
    scanned.hash ||
    !["http:", "https:"].includes(scanned.protocol)
  ) {
    return null;
  }

  const allowedOrigins = new Set([window.location.origin]);
  if (apiBaseUrl) {
    try {
      allowedOrigins.add(new URL(apiBaseUrl).origin);
    } catch {
      // Invalid API configuration is not a QR URL.
    }
  }

  if (!allowedOrigins.has(scanned.origin)) return null;

  const match = scanned.pathname.match(/^\/evidence\/qr\/([A-Za-z0-9_-]{43})\/?$/);
  return match ? match[1] : null;
}
