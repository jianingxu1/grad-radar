import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const supabaseMock = vi.hoisted(() => {
  const authStateListeners: Array<(event: string, session: unknown) => void> = [];
  return {
    auth: {
      getSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
      onAuthStateChange: vi.fn((callback: (event: string, session: unknown) => void) => {
        authStateListeners.push(callback);
        return { data: { subscription: { unsubscribe: vi.fn() } } };
      }),
      refreshSession: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
      signInWithOAuth: vi.fn().mockResolvedValue({
        data: { provider: "google", url: "https://accounts.google.com" },
        error: null,
      }),
      signOut: vi.fn().mockResolvedValue({ error: null }),
    },
    authStateListeners,
  };
});

vi.mock("./lib/supabase", () => ({ supabase: supabaseMock }));
vi.mock("./lib/github", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./lib/github")>();
  return { ...actual, fetchGitHubStars: vi.fn().mockResolvedValue(null) };
});

import { App } from "./App";

const response = {
  items: [
    {
      id: "1",
      company_name: "Figma",
      title: "Platform Engineer, New Grad",
      apply_url: "https://jobs.example.com/figma",
      location: "Boston, MA",
      listed_at: "2026-09-14T10:00:00Z",
      first_seen_at: "2026-09-14T11:00:00Z",
      sources: [
        {
          name: "simplify",
          url: "https://github.com/SimplifyJobs/New-Grad-Positions#-software-engineering-new-grad-roles",
        },
      ],
    },
  ],
  offset: 0,
  limit: 25,
  total: 26,
  source_freshness: [
    {
      name: "simplify",
      url: "https://github.com/SimplifyJobs/New-Grad-Positions#-software-engineering-new-grad-roles",
      last_successful_sync_at: "2026-09-14T11:00:00Z",
    },
    {
      name: "speedyapply",
      url: "https://github.com/speedyapply/2027-SWE-College-Jobs/blob/main/NEW_GRAD_USA.md",
      last_successful_sync_at: null,
    },
  ],
};

