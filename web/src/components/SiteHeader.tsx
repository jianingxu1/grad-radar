import type { RefObject } from "react";
import type { User } from "@supabase/supabase-js";
import type { SourceFreshness } from "../lib/api";
import { supabase } from "../lib/supabase";

export type AppPath = "/" | "/faq" | "/sources" | "/settings/notifications";

function formatSyncAge(sources: SourceFreshness[] | undefined): string | null {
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

const PRIMARY_NAV_ITEMS: Array<{ path: "/" | "/sources" | "/faq"; label: string }> = [
  { path: "/", label: "Jobs" },
  { path: "/sources", label: "Sources" },
  { path: "/faq", label: "FAQ" },
];

export function SiteHeader({
  currentPath,
  user,
  googleLoadError,
  googleButtonRef,
  onNavigate,
  onSignOut,
  sourceFreshness,
}: {
  currentPath: AppPath;
  user: User | null;
  googleLoadError: boolean;
  googleButtonRef: RefObject<HTMLDivElement | null>;
  onNavigate: (path: AppPath) => void;
  onSignOut: () => void;
  sourceFreshness?: SourceFreshness[];
}) {
  const syncLabel = formatSyncAge(sourceFreshness);
  const isAlertsActive = currentPath === "/settings/notifications";

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800/80 bg-[#09090b]/90 backdrop-blur-md">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-5 gap-y-3 px-4 py-3.5 sm:px-6">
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
          <nav aria-label="Primary" className="flex flex-wrap items-center gap-2 sm:gap-2.5">
            <div className="inline-flex items-center gap-0.5 rounded-lg border border-zinc-800 bg-[#111114] p-1">
              {PRIMARY_NAV_ITEMS.map(({ path, label }) => {
                const isActive = currentPath === path;
                return (
                  <button
                    key={path}
                    aria-current={isActive ? "page" : undefined}
                    className={
                      isActive
                        ? "rounded-md border border-zinc-500 bg-zinc-800 px-2.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-zinc-800 sm:text-[13px]"
                        : "rounded-md border border-transparent bg-white/[0.03] px-2.5 py-1.5 text-xs font-medium text-zinc-400 hover:bg-[#1c1c21] hover:text-zinc-100 sm:text-[13px]"
                    }
                    onClick={() => onNavigate(path)}
                    type="button"
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            <button
              aria-current={isAlertsActive ? "page" : undefined}
              className={
                isAlertsActive
                  ? "inline-flex items-center gap-1.5 rounded-md border border-violet-400 bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white shadow-[0_0_14px_rgba(124,58,237,0.35)] transition hover:bg-violet-500 sm:text-[13px]"
                  : "inline-flex items-center gap-1.5 rounded-md border border-violet-400/45 bg-violet-500/15 px-3 py-1.5 text-xs font-semibold text-violet-200 transition hover:border-violet-400/70 hover:bg-violet-500/25 hover:text-white sm:text-[13px]"
              }
              onClick={() => onNavigate("/settings/notifications")}
              type="button"
            >
              <svg
                aria-hidden="true"
                className="size-3.5 shrink-0"
                fill="none"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2.1"
                viewBox="0 0 24 24"
              >
                <path d="M22 2 11 13" />
                <path d="m22 2-7 20-4-9-9-4Z" />
              </svg>
              {user ? "Notifications" : "Telegram Alerts"}
            </button>
          </nav>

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
      </div>
    </header>
  );
}
