export const GITHUB_REPO = "jianingxu1/grad-radar";
export const GITHUB_REPO_URL = `https://github.com/${GITHUB_REPO}`;
export const GITHUB_STARS_THRESHOLD = 50;

const GITHUB_API_URL = `https://api.github.com/repos/${GITHUB_REPO}`;
const CACHE_KEY = "gradradar:github-stars";
const CACHE_TTL_MS = 30 * 60 * 1000;

interface CachedStars {
  count: number;
  fetchedAt: number;
}

function readCachedStars(): number | null {
  try {
    const raw = window.sessionStorage.getItem(CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<CachedStars>;
    if (
      typeof parsed.count === "number" &&
      Number.isFinite(parsed.count) &&
      typeof parsed.fetchedAt === "number" &&
      Date.now() - parsed.fetchedAt < CACHE_TTL_MS
    ) {
      return parsed.count;
    }
  } catch {
    // Ignore storage errors (e.g. private mode or malformed cache).
  }
  return null;
}

function writeCachedStars(count: number): void {
  try {
    const payload: CachedStars = { count, fetchedAt: Date.now() };
    window.sessionStorage.setItem(CACHE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota or access errors.
  }
}

export function formatStarCount(count: number): string {
  if (count < 1000) return String(count);
  if (count < 10_000) {
    const rounded = Math.round(count / 100) / 10;
    return `${rounded.toFixed(1).replace(/\.0$/, "")}k`;
  }
  return `${Math.floor(count / 1000)}k`;
}

export async function fetchGitHubStars(signal?: AbortSignal): Promise<number | null> {
  const cached = readCachedStars();
  if (cached !== null) return cached;

  try {
    const response = await fetch(GITHUB_API_URL, {
      headers: { Accept: "application/vnd.github+json" },
      signal,
    });
    if (!response.ok) return null;
    const data = (await response.json()) as { stargazers_count?: unknown };
    if (typeof data.stargazers_count !== "number" || !Number.isFinite(data.stargazers_count)) {
      return null;
    }
    writeCachedStars(data.stargazers_count);
    return data.stargazers_count;
  } catch {
    return null;
  }
}
