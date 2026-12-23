import { defineRailway, github, project, service } from "railway/iac";

export default defineRailway(() => {
  const repo = github("jianingxu1/grad-radar", { branch: "main", checkSuites: true, rootDirectory: "backend" });

  const apiService = service("grad-radar", {
    source: repo,
    build: { buildEnvironment: "V3", builder: "RAILPACK", watchPatterns: ["backend/**"] },
    start: "uvicorn app.main:app --host 0.0.0.0 --port $PORT",
    healthcheck: "/health",
    healthcheckTimeout: 120,
    replicas: { "us-west2": 1 },
    deploy: { ipv6EgressEnabled: true, restartPolicyMaxRetries: 5 },
  });

  const ingestJobSources = service("ingest-job-sources", {
    source: repo,
    build: { buildEnvironment: "V3", builder: "RAILPACK", watchPatterns: ["backend/**"] },
    start: "python -m app.cli ingest",
    replicas: { "us-west2": 1 },
    deploy: { cronSchedule: "*/15 * * * *", ipv6EgressEnabled: true, restartPolicyType: "NEVER" },
  });

  const telegramNotifications = service("telegram-notifications", {
    source: repo,
    build: { buildEnvironment: "V3", builder: "RAILPACK", watchPatterns: ["backend/**"] },
    start: "python -m app.cli deliver-notifications",
    replicas: { "us-west2": 1 },
    deploy: { cronSchedule: "*/5 * * * *", ipv6EgressEnabled: true, restartPolicyType: "NEVER" },
  });

  return project("GradRadar", {
    id: "1ea9932d-357a-4d7d-b909-8d749ca18645",
    variables: { managed: false },
    resources: [apiService, ingestJobSources, telegramNotifications],
  });
});
