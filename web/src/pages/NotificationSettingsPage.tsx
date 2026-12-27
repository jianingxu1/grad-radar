import { useEffect, useState } from "react";
import type { User } from "@supabase/supabase-js";
import {
  createTelegramLink,
  disconnectTelegram,
  fetchNotificationSettings,
  type NotificationSettings,
} from "../lib/api";
import { GoogleIcon } from "../components/SiteHeader";
import { formatDate } from "../lib/format";
import { supabase } from "../lib/supabase";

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

  const load = async (): Promise<NotificationSettings | null> => {
    try {
      const next = await fetchNotificationSettings();
      setSettings(next);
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
    void Promise.resolve().then(load);
  }, [user]);

  useEffect(() => {
    if (!user || settings?.status !== "pending") return;
    const timer = window.setInterval(() => void load(), 2500);
    return () => window.clearInterval(timer);
  }, [settings?.status, user]);

  async function connect(): Promise<void> {
    setBusy(true);
    try {
      const link = await createTelegramLink();
      window.open(link.deep_link, "_blank", "noopener,noreferrer");
      await load();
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
      await load();
    } catch (reason: unknown) {
      setError(
        reason instanceof Error ? reason.message : "Telegram could not be disconnected right now.",
      );
    } finally {
      setBusy(false);
    }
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
                  void load();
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
          posting, so you can apply early.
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
