export function sourceLabel(name: string): string {
  if (name === "simplify") return "Simplify (SWE)";
  if (name === "simplify_ai") return "Simplify (AI/Data/ML)";
  if (name === "speedyapply") return "SpeedyApply (SWE)";
  if (name === "speedyapply_ai") return "SpeedyApply (AI/Data/ML)";
  const [platform, board] = name.split(":", 2);
  if (!board) return name;
  const knownCompanyNames: Record<string, string> = {
    openai: "OpenAI",
    shieldai: "Shield AI",
    linkedin3: "LinkedIn",
    servicenow: "ServiceNow",
  };
  const company =
    knownCompanyNames[board] ??
    board.replace(/[-_]/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  const platformLabel =
    platform === "smartrecruiters"
      ? "SmartRecruiters"
      : `${platform[0]?.toUpperCase()}${platform.slice(1)}`;
  return `${company} (${platformLabel})`;
}

export function formatDate(value: string | null): string {
  if (!value) return "Not provided";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(value),
  );
}
