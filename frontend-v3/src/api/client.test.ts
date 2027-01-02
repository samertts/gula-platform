import { describe, expect, it } from "vitest";

import {
  assertFrontendWriteIsAllowed,
  OperationalWriteBlockedError,
} from "./client";

const expectAllowed = (path: string) => {
  expect(() => assertFrontendWriteIsAllowed("post", path)).not.toThrow();
};

describe("frontend request write guard", () => {
  it("allows the refresh endpoint required by the 401 recovery flow", () => {
    expectAllowed("/auth/refresh");
  });

  it("allows authentication and workspace context mutations", () => {
    expectAllowed("/login");
    expectAllowed("/niam/workspaces/workspace-1/switch");
  });

  it("blocks unreviewed clinical writes", () => {
    expect(() =>
      assertFrontendWriteIsAllowed("post", "/api/v1/clinical/results"),
    ).toThrow(OperationalWriteBlockedError);
  });

  it("normalizes query strings before evaluating the route contract", () => {
    expectAllowed("/auth/refresh?source=retry");
  });
});
