export type JobCategory =
  | "software_engineering"
  | "data_engineering"
  | "ml_ai"
  | "data_science"
  | "data_analytics"
  | "other";

export type JobCategoryMeta = {
  value: JobCategory;
  label: string;
  hint: string;
  badgeClass: string;
};

export const JOB_CATEGORIES: readonly JobCategoryMeta[] = [
  {
    value: "software_engineering",
    label: "Software Engineering",
    hint: "SWE, Backend, Frontend, Full-Stack, Cloud, Embedded",
    badgeClass: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  },
  {
    value: "data_engineering",
    label: "Data Engineering",
    hint: "Data Engineer, Analytics Engineer, Data Platform",
    badgeClass: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  },
  {
    value: "ml_ai",
    label: "ML / AI",
    hint: "ML Engineer, AI Engineer, Applied AI, Research Scientist",
    badgeClass: "border-pink-500/30 bg-pink-500/10 text-pink-300",
  },
  {
    value: "data_science",
    label: "Data Science",
    hint: "Data Scientist, Decision Scientist, Quant Researcher",
    badgeClass: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  },
  {
    value: "data_analytics",
    label: "Data Analytics",
    hint: "Data Analyst, BI Analyst, Product / Business Analyst",
    badgeClass: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  },
  {
    value: "other",
    label: "Other",
    hint: "Uncategorized, QA, support, consulting",
    badgeClass: "border-zinc-700 bg-zinc-800/70 text-zinc-400",
  },
] as const;

const CATEGORY_BY_VALUE = new Map<string, JobCategoryMeta>(
  JOB_CATEGORIES.map((category) => [category.value, category]),
);

export function isJobCategory(value: string): value is JobCategory {
  return CATEGORY_BY_VALUE.has(value);
}

export function categoryLabel(category: string): string {
  return CATEGORY_BY_VALUE.get(category)?.label ?? category;
}

export function categoryBadgeClass(category: string): string {
  return (
    CATEGORY_BY_VALUE.get(category)?.badgeClass ??
    "border-zinc-700 bg-zinc-800/70 text-zinc-400"
  );
}
