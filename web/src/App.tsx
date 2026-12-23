import { useEffect, useRef, useState } from "react";
import type { User } from "@supabase/supabase-js";
import { supabase } from "./lib/supabase";
import { FaqPage } from "./pages/FaqPage";
import { NotificationSettingsPage } from "./pages/NotificationSettingsPage";
import { SourcesPage } from "./pages/SourcesPage";
import { JobsPage } from "./pages/jobs/JobsPage";

export function App() {
  const [path, setPath] = useState(() => window.location.pathname);
  const [user, setUser] = useState<User | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [googleLoadError, setGoogleLoadError] = useState(false);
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
  }, [path, user]);

  useEffect(() => {
    const onPopState = () => {
      setPath(window.location.pathname);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function navigate(nextPath: "/" | "/faq" | "/sources" | "/settings/notifications"): void {
    if (path === "/" && nextPath !== "/") {
      jobsSearchRef.current = window.location.search;
    }
    const nextUrl =
      nextPath === "/"
        ? `/${path === "/" ? window.location.search : jobsSearchRef.current}`
        : nextPath;
    window.history.pushState({}, "", nextUrl);
    setPath(nextPath);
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

  if (path === "/faq") {
    return <FaqPage onNavigate={navigate} />;
  }
  if (path === "/settings/notifications") {
    return (
      <NotificationSettingsPage key={user?.id ?? "signed-out"} user={user} onNavigate={navigate} />
    );
  }
  if (path === "/sources") {
    return <SourcesPage key={user?.id ?? "signed-out"} user={user} onNavigate={navigate} />;
  }

  return (
    <JobsPage
      user={user}
      authError={authError}
      googleLoadError={googleLoadError}
      googleButtonRef={googleButtonRef}
      onNavigate={navigate}
      onSignOut={() => void signOut()}
    />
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
