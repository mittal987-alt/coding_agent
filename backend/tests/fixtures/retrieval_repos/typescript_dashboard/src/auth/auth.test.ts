import { describe, expect, it } from "vitest";
import { validateJwt } from "./jwt";

describe("validateJwt", () => {
  it("rejects an invalid issuer", () => {
    expect(() => validateJwt("header.payload.sig", "secret", "issuer")).toThrow();
  });
});
