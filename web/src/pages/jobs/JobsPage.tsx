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
    <main className="flex min-h-screen flex-col bg-white text-slate-950">
      <div className="border-b border-slate-200">
        <div className="mx-auto w-full max-w-[1800px] px-5 pt-5 sm:px-8">
          <FeedHeader
            user={user}
            googleLoadError={googleLoadError}
            googleButtonRef={googleButtonRef}
            onNavigate={onNavigate}
            onSignOut={onSignOut}
          />
        </div>
      </div>
      <div className="mx-auto w-full max-w-[1800px] flex-1 px-5 py-5 sm:px-8">
        {authError && (
          <p className="mb-3 text-sm text-red-700" role="alert">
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
      <footer className="border-t border-slate-200 px-5 py-5 sm:px-8">
        <div className="mx-auto max-w-[1800px] text-sm font-medium tracking-tight text-slate-400">
          © GradRadar
        </div>
      </footer>
    </main>
  );
}
