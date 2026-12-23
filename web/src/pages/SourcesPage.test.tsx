import type { User } from "@supabase/supabase-js";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const supabaseMock = vi.hoisted(() => ({
  auth: {
    getSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
    refreshSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
  },
}));

vi.mock("../lib/supabase", () => ({ supabase: supabaseMock }));

import { SourcesPage } from "./SourcesPage";

const adminUser = { id: "admin", email: "admin@example.com" } as User;

describe("SourcesPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    supabaseMock.auth.getSession.mockResolvedValue({ data: { session: null }, error: null });
    supabaseMock.auth.refreshSession.mockResolvedValue({ data: { session: null }, error: null });
  });

  it("shows the public Sources page without admin controls", async () => {
    const sources = [
      {
        id: "1",
        name: "greenhouse:stripe",
        url: "https://job-boards.greenhouse.io/stripe",
        platform: "greenhouse",
        board_name: "stripe",
        company_name: "Stripe",
        enabled: true,
        filter_config: {
          role_terms: ["software engineer"],
          level_terms: ["new grad"],
          exclude_terms: ["intern"],
        },
        last_successful_sync_at: null,
        last_sync_status: "success",
      },
    ];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => sources }));
    render(<SourcesPage user={null} onNavigate={vi.fn()} />);

    expect(await screen.findByRole("link", { name: "Stripe" })).toHaveAttribute(
      "href",
      "https://job-boards.greenhouse.io/stripe",
    );
    expect(screen.getByRole("heading", { level: 1, name: "Sources" })).toBeVisible();
    expect(screen.getByRole("contentinfo")).toHaveTextContent("© GradRadar");
    expect(screen.queryByRole("button", { name: "Add Source" })).not.toBeInTheDocument();
  });

  it("lets an admin add a board from the Sources page", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: adminUser, access_token: "token" },
      },
      error: null,
    });
    const created = {
      id: "1",
      name: "greenhouse:stripe",
      url: "https://job-boards.greenhouse.io/stripe",
      platform: "greenhouse",
      board_name: "stripe",
      company_name: "Stripe",
      enabled: true,
      filter_config: {
        role_terms: ["software engineer"],
        level_terms: ["new grad"],
        exclude_terms: ["intern"],
      },
      last_successful_sync_at: null,
      last_sync_status: null,
    };
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/v1/sources") && init?.method === "POST") {
        return { ok: true, json: async () => created };
      }
      if (url.endsWith("/v1/sources")) return { ok: true, json: async () => [] };
      if (url.endsWith("/v1/me/source-admin")) {
        return { ok: true, json: async () => ({ is_admin: true }) };
      }
      throw new Error(`unexpected URL: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SourcesPage user={adminUser} onNavigate={vi.fn()} />);

    fireEvent.click(await screen.findByRole("button", { name: "Add Source" }));
    fireEvent.change(screen.getByLabelText("Board name"), { target: { value: "stripe" } });
    fireEvent.change(screen.getByLabelText("Company"), { target: { value: "Stripe" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Add Source" })[1]);

    expect(await screen.findByRole("link", { name: "Stripe" })).toBeVisible();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/v1/sources"),
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("lets an admin edit a board filter", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: adminUser, access_token: "token" },
      },
      error: null,
    });
    const source = {
      id: "1",
      name: "lever:palantir",
      url: "https://jobs.lever.co/palantir",
      platform: "lever",
      board_name: "palantir",
      company_name: "Palantir",
      enabled: true,
      filter_config: {
        role_terms: ["software engineer"],
        level_terms: ["new grad"],
        exclude_terms: ["intern"],
      },
      last_successful_sync_at: null,
      last_sync_status: null,
    };
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/v1/sources/1") && init?.method === "PATCH") {
        return { ok: true, json: async () => source };
      }
      if (url.endsWith("/v1/sources")) return { ok: true, json: async () => [source] };
      return { ok: true, json: async () => ({ is_admin: true }) };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<SourcesPage user={adminUser} onNavigate={vi.fn()} />);

    fireEvent.click(await screen.findByRole("button", { name: "Edit filter" }));
    fireEvent.change(screen.getByLabelText(/level terms/i), {
      target: { value: "new grad, early career" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save filter" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/v1/sources/1"),
        expect.objectContaining({ method: "PATCH" }),
      ),
    );
  });
});
