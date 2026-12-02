"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bookmark, ExternalLink, RefreshCw, Search } from "lucide-react";
import { Badge, Button, Card, Input } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import type {
  ApplicationItem,
  DashboardOverview,
  JobDetail,
  JobMatch,
  JobSummary,
  SavedJob,
} from "@/types/api";

export function OverviewPanel({ overview }: { overview: DashboardOverview | null }) {
  const stats = [
    { label: "Collected Jobs", value: overview?.collected_jobs ?? 0 },
    { label: "Eligible Matches", value: overview?.eligible_matches ?? 0 },
    { label: "Saved Jobs", value: overview?.saved_jobs ?? 0 },
    { label: "Applications", value: overview?.applications ?? 0 },
    { label: "Telegram Alerts", value: overview?.delivered_notifications ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {stats.map((item) => (
          <Card key={item.label} className="p-4">
            <p className="text-xs font-medium text-slate-500">{item.label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{item.value}</p>
          </Card>
        ))}
      </div>

      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Source Performance</h3>
        {!overview || overview.source_metrics.length === 0 ? (
          <p className="text-sm text-slate-500">No source metrics yet. Add sources and collect jobs.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Source</th>
                  <th className="py-2 pr-4">Collected Jobs</th>
                  <th className="py-2 pr-4">Eligible Matches</th>
                  <th className="py-2">Avg Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {overview.source_metrics.map((row) => (
                  <tr key={row.source_name}>
                    <td className="py-2.5 pr-4 font-medium text-slate-900">{row.source_name}</td>
                    <td className="py-2.5 pr-4 tabular-nums">{row.total_jobs}</td>
                    <td className="py-2.5 pr-4 tabular-nums">{row.eligible_matches}</td>
                    <td className="py-2.5 tabular-nums">{row.avg_score}/100</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

export function AllJobsPanel({ onChanged }: { onChanged: () => void }) {
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<JobDetail | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    setJobs(await api.jobs(qs));
  }, [query]);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  async function inspectJob(id: string) {
    setSelected(await api.jobDetail(id));
  }

  async function handleSave(jobId: string) {
    await api.saveJob(jobId);
    setStatusMsg("Saved to bookmarks.");
    onChanged();
  }

  async function handleApply(jobId: string) {
    await api.createApplication(jobId, "applied");
    setStatusMsg("Application tracked.");
    onChanged();
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by title, company, or keyword..."
            className="pl-9"
          />
        </div>
        <Button variant="outline" onClick={() => void loadJobs()}>
          Search
        </Button>
      </div>

      {statusMsg && <p className="text-xs font-medium text-emerald-700">{statusMsg}</p>}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          {jobs.length === 0 ? (
            <Card className="p-6 text-sm text-slate-500">No vacancies collected yet.</Card>
          ) : (
            jobs.map((job) => (
              <Card key={job.id} className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h4 className="font-semibold text-slate-900">{job.title}</h4>
                    <p className="text-xs text-slate-600">
                      {job.company || "Company N/A"} · {job.location || (job.is_remote ? "Remote" : "Unspecified")}
                    </p>
                  </div>
                  {job.is_remote && <Badge variant="info">Remote</Badge>}
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button size="sm" variant="outline" onClick={() => void inspectJob(job.id)}>
                    Original Text
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => void handleSave(job.id)}>
                    <Bookmark className="h-3.5 w-3.5" /> Save
                  </Button>
                  <Button size="sm" onClick={() => void handleApply(job.id)}>
                    Track Applied
                  </Button>
                </div>
              </Card>
            ))
          )}
        </div>

        <Card className="p-5">
          {selected ? (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h4 className="text-base font-semibold text-slate-900">{selected.title}</h4>
                  <p className="text-xs text-slate-500">{selected.company || "Company N/A"}</p>
                </div>
                {selected.application_url && (
                  <a
                    href={selected.application_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:underline"
                  >
                    Apply Link <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selected.skills.map((skill) => (
                  <Badge key={skill}>{skill}</Badge>
                ))}
              </div>
              <div>
                <p className="mb-1 text-xs font-medium text-slate-500">Original Vacancy Text</p>
                <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs text-slate-800">
                  {selected.raw_text}
                </pre>
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-500">Select a vacancy to inspect extracted skills and original text.</p>
          )}
        </Card>
      </div>
    </div>
  );
}

export function MatchesPanel({ onChanged }: { onChanged: () => void }) {
  const [matches, setMatches] = useState<JobMatch[]>([]);
  const [eligibleOnly, setEligibleOnly] = useState(true);
  const [running, setRunning] = useState(false);

  const loadMatches = useCallback(async () => {
    setMatches(await api.matches(eligibleOnly));
  }, [eligibleOnly]);

  useEffect(() => {
    void loadMatches();
  }, [loadMatches]);

  async function handleRun() {
    setRunning(true);
    try {
      await api.runMatching();
      await loadMatches();
      onChanged();
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm">
          <button
            type="button"
            onClick={() => setEligibleOnly(true)}
            className={`rounded-lg px-3 py-1.5 font-medium ${eligibleOnly ? "bg-slate-900 text-white" : "bg-white text-slate-600 border border-slate-200"}`}
          >
            Eligible Only
          </button>
          <button
            type="button"
            onClick={() => setEligibleOnly(false)}
            className={`rounded-lg px-3 py-1.5 font-medium ${!eligibleOnly ? "bg-slate-900 text-white" : "bg-white text-slate-600 border border-slate-200"}`}
          >
            Include Dropped
          </button>
        </div>

        <Button onClick={() => void handleRun()} disabled={running}>
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} />
          Run Matching Now
        </Button>
      </div>

      {matches.length === 0 ? (
        <Card className="p-6 text-sm text-slate-500">
          No matches yet. Upload a CV or run matching after jobs are collected.
        </Card>
      ) : (
        <div className="space-y-3">
          {matches.map((m) => (
            <Card key={m.id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="font-semibold text-slate-900">{m.job_title ?? "Vacancy"}</h4>
                    {m.eligible ? (
                      <Badge variant={m.score >= 70 ? "success" : "warning"}>{m.score}/100</Badge>
                    ) : (
                      <Badge variant="danger">Ineligible</Badge>
                    )}
                    {m.source_name && <Badge>{m.source_name}</Badge>}
                  </div>
                  <p className="mt-0.5 text-xs text-slate-600">
                    {m.company || "Company N/A"} · {m.location || (m.is_remote ? "Remote" : "Unspecified")}
                  </p>
                </div>
                {m.application_url && (
                  <a
                    href={m.application_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:underline"
                  >
                    Apply <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
              </div>

              {m.ai_explanation && (
                <p className="mt-2 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700">{m.ai_explanation}</p>
              )}

              {!m.eligible && m.ineligible_reasons.length > 0 && (
                <p className="mt-2 text-xs text-red-700">Dropped: {m.ineligible_reasons.join(" · ")}</p>
              )}

              {m.missing_skills.length > 0 && (
                <p className="mt-2 text-xs text-amber-700">Missing skills: {m.missing_skills.join(", ")}</p>
              )}

              <div className="mt-3 flex flex-wrap gap-3 text-[11px] text-slate-500">
                {Object.entries(m.score_breakdown).map(([k, v]) => (
                  <span key={k}>
                    {k}: <strong className="text-slate-800">{v}</strong>
                  </span>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function SavedAndApplicationsPanel({
  mode,
  onChanged,
}: {
  mode: "saved" | "applications";
  onChanged: () => void;
}) {
  const [saved, setSaved] = useState<SavedJob[]>([]);
  const [apps, setApps] = useState<ApplicationItem[]>([]);
  const [err, setErr] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      setErr(null);
      if (mode === "saved") {
        setSaved(await api.savedJobs());
      } else {
        setApps(await api.applications());
      }
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load items.");
    }
  }, [mode]);

  useEffect(() => {
    void reload();
  }, [reload]);

  if (err) return <Card className="p-4 text-sm text-red-700">{err}</Card>;

  if (mode === "saved") {
    return (
      <div className="space-y-3">
        {saved.length === 0 ? (
          <Card className="p-6 text-sm text-slate-500">No saved jobs yet.</Card>
        ) : (
          saved.map((item) => (
            <Card key={item.id} className="flex items-center justify-between p-4">
              <div>
                <h4 className="font-semibold text-slate-900">{item.job_title ?? "Vacancy"}</h4>
                <p className="text-xs text-slate-600">{item.company || "Company N/A"} · {item.location || "Unspecified"}</p>
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  onClick={async () => {
                    await api.createApplication(item.job_id, "applied");
                    onChanged();
                  }}
                >
                  Mark Applied
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={async () => {
                    await api.unsaveJob(item.job_id);
                    await reload();
                    onChanged();
                  }}
                >
                  Remove
                </Button>
              </div>
            </Card>
          ))
        )}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {apps.length === 0 ? (
        <Card className="p-6 text-sm text-slate-500">No tracked applications yet.</Card>
      ) : (
        apps.map((app) => (
          <Card key={app.id} className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h4 className="font-semibold text-slate-900">{app.job_title ?? "Vacancy"}</h4>
                <p className="text-xs text-slate-600">{app.company || "Company N/A"}</p>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={app.status}
                  onChange={async (e) => {
                    await api.updateApplication(app.id, e.target.value, app.notes);
                    await reload();
                    onChanged();
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium"
                >
                  {["saved", "applied", "interview", "offer", "rejected"].map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {app.history.length > 0 && (
              <p className="mt-2 text-[11px] text-slate-500">
                Updates: {app.history.map((h) => `${h.status} (${h.at.slice(0, 10)})`).join(" → ")}
              </p>
            )}
          </Card>
        ))
      )}
    </div>
  );
}
