import type { RefObject } from "react";
import type { User } from "@supabase/supabase-js";
import type { JobPage } from "../../lib/api";
import { supabase } from "../../lib/supabase";

function formatSyncAge(sources: JobPage["source_freshness"] | undefined): string | null {
  if (!sources || sources.length === 0) return null;
  const timestamps = sources
    .map((item) =>
      item.last_successful_sync_at ? new Date(item.last_successful_sync_at).getTime() : 0,
    )
    .filter((value) => value > 0);
  if (timestamps.length === 0) return `${sources.length} sources`;
  const latest = Math.max(...timestamps);
  const minutes = Math.max(1, Math.floor((Date.now() - latest) / 60_000));
  if (minutes < 60) return `Synced ${minutes}m ago · ${sources.length} sources`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `Synced ${hours}h ago · ${sources.length} sources`;
  return `${sources.length} sources`;
}

export function FeedHeader({
  user,
  googleLoadError,
  googleButtonRef,
  onNavigate,
  onSignOut,
  sourceFreshness,
}: {
  user: User | null;
  googleLoadError: boolean;
  googleButtonRef: RefObject<HTMLDivElement | null>;
  onNavigate: (path: "/" | "/faq" | "/sources" | "/settings/notifications") => void;
  onSignOut: () => void;
  sourceFreshness?: JobPage["source_freshness"];
}) {
  const syncLabel = formatSyncAge(sourceFreshness);

  return (
    <header className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3 py-3.5">
      <div className="flex flex-wrap items-center gap-3">
        <button
          aria-label="Go to GradRadar home"
          className="flex cursor-pointer items-center gap-2.5 bg-transparent p-0 text-left text-zinc-50 shadow-none hover:bg-transparent"
          type="button"
          onClick={() => onNavigate("/")}
        >
          <img
            alt=""
            aria-hidden="true"
            className="size-7 rounded-md ring-1 ring-white/10"
            src="/gradradar-logo-512.png"
          />
          <span className="text-[15px] font-semibold tracking-tight text-zinc-50">GradRadar</span>
        </button>
        {syncLabel && (
          <span className="hidden items-center gap-1.5 rounded-md border border-zinc-800 bg-[#111114] px-2.5 py-1 text-[11px] font-medium tabular-nums text-zinc-400 sm:inline-flex">
            <span className="size-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
            {syncLabel}
          </span>
        )}
      </div>

      <div className="flex max-w-full flex-wrap items-center gap-2 sm:gap-2.5">
        <button
          className="button-ghost px-2.5 py-1.5 text-xs sm:text-[13px]"
          onClick={() => onNavigate("/sources")}
          type="button"
        >
          Sources
        </button>
        <button
          className="button-ghost px-2.5 py-1.5 text-xs sm:text-[13px]"
          onClick={() => onNavigate("/faq")}
          type="button"
        >
          FAQ
        </button>
        <button
          className="rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-semibold text-zinc-950 transition hover:bg-white sm:text-[13px]"
          onClick={() => onNavigate("/settings/notifications")}
          type="button"
        >
          {user ? "Notifications" : "Telegram Alerts"}
        </button>
        {user ? (
          <details className="relative">
            <summary
              className="cursor-pointer list-none rounded-md border border-zinc-800 bg-[#111114] px-2.5 py-1.5 text-xs text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100 sm:text-[13px]"
              aria-label="Account menu"
            >
              {user.email} <span className="ml-0.5 text-zinc-500">▾</span>
            </summary>
            <div className="absolute right-0 z-30 mt-2 grid min-w-44 gap-1 rounded-lg border border-zinc-800 bg-[#111114] p-1 shadow-xl shadow-black/50">
              <button
                className="w-full rounded-md bg-transparent px-3 py-1.5 text-left text-xs text-zinc-300 hover:bg-zinc-800 hover:text-white sm:text-sm"
                type="button"
                onClick={() => onSignOut()}
              >
                Sign out
              </button>
            </div>
          </details>
        ) : googleLoadError ? (
          <span className="text-xs text-red-400 sm:text-sm" role="alert">
            Google sign-in is unavailable. Refresh and try again.
          </span>
        ) : import.meta.env.VITE_GOOGLE_CLIENT_ID && supabase ? (
          <div
            aria-label="Sign in with Google"
            className="min-h-[40px]"
            ref={googleButtonRef}
            style={{ colorScheme: "light" }}
          />
        ) : (
          <span className="text-xs text-zinc-500">Google sign-in is not configured</span>
        )}
      </div>
    </header>
  );
}
