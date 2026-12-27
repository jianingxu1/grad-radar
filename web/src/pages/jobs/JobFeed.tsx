import { useEffect, useState } from "react";
import type { JobCategory, JobFilters, JobPage } from "../../lib/api";
import { categoryBadgeClass, categoryLabel } from "../../lib/categories";
import { formatDate, sourceLabel } from "../../lib/format";

function useIsMobile(): boolean {
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(max-width: 767px)").matches
      : false,
  );

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const media = window.matchMedia("(max-width: 767px)");
    const onChange = (event: MediaQueryListEvent) => setIsMobile(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  return isMobile;
}

function formatAge(value: string | null): { text: string; isFresh: boolean; isRecent: boolean } {
  if (!value) return { text: "—", isFresh: false, isRecent: false };
  const diffMs = Date.now() - new Date(value).getTime();
  const hours = Math.floor(diffMs / 3_600_000);
  if (hours < 1) return { text: "today", isFresh: true, isRecent: true };
  if (hours < 24) return { text: "today", isFresh: true, isRecent: true };
  const days = Math.floor(diffMs / 86_400_000);
  return { text: `${days}d ago`, isFresh: false, isRecent: days <= 2 };
}

function displayText(value: string): string {
  const element = document.createElement("div");
  element.innerHTML = value;
  return element.textContent?.trim() || value;
}

