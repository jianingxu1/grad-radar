import { useEffect, useState } from "react";
import { Pagination } from "../../components/Pagination";
import {
  fetchJobs,
  PAGE_SIZE,
  type JobCategory,
  type JobFilters,
  type JobPage,
  type SourceFreshness,
  type SourceName,
} from "../../lib/api";
import { FeedFilters } from "./FeedFilters";
import { JobFeed } from "./JobFeed";
import { NO_SOURCES, defaultFilters, filtersFromSearch, filtersToSearch } from "./filterState";

function updateUrl(filters: JobFilters, replace = false): void {
  const url = `${window.location.pathname}${filtersToSearch(filters)}`;
  window.history[replace ? "replaceState" : "pushState"]({}, "", url);
}

export function JobsPage({
  onSourceFreshnessChange,
}: {
  onSourceFreshnessChange?: (sources: SourceFreshness[]) => void;
}) {
  const [filters, setFilters] = useState<JobFilters>(() =>
    filtersFromSearch(window.location.search),
  );
  const [page, setPage] = useState<JobPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void fetchJobs(filters, controller.signal)
      .then((nextPage) => {
        if (controller.signal.aborted) return;
        const lastPage = Math.max(1, Math.ceil(nextPage.total / PAGE_SIZE));
        if (filters.page > lastPage) {
          const next = { ...filters, page: lastPage };
          setFilters(next);
          updateUrl(next, true);
          return;
        }
        setPage(nextPage);
        onSourceFreshnessChange?.(nextPage.source_freshness);
      })
      .catch((reason: unknown) => {
        if ((reason as Error).name !== "AbortError") setError((reason as Error).message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [filters, retry, onSourceFreshnessChange]);

  useEffect(() => {
    const onPopState = () => {
      setLoading(true);
      setError(null);
      setFilters(filtersFromSearch(window.location.search));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function changeFilters(changes: Partial<JobFilters>): void {
    const next = { ...filters, ...changes, page: 1 };
    setLoading(true);
    setError(null);
    setFilters(next);
    updateUrl(next, true);
  }

  function toggleSource(source: SourceName): void {
    const available = page?.source_freshness.map((item) => item.name) ?? [];
    const selected = filters.sources.length === 0 ? available : filters.sources;
    const next = selected.includes(source)
      ? selected.filter((value) => value !== source)
      : [...selected.filter((value) => value !== NO_SOURCES), source];
    changeFilters({
      sources: next.length === 0 ? [NO_SOURCES] : next.length === available.length ? [] : next,
    });
  }

  function toggleCategory(category: JobCategory): void {
    const next = filters.categories.includes(category)
      ? filters.categories.filter((value) => value !== category)
      : [...filters.categories, category];
    changeFilters({ categories: next });
  }

  function changePage(nextPage: number): void {
    const next = { ...filters, page: nextPage };
    setLoading(true);
    setError(null);
    setFilters(next);
    updateUrl(next);
  }

  function changeSort(sortBy: JobFilters["sortBy"]): void {
    const sortDirection =
      filters.sortBy === sortBy
        ? filters.sortDirection === "desc"
          ? "asc"
          : "desc"
        : sortBy === "company_name"
          ? "asc"
          : "desc";
    changeFilters({ sortBy, sortDirection });
  }

  return (
    <>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-50 sm:text-2xl">
            U.S. New-Grad Tech Radar
          </h1>
          <p className="mt-1 text-xs text-zinc-400 sm:text-sm">
            Deduplicated entry-level software, data, and AI/ML roles from community trackers and
            direct company boards.
          </p>
        </div>
        {page && (
          <div className="flex items-center gap-5">
            <div className="text-left lg:text-right">
              <div className="text-base font-semibold tabular-nums text-zinc-100">{page.total}</div>
              <div className="text-[11px] text-zinc-500">Matching roles</div>
            </div>
            <div className="h-7 w-px bg-zinc-800" aria-hidden="true" />
            <div className="text-left lg:text-right">
              <div className="text-base font-semibold tabular-nums text-zinc-100">
                {page.source_freshness.length}
              </div>
              <div className="text-[11px] text-zinc-500">Sources</div>
            </div>
          </div>
        )}
      </div>

      <FeedFilters
        filters={filters}
        onChange={changeFilters}
        onToggleSource={toggleSource}
        onToggleCategory={toggleCategory}
        onClearCategories={() => changeFilters({ categories: [] })}
        onUncheckAll={() => changeFilters({ sources: [NO_SOURCES] })}
        onCheckAll={() => changeFilters({ sources: [] })}
        sources={page?.source_freshness.map((source) => source.name) ?? []}
      />

      <JobFeed
        page={page}
        loading={loading}
        error={error}
        filters={filters}
        onRetry={() => {
          setLoading(true);
          setError(null);
          setRetry((value) => value + 1);
        }}
        onClearFilters={() => changeFilters(defaultFilters)}
        onSort={changeSort}
      />

      {page && page.total > 0 && (
        <Pagination filters={filters} page={page} onChangePage={changePage} />
      )}
    </>
  );
}
