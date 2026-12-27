create table if not exists public.user_notification_preferences (
  user_id uuid primary key references auth.users (id) on delete cascade,
  subscribed_categories text[] not null default '{software_engineering}'
    check (cardinality(subscribed_categories) >= 1),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

insert into public.user_notification_preferences (user_id, subscribed_categories)
select user_id, '{software_engineering}'::text[]
from public.telegram_connections
on conflict (user_id) do nothing;

alter table public.user_notification_preferences enable row level security;
revoke all on public.user_notification_preferences from anon, authenticated;