export function JobFeed({
  page,
  loading,
  error,
  filters,
  onRetry,
  onClearFilters,
  onSort,
}: {
  page: JobPage | null;
  loading: boolean;
  error: string | null;
  filters: JobFilters;
  onRetry: () => void;
  onClearFilters: () => void;
  onSort: (sortBy: JobFilters["sortBy"]) => void;
}) {
  const isMobile = useIsMobile();
  const showInitialSkeleton = loading && page === null;

  return (
    <>
      {page && <Freshness sources={page.source_freshness} />}
      <section aria-live="polite" aria-busy={loading}>
        <div className="mb-2.5 flex items-center justify-between gap-4 text-xs text-zinc-500">
          <p className="tabular-nums">{page ? `${page.total} matching jobs` : "Loading jobs…"}</p>
          {loading && page && <span className="text-violet-300">Refreshing…</span>}
        </div>

        {error && (
          <div
            className="mb-4 rounded-xl border border-red-500/30 bg-red-950/30 p-4 text-sm text-red-200"
            role="alert"
          >
            <p>{error}</p>
            <button className="mt-3" onClick={onRetry} type="button">
              Try again
            </button>
          </div>
        )}

        {showInitialSkeleton && <Skeletons />}

        {!loading && !error && page?.items.length === 0 && (
          <div className="rounded-xl border border-dashed border-zinc-800 bg-[#111114] p-10 text-center">
            <h2 className="text-base font-semibold text-zinc-100">No jobs match these filters.</h2>
            <p className="mt-1 text-xs text-zinc-500">
              Try broadening your search, date range, or enabled sources.
            </p>
            <button className="mt-4" onClick={() => onClearFilters()} type="button">
              Clear filters
            </button>
          </div>
        )}

        {page?.items.length ? (
          isMobile ? (
            <div className="grid gap-2.5" aria-label="Job listings cards">
              {page.items.map((job) => (
                <JobCard job={job} key={job.id} />
              ))}
            </div>
          ) : (
            <div
              aria-label="Job listings"
              className="overflow-x-auto rounded-xl border border-zinc-800 bg-[#111114] focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-400"
              role="region"
              tabIndex={0}
            >
              <table className="w-full table-fixed border-collapse text-left text-[13px]">
                <thead className="border-b border-zinc-800 bg-[#141418] text-[11px] font-medium text-zinc-500">
                  <tr>
                    <SortableHeader
                      className="w-[18%]"
                      currentSort={filters.sortBy}
                      direction={filters.sortDirection}
                      label="Company"
                      onClick={() => onSort("company_name")}
                      sortKey="company_name"
                    />
                    <th className="w-[29%] px-3.5 py-2.5 font-medium">Role</th>
                    <th className="w-[17%] px-3.5 py-2.5 font-medium">Location</th>
                    <SortableHeader
                      className="w-[10%]"
                      currentSort={filters.sortBy}
                      direction={filters.sortDirection}
                      label="Listed"
                      onClick={() => onSort("listed_at")}
                      sortKey="listed_at"
                    />
                    <th className="w-[15%] px-3.5 py-2.5 font-medium">Source</th>
                    <th className="w-[11%] px-3.5 py-2.5 text-right font-medium">
                      <span className="sr-only">Apply</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {page.items.map((job) => (
                    <JobRow job={job} key={job.id} />
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}
      </section>
    </>
  );
}

function SortableHeader({
  className,
  currentSort,
  direction,
  label,
  onClick,
  sortKey,
}: {
  className: string;
  currentSort: JobFilters["sortBy"];
  direction: JobFilters["sortDirection"];
  label: string;
  onClick: () => void;
  sortKey: JobFilters["sortBy"];
}) {
  const isActive = currentSort === sortKey;
  return (
    <th
      aria-sort={isActive ? (direction === "asc" ? "ascending" : "descending") : "none"}
      className={`${className} px-3.5 py-2.5 font-medium`}
    >
      <button
        className="bg-transparent p-0 text-[11px] font-medium text-zinc-400 hover:bg-transparent hover:text-zinc-100"
        onClick={onClick}
        type="button"
      >
        {label}
        {isActive && (
          <span className="ml-1 text-[10px] text-violet-300">
            {direction === "asc" ? "↑" : "↓"}
          </span>
        )}
      </button>
    </th>
  );
}

function Freshness({ sources }: { sources: JobPage["source_freshness"] }) {
  const githubSources = sources.filter((source) => !source.name.includes(":"));
  const companySources = sources.filter((source) => source.name.includes(":"));

  return (
    <aside
      className="mb-4 rounded-lg border border-zinc-800/80 bg-[#111114]/70 px-3.5 py-2.5 text-xs text-zinc-400"
      aria-label="Source freshness"
    >
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <span className="order-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
          Source freshness
        </span>
        <FreshnessGroup title="GitHub sources" sources={githubSources} />
        <FreshnessGroup title="Company job boards" sources={companySources} />
      </div>
    </aside>
  );
}

function FreshnessGroup({
  title,
  sources,
}: {
  title: string;
  sources: JobPage["source_freshness"];
}) {
  if (sources.length === 0) return null;

  return (
    <details className="group order-1 open:order-2 open:basis-full">
      <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 text-xs font-medium text-zinc-300 transition hover:text-white marker:hidden">
        <span>
          {title} ({sources.length})
        </span>
        <span
          aria-hidden="true"
          className="text-[10px] text-zinc-500 transition-transform group-open:rotate-180"
        >
          ▾
        </span>
      </summary>
      <div className="mt-2 border-t border-zinc-800/80 pt-2">
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-zinc-400">
          {sources.map((source) => (
            <li key={source.name}>
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer"
                className="text-zinc-300 underline decoration-zinc-700 underline-offset-2 hover:text-violet-300"
              >
                {sourceLabel(source.name)}
              </a>
              <span className="text-zinc-500">
                {": "}
                {source.last_successful_sync_at
                  ? formatDate(source.last_successful_sync_at)
                  : "not checked yet"}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}

function CategoryBadges({ categories }: { categories?: JobCategory[] }) {
  if (!categories || categories.length === 0) return null;
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {categories.map((category) => (
        <span
          key={category}
          className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium ${categoryBadgeClass(category)}`}
        >
          {categoryLabel(category)}
        </span>
      ))}
    </div>
  );
}

function SourceBadges({ sources }: { sources: JobPage["items"][number]["sources"] }) {
  return (
    <div className="flex flex-wrap gap-1">
      {sources.map((source) => {
        const isBoard = source.name.includes(":");
        return (
          <a
            key={source.name}
            href={source.url}
            target="_blank"
            rel="noreferrer"
            className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] no-underline transition ${
              isBoard
                ? "border-zinc-700 bg-zinc-800/80 text-zinc-200 hover:border-violet-400/50 hover:text-white"
                : "border-zinc-800 bg-zinc-900/80 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
            }`}
          >
            {sourceLabel(source.name)}
          </a>
        );
      })}
    </div>
  );
}

function JobRow({ job }: { job: JobPage["items"][number] }) {
  const companyName = displayText(job.company_name);
  const age = formatAge(job.listed_at);

  return (
    <tr className="group transition-colors hover:bg-[#19191f]">
      <td className="break-words px-3.5 py-3 font-medium text-zinc-100" title={companyName}>
        {companyName}
      </td>
      <td className="break-words px-3.5 py-3">
        <a
          href={job.apply_url}
          target="_blank"
          rel="noreferrer"
          className="font-medium text-zinc-100 no-underline transition hover:text-violet-300"
          aria-label={`Open application link for ${companyName}`}
          title={job.title}
        >
          {job.title}
        </a>
        <CategoryBadges categories={job.categories} />
      </td>
      <td className="break-words px-3.5 py-3 text-xs text-zinc-400" title={job.location}>
        {job.location}
      </td>
      <td className="px-3.5 py-3" title={formatDate(job.listed_at)}>
        <span
          className={`text-xs tabular-nums whitespace-nowrap ${
            age.isFresh
              ? "rounded bg-violet-500/15 px-1.5 py-0.5 font-medium text-violet-300"
              : age.isRecent
                ? "text-zinc-300"
                : "text-zinc-500"
          }`}
        >
          {age.text}
        </span>
      </td>
      <td
        className="px-3.5 py-3"
        title={job.sources.map((source) => sourceLabel(source.name)).join(", ")}
      >
        <SourceBadges sources={job.sources} />
      </td>
      <td className="px-3.5 py-3 text-right">
        <a
          href={job.apply_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center whitespace-nowrap rounded-md border border-zinc-800 bg-zinc-900/70 px-2.5 py-1 text-xs font-medium text-zinc-300 no-underline transition hover:border-zinc-600 hover:bg-zinc-800 hover:text-white"
        >
          Apply ↗
        </a>
      </td>
    </tr>
  );
}

function JobCard({ job }: { job: JobPage["items"][number] }) {
  const companyName = displayText(job.company_name);
  const age = formatAge(job.listed_at);

  return (
    <article className="rounded-xl border border-zinc-800 bg-[#111114] p-3.5">
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 truncate text-xs font-semibold text-zinc-300">{companyName}</span>
        <span
          className={`shrink-0 text-[11px] tabular-nums ${
            age.isFresh
              ? "rounded bg-violet-500/15 px-1.5 py-0.5 font-medium text-violet-300"
              : "text-zinc-500"
          }`}
          title={formatDate(job.listed_at)}
        >
          {age.text}
        </span>
      </div>
      <a
        href={job.apply_url}
        target="_blank"
        rel="noreferrer"
        className="mt-2 block text-sm font-medium leading-snug text-zinc-100 no-underline hover:text-violet-300"
      >
        {job.title}
      </a>
      <CategoryBadges categories={job.categories} />
      <p className="mt-1 text-xs text-zinc-400">{job.location}</p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800/70 pt-2.5">
        <SourceBadges sources={job.sources} />
        <a
          href={job.apply_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 no-underline hover:bg-zinc-800 hover:text-white"
        >
          Apply ↗
        </a>
      </div>
    </article>
  );
}

function Skeletons() {
  return (
    <div className="grid gap-0 overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
      {[1, 2, 3, 4, 5].map((number) => (
        <div
          className="h-12 animate-pulse border-b border-zinc-800/60 bg-zinc-900/40 last:border-b-0"
          key={number}
        />
      ))}
    </div>
  );
}
