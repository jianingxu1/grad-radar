import { useEffect, useState, type RefObject } from "react";
import type { User } from "@supabase/supabase-js";
import { Pagination } from "../../components/Pagination";
import {
  fetchJobs,
  PAGE_SIZE,
  type JobFilters,
  type JobPage,
  type SourceName,
} from "../../lib/api";
import { FeedFilters } from "./FeedFilters";
import { FeedHeader } from "./FeedHeader";
import { JobFeed } from "./JobFeed";
import { NO_SOURCES, defaultFilters, filtersFromSearch, filtersToSearch } from "./filterState";

function updateUrl(filters: JobFilters, replace = false): void {
  const url = `${window.location.pathname}${filtersToSearch(filters)}`;
  window.history[replace ? "replaceState" : "pushState"]({}, "", url);
}

export function JobsPage({
  user,
  authError,
  googleLoadError,
  googleButtonRef,
  onNavigate,
  onSignOut,
}: {
  user: User | null;
  authError: string | null;
  googleLoadError: boolean;
  googleButtonRef: RefObject<HTMLDivElement | null>;
  onNavigate: (path: "/" | "/faq" | "/sources" | "/settings/notifications") => void;
  onSignOut: () => void;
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
      })
      .catch((reason: unknown) => {
        if ((reason as Error).name !== "AbortError") setError((reason as Error).message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [filters, retry]);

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
    <main className="flex min-h-screen flex-col bg-[#09090b] text-zinc-100">
      <div className="sticky top-0 z-30 border-b border-zinc-800/80 bg-[#09090b]/90 backdrop-blur-md">
        <div className="mx-auto w-full max-w-6xl px-4 sm:px-6">
          <FeedHeader
            user={user}
            googleLoadError={googleLoadError}
            googleButtonRef={googleButtonRef}
            onNavigate={onNavigate}
            onSignOut={onSignOut}
            sourceFreshness={page?.source_freshness}
          />
        </div>
      </div>

      <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-zinc-50 sm:text-2xl">
              U.S. New-Grad SWE Radar
            </h1>
            <p className="mt-1 text-xs text-zinc-400 sm:text-sm">
              Deduplicated entry-level software engineering roles from community trackers and direct
              company boards.
            </p>
          </div>
          {page && (
            <div className="flex items-center gap-5">
              <div className="text-left lg:text-right">
                <div className="text-base font-semibold tabular-nums text-zinc-100">
                  {page.total}
                </div>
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

        {authError && (
          <p
            className="mb-4 rounded-lg border border-red-500/30 bg-red-950/30 px-3.5 py-2.5 text-sm text-red-300"
            role="alert"
          >
            {authError}
          </p>
        )}

        <FeedFilters
          filters={filters}
          onChange={changeFilters}
          onToggleSource={toggleSource}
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
      </div>

      <footer className="border-t border-zinc-800/80 px-4 py-5 sm:px-6">
        <div className="mx-auto flex max-w-6xl items-center justify-between text-xs text-zinc-500">
          <span>© GradRadar</span>
          <span className="text-[11px] text-zinc-600">Updated every 15m</span>
        </div>
      </footer>
    </main>
  );
}
