import { useEffect, useState, type FormEvent } from "react";
import type { User } from "@supabase/supabase-js";
import {
  createSource,
  fetchSourceAdminStatus,
  fetchSources,
  updateSource,
  type SourceDetail,
  type SourceFilter,
  type SourceFreshness,
} from "../lib/api";
import { formatDate, sourceLabel } from "../lib/format";

type BoardPlatform = "greenhouse" | "ashby" | "lever" | "oracle" | "smartrecruiters";

export function SourcesPage({
  user,
  onSourceFreshnessChange,
}: {
  user: User | null;
  onSourceFreshnessChange?: (sources: SourceFreshness[]) => void;
}) {
  const [sources, setSources] = useState<SourceDetail[]>([]);
  const [isAdmin, setIsAdmin] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [platform, setPlatform] = useState<BoardPlatform>("greenhouse");
  const [boardName, setBoardName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [oracleHost, setOracleHost] = useState("");
  const [oracleSiteNumber, setOracleSiteNumber] = useState("CX_1");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [terms, setTerms] = useState<SourceFilter | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void fetchSources(controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) {
          setSources(items);
          onSourceFreshnessChange?.(
            items.map((item) => ({
              name: item.name,
              url: item.url,
              last_successful_sync_at: item.last_successful_sync_at,
            })),
          );
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(message(reason));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [onSourceFreshnessChange]);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    void fetchSourceAdminStatus()
      .then((value) => {
        if (!cancelled) setIsAdmin(value);
      })
      .catch(() => {
        if (!cancelled) setIsAdmin(false);
      });
    return () => {
      cancelled = true;
    };
  }, [user]);

  async function add(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const source = await createSource({
        platform,
        board_name: boardName.trim(),
        company_name: companyName.trim(),
        ...(platform === "oracle"
          ? { platform_config: { host: oracleHost.trim(), site_number: oracleSiteNumber.trim() } }
          : {}),
      });
      setSources((items) => [...items, source]);
      setFormOpen(false);
      setBoardName("");
      setCompanyName("");
    } catch (reason: unknown) {
      setError(message(reason));
    } finally {
      setSaving(false);
    }
  }

  async function save(id: string, input: { enabled?: boolean; filter_config?: SourceFilter }) {
    setSaving(true);
    setError(null);
    try {
      const updated = await updateSource(id, input);
      setSources((items) => items.map((source) => (source.id === id ? updated : source)));
      setEditingId(null);
    } catch (reason: unknown) {
      setError(message(reason));
    } finally {
      setSaving(false);
    }
  }

  function edit(source: SourceDetail): void {
    setEditingId(source.id);
    const config = source.filter_config as SourceFilter;
    setTerms({
      role_terms: [...config.role_terms],
      level_terms: [...config.level_terms],
      exclude_terms: [...config.exclude_terms],
    });
  }

  return (
    <div className="py-2">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">Sources</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Job listings come from GitHub trackers and direct company job boards.
          </p>
        </div>
        {isAdmin && (
          <button
            className="button-secondary text-xs sm:text-sm"
            onClick={() => setFormOpen((value) => !value)}
            type="button"
          >
            Add Source
          </button>
        )}
      </div>

      {error && (
        <p
          role="alert"
          className="mb-4 rounded-lg border border-red-500/30 bg-red-950/30 px-3.5 py-2.5 text-sm text-red-300"
        >
          {error}
        </p>
      )}

      {formOpen && isAdmin && (
        <form
          onSubmit={(event) => void add(event)}
          className="mb-6 grid gap-3 rounded-xl border border-zinc-800 bg-[#111114] p-4 sm:grid-cols-4"
        >
          <label className="grid gap-1.5 text-xs font-medium text-zinc-400">
            Platform
            <select
              value={platform}
              onChange={(event) => setPlatform(event.target.value as BoardPlatform)}
            >
              <option value="greenhouse">Greenhouse</option>
              <option value="ashby">Ashby</option>
              <option value="lever">Lever</option>
              <option value="oracle">Oracle Recruiting</option>
              <option value="smartrecruiters">SmartRecruiters</option>
            </select>
          </label>
          {platform === "oracle" && (
            <>
              <label className="grid gap-1.5 text-xs font-medium text-zinc-400">
                Oracle tenant hostname
                <input
                  required
                  value={oracleHost}
                  onChange={(event) => setOracleHost(event.target.value)}
                  placeholder="e.g. example.fa.ocs.oraclecloud.com"
                />
              </label>
              <label className="grid gap-1.5 text-xs font-medium text-zinc-400">
                Oracle site number
                <input
                  required
                  pattern="CX(_[0-9]+)?"
                  value={oracleSiteNumber}
                  onChange={(event) => setOracleSiteNumber(event.target.value)}
                  placeholder="CX_1"
                />
              </label>
            </>
          )}
          <label className="grid gap-1.5 text-xs font-medium text-zinc-400">
            Board name
            <input
              required
              pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
              value={boardName}
              onChange={(event) => setBoardName(event.target.value)}
              placeholder="e.g. stripe"
            />
          </label>
          <label className="grid gap-1.5 text-xs font-medium text-zinc-400">
            Company
            <input
              required
              value={companyName}
              onChange={(event) => setCompanyName(event.target.value)}
              placeholder="e.g. Stripe"
            />
          </label>
          <button disabled={saving} className="self-end py-2" type="submit">
            {saving ? "Checking…" : "Add Source"}
          </button>
        </form>
      )}

      {loading ? (
        <div className="grid gap-0 overflow-hidden rounded-xl border border-zinc-800 bg-[#111114]">
          {[1, 2, 3, 4].map((item) => (
            <div
              key={item}
              className="h-12 animate-pulse border-b border-zinc-800/60 bg-zinc-900/40 last:border-b-0"
            />
          ))}
        </div>
      ) : (
        <div
          className="overflow-x-auto rounded-xl border border-zinc-800 bg-[#111114]"
          role="region"
          aria-label="Sources table"
          tabIndex={0}
        >
          <table className="w-full min-w-[680px] text-left text-[13px]">
            <thead className="border-b border-zinc-800 bg-[#141418] text-[11px] font-medium text-zinc-500">
              <tr>
                <th className="px-4 py-3 font-medium">Source</th>
                <th className="px-4 py-3 font-medium">Platform</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Last sync</th>
                <th className="px-4 py-3 font-medium">Filter</th>
                {isAdmin && <th className="px-4 py-3 font-medium">Manage</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {sources.map((source) => {
                const statusText = source.enabled
                  ? (source.last_sync_status ?? "Pending")
                  : "Disabled";
                const isOk =
                  source.enabled &&
                  (statusText.toLowerCase() === "success" || statusText.toLowerCase() === "ok");

                return (
                  <tr key={source.id} className="align-middle transition hover:bg-[#19191f]">
                    <td className="px-4 py-3">
                      <a
                        className="font-medium text-zinc-100 underline decoration-zinc-700 underline-offset-2 hover:text-violet-300"
                        href={source.url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {source.company_name ?? sourceLabel(source.name)}
                      </a>
                      <div className="mt-0.5 font-mono text-[11px] text-zinc-500">
                        {source.board_name ?? source.name}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded border border-zinc-800 bg-zinc-900 px-2 py-0.5 text-[11px] font-medium capitalize text-zinc-300">
                        {source.platform}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium capitalize ${
                          isOk
                            ? "bg-emerald-500/10 text-emerald-400"
                            : !source.enabled
                              ? "bg-zinc-800 text-zinc-500"
                              : "bg-amber-500/10 text-amber-300"
                        }`}
                      >
                        <span
                          className={`size-1.5 rounded-full ${
                            isOk
                              ? "bg-emerald-400"
                              : !source.enabled
                                ? "bg-zinc-600"
                                : "bg-amber-400"
                          }`}
                          aria-hidden="true"
                        />
                        {statusText}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs tabular-nums text-zinc-400">
                      {formatDate(source.last_successful_sync_at)}
                    </td>
                    <td className="px-4 py-3 text-xs text-zinc-400">
                      {source.platform === "github" ? "Tracker curated" : "U.S. new-grad SWE"}
                    </td>
                    {isAdmin && (
                      <td className="px-4 py-3">
                        {source.platform !== "github" && (
                          <div className="flex gap-2">
                            <button
                              className="button-secondary px-2.5 py-1 text-xs"
                              disabled={saving}
                              onClick={() => edit(source)}
                              type="button"
                            >
                              Edit filter
                            </button>
                            <button
                              className="button-secondary px-2.5 py-1 text-xs"
                              disabled={saving}
                              onClick={() => void save(source.id, { enabled: !source.enabled })}
                              type="button"
                            >
                              {source.enabled ? "Disable" : "Enable"}
                            </button>
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {editingId && terms && isAdmin && (
        <form
          className="mt-5 grid gap-3 rounded-xl border border-zinc-800 bg-[#111114] p-5"
          onSubmit={(event) => {
            event.preventDefault();
            void save(editingId, { filter_config: terms });
          }}
        >
          <h3 className="text-base font-semibold text-zinc-100">Edit source filter</h3>
          {(["role_terms", "level_terms", "exclude_terms"] as const).map((key) => (
            <label key={key} className="grid gap-1.5 text-xs font-medium text-zinc-400">
              {key.replace("_", " ")} (comma separated)
              <input
                required
                value={terms[key].join(", ")}
                onChange={(event) =>
                  setTerms({
                    ...terms,
                    [key]: event.target.value
                      .split(",")
                      .map((term) => term.trim())
                      .filter(Boolean),
                  })
                }
              />
            </label>
          ))}
          <div className="mt-1 flex gap-2">
            <button disabled={saving} type="submit">
              Save filter
            </button>
            <button className="button-secondary" type="button" onClick={() => setEditingId(null)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function message(reason: unknown): string {
  return reason instanceof Error ? reason.message : "The request failed.";
}
