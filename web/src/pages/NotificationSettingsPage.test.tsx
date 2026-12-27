import type { User } from "@supabase/supabase-js";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const supabaseMock = vi.hoisted(() => ({
  auth: {
    getSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
    refreshSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
  },
}));

vi.mock("../lib/supabase", () => ({ supabase: supabaseMock }));

import { NotificationSettingsPage } from "./NotificationSettingsPage";

const signedInUser = { id: "user-1", email: "user@example.com" } as User;

describe("NotificationSettingsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    supabaseMock.auth.getSession.mockResolvedValue({ data: { session: null }, error: null });
    supabaseMock.auth.refreshSession.mockResolvedValue({ data: { session: null }, error: null });
  });

  it("shows a login prompt with a direct sign-in button when signed out", () => {
    const onSignIn = vi.fn();
    render(<NotificationSettingsPage user={null} onSignIn={onSignIn} />);

    expect(screen.getByText("Don’t miss new jobs. Sign in for Telegram alerts.")).toBeVisible();
    expect(
      screen.getByText("Connect your Google account to link the GradRadar Telegram bot."),
    ).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Sign in with Google" }));
    expect(onSignIn).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button", { name: "Return to sign in" })).not.toBeInTheDocument();
  });

  it("shows Telegram setup steps below the connection box", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: signedInUser, access_token: "token" },
      },
      error: null,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ status: "not_connected", expires_at: null }),
      }),
    );

    render(<NotificationSettingsPage user={signedInUser} />);

    const connectButton = await screen.findByRole("button", { name: "Connect Telegram" });
    const guide = screen.getByRole("region", { name: "How to set up Telegram alerts" });
    expect(
      connectButton.compareDocumentPosition(guide) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(within(guide).getAllByRole("listitem")).toHaveLength(4);
    expect(within(guide).getByText(/Telegram alerts connected/)).toBeVisible();
    expect(within(guide).getByText(/Turn on Telegram notifications/)).toBeVisible();
  });

  it("shows connected notification controls for an active Telegram connection", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: signedInUser, access_token: "token" },
      },
      error: null,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ status: "connected", expires_at: null }),
      }),
    );

    render(<NotificationSettingsPage user={signedInUser} />);

    expect(screen.getByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
    expect(screen.getByText(/Manage Telegram alerts/i)).toBeVisible();
    expect(
      await screen.findByText(
        /You’ll receive a message whenever GradRadar detects a new job posting/i,
      ),
    ).toBeVisible();
    const stopNotificationsButton = screen.getByRole("button", { name: "Stop notifications" });
    expect(stopNotificationsButton).toBeVisible();
    expect(stopNotificationsButton).toHaveClass("bg-red-600", "hover:bg-red-700");
  });

  it("refreshes an expired session before retrying notification settings", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: { session: { user: signedInUser, access_token: "old" } },
      error: null,
    });
    supabaseMock.auth.refreshSession.mockResolvedValue({
      data: { session: { access_token: "new" } },
      error: null,
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 401 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: "not_connected", expires_at: null }),
      });
    vi.stubGlobal("fetch", fetchMock);

    render(<NotificationSettingsPage user={signedInUser} />);

    expect(await screen.findByRole("button", { name: "Connect Telegram" })).toBeVisible();
    expect(supabaseMock.auth.refreshSession).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[1]?.[1]?.headers).toMatchObject({ Authorization: "Bearer new" });
  });

  it("offers a retry when notification settings fail to load", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: signedInUser, access_token: "token" },
      },
      error: null,
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: "not_connected", expires_at: null }),
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<NotificationSettingsPage user={signedInUser} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Notification settings could not be loaded.",
    );
    expect(screen.queryByText("Loading notification settings…")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("button", { name: "Connect Telegram" })).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("lets signed-in users edit categories before connecting with explicit Save and Cancel", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: signedInUser, access_token: "token" },
      },
      error: null,
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: "not_connected",
          expires_at: null,
          subscribed_categories: ["software_engineering"],
          subscribed_sources: null,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: "not_connected",
          expires_at: null,
          subscribed_categories: ["software_engineering", "data_engineering", "ml_ai"],
          subscribed_sources: null,
        }),
      });
    vi.stubGlobal("fetch", fetchMock);

    render(<NotificationSettingsPage user={signedInUser} />);

    await screen.findByRole("button", { name: "Connect Telegram" });
    const categorySection = screen.getByRole("region", { name: "Alert categories" });
    const sweCheckbox = within(categorySection).getByRole("checkbox", {
      name: /Software Engineering/,
    });
    const deCheckbox = within(categorySection).getByRole("checkbox", { name: /Data Engineering/ });
    const mlCheckbox = within(categorySection).getByRole("checkbox", { name: /ML \/ AI/ });
    const saveButton = within(categorySection).getByRole("button", { name: "Save" });
    const cancelButton = within(categorySection).getByRole("button", { name: "Cancel" });

    expect(sweCheckbox).toBeChecked();
    expect(deCheckbox).not.toBeChecked();
    expect(saveButton).toBeDisabled();
    expect(cancelButton).toBeDisabled();

    // Toggling does not call API until Save is clicked
    fireEvent.click(deCheckbox);
    expect(deCheckbox).toBeChecked();
    expect(saveButton).toBeEnabled();
    expect(cancelButton).toBeEnabled();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Cancel reverts draft without calling API
    fireEvent.click(cancelButton);
    expect(deCheckbox).not.toBeChecked();
    expect(saveButton).toBeDisabled();
    expect(cancelButton).toBeDisabled();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Unchecking all blocks Save with guidance
    fireEvent.click(sweCheckbox);
    expect(saveButton).toBeDisabled();
    expect(within(categorySection).getByText(/Select at least 1 category/)).toBeVisible();

    // Select SWE + DE + ML/AI and Save
    fireEvent.click(sweCheckbox);
    fireEvent.click(deCheckbox);
    fireEvent.click(mlCheckbox);
    fireEvent.click(saveButton);

    expect(
      await within(categorySection).findByText(/Preferences saved · 3 categories · all sources/),
    ).toBeVisible();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1]?.[0]).toContain("/v1/me/notification-settings");
    expect(fetchMock.mock.calls[1]?.[1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({
        subscribed_categories: ["software_engineering", "data_engineering", "ml_ai"],
        subscribed_sources: null,
      }),
    });
    expect(saveButton).toBeDisabled();
    expect(cancelButton).toBeDisabled();
  });

  it("lets users choose All sources or one or more specific GitHub sources with Save and Cancel", async () => {
    supabaseMock.auth.getSession.mockResolvedValue({
      data: {
        session: { user: signedInUser, access_token: "token" },
      },
      error: null,
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: "not_connected",
          expires_at: null,
          subscribed_categories: ["software_engineering"],
          subscribed_sources: null,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          status: "not_connected",
          expires_at: null,
          subscribed_categories: ["software_engineering"],
          subscribed_sources: ["simplify", "simplify_ai"],
        }),
      });
    vi.stubGlobal("fetch", fetchMock);

    render(<NotificationSettingsPage user={signedInUser} />);

    await screen.findByRole("button", { name: "Connect Telegram" });
    const section = screen.getByRole("region", { name: "Alert categories" });
    const allRadio = within(section).getByRole("radio", { name: /All sources/ });
    const specificRadio = within(section).getByRole("radio", { name: /Specific GitHub sources/ });
    const saveButton = within(section).getByRole("button", { name: "Save" });
    const cancelButton = within(section).getByRole("button", { name: "Cancel" });

    expect(allRadio).toBeChecked();
    expect(specificRadio).not.toBeChecked();

    // Switch to specific GitHub sources: Save disabled until at least 1 is checked
    fireEvent.click(specificRadio);
    expect(saveButton).toBeDisabled();
    expect(cancelButton).toBeEnabled();
    expect(
      within(section).getByText(/Select at least 1 GitHub source \(or choose All sources\)/),
    ).toBeVisible();

    const simplifySwe = within(section).getByRole("checkbox", { name: /Simplify \(SWE\)/ });
    const simplifyAi = within(section).getByRole("checkbox", { name: /Simplify \(AI\/Data\/ML\)/ });
    fireEvent.click(simplifySwe);
    fireEvent.click(simplifyAi);
    expect(saveButton).toBeEnabled();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    fireEvent.click(saveButton);
    expect(
      await within(section).findByText(/Preferences saved · 1 category · 2 GitHub sources/),
    ).toBeVisible();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1]?.[1]).toMatchObject({
      method: "PATCH",
      body: JSON.stringify({
        subscribed_categories: ["software_engineering"],
        subscribed_sources: ["simplify", "simplify_ai"],
      }),
    });
  });
});
