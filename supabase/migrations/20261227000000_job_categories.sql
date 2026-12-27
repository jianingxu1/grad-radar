alter table public.job_postings
  add column if not exists categories text[] not null default '{other}';

create index if not exists idx_job_postings_categories
  on public.job_postings using gin (categories);
