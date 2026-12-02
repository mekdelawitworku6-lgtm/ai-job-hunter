"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Upload } from "lucide-react";
import { Badge, Button, Card, Input, Textarea } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import type { CVDocument, CVProfile, NotificationItem, UserSource } from "@/types/api";

export function MyCVPanel() {
  const [profile, setProfile] = useState<CVProfile | null>(null);
  const [docs, setDocs] = useState<CVDocument[]>([]);
  const [skillsText, setSkillsText] = useState("");
  const [targetRole, setTargetRole] = useState("");
  const [summary, setSummary] = useState("");
  const [education, setEducation] = useState("bachelor");
  const [expYears, setExpYears] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setDocs(await api.cvDocuments());
    try {
      const p = await api.cvProfile();
      setProfile(p);
      setTargetRole(p.target_role);
      setSummary(p.summary);
      setEducation(p.education_level);
      setExpYears(p.experience_years);
      setSkillsText(p.skills.join(", "));
    } catch {
      setProfile(null);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setErr(null);
    setMsg(null);
    try {
      await api.uploadCV(file);
      setMsg("CV uploaded and extracted into your editable profile.");
      await load();
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Upload failed.");
    }
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      const skills = skillsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const updated = await api.updateCvProfile({
        target_role: targetRole,
        summary,
        education_level: education,
        experience_years: Number(expYears),
        skills,
      });
      setProfile(updated);
      setMsg("Profile saved.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to save profile.");
    }
  }

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <h3 className="text-sm font-semibold text-slate-900">Upload CV (PDF or DOCX)</h3>
        <p className="mt-1 text-xs text-slate-500">
          Your CV is stored privately. When a vacancy passes your score threshold, relevant CV text is sent to the AI provider to write a match explanation.
        </p>
        <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
          <Upload className="h-4 w-4" />
          Choose PDF / DOCX
          <input type="file" accept=".pdf,.docx" onChange={handleUpload} className="hidden" />
        </label>
        {msg && <p className="mt-2 text-xs font-medium text-emerald-700">{msg}</p>}
        {err && <p className="mt-2 text-xs font-medium text-red-700">{err}</p>}
      </Card>

      {profile && (
        <Card className="p-5">
          <h3 className="mb-4 text-sm font-semibold text-slate-900">Editable Job Profile</h3>
          <form onSubmit={handleSaveProfile} className="space-y-3.5">
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Target Role</label>
                <Input value={targetRole} onChange={(e) => setTargetRole(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Education Level</label>
                <select
                  value={education}
                  onChange={(e) => setEducation(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  {["diploma", "bachelor", "master", "phd"].map((lvl) => (
                    <option key={lvl} value={lvl}>
                      {lvl}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Experience (Years)</label>
                <Input
                  type="number"
                  min={0}
                  max={50}
                  value={expYears}
                  onChange={(e) => setExpYears(Number(e.target.value))}
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Skills (comma separated)</label>
              <Input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Summary</label>
              <Textarea rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} />
            </div>
            <Button type="submit">Save Profile</Button>
          </form>
        </Card>
      )}

      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Uploaded CV Versions</h3>
        {docs.length === 0 ? (
          <p className="text-sm text-slate-500">No CV documents uploaded yet.</p>
        ) : (
          <div className="space-y-2">
            {docs.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{d.original_filename}</span>{" "}
                  <Badge>v{d.version}</Badge>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={async () => {
                    await api.deleteCvDocument(d.id);
                    await load();
                  }}
                >
                  Delete
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

export function NotificationsAndTelegramPanel() {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [linkCode, setLinkCode] = useState<string | null>(null);

  useEffect(() => {
    void api.notifications().then(setItems);
  }, []);

  async function generateCode() {
    const res = await api.telegramLinkCode();
    setLinkCode(res.code);
  }

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <h3 className="text-sm font-semibold text-slate-900">Link Telegram Bot</h3>
        <p className="mt-1 text-xs text-slate-500">
          Generate a one-time code and send <code className="rounded bg-slate-100 px-1 py-0.5">/start CODE</code> to your bot.
        </p>
        <div className="mt-3 flex items-center gap-3">
          <Button onClick={() => void generateCode()}>Generate Link Code</Button>
          {linkCode && (
            <code className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-sm font-semibold text-emerald-800">
              /start {linkCode}
            </code>
          )}
        </div>
      </Card>

      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Sent Alerts</h3>
        {items.length === 0 ? (
          <p className="text-sm text-slate-500">No Telegram alerts sent yet.</p>
        ) : (
          <div className="space-y-2">
            {items.map((n) => (
              <div key={n.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <div>
                  <p className="font-medium text-slate-900">{n.job_title ?? "Job Alert"}</p>
                  <p className="text-xs text-slate-500">Score: {n.score ?? 0}/100</p>
                </div>
                <Badge variant={n.delivered ? "success" : "danger"}>
                  {n.delivered ? "Delivered" : "Failed"}
                </Badge>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

export function UserSettingsPanel() {
  const [sources, setSources] = useState<UserSource[]>([]);
  const [locationsText, setLocationsText] = useState("Addis Ababa, Remote");
  const [threshold, setThreshold] = useState(70);
  const [weights, setWeights] = useState<Record<string, number>>({
    skills: 40,
    experience: 20,
    education: 15,
    location: 15,
    role: 10,
  });
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    void api.mySources().then(setSources);
    void api
      .cvProfile()
      .then((p) => {
        setLocationsText(p.preferred_locations.join(", "));
        setThreshold(p.score_threshold);
        setWeights(p.score_weights);
      })
      .catch(() => undefined);
  }, []);

  async function savePreferences(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await api.updateCvProfile({
        preferred_locations: locationsText.split(",").map((s) => s.trim()).filter(Boolean),
        score_threshold: Number(threshold),
        score_weights: weights,
      });
      setMsg("Preferences and score weights saved.");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update settings.");
    }
  }

  async function toggleSource(sourceId: string, subscribed: boolean) {
    const updated = await api.updateMySources(
      sources.map((s) =>
        s.source_id === sourceId
          ? { source_id: s.source_id, enabled: subscribed, keyword_filters: s.keyword_filters }
          : { source_id: s.source_id, enabled: s.subscribed, keyword_filters: s.keyword_filters }
      )
    );
    setSources(updated);
  }

  const weightSum = Object.values(weights).reduce((a, b) => a + Number(b || 0), 0);

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Matching Weights & Threshold</h3>
        <form onSubmit={savePreferences} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Preferred Locations</label>
              <Input value={locationsText} onChange={(e) => setLocationsText(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Alert Score Threshold (0–100)</label>
              <Input
                type="number"
                min={0}
                max={100}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-5">
            {Object.entries(weights).map(([k, val]) => (
              <div key={k}>
                <label className="mb-1 block text-xs font-medium capitalize text-slate-700">{k}</label>
                <Input
                  type="number"
                  min={0}
                  max={100}
                  value={val}
                  onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })}
                />
              </div>
            ))}
          </div>
          <p className={`text-xs ${weightSum === 100 ? "text-slate-500" : "text-red-600"}`}>
            Total weight: {weightSum}/100 (must equal 100)
          </p>
          {msg && <p className="text-xs font-medium text-emerald-700">{msg}</p>}
          {err && <p className="text-xs font-medium text-red-700">{err}</p>}
          <Button type="submit" disabled={weightSum !== 100}>
            Save Matching Settings
          </Button>
        </form>
      </Card>

      <Card className="p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Subscribed Sources</h3>
        {sources.length === 0 ? (
          <p className="text-sm text-slate-500">No system sources added yet.</p>
        ) : (
          <div className="space-y-2">
            {sources.map((s) => (
              <div key={s.source_id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{s.name}</span>{" "}
                  <span className="text-xs text-slate-500">({s.identifier})</span>
                </div>
                <Button
                  size="sm"
                  variant={s.subscribed ? "primary" : "outline"}
                  onClick={() => void toggleSource(s.source_id, !s.subscribed)}
                >
                  {s.subscribed ? "Subscribed" : "Subscribe"}
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
