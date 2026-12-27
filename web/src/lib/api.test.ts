import { describe, expect, it } from "vitest";

import { PAGE_SIZE, toSearchParams } from "./api";
import { NO_SOURCES, filtersFromSearch, filtersToSearch } from "../pages/jobs/filterState";

describe("job feed query state", () => {
  it("serializes API filters with repeated source parameters and an offset", () => {
    const params = toSearchParams({
      q: "platform",
      listedWithinHours: "168",
      sources: ["simplify", "speedyapply"],
      categories: ["data_engineering", "ml_ai"],
      sortBy: "company_name",
      sortDirection: "asc",
      page: 2,
    });

    expect(params.get("offset")).toBe(String(PAGE_SIZE));
    expect(params.getAll("sources")).toEqual(["simplify", "speedyapply"]);
    expect(params.getAll("categories")).toEqual(["data_engineering", "ml_ai"]);
    expect(params.get("sort_by")).toBe("company_name");
    expect(params.get("sort_direction")).toBe("asc");
  });

  it("hydrates shareable filters and omits the first page from the URL", () => {
    const filters = filtersFromSearch(
      "?q=platform&sources=simplify&sort_by=company_name&sort_direction=asc&page=3",
    );

    expect(filters).toMatchObject({
      q: "platform",
      sources: ["simplify"],
      sortBy: "company_name",
      sortDirection: "asc",
      page: 3,
    });
    expect(filtersToSearch({ ...filters, page: 1 })).not.toContain("page=");
  });

  it("ignores an invalid listing-hours value in a shared URL", () => {
    expect(filtersFromSearch("?listed_within_hours=two-days").listedWithinHours).toBe("");
  });

  it("keeps a company board source in a shareable feed URL", () => {
    const filters = filtersFromSearch("?sources=lever%3Apalantir");
    expect(filters.sources).toEqual(["lever:palantir"]);
    expect(filtersToSearch(filters)).toContain("sources=lever%3Apalantir");
  });

  it("keeps an explicit no-sources selection in the URL and API query", () => {
    const filters = filtersFromSearch(`?sources=${NO_SOURCES}`);
    expect(filters.sources).toEqual([NO_SOURCES]);
    expect(filtersToSearch(filters)).toContain(`sources=${NO_SOURCES}`);
    expect(toSearchParams(filters).getAll("sources")).toEqual([NO_SOURCES]);
  });

  it("hydrates valid categories and ignores unknown category params", () => {
    const filters = filtersFromSearch(
      "?categories=data_engineering&categories=invalid_cat&categories=ml_ai",
    );
    expect(filters.categories).toEqual(["data_engineering", "ml_ai"]);
    expect(filtersToSearch(filters)).toContain("categories=data_engineering&categories=ml_ai");
  });
});
