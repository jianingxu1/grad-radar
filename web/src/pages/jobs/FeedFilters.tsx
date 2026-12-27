import { useEffect, useRef } from "react";
import type { JobCategory, JobFilters, SourceName } from "../../lib/api";
import { JOB_CATEGORIES } from "../../lib/categories";
import { sourceLabel } from "../../lib/format";
import { NO_SOURCES } from "./filterState";

const LISTED_WITHIN_OPTIONS = [
  { value: "", label: "Any time", shortLabel: "All" },
  { value: "24", label: "Past 24 hours", shortLabel: "24h" },
  { value: "48", label: "Past 48 hours", shortLabel: "48h" },
  { value: "168", label: "Past 7 days", shortLabel: "7d" },
  { value: "720", label: "Past 30 days", shortLabel: "30d" },
];

export function FeedFilters({
  filters,
  onChange,
  onToggleSource,
  onToggleCategory,
  onClearCategories,
  onUncheckAll,
  onCheckAll,
  sources,
}: {
  filters: JobFilters;
  onChange: (changes: Partial<JobFilters>) => void;
  onToggleSource: (source: SourceName) => void;
  onToggleCategory: (category: JobCategory) => void;
  onClearCategories: () => void;
  onUncheckAll: () => void;
  onCheckAll: () => void;
  sources: SourceName[];
}) {
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.key === "/" &&
        document.activeElement?.tagName !== "INPUT" &&
        document.activeElement?.tagName !== "TEXTAREA" &&
        document.activeElement?.tagName !== "SELECT"
      ) {
        event.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const selectedCount =
    filters.sources.length === 0
      ? sources.length
      : filters.sources.filter((source) => source !== NO_SOURCES).length;

  return (
    <section aria-label="Feed filters" className="mb-4">
      <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <label htmlFor="feed-search" className="sr-only">
            Search
          </label>
          <span
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500"
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.3-4.3" />
            </svg>
          </span>
          <input
            ref={searchRef}
            id="feed-search"
            value={filters.q}
            onChange={(event) => onChange({ q: event.target.value })}
            placeholder="Company or role"
            className="pl-9 pr-10"
          />
          <kbd
            aria-hidden="true"
            className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 rounded border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 font-mono text-[10px] text-zinc-500 sm:inline-block"
          >
            /
          </kbd>
        </div>

        <div
          aria-label="Listed within"
          role="group"
          className="inline-flex w-full overflow-x-auto rounded-lg border border-zinc-800 bg-[#111114] p-1 lg:w-auto"
        >
          {LISTED_WITHIN_OPTIONS.map((option) => {
            const selected = filters.listedWithinHours === option.value;
            return (
              <button
                key={option.value}
                type="button"
                aria-label={option.label}
                aria-pressed={selected}
                onClick={() => onChange({ listedWithinHours: option.value })}
                className={`flex-1 whitespace-nowrap rounded-md px-2.5 py-1 text-xs font-medium transition lg:flex-none ${
                  selected
                    ? "bg-zinc-800 text-zinc-50 shadow-sm hover:bg-zinc-800"
                    : "bg-transparent text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                }`}
              >
                {option.shortLabel}
              </button>
            );
          })}
        </div>

        <div aria-label="Source" role="group" className="w-full lg:w-auto">
          <details className="group relative w-full lg:w-52">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-[#111114] px-3 py-2 text-xs font-medium text-zinc-200 transition hover:border-zinc-700 marker:hidden sm:text-sm">
              <span className="truncate">
                {filters.sources.length === 0
                  ? `All sources (${sources.length})`
                  : `${selectedCount} of ${sources.length} sources`}
              </span>
              <span
                aria-hidden="true"
                className="text-zinc-500 transition-transform group-open:rotate-180"
              >
                ▾
              </span>
            </summary>
            <div className="absolute right-0 z-30 mt-1.5 max-h-80 w-[min(22rem,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-zinc-800 bg-[#111114] p-3.5 shadow-2xl shadow-black/60">
              <div className="mb-3 flex gap-2">
                <button
                  type="button"
                  className="button-secondary flex-1 py-1 text-xs"
                  onClick={onUncheckAll}
                >
                  Uncheck all
                </button>
                <button
                  type="button"
                  className="button-secondary flex-1 py-1 text-xs"
                  onClick={onCheckAll}
                >
                  Check all
                </button>
              </div>
              <SourceGroup
                title="GitHub sources"
                sources={sources.filter((source) => !source.includes(":"))}
                selected={filters.sources}
                onToggleSource={onToggleSource}
              />
              <SourceGroup
                title="Company job boards"
                sources={sources.filter((source) => source.includes(":"))}
                selected={filters.sources}
                onToggleSource={onToggleSource}
              />
            </div>
          </details>
        </div>
      </div>

      <div
        aria-label="Category"
        role="group"
        className="mt-2.5 flex flex-wrap items-center gap-1.5"
      >
        <button
          type="button"
          aria-pressed={filters.categories.length === 0}
          onClick={onClearCategories}
          className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
            filters.categories.length === 0
              ? "border-violet-500/60 bg-violet-500/15 text-violet-100 hover:bg-violet-500/20"
              : "border-zinc-800 bg-[#111114] text-zinc-400 hover:border-zinc-700 hover:bg-zinc-900 hover:text-zinc-200"
          }`}
        >
          All categories
        </button>
        {JOB_CATEGORIES.map((category) => {
          const selected = filters.categories.includes(category.value);
          return (
            <button
              key={category.value}
              type="button"
              aria-pressed={selected}
              onClick={() => onToggleCategory(category.value)}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                selected
                  ? "border-violet-500/60 bg-violet-500/15 text-violet-100 hover:bg-violet-500/20"
                  : "border-zinc-800 bg-[#111114] text-zinc-400 hover:border-zinc-700 hover:bg-zinc-900 hover:text-zinc-200"
              }`}
            >
              {category.label}
            </button>
          );
        })}
      </div>
    </section>
  );
}

function SourceGroup({
  title,
  sources,
  selected,
  onToggleSource,
}: {
  title: string;
  sources: SourceName[];
  selected: SourceName[];
  onToggleSource: (source: SourceName) => void;
}) {
  return (
    <fieldset className="mb-3 grid gap-1.5 border-0 p-0 last:mb-0">
      <legend className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
        {title}
      </legend>
      {sources.map((source) => (
        <label
          className="flex cursor-pointer items-center gap-2.5 rounded-md px-1.5 py-1 text-xs font-normal text-zinc-300 transition hover:bg-zinc-900 hover:text-zinc-100 sm:text-sm"
          key={source}
        >
          <input
            aria-label={sourceLabel(source)}
            checked={selected.length === 0 || selected.includes(source)}
            onChange={() => onToggleSource(source)}
            type="checkbox"
          />
          <span className="truncate">{sourceLabel(source)}</span>
        </label>
      ))}
    </fieldset>
  );
}
