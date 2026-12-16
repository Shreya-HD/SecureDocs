import { describe, expect, it } from "vitest";

import { extractSecureQrToken } from "./qrUrl";

describe("extractSecureQrToken", () => {
  it("extracts a token from the configured frontend origin", () => {
    const token = "A".repeat(43);
    expect(
      extractSecureQrToken(
        `http://localhost:3000/evidence/qr/${token}`,
        "http://localhost:8000"
      )
    ).toBe(token);
  });

  it("rejects external URLs", () => {
    expect(
      extractSecureQrToken(
        `https://evil.example/evidence/qr/${"A".repeat(43)}`,
        "http://localhost:8000"
      )
    ).toBeNull();
  });

  it("rejects URLs with query strings or invalid token lengths", () => {
    expect(
      extractSecureQrToken(
        `http://localhost:3000/evidence/qr/${"A".repeat(43)}?download=true`,
        "http://localhost:8000"
      )
    ).toBeNull();
    expect(
      extractSecureQrToken(
        "http://localhost:3000/evidence/qr/short",
        "http://localhost:8000"
      )
    ).toBeNull();
  });

  it("rejects credentials, fragments and unexpected ports/protocols", () => {
    const token = "A".repeat(43);
    expect(
      extractSecureQrToken(
        `http://user:password@localhost:3000/evidence/qr/${token}`,
        "http://localhost:8000"
      )
    ).toBeNull();
    expect(
      extractSecureQrToken(
        `http://localhost:3000/evidence/qr/${token}#section`,
        "http://localhost:8000"
      )
    ).toBeNull();
    expect(
      extractSecureQrToken(
        `http://localhost:9999/evidence/qr/${token}`,
        "http://localhost:8000"
      )
    ).toBeNull();
    expect(
      extractSecureQrToken(
        `ftp://localhost:3000/evidence/qr/${token}`,
        "http://localhost:8000"
      )
    ).toBeNull();
  });

  it("accepts the configured API origin without assuming a public domain", () => {
    const token = "B".repeat(43);
    expect(
      extractSecureQrToken(
        `https://api.securedocs.example/evidence/qr/${token}`,
        "https://api.securedocs.example"
      )
    ).toBe(token);
  });
});
