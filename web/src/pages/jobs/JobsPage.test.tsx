import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/supabase", () => ({ supabase: {} }));

import { JobsPage } from "./JobsPage";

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
      categories: ["software_engineering", "ml_ai"],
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

function renderJobsPage() {
  return render(<JobsPage />);
}

describe("JobsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/");
  });

  it("renders jobs, freshness, and safe external links", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    expect(await screen.findByText("Platform Engineer, New Grad")).toBeVisible();
    const freshness = screen.getByLabelText("Source freshness");
    expect(within(freshness).getByText("Source freshness")).toHaveClass("uppercase");
    const githubToggle = within(freshness).getByText("GitHub sources (2)");
    const githubSection = githubToggle.closest("details");
    expect(githubSection).not.toHaveAttribute("open");
    fireEvent.click(githubToggle);
    expect(githubSection).toHaveAttribute("open");
    expect(githubToggle.closest("summary")).not.toHaveClass("uppercase");
    expect(freshness).toHaveTextContent(/Simplify \(SWE\): Sep 14, 2026/);
    expect(freshness).toHaveTextContent(/SpeedyApply \(SWE\): not checked yet/);
    for (const source of response.source_freshness) {
      const label = source.name === "simplify" ? "Simplify (SWE)" : "SpeedyApply (SWE)";
      expect(within(freshness).getByRole("link", { name: label })).toHaveAttribute(
        "href",
        source.url,
      );
    }
    fireEvent.click(githubToggle);
    expect(githubSection).not.toHaveAttribute("open");
    const applicationLink = screen.getByRole("link", { name: /Open application link for Figma/ });
    expect(applicationLink).toHaveAttribute("href", response.items[0].apply_url);
    expect(applicationLink).toHaveAttribute("target", "_blank");
    expect(applicationLink).toHaveAttribute("rel", "noreferrer");
  });

  it("links each source to its source URL while the role links to the application", async () => {
    const provenance = {
      ...response,
      items: [
        {
          ...response.items[0],
          sources: [
            {
              name: "simplify",
              url: "https://github.com/SimplifyJobs/New-Grad-Positions#-software-engineering-new-grad-roles",
              apply_url: "https://tracker.example/apply",
            },
            {
              name: "greenhouse:figma",
              url: "https://job-boards.greenhouse.io/figma",
              apply_url: "https://job-boards.greenhouse.io/figma/jobs/123",
            },
          ],
        },
      ],
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => provenance }));
    renderJobsPage();

    const listings = await screen.findByRole("region", { name: /Job listings/ });
    expect(within(listings).getByRole("link", { name: "Simplify (SWE)" })).toHaveAttribute(
      "href",
      "https://github.com/SimplifyJobs/New-Grad-Positions#-software-engineering-new-grad-roles",
    );
    expect(within(listings).getByRole("link", { name: "Figma (Greenhouse)" })).toHaveAttribute(
      "href",
      "https://job-boards.greenhouse.io/figma",
    );
  });

  it("renders a desktop table with all columns and a mobile card list", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    const listings = await screen.findByRole("region", { name: "Job listings" });
    expect(listings).toHaveClass("overflow-x-auto");
    expect(listings).toHaveAttribute("tabindex", "0");
    const table = within(listings).getByRole("table");
    for (const column of ["Company", "Role", "Location", "Listed", "Source"]) {
      expect(within(table).getByRole("columnheader", { name: new RegExp(column) })).not.toHaveClass(
        "hidden",
      );
    }
    const row = within(table).getByRole("row", { name: /Figma/ });
    expect(within(row).getAllByRole("cell")).toHaveLength(6);
    expect(row).toHaveTextContent("Boston, MA");
    expect(row).toHaveTextContent("Simplify (SWE)");
  });

  it("renders stacked job cards on mobile viewports", async () => {
    vi.stubGlobal("matchMedia", () => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    const cards = await screen.findByLabelText("Job listings cards");
    expect(cards).toHaveTextContent("Platform Engineer, New Grad");
    expect(cards).toHaveTextContent("Boston, MA");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("keeps the newest filter result when an older request resolves late", async () => {
    let resolveFirstResponse: ((value: typeof response) => void) | undefined;
    const firstResponse = new Promise<typeof response>((resolve) => {
      resolveFirstResponse = resolve;
    });
    const refreshedResponse = {
      ...response,
      items: [{ ...response.items[0], company_name: "Stripe" }],
    };
    const fetchMock = vi
      .fn()
      .mockReturnValueOnce(firstResponse.then((value) => ({ ok: true, json: async () => value })))
      .mockResolvedValueOnce({ ok: true, json: async () => refreshedResponse });
    vi.stubGlobal("fetch", fetchMock);
    renderJobsPage();

    fireEvent.change(screen.getByPlaceholderText("Company or role"), {
      target: { value: "stripe" },
    });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(await screen.findByText("Stripe")).toBeVisible();

    resolveFirstResponse?.(response);
    await waitFor(() => expect(screen.queryByText("Figma")).not.toBeInTheDocument());
  });

  it("renders source-supplied HTML in company names as plain text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          ...response,
          items: [
            {
              ...response.items[0],
              company_name: '<a href="https://example.com"><strong>SpaceX</strong></a>',
            },
          ],
        }),
      }),
    );
    renderJobsPage();

    expect(await screen.findByText("SpaceX")).toBeVisible();
    expect(screen.queryByText(/<strong>/)).not.toBeInTheDocument();
  });

  it("resets to the first page when a filter changes and advances within bounds", async () => {
    window.history.replaceState({}, "", "/?page=2");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await screen.findByLabelText("Page 2 of 2");
    expect(screen.queryByLabelText("Location")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Workplace")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "platform" } });
    await waitFor(() => expect(window.location.search).toContain("q=platform"));
    expect(window.location.search).not.toContain("page=");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(window.location.search).toContain("page=2"));
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("shows a grouped source checklist with all checked and can clear it", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await screen.findByText("Platform Engineer, New Grad");
    fireEvent.click(screen.getByText("All sources (2)"));
    const sourceFilters = screen.getByRole("group", { name: "Source" });
    expect(within(sourceFilters).getByText("GitHub sources")).toBeVisible();
    expect(within(sourceFilters).getByText("Company job boards")).toBeVisible();
    const simplifyCheckbox = within(sourceFilters).getByRole("checkbox", {
      name: "Simplify (SWE)",
    });
    const speedyCheckbox = within(sourceFilters).getByRole("checkbox", {
      name: "SpeedyApply (SWE)",
    });
    expect(simplifyCheckbox).toBeChecked();
    expect(speedyCheckbox).toBeChecked();

    fireEvent.click(simplifyCheckbox);
    await waitFor(() => expect(window.location.search).toContain("sources=speedyapply"));
    expect(simplifyCheckbox).not.toBeChecked();
    fireEvent.click(within(sourceFilters).getByRole("button", { name: "Uncheck all" }));
    expect(within(sourceFilters).getByRole("button", { name: "Uncheck all" })).toHaveClass(
      "button-secondary",
    );
    expect(within(sourceFilters).getByRole("button", { name: "Check all" })).toHaveClass(
      "button-secondary",
    );
    expect(simplifyCheckbox).not.toBeChecked();
    expect(speedyCheckbox).not.toBeChecked();
    expect(window.location.search).toContain("sources=__none__");
    fireEvent.click(within(sourceFilters).getByRole("button", { name: "Check all" }));
    expect(simplifyCheckbox).toBeChecked();
    expect(speedyCheckbox).toBeChecked();
    expect(window.location.search).not.toContain("sources=");
  });

  it("selects a date range from the segmented quick-filter pills", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await screen.findByText("Platform Engineer, New Grad");
    const dateFilter = screen.getByRole("group", { name: "Listed within" });
    const past24Button = within(dateFilter).getByRole("button", { name: "Past 24 hours" });
    expect(past24Button).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(past24Button);
    expect(past24Button).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(window.location.search).toContain("listed_within_hours=24"));

    fireEvent.click(within(dateFilter).getByRole("button", { name: "Any time" }));
    expect(window.location.search).not.toContain("listed_within_hours");
  });

  it("shows company board sources in feed filters", async () => {
    const boardResponse = {
      ...response,
      source_freshness: [
        ...response.source_freshness,
        {
          name: "lever:palantir",
          url: "https://jobs.lever.co/palantir",
          last_successful_sync_at: null,
        },
      ],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => boardResponse }),
    );
    renderJobsPage();

    await screen.findByText("All sources (3)");
    const freshness = screen.getByLabelText("Source freshness");
    const companyToggle = within(freshness).getByText("Company job boards (1)");
    const companySection = companyToggle.closest("details");
    expect(companySection).not.toHaveAttribute("open");
    fireEvent.click(companyToggle);
    expect(companySection).toHaveAttribute("open");
    expect(within(freshness).getByRole("link", { name: "Palantir (Lever)" })).toHaveAttribute(
      "href",
      "https://jobs.lever.co/palantir",
    );
    fireEvent.click(screen.getByText("All sources (3)"));
    const sourceFilters = screen.getByRole("group", { name: "Source" });
    fireEvent.click(within(sourceFilters).getByRole("button", { name: "Uncheck all" }));
    const checkbox = within(sourceFilters).getByRole("checkbox", { name: "Palantir (Lever)" });
    fireEvent.click(checkbox);
    expect(window.location.search).toContain("sources=lever%3Apalantir");
    expect(checkbox).toBeChecked();
  });

  it("shows a compact paginator", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    expect(await screen.findByText("Showing 1–25 of 26")).toBeVisible();
    expect(screen.getByRole("button", { name: "1" })).toHaveAttribute("aria-current", "page");
  });

  it("returns an out-of-range shared page to the last available page", async () => {
    window.history.replaceState({}, "", "/?page=99");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await waitFor(() =>
      expect(window.location.search).toBe("?sort_by=listed_at&sort_direction=desc&page=2"),
    );
  });

  it("updates URL-backed sorting from the Company and Listed headers", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await screen.findByText("Platform Engineer, New Grad");
    fireEvent.click(screen.getByRole("button", { name: "Company" }));
    await waitFor(() => expect(window.location.search).toContain("sort_by=company_name"));
    expect(window.location.search).toContain("sort_direction=asc");
    fireEvent.click(screen.getByRole("button", { name: "Listed" }));
    await waitFor(() => expect(window.location.search).toContain("sort_by=listed_at"));
    expect(window.location.search).toContain("sort_direction=desc");
  });

  it("shows a retryable API error and clears empty filters", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ ...response, items: [], total: 0 }),
      });
    vi.stubGlobal("fetch", fetchMock);
    renderJobsPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("could not be loaded");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No jobs match these filters.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("filters by multiple categories and renders category badges on jobs", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => response }));
    renderJobsPage();

    await screen.findByText("Platform Engineer, New Grad");
    const listings = screen.getByRole("region", { name: "Job listings" });
    expect(within(listings).getByText("Software Engineering")).toBeVisible();
    expect(within(listings).getByText("ML / AI")).toBeVisible();

    const categoryGroup = screen.getByRole("group", { name: "Category" });
    const allButton = within(categoryGroup).getByRole("button", { name: "All categories" });
    const deButton = within(categoryGroup).getByRole("button", { name: "Data Engineering" });
    const mlButton = within(categoryGroup).getByRole("button", { name: "ML / AI" });

    expect(allButton).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(deButton);
    await waitFor(() => expect(window.location.search).toContain("categories=data_engineering"));
    expect(deButton).toHaveAttribute("aria-pressed", "true");
    expect(allButton).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(mlButton);
    await waitFor(() =>
      expect(window.location.search).toContain("categories=data_engineering&categories=ml_ai"),
    );

    fireEvent.click(allButton);
    await waitFor(() => expect(window.location.search).not.toContain("categories="));
    expect(allButton).toHaveAttribute("aria-pressed", "true");
  });
});
