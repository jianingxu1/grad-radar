import { useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import type { SourceFreshness } from "../lib/api";
import {
  fetchGitHubStars,
  formatStarCount,
  GITHUB_REPO_URL,
  GITHUB_STARS_THRESHOLD,
} from "../lib/github";
import { supabase } from "../lib/supabase";

export type AppPath = "/" | "/faq" | "/sources" | "/settings/notifications";

export function GoogleIcon({ className = "size-3.5 shrink-0" }: { className?: string }) {
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 24 24">
      <path
        d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.5h6.5c-.3 1.5-1.1 2.8-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.8z"
        fill="#4285F4"
      />
      <path
        d="M12 24c3.2 0 6-1.1 8-3l-3.9-3c-1.1.7-2.5 1.2-4.1 1.2-3.2 0-5.8-2.1-6.8-5H1.2v3.1C3.2 21.3 7.3 24 12 24z"
        fill="#34A853"
      />
      <path
        d="M5.2 14.2c-.2-.7-.4-1.5-.4-2.2s.1-1.5.4-2.2V6.7H1.2C.4 8.3 0 10.1 0 12s.4 3.7 1.2 5.3l4-3.1z"
        fill="#FBBC05"
      />
      <path
        d="M12 4.8c1.8 0 3.3.6 4.6 1.8l3.4-3.4C17.9 1.2 15.2 0 12 0 7.3 0 3.2 2.7 1.2 6.7l4 3.1c1-2.9 3.6-5 6.8-5z"
        fill="#EA4335"
      />
    </svg>
  );
}

function GitHubIcon({ className = "size-4 shrink-0" }: { className?: string }) {
  return (
    <svg aria-hidden="true" className={className} fill="currentColor" viewBox="0 0 24 24">
      <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12z" />
    </svg>
  );
}

function StarIcon({ className = "size-3 shrink-0" }: { className?: string }) {
  return (
    <svg aria-hidden="true" className={className} fill="currentColor" viewBox="0 0 24 24">
      <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z" />
    </svg>
  );
}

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
  signingIn,
  onNavigate,
  onSignIn,
  onSignOut,
  sourceFreshness,
}: {
  currentPath: AppPath;
  user: User | null;
  signingIn: boolean;
  onNavigate: (path: AppPath) => void;
  onSignIn: () => void;
  onSignOut: () => void;
  sourceFreshness?: SourceFreshness[];
}) {
  const syncLabel = formatSyncAge(sourceFreshness);
  const isAlertsActive = currentPath === "/settings/notifications";
  const [githubStars, setGithubStars] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void fetchGitHubStars(controller.signal).then((count) => {
      if (!controller.signal.aborted && count !== null) {
        setGithubStars(count);
      }
    });
    return () => controller.abort();
  }, []);

  const showStars = githubStars !== null && githubStars >= GITHUB_STARS_THRESHOLD;

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800/80 bg-[#09090b]/90 backdrop-blur-md">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-2.5 gap-y-3 px-4 py-3.5 sm:px-6">
        <div className="order-1 flex flex-wrap items-center gap-3">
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

        <div className="order-3 flex w-full max-w-full flex-wrap items-center gap-2 sm:gap-2.5 lg:order-2 lg:ml-auto lg:w-auto">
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
              <div className="absolute inset-x-0 z-30 mt-1.5 overflow-hidden rounded-md border border-zinc-800 bg-[#111114] shadow-xl shadow-black/50">
                <button
                  className="w-full rounded-none bg-transparent px-2.5 py-1.5 text-left text-xs font-normal text-zinc-300 hover:bg-zinc-800 hover:text-white sm:text-[13px]"
                  type="button"
                  onClick={() => onSignOut()}
                >
                  Sign out
                </button>
              </div>
            </details>
          ) : supabase ? (
            <button
              aria-label="Sign in with Google"
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-700 bg-[#18181b] px-3 py-1.5 text-xs font-medium text-zinc-100 transition hover:border-zinc-600 hover:bg-zinc-800 hover:text-white sm:text-[13px]"
              disabled={signingIn}
              onClick={onSignIn}
              type="button"
            >
              <GoogleIcon />
              {signingIn ? "Signing in…" : "Sign in"}
            </button>
          ) : (
            <span className="text-xs text-zinc-400">Google sign-in is not configured</span>
          )}
        </div>

        <a
          aria-label={
            showStars
              ? `View GradRadar on GitHub (${githubStars} stars)`
              : "View GradRadar on GitHub"
          }
          className={
            showStars
              ? "group order-2 inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md border border-zinc-800 bg-[#111114] px-2.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-700 hover:bg-zinc-800/80 hover:text-white sm:text-[13px] lg:order-3"
              : "order-2 inline-flex size-8 shrink-0 items-center justify-center rounded-md border border-zinc-800 bg-[#111114] text-zinc-400 transition hover:border-zinc-700 hover:bg-zinc-800/80 hover:text-zinc-100 lg:order-3"
          }
          href={GITHUB_REPO_URL}
          rel="noopener noreferrer"
          target="_blank"
          title={
            showStars
              ? `Star GradRadar on GitHub (${githubStars} stars)`
              : "View GradRadar on GitHub"
          }
        >
          <GitHubIcon />
          {showStars && (
            <span className="inline-flex items-center gap-1 border-l border-zinc-800 pl-1.5 tabular-nums text-zinc-400 transition group-hover:border-zinc-700 group-hover:text-zinc-100">
              <StarIcon className="size-3 shrink-0 transition group-hover:text-amber-400" />
              {formatStarCount(githubStars)}
            </span>
          )}
        </a>
      </div>
    </header>
  );
}
