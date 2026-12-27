alter table public.user_notification_preferences
  add column if not exists subscribed_sources text[] default null
    check (subscribed_sources is null or cardinality(subscribed_sources) >= 1);
