import { useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import {
  GITHUB_NOTIFICATION_SOURCES,
  createTelegramLink,
  disconnectTelegram,
  fetchNotificationSettings,
  updateNotificationSettings,
  type GitHubSourceName,
  type JobCategory,
  type NotificationSettings,
} from "../lib/api";
import { JOB_CATEGORIES } from "../lib/categories";
import { GoogleIcon } from "../components/SiteHeader";
import { formatDate } from "../lib/format";
import { supabase } from "../lib/supabase";

const DEFAULT_SUBSCRIBED_CATEGORIES: JobCategory[] = ["software_engineering"];

function sameStringSet<T extends string>(a: T[], b: T[]): boolean {
  if (a.length !== b.length) return false;
  const setB = new Set(b);
  return a.every((item) => setB.has(item));
}

function sameSources(a: GitHubSourceName[] | null, b: GitHubSourceName[] | null): boolean {
  if (a === null && b === null) return true;
  if (a === null || b === null) return false;
  return sameStringSet(a, b);
}

export function NotificationSettingsPage({
  user,
  signingIn = false,
  onSignIn,
}: {
  user: User | null;
  signingIn?: boolean;
  onSignIn?: () => void;
}) {
  const [settings, setSettings] = useState<NotificationSettings | null>(null);
  const [settingsLoaded, setSettingsLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [draftCategories, setDraftCategories] = useState<JobCategory[]>(
    DEFAULT_SUBSCRIBED_CATEGORIES,
  );
  const [draftSources, setDraftSources] = useState<GitHubSourceName[] | null>(null);
  const [savingPreferences, setSavingPreferences] = useState(false);
  const [preferencesError, setPreferencesError] = useState<string | null>(null);
  const [preferencesSavedNotice, setPreferencesSavedNotice] = useState(false);

  const savedCategories = settings?.subscribed_categories ?? DEFAULT_SUBSCRIBED_CATEGORIES;
  const savedSources = settings?.subscribed_sources ?? null;
  const isDirty =
    !sameStringSet(draftCategories, savedCategories) || !sameSources(draftSources, savedSources);
  const hasInvalidCategories = draftCategories.length === 0;
  const hasInvalidSources = draftSources !== null && draftSources.length === 0;
  const canSave = isDirty && !hasInvalidCategories && !hasInvalidSources && !savingPreferences;

  const load = async (preserveDraft = false): Promise<NotificationSettings | null> => {
    try {
      const next = await fetchNotificationSettings();
      setSettings(next);
      if (!preserveDraft) {
        setDraftCategories(next.subscribed_categories ?? DEFAULT_SUBSCRIBED_CATEGORIES);
        setDraftSources(next.subscribed_sources ?? null);
      }
      setError(null);
      return next;
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Notification settings could not be loaded.",
      );
      return null;
    } finally {
      setSettingsLoaded(true);
    }
  };

  useEffect(() => {
    if (!user) return;
    void Promise.resolve().then(() => load(false));
  }, [user]);

  useEffect(() => {
    if (!user || settings?.status !== "pending") return;
    const timer = window.setInterval(() => void load(true), 2500);
    return () => window.clearInterval(timer);
  }, [settings?.status, user]);

  async function connect(): Promise<void> {
    setBusy(true);
    try {
      const link = await createTelegramLink();
      window.open(link.deep_link, "_blank", "noopener,noreferrer");
      await load(true);
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Telegram could not be connected right now.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function stop(): Promise<void> {
    setBusy(true);
    try {
      await disconnectTelegram();
      await load(true);
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Telegram could not be disconnected right now.",
      );
    } finally {
      setBusy(false);
    }
  }

  function toggleDraftCategory(category: JobCategory): void {
    setPreferencesError(null);
    setPreferencesSavedNotice(false);
    setDraftCategories((current) =>
      current.includes(category)
        ? current.filter((item) => item !== category)
        : [...current, category],
    );
  }

  function selectAllSources(): void {
    setPreferencesError(null);
    setPreferencesSavedNotice(false);
    setDraftSources(null);
  }

  function selectSpecificSources(): void {
    setPreferencesError(null);
    setPreferencesSavedNotice(false);
    setDraftSources((current) => current ?? []);
  }

  function toggleDraftSource(source: GitHubSourceName): void {
    setPreferencesError(null);
    setPreferencesSavedNotice(false);
    setDraftSources((current) => {
      const list = current ?? [];
      return list.includes(source) ? list.filter((item) => item !== source) : [...list, source];
    });
  }

  function cancelPreferences(): void {
    setDraftCategories(savedCategories);
    setDraftSources(savedSources);
    setPreferencesError(null);
    setPreferencesSavedNotice(false);
  }

  async function savePreferences(): Promise<void> {
    if (hasInvalidCategories || hasInvalidSources) return;
    setSavingPreferences(true);
    setPreferencesError(null);
    try {
      const updated = await updateNotificationSettings(draftCategories, draftSources);
      setSettings(updated);
      setDraftCategories(updated.subscribed_categories ?? draftCategories);
      setDraftSources(updated.subscribed_sources ?? null);
      setPreferencesSavedNotice(true);
    } catch (reason: unknown) {
      setPreferencesError(
        reason instanceof Error ? reason.message : "Notification preferences could not be saved.",
      );
    } finally {
      setSavingPreferences(false);
    }
  }

  function formatSummary(
    categories: JobCategory[],
    sources: GitHubSourceName[] | null,
  ): string {
    const catPart = `${categories.length} ${categories.length === 1 ? "category" : "categories"}`;
    const srcPart =
      sources === null
        ? "all sources"
        : `${sources.length} GitHub ${sources.length === 1 ? "source" : "sources"}`;
    return `${catPart} · ${srcPart}`;
  }

  return (
    <div className="mx-auto max-w-2xl py-2">
      <section aria-labelledby="notifications-heading">
        <h1
          className="text-2xl font-semibold tracking-tight text-zinc-50"
          id="notifications-heading"
        >
          Notifications
        </h1>
        <p className="mt-2 text-sm text-zinc-400">
          Manage Telegram alerts for newly discovered GradRadar jobs.
        </p>
      </section>

      {!user ? (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-zinc-800 bg-[#111114] p-6">
          <div>
            <p className="text-sm font-medium text-zinc-100">
              Don’t miss new jobs. Sign in for Telegram alerts.
            </p>
            <p className="mt-1.5 text-xs text-zinc-400">
              Connect your Google account to link the GradRadar Telegram bot.
            </p>
          </div>
          {supabase && onSignIn && (
            <button
              className="inline-flex items-center gap-2 rounded-md bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white sm:text-[13px]"
              disabled={signingIn}
              onClick={onSignIn}
              type="button"
            >
              <GoogleIcon />
              {signingIn ? "Signing in…" : "Sign in with Google"}
            </button>
          )}
        </div>
      ) : (
        <>
          <section
            className="mt-6 rounded-xl border border-zinc-800 bg-[#111114] p-6"
            aria-live="polite"
          >
            {error && (
              <p
                className="mb-4 rounded-lg border border-red-500/30 bg-red-950/30 px-3.5 py-2.5 text-sm text-red-300"
                role="alert"
              >
                {error}
              </p>
            )}
            {!settings && !settingsLoaded ? (
              <p className="text-xs text-zinc-400">Loading notification settings…</p>
            ) : !settings ? (
              <button
                onClick={() => {
                  setSettingsLoaded(false);
                  void load(false);
                }}
                type="button"
              >
                Try again
              </button>
            ) : (
              <NotificationState
                settings={settings}
                busy={busy}
                onConnect={() => void connect()}
                onStop={() => void stop()}
              />
            )}
          </section>

          {settings && (
            <section
              className="mt-6 rounded-xl border border-zinc-800 bg-[#111114] p-6"
              aria-labelledby="alert-categories-heading"
            >
              <h2 className="text-base font-semibold text-zinc-100" id="alert-categories-heading">
                Alert categories
              </h2>
              <p className="mt-1 text-xs leading-relaxed text-zinc-400 sm:text-sm">
                Choose which job types trigger Telegram alerts. You can configure this before
                connecting Telegram.
              </p>

              {preferencesError && (
                <p
                  className="mt-4 rounded-lg border border-red-500/30 bg-red-950/30 px-3.5 py-2.5 text-sm text-red-300"
                  role="alert"
                >
                  {preferencesError}
                </p>
              )}

              <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
                {JOB_CATEGORIES.map((category) => {
                  const checked = draftCategories.includes(category.value);
                  return (
                    <label
                      key={category.value}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 transition ${
                        checked
                          ? "border-violet-500/50 bg-violet-500/10"
                          : "border-zinc-800 bg-zinc-900/40 hover:border-zinc-700"
                      }`}
                    >
                      <input
                        type="checkbox"
                        className="mt-0.5 shrink-0"
                        checked={checked}
                        disabled={savingPreferences}
                        onChange={() => toggleDraftCategory(category.value)}
                      />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium text-zinc-100">
                          {category.label}
                        </span>
                        <span className="mt-0.5 block text-[11px] leading-snug text-zinc-400">
                          {category.hint}
                        </span>
                      </span>
                    </label>
                  );
                })}
              </div>

              <div className="mt-6 border-t border-zinc-800 pt-5">
                <h3 className="text-base font-semibold text-zinc-100" id="alert-sources-heading">
                  Alert sources
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-zinc-400 sm:text-sm">
                  Receive alerts from all sources (including company job boards) or pick specific
                  GitHub repositories.
                </p>

                <div
                  className="mt-3.5 grid gap-2.5 sm:grid-cols-2"
                  role="radiogroup"
                  aria-labelledby="alert-sources-heading"
                >
                  <label
                    className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 transition ${
                      draftSources === null
                        ? "border-violet-500/50 bg-violet-500/10"
                        : "border-zinc-800 bg-zinc-900/40 hover:border-zinc-700"
                    }`}
                  >
                    <input
                      type="radio"
                      name="alert-source-mode"
                      className="mt-0.5 size-4 shrink-0 accent-violet-400"
                      checked={draftSources === null}
                      disabled={savingPreferences}
                      onChange={selectAllSources}
                    />
                    <span className="min-w-0">
                      <span className="block text-sm font-medium text-zinc-100">All sources</span>
                      <span className="mt-0.5 block text-[11px] leading-snug text-zinc-400">
                        All GitHub trackers and company job boards
                      </span>
                    </span>
                  </label>

                  <label
                    className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 transition ${
                      draftSources !== null
                        ? "border-violet-500/50 bg-violet-500/10"
                        : "border-zinc-800 bg-zinc-900/40 hover:border-zinc-700"
                    }`}
                  >
                    <input
                      type="radio"
                      name="alert-source-mode"
                      className="mt-0.5 size-4 shrink-0 accent-violet-400"
                      checked={draftSources !== null}
                      disabled={savingPreferences}
                      onChange={selectSpecificSources}
                    />
                    <span className="min-w-0">
                      <span className="block text-sm font-medium text-zinc-100">
                        Specific GitHub sources
                      </span>
                      <span className="mt-0.5 block text-[11px] leading-snug text-zinc-400">
                        Pick one or more GitHub repositories below
                      </span>
                    </span>
                  </label>
                </div>

                {draftSources !== null && (
                  <div className="ml-3 mt-3 grid gap-2 border-l-2 border-violet-500/30 pl-3.5 sm:ml-4 sm:grid-cols-2 sm:pl-4">
                    {GITHUB_NOTIFICATION_SOURCES.map((source) => {
                      const checked = draftSources.includes(source.value);
                      return (
                        <label
                          key={source.value}
                          className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-3 transition ${
                            checked
                              ? "border-violet-500/50 bg-violet-500/10"
                              : "border-zinc-800 bg-zinc-900/40 hover:border-zinc-700"
                          }`}
                        >
                          <input
                            type="checkbox"
                            className="mt-0.5 shrink-0"
                            checked={checked}
                            disabled={savingPreferences}
                            onChange={() => toggleDraftSource(source.value)}
                          />
                          <span className="min-w-0">
                            <span className="block text-sm font-medium text-zinc-100">
                              {source.label}
                            </span>
                            <span className="mt-0.5 block text-[11px] leading-snug text-zinc-400">
                              {source.hint}
                            </span>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-zinc-800 pt-4">
                <p
                  className={`text-xs ${
                    hasInvalidCategories || hasInvalidSources
                      ? "font-medium text-red-300"
                      : isDirty
                        ? "font-medium text-amber-300"
                        : preferencesSavedNotice
                          ? "font-medium text-emerald-400"
                          : "text-zinc-400"
                  }`}
                >
                  {hasInvalidCategories
                    ? "Select at least 1 category (or use Stop notifications)."
                    : hasInvalidSources
                      ? "Select at least 1 GitHub source (or choose All sources)."
                      : isDirty
                        ? `Unsaved changes · ${formatSummary(draftCategories, draftSources)}`
                        : preferencesSavedNotice
                          ? `Preferences saved · ${formatSummary(savedCategories, savedSources)}`
                          : `Saved · ${formatSummary(savedCategories, savedSources)}`}
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    className="button-secondary"
                    disabled={!isDirty || savingPreferences}
                    onClick={cancelPreferences}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={!canSave}
                    onClick={() => void savePreferences()}
                  >
                    {savingPreferences ? "Saving…" : "Save"}
                  </button>
                </div>
              </div>
            </section>
          )}

          <section
            className="mt-6 rounded-xl border border-zinc-800/80 bg-[#111114]/50 p-6"
            aria-labelledby="telegram-setup-heading"
          >
            <h3 className="text-base font-semibold text-zinc-100" id="telegram-setup-heading">
              How to set up Telegram alerts
            </h3>
            <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-zinc-300">
              <li>Install Telegram on your phone or computer and sign in.</li>
              <li>Click the Telegram button above to open the GradRadar bot in Telegram.</li>
              <li>Press Start in the bot chat to finish connecting.</li>
              <li>Once you receive “Telegram alerts connected.” in the chat, you are done!</li>
            </ol>
            <p className="mt-4 text-xs leading-relaxed text-zinc-400">
              New job postings will be sent to that chat. Turn on Telegram notifications on your
              phone or computer so you don’t miss them.
            </p>
          </section>
        </>
      )}
    </div>
  );
}

function NotificationState({
  settings,
  busy,
  onConnect,
  onStop,
}: {
  settings: NotificationSettings;
  busy: boolean;
  onConnect: () => void;
  onStop: () => void;
}) {
  if (settings.status === "connected") {
    return (
      <>
        <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-400">
          <span className="size-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
          Connected
        </div>
        <p className="text-sm leading-relaxed text-zinc-300">
          Telegram alerts are on. You’ll receive a message whenever GradRadar detects a new job
          posting matching your alert categories and sources, so you can apply early.
        </p>
        <button
          className="mt-4 bg-red-600 text-white hover:bg-red-700"
          disabled={busy}
          onClick={onStop}
          type="button"
        >
          Stop notifications
        </button>
      </>
    );
  }
  if (settings.status === "pending") {
    return (
      <>
        <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-300">
          <span className="size-1.5 rounded-full bg-amber-400" aria-hidden="true" />
          Pending confirmation
        </div>
        <p className="text-sm leading-relaxed text-zinc-300">
          Open Telegram and press Start to finish connecting. This link expires{" "}
          {settings.expires_at ? formatDate(settings.expires_at) : "soon"}.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <button disabled={busy} onClick={onConnect} type="button">
            Open Telegram
          </button>
          <button className="button-secondary" disabled={busy} onClick={onConnect} type="button">
            Create a new link
          </button>
        </div>
      </>
    );
  }
  if (settings.status === "disabled") {
    return (
      <>
        <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-zinc-800 px-2.5 py-0.5 text-[11px] font-medium text-zinc-400">
          Disconnected
        </div>
        <p className="text-sm leading-relaxed text-zinc-300">
          Telegram alerts are off or the bot can no longer message this chat.
        </p>
        <button className="mt-4" disabled={busy} onClick={onConnect} type="button">
          Reconnect Telegram
        </button>
      </>
    );
  }
  return (
    <>
      <div className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-zinc-800 px-2.5 py-0.5 text-[11px] font-medium text-zinc-400">
        Not connected
      </div>
      <p className="text-sm leading-relaxed text-zinc-300">
        Connect Telegram to get alerts for jobs GradRadar discovers after you confirm the
        connection.
      </p>
      <button className="mt-4" disabled={busy} onClick={onConnect} type="button">
        Connect Telegram
      </button>
    </>
  );
}
