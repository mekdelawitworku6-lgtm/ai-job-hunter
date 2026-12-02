"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, Input } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import type {
  AuditLogItem,
  GlobalSettings,
  JobSource,
  SystemHealth,
  User,
  UserAIUsage,
} from "@/types/api";

export function AdminUsersAndSourcesPanel({ section }: { section: "users" | "sources" | "health" }) {
  const [users, setUsers] = useState<User[]>([]);
  const [sources, setSources] = useState<JobSource[]>([]);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteCode, setInviteCode] = useState<string | null>(null);
  const [srcName, setSrcName] = useState("");
  const [srcType, setSrcType] = useState("telegram_channel");
  const [srcIdentifier, setSrcIdentifier] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    try {
      if (section === "users") setUsers(await api.adminUsers());
      if (section === "sources") setSources(await api.adminSources());
      if (section === "health") setHealth(await api.systemHealth());
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load admin view.");
    }
  }, [section]);

  useEffect(() => {
    void load();
  }, [load]);

  if (err) return <Card className="p-4 text-sm text-red-700">{err}</Card>;

  if (section === "users") {
    return (
      <div className="space-y-6">
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Create Invitation</h3>
          <div className="flex flex-wrap gap-2">
            <Input
              className="max-w-xs"
              placeholder="Optional email restriction"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
            />
            <Button
              onClick={async () => {
                const inv = await api.createInvite({
                  email: inviteEmail.trim() || undefined,
                  role: "user",
                });
                setInviteCode(inv.code);
                setInviteEmail("");
              }}
            >
              Generate Invite Code
            </Button>
          </div>
          {inviteCode && (
            <p className="mt-2 text-xs text-emerald-700">
              Invite code: <code className="rounded bg-emerald-50 px-2 py-0.5 font-semibold">{inviteCode}</code>
            </p>
          )}
        </Card>

        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Users</h3>
          <div className="space-y-2">
            {users.map((u) => (
              <div key={u.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{u.full_name}</span>{" "}
                  <span className="text-xs text-slate-500">({u.email})</span>{" "}
                  <Badge>{u.role}</Badge>
                </div>
                {u.role !== "super_admin" && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={async () => {
                      await api.setUserActive(u.id, !u.is_active);
                      await load();
                    }}
                  >
                    {u.is_active ? "Disable" : "Enable"}
                  </Button>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>
    );
  }

  if (section === "sources") {
    return (
      <div className="space-y-6">
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Add Job Source</h3>
          <form
            className="grid gap-3 sm:grid-cols-4"
            onSubmit={async (e) => {
              e.preventDefault();
              await api.createSource({
                name: srcName,
                source_type: srcType,
                identifier: srcIdentifier,
                keyword_filters: [],
              });
              setSrcName("");
              setSrcIdentifier("");
              await load();
            }}
          >
            <Input placeholder="Display name" value={srcName} onChange={(e) => setSrcName(e.target.value)} required />
            <select
              value={srcType}
              onChange={(e) => setSrcType(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="telegram_channel">Telegram Channel</option>
              <option value="telegram_group">Telegram Group</option>
              <option value="website">Website</option>
              <option value="email">Email</option>
            </select>
            <Input
              placeholder="@channel or https://..."
              value={srcIdentifier}
              onChange={(e) => setSrcIdentifier(e.target.value)}
              required
            />
            <Button type="submit">Add Source</Button>
          </form>
        </Card>

        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">System Sources</h3>
          <div className="space-y-2">
            {sources.map((s) => (
              <div key={s.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <div>
                  <span className="font-medium text-slate-900">{s.name}</span>{" "}
                  <span className="text-xs text-slate-500">{s.identifier}</span>{" "}
                  <Badge variant={s.enabled ? "success" : "warning"}>{s.enabled ? "Active" : "Paused"}</Badge>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={async () => {
                    await api.patchSource(s.id, { enabled: !s.enabled });
                    await load();
                  }}
                >
                  {s.enabled ? "Pause" : "Resume"}
                </Button>
              </div>
            ))}
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
      {[
        { label: "Total Users", value: health?.total_users ?? 0 },
        { label: "Active Sources", value: health?.active_sources ?? 0 },
        { label: "Paused Sources", value: health?.paused_sources ?? 0 },
        { label: "Source Errors", value: health?.sources_with_errors ?? 0 },
        { label: "Collected Jobs", value: health?.total_jobs ?? 0 },
      ].map((c) => (
        <Card key={c.label} className="p-4">
          <p className="text-xs font-medium text-slate-500">{c.label}</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{c.value}</p>
        </Card>
      ))}
    </div>
  );
}

export function SuperAdminPanel({ section }: { section: "admins" | "settings" | "audit" }) {
  const [users, setUsers] = useState<User[]>([]);
  const [globalCfg, setGlobalCfg] = useState<GlobalSettings | null>(null);
  const [usage, setUsage] = useState<UserAIUsage[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [showAdminPassword, setShowAdminPassword] = useState(false);
  const [limit, setLimit] = useState(20);

  const load = useCallback(async () => {
    if (section === "admins") setUsers(await api.adminUsers());
    if (section === "settings") {
      const cfg = await api.globalSettings();
      setGlobalCfg(cfg);
      setLimit(cfg.daily_ai_limit_per_user);
      setUsage(await api.aiUsage());
    }
    if (section === "audit") setLogs(await api.auditLogs());
  }, [section]);

  useEffect(() => {
    void load();
  }, [load]);

  if (section === "admins") {
    return (
      <div className="space-y-6">
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Create Admin</h3>
          <form
            className="grid gap-3 sm:grid-cols-4"
            onSubmit={async (e) => {
              e.preventDefault();
              await api.createAdmin({ email, full_name: fullName, password });
              setEmail("");
              setFullName("");
              setPassword("");
              await load();
            }}
          >
            <Input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            <Input type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <div className="relative">
              <Input
                type={showAdminPassword ? "text" : "password"}
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="pr-14"
                required
              />
              <button
                type="button"
                onClick={() => setShowAdminPassword((prev) => !prev)}
                className="absolute inset-y-0 right-2.5 flex items-center text-xs font-medium text-slate-600 hover:text-slate-900"
              >
                {showAdminPassword ? "Hide" : "Show"}
              </button>
            </div>
            <Button type="submit">Add Admin</Button>
          </form>
        </Card>
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Current Admins</h3>
          <div className="space-y-2">
            {users
              .filter((u) => u.role === "admin")
              .map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                  <span>
                    {a.full_name} ({a.email})
                  </span>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={async () => {
                      await api.demoteAdmin(a.id);
                      await load();
                    }}
                  >
                    Demote
                  </Button>
                </div>
              ))}
          </div>
        </Card>
      </div>
    );
  }

  if (section === "settings") {
    return (
      <div className="space-y-6">
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Global AI Usage Limit</h3>
          <div className="flex items-center gap-3">
            <Input
              type="number"
              className="max-w-[160px]"
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
            />
            <Button
              onClick={async () => {
                const updated = await api.updateGlobalSettings({
                  daily_ai_limit_per_user: Number(limit),
                  open_registration: globalCfg?.open_registration ?? false,
                });
                setGlobalCfg(updated);
                await load();
              }}
            >
              Update Global Limit
            </Button>
          </div>
        </Card>
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Today&apos;s AI Usage by User</h3>
          <div className="space-y-2">
            {usage.map((u) => (
              <div key={u.user_id} className="flex items-center justify-between rounded-lg border border-slate-100 p-3 text-sm">
                <span>
                  {u.full_name} ({u.email})
                </span>
                <Badge>
                  {u.ai_calls_today} / {u.daily_limit}
                </Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>
    );
  }

  return (
    <Card className="p-5">
      <h3 className="mb-3 text-sm font-semibold text-slate-900">Audit Log</h3>
      <div className="space-y-2 text-xs">
        {logs.map((l) => (
          <div key={l.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 p-2.5">
            <div>
              <Badge variant="info">{l.action}</Badge>{" "}
              <span className="ml-2 text-slate-600">{JSON.stringify(l.details)}</span>
            </div>
            <span className="text-slate-400">{l.created_at.slice(0, 19).replace("T", " ")}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}