describe("App", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    supabaseMock.auth.getSession.mockResolvedValue({ data: { session: null }, error: null });
    supabaseMock.auth.refreshSession.mockResolvedValue({ data: { session: null }, error: null });
    supabaseMock.authStateListeners.length = 0;
    window.history.replaceState({}, "", "/");
  });

  it("shows the FAQ at its own URL without loading the job feed", () => {
    window.history.replaceState({}, "", "/faq");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    expect(screen.getByRole("heading", { level: 1, name: "How GradRadar works" })).toBeVisible();
    expect(screen.getByText(/The feed is updated every 15 minutes\./i)).toBeVisible();
    expect(
      screen.getByText(/specific company job boards listed on the Sources page/i),
    ).toBeVisible();
    expect(
      screen.getByText(/How do I set up Telegram notifications to get the latest postings\?/i),
    ).toBeVisible();
    expect(
      screen.getByText(
        /Log in first, then open the Notifications tab\. Follow the instructions there\./i,
      ),
    ).toBeVisible();
    const primaryNav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(primaryNav).getByRole("button", { name: "FAQ" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(primaryNav).getByRole("button", { name: "FAQ" })).toHaveClass("border-zinc-500");
    expect(within(primaryNav).getByRole("button", { name: "Jobs" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(within(primaryNav).getByRole("button", { name: "Sources" })).toBeVisible();
    expect(within(primaryNav).getByRole("button", { name: "Telegram Alerts" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(screen.getByRole("contentinfo")).toHaveTextContent("© GradRadar");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("preserves feed filters and sync badge when navigating across pages", async () => {
    window.history.replaceState({}, "", "/?q=platform&page=2");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    render(<App />);

    await screen.findByText("Platform Engineer, New Grad");
    expect(screen.getByRole("button", { name: "Jobs" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText(/2 sources/i)).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "FAQ" }));
    expect(screen.getByRole("button", { name: "FAQ" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText(/2 sources/i)).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Jobs" }));

    expect(window.location.pathname).toBe("/");
    expect(new URLSearchParams(window.location.search).get("q")).toBe("platform");
    expect(new URLSearchParams(window.location.search).get("page")).toBe("2");
    expect(screen.getByLabelText("Search")).toHaveValue("platform");
    expect(screen.getByRole("button", { name: "Jobs" })).toHaveAttribute("aria-current", "page");
  });

  it("renders the native Google sign-in button and starts OAuth redirect on click", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    render(<App />);

    await screen.findByText("Platform Engineer, New Grad");
    const signInButton = screen.getByRole("button", { name: "Sign in with Google" });
    expect(signInButton).toBeVisible();

    fireEvent.click(signInButton);
    await waitFor(() =>
      expect(supabaseMock.auth.signInWithOAuth).toHaveBeenCalledWith({
        provider: "google",
        options: { redirectTo: window.location.href },
      }),
    );
  });

  it("keeps the Google sign-in button available across FAQ and jobs navigation", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    render(<App />);

    await screen.findByText("Platform Engineer, New Grad");
    expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "FAQ" }));
    expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Jobs" }));
    expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeVisible();
  });

  it("shows the signed-in account without the Google button", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    render(<App />);

    const session = { user: { id: "user-1", email: "user@example.com" } };
    await waitFor(() => expect(supabaseMock.authStateListeners).toHaveLength(1));
    supabaseMock.authStateListeners[0]?.("SIGNED_IN", session);

    const accountMenu = await screen.findByLabelText("Account menu");
    expect(accountMenu).toHaveTextContent("user@example.com");
    expect(accountMenu).not.toHaveClass("button-secondary");
    const notificationsButton = screen.getByRole("button", { name: "Notifications" });
    expect(notificationsButton).toBeVisible();
    fireEvent.click(accountMenu);
    const signOutButton = screen.getByRole("button", { name: "Sign out" });
    expect(signOutButton).toBeVisible();
    expect(signOutButton).toHaveClass("bg-transparent", "text-zinc-300");
    fireEvent.click(notificationsButton);
    expect(await screen.findByRole("heading", { level: 1, name: "Notifications" })).toBeVisible();
    expect(notificationsButton).toHaveAttribute("aria-current", "page");
    expect(notificationsButton).toHaveClass("bg-violet-600");
    expect(window.location.pathname).toBe("/settings/notifications");
    expect(screen.queryByLabelText("Sign in with Google")).not.toBeInTheDocument();
  });

  it("clears notification settings when the signed-in account changes", async () => {
    window.history.replaceState({}, "", "/settings/notifications");
    let session = { user: { id: "user-1", email: "first@example.com" }, access_token: "first" };
    supabaseMock.auth.getSession.mockImplementation(async () => ({
      data: { session },
      error: null,
    }));
    let resolveSecond: ((value: { ok: boolean; json: () => Promise<unknown> }) => void) | undefined;
    const secondResponse = new Promise<{ ok: boolean; json: () => Promise<unknown> }>((resolve) => {
      resolveSecond = resolve;
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: "connected", expires_at: null }),
      })
      .mockReturnValueOnce(secondResponse);
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    expect(await screen.findByRole("button", { name: "Stop notifications" })).toBeVisible();
    session = { user: { id: "user-2", email: "second@example.com" }, access_token: "second" };
    act(() => supabaseMock.authStateListeners[0]?.("SIGNED_IN", session));

    expect(screen.queryByRole("button", { name: "Stop notifications" })).not.toBeInTheDocument();
    expect(screen.getByText("Loading notification settings…")).toBeVisible();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await act(async () => {
      resolveSecond?.({
        ok: true,
        json: async () => ({ status: "not_connected", expires_at: null }),
      });
    });
    expect(await screen.findByRole("button", { name: "Connect Telegram" })).toBeVisible();
  });

  it("ignores a previous account's late notification settings response", async () => {
    window.history.replaceState({}, "", "/settings/notifications");
    let session = { user: { id: "user-1", email: "first@example.com" }, access_token: "first" };
    supabaseMock.auth.getSession.mockImplementation(async () => ({
      data: { session },
      error: null,
    }));
    let resolveFirst: ((value: { ok: boolean; json: () => Promise<unknown> }) => void) | undefined;
    const firstResponse = new Promise<{ ok: boolean; json: () => Promise<unknown> }>((resolve) => {
      resolveFirst = resolve;
    });
    const fetchMock = vi
      .fn()
      .mockReturnValueOnce(firstResponse)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: "not_connected", expires_at: null }),
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    session = { user: { id: "user-2", email: "second@example.com" }, access_token: "second" };
    act(() => supabaseMock.authStateListeners[0]?.("SIGNED_IN", session));
    expect(await screen.findByRole("button", { name: "Connect Telegram" })).toBeVisible();

    await act(async () => {
      resolveFirst?.({
        ok: true,
        json: async () => ({ status: "connected", expires_at: null }),
      });
    });
    expect(screen.getByRole("button", { name: "Connect Telegram" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Stop notifications" })).not.toBeInTheDocument();
  });

  it("clears an auth error after a successful sign-out", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    supabaseMock.auth.signOut.mockResolvedValueOnce({ error: new Error("sign-out failed") });
    render(<App />);

    await waitFor(() => expect(supabaseMock.authStateListeners).toHaveLength(1));
    supabaseMock.authStateListeners[0]?.("SIGNED_IN", {
      user: { id: "user-1", email: "user@example.com" },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("sign-out failed");

    supabaseMock.auth.signOut.mockResolvedValueOnce({ error: null });
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  });

  it("shows an error alert when Google OAuth sign-in fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    supabaseMock.auth.signInWithOAuth.mockResolvedValueOnce({
      data: { provider: "google", url: null },
      error: new Error("OAuth provider error"),
    });
    render(<App />);

    await screen.findByText("Platform Engineer, New Grad");
    fireEvent.click(screen.getByRole("button", { name: "Sign in with Google" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("OAuth provider error");
    expect(screen.getByRole("button", { name: "Sign in with Google" })).not.toBeDisabled();
  });
});
