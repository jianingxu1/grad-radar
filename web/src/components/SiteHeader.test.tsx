import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SiteHeader } from "./SiteHeader";
import { formatStarCount, GITHUB_REPO_URL } from "../lib/github";

vi.mock("../lib/supabase", () => ({ supabase: null }));

function renderHeader() {
  return render(
    <SiteHeader
      currentPath="/"
      user={null}
      signingIn={false}
      onNavigate={vi.fn()}
      onSignIn={vi.fn()}
      onSignOut={vi.fn()}
    />,
  );
}

describe("SiteHeader GitHub link", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    window.sessionStorage.clear();
  });

  it("links to the repository without a star count when stars are below 50", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ stargazers_count: 49 }),
      }),
    );

    renderHeader();

    const link = screen.getByRole("link", { name: "View GradRadar on GitHub" });
    expect(link).toHaveAttribute("href", GITHUB_REPO_URL);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");

    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("49")).not.toBeInTheDocument();
  });

  it("shows the star count when stars are equal to 50", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ stargazers_count: 50 }),
      }),
    );

    renderHeader();

    const link = await screen.findByRole("link", {
      name: "View GradRadar on GitHub (50 stars)",
    });
    expect(link).toHaveTextContent("50");
  });

  it("formats star counts above 1,000 and caches them in sessionStorage", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ stargazers_count: 1250 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const { unmount } = renderHeader();

    const link = await screen.findByRole("link", {
      name: "View GradRadar on GitHub (1250 stars)",
    });
    expect(link).toHaveTextContent("1.3k");
    expect(fetchMock).toHaveBeenCalledTimes(1);

    unmount();
    renderHeader();

    expect(
      await screen.findByRole("link", {
        name: "View GradRadar on GitHub (1250 stars)",
      }),
    ).toHaveTextContent("1.3k");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("falls back cleanly to icon-only when the GitHub API fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("rate limited")));

    renderHeader();

    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    const link = screen.getByRole("link", { name: "View GradRadar on GitHub" });
    expect(link).toBeVisible();
    expect(link).toHaveTextContent("");
  });
});

describe("formatStarCount", () => {
  it("formats small, thousand, and ten-thousand counts", () => {
    expect(formatStarCount(50)).toBe("50");
    expect(formatStarCount(999)).toBe("999");
    expect(formatStarCount(1000)).toBe("1k");
    expect(formatStarCount(1450)).toBe("1.5k");
    expect(formatStarCount(12_400)).toBe("12k");
  });
});
