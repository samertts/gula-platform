import { describe, expect, it } from "vitest";

import {
  assertFrontendWriteIsAllowed,
  OperationalWriteBlockedError,
} from "./client";

describe("frontend request write guard", () => {
  it("allows the refresh endpoint required by the 401 recovery flow", () => {
    expect(() =>
      assertFrontendWriteIsAllowed("post", "/auth/refresh"),
    ).not.toThrow();
  });

  it("allows authentication and workspace context mutations", () => {
    expect(() => assertFrontendWriteIsAllowed("post", "/login")).not.toThrow();
    expect(() =>
      assertFrontendWriteIsAllowed("post", "/niam/workspaces/workspace-1/switch"),
    ).not.toThrow();
  });

  it("blocks unreviewed clinical writes", () => {
    expect(() =>
      assertFrontendWriteIsAllowed("post", "/api/v1/clinical/results"),
    ).toThrow(OperationalWriteBlockedError);
  });

  it("normalizes query strings before evaluating the route contract", () => {
    expect(() =>
      assertFrontendWriteIsAllowed("post", "/auth/refresh?source=retry"),
    ).not.toThrow();
  });
});
