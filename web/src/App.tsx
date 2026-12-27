import { useCallback, useEffect, useRef, useState } from "react";
import type { User } from "@supabase/supabase-js";
import { SiteHeader, type AppPath } from "./components/SiteHeader";
import type { SourceFreshness } from "./lib/api";
import { supabase } from "./lib/supabase";
import { FaqPage } from "./pages/FaqPage";
import { NotificationSettingsPage } from "./pages/NotificationSettingsPage";
import { SourcesPage } from "./pages/SourcesPage";
import { JobsPage } from "./pages/jobs/JobsPage";

function toAppPath(pathname: string): AppPath {
  if (pathname === "/faq" || pathname === "/sources" || pathname === "/settings/notifications") {
    return pathname;
  }
  return "/";
}

export function App() {
  const [path, setPath] = useState<AppPath>(() => toAppPath(window.location.pathname));
  const [user, setUser] = useState<User | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [signingIn, setSigningIn] = useState(false);
  const [sourceFreshness, setSourceFreshness] = useState<SourceFreshness[] | undefined>(undefined);
  const jobsSearchRef = useRef(window.location.pathname === "/" ? window.location.search : "");

  useEffect(() => {
    if (!supabase) return;

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) {
        setAuthError(null);
        setSigningIn(false);
      }
      setUser(session?.user ?? null);
    });
    void supabase.auth
      .getSession()
      .then(({ data, error: sessionError }) => {
        if (sessionError) {
          setAuthError(sessionError.message);
          return;
        }
        setUser(data.session?.user ?? null);
      })
      .catch((reason: unknown) => {
        setAuthError(reason instanceof Error ? reason.message : "Could not restore auth session");
      });
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    const onPopState = () => {
      setPath(toAppPath(window.location.pathname));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigate = useCallback(
    (nextPath: AppPath): void => {
      if (path === "/" && nextPath !== "/") {
        jobsSearchRef.current = window.location.search;
      }
      const nextUrl =
        nextPath === "/"
          ? `/${path === "/" ? window.location.search : jobsSearchRef.current}`
          : nextPath;
      window.history.pushState({}, "", nextUrl);
      setPath(nextPath);
    },
    [path],
  );

  async function signIn(): Promise<void> {
    if (!supabase) return;
    setSigningIn(true);
    setAuthError(null);
    try {
      const { error: signInError } = await supabase.auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: window.location.href },
      });
      if (signInError) {
        setAuthError(signInError.message);
        setSigningIn(false);
      }
    } catch (reason: unknown) {
      setAuthError(reason instanceof Error ? reason.message : "Google sign-in failed");
      setSigningIn(false);
    }
  }

  async function signOut(): Promise<void> {
    if (!supabase) return;
    try {
      const { error: signOutError } = await supabase.auth.signOut();
      if (signOutError) {
        setAuthError(signOutError.message);
      } else {
        setAuthError(null);
      }
    } catch (reason: unknown) {
      setAuthError(reason instanceof Error ? reason.message : "Sign-out failed");
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#09090b] text-zinc-100">
      <a
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-50 focus:rounded-md focus:bg-zinc-100 focus:px-3 focus:py-1.5 focus:text-xs focus:font-semibold focus:text-zinc-950"
        href="#main-content"
      >
        Skip to main content
      </a>
      <SiteHeader
        currentPath={path}
        user={user}
        signingIn={signingIn}
        onNavigate={navigate}
        onSignIn={() => void signIn()}
        onSignOut={() => void signOut()}
        sourceFreshness={sourceFreshness}
      />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6" id="main-content">
        {authError && (
          <p
            className="mb-4 rounded-lg border border-red-500/30 bg-red-950/30 px-3.5 py-2.5 text-sm text-red-300"
            role="alert"
          >
            {authError}
          </p>
        )}

        {path === "/faq" ? (
          <FaqPage />
        ) : path === "/settings/notifications" ? (
          <NotificationSettingsPage
            key={user?.id ?? "signed-out"}
            user={user}
            signingIn={signingIn}
            onSignIn={() => void signIn()}
          />
        ) : path === "/sources" ? (
          <SourcesPage
            key={user?.id ?? "signed-out"}
            user={user}
            onSourceFreshnessChange={setSourceFreshness}
          />
        ) : (
          <JobsPage onSourceFreshnessChange={setSourceFreshness} />
        )}
      </main>

      <footer className="border-t border-zinc-800/80 px-4 py-5 sm:px-6">
        <div className="mx-auto flex max-w-6xl items-center justify-between text-xs text-zinc-400">
          <span>© GradRadar</span>
          <span className="text-[11px] text-zinc-400">Updated every 15m</span>
        </div>
      </footer>
    </div>
  );
}
