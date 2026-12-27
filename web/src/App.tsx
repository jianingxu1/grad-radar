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
  const [googleLoadError, setGoogleLoadError] = useState(false);
  const [sourceFreshness, setSourceFreshness] = useState<SourceFreshness[] | undefined>(undefined);
  const googleButtonRef = useRef<HTMLDivElement>(null);
  const jobsSearchRef = useRef(window.location.pathname === "/" ? window.location.search : "");

  useEffect(() => {
    if (!supabase) return;

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) {
        setAuthError(null);
        googleButtonRef.current?.replaceChildren();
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
    const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
    if (user || !supabase || !googleClientId || !googleButtonRef.current) return;
    const authClient = supabase;

    let cancelled = false;
    let loadTimeout: ReturnType<typeof setTimeout> | undefined;
    let buttonWidth = window.innerWidth < 640 ? 200 : 220;
    async function renderGoogleButton(): Promise<void> {
      if (!window.google || cancelled || !googleButtonRef.current) return;
      try {
        const nonce = await createNonce();
        if (cancelled || !googleButtonRef.current) return;

        window.google.accounts.id.initialize({
          client_id: googleClientId,
          nonce: nonce.hashed,
          callback: (response) => {
            void authClient.auth
              .signInWithIdToken({
                provider: "google",
                token: response.credential,
                nonce: nonce.raw,
              })
              .then(({ error: signInError }) => {
                if (signInError) {
                  setAuthError(signInError.message);
                } else {
                  setAuthError(null);
                }
              })
              .catch((reason: unknown) => {
                setAuthError(reason instanceof Error ? reason.message : "Google sign-in failed");
              });
          },
        });
        googleButtonRef.current.replaceChildren();
        buttonWidth = window.innerWidth < 640 ? 200 : 220;
        window.google.accounts.id.renderButton(googleButtonRef.current, {
          theme: "filled_black",
          size: "large",
          text: "sign_in",
          shape: "rectangular",
          width: buttonWidth,
        });
        setGoogleLoadError(false);
      } catch (reason: unknown) {
        setGoogleLoadError(true);
        setAuthError(reason instanceof Error ? reason.message : "Google sign-in failed");
      }
    }

    const script = document.querySelector<HTMLScriptElement>(
      'script[src="https://accounts.google.com/gsi/client"]',
    );
    const handleScriptError = () => setGoogleLoadError(true);
    const handleResize = () => {
      if ((window.innerWidth < 640 ? 200 : 220) !== buttonWidth) {
        void renderGoogleButton();
      }
    };
    script?.addEventListener("error", handleScriptError);
    script?.addEventListener("load", renderGoogleButton);
    window.addEventListener("resize", handleResize);
    if (window.google) {
      void renderGoogleButton();
    } else {
      loadTimeout = setTimeout(() => {
        if (!cancelled && !window.google) setGoogleLoadError(true);
      }, 10000);
    }
    return () => {
      cancelled = true;
      if (loadTimeout) clearTimeout(loadTimeout);
      script?.removeEventListener("error", handleScriptError);
      script?.removeEventListener("load", renderGoogleButton);
      window.removeEventListener("resize", handleResize);
    };
  }, [user]);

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
        googleLoadError={googleLoadError}
        googleButtonRef={googleButtonRef}
        onNavigate={navigate}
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
          <NotificationSettingsPage key={user?.id ?? "signed-out"} user={user} />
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

async function createNonce(): Promise<{ hashed: string; raw: string }> {
  const raw = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))));
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
  const hashed = Array.from(new Uint8Array(hash))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
  return { raw, hashed };
}
