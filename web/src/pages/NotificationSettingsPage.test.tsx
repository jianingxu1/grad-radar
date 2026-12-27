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
});
