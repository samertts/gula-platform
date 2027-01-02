import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { GlobalNavigationSearch } from "./GlobalNavigationSearch";

const authState = {
  user: { role: "doctor", lab_id: "lab-1" },
  demoMode: true,
  effectivePermissions: {} as Record<string, string[]>,
};

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => authState,
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) =>
      ({
        "common.search": "Search sections",
        "common.noData": "No matching sections",
        "mobileNav.mainNavigation": "Main navigation",
        "nav.dashboard": "Dashboard",
        "nav.patients": "Patients",
        "nav.orders": "Orders",
        "nav.results": "Results",
        "nav.notifications": "Notifications",
      })[key] ?? key,
  }),
}));

function renderSearch() {
  return render(
    <MemoryRouter>
      <GlobalNavigationSearch />
    </MemoryRouter>,
  );
}

describe("GlobalNavigationSearch", () => {
  beforeEach(() => {
    authState.user = { role: "doctor", lab_id: "lab-1" };
    authState.demoMode = true;
    authState.effectivePermissions = {};
  });

  it("opens from the visible trigger and filters navigation by label", async () => {
    const user = userEvent.setup();
    renderSearch();

    await user.click(screen.getByRole("button", { name: "Search sections" }));
    const input = screen.getByRole("textbox", { name: "Search sections" });
    await user.type(input, "Patients");

    expect(screen.getByRole("link", { name: /Patients/ })).toHaveAttribute("href", "/patients");
    expect(screen.queryByRole("link", { name: /Orders/ })).not.toBeInTheDocument();
  });

  it("opens with Ctrl+K", () => {
    renderSearch();

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });

    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("does not expose live routes without server-reflected permissions", async () => {
    authState.demoMode = false;
    authState.effectivePermissions = {};
    const user = userEvent.setup();
    renderSearch();

    await user.click(screen.getByRole("button", { name: "Search sections" }));

    expect(screen.queryByRole("link", { name: /Patients/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Orders/ })).not.toBeInTheDocument();
  });

  it("does not open the palette when Ctrl+K is pressed inside a text field", () => {
    renderSearch();
    const field = document.createElement("input");
    document.body.append(field);

    fireEvent.keyDown(field, { key: "k", ctrlKey: true });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    field.remove();
  });
});
