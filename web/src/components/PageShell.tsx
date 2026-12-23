import type { ReactNode } from "react";

export function PageShell({
  label,
  onNavigate,
  children,
}: {
  label: string;
  onNavigate: (path: "/") => void;
  children: ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col bg-[#09090b] text-zinc-100">
      <header className="sticky top-0 z-30 border-b border-zinc-800/80 bg-[#09090b]/90 backdrop-blur-md">
        <div className="mx-auto grid w-full max-w-6xl grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2.5 px-4 py-3.5 sm:min-h-[65px] sm:grid-cols-[1fr_auto_1fr] sm:gap-y-0 sm:px-6">
          <button
            aria-label="Go to GradRadar home"
            className="flex w-fit cursor-pointer items-center gap-2.5 bg-transparent p-0 text-left text-zinc-100 shadow-none hover:bg-transparent"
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
          <h1 className="col-span-2 row-start-2 text-center text-sm font-medium tracking-tight text-zinc-300 sm:col-span-1 sm:row-start-auto sm:text-base">
            {label}
          </h1>
          <button
            className="button-secondary ml-auto text-xs sm:text-sm"
            onClick={() => onNavigate("/")}
            type="button"
          >
            Back to jobs
          </button>
        </div>
      </header>
      <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">{children}</div>
      <footer className="border-t border-zinc-800/80">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-5 text-xs text-zinc-500 sm:px-6">
          <span>© GradRadar</span>
          <span className="text-[11px] text-zinc-600">U.S. New-Grad SWE Radar</span>
        </div>
      </footer>
    </main>
  );
}
