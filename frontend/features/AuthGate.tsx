"use client";

import React, { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { Button, Card, Input } from "@/components/ui";
import { api, ApiError } from "@/services/api";
import type { User } from "@/types/api";

export function AuthGate({ onSuccess }: { onSuccess: (token: string, user: User) => void }) {
  const [needsBootstrap, setNeedsBootstrap] = useState(false);
  const [mode, setMode] = useState<"login" | "invite" | "bootstrap">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [totpCode, setTotpCode] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api
      .bootstrapStatus()
      .then((res) => {
        setNeedsBootstrap(res.needs_bootstrap);
        if (res.needs_bootstrap) {
          setMode("bootstrap");
        }
      })
      .catch(() => setNeedsBootstrap(false));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") {
        const res = await api.login({
          email,
          password,
          totp_code: totpCode.trim() || undefined,
        });
        onSuccess(res.access_token, res.user);
      } else if (mode === "invite") {
        const res = await api.acceptInvite({
          code: inviteCode,
          email,
          full_name: fullName,
          password,
        });
        onSuccess(res.access_token, res.user);
      } else {
        const res = await api.bootstrap({ email, full_name: fullName, password });
        onSuccess(res.access_token, res.user);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  const tabs: Array<"login" | "invite" | "bootstrap"> = needsBootstrap
    ? ["login", "invite", "bootstrap"]
    : ["login", "invite"];

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <Card className="w-full max-w-md p-6">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-900 text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">AI Job Hunter</h1>
            <p className="text-xs text-slate-500">Private vacancy matching & Telegram alerts</p>
          </div>
        </div>

        <div
          className={`mb-5 grid gap-1 rounded-lg bg-slate-100 p-1 text-xs font-medium ${
            tabs.length === 3 ? "grid-cols-3" : "grid-cols-2"
          }`}
        >
          {tabs.map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => {
                setMode(tab);
                setError(null);
              }}
              className={`rounded-md py-1.5 capitalize transition-colors ${
                mode === tab ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {tab === "invite" ? "Accept Invite" : tab === "bootstrap" ? "First Setup" : "Sign In"}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          {mode === "invite" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Invite Code</label>
              <Input
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                placeholder="Paste invitation token"
                required
              />
            </div>
          )}

          {mode !== "login" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">Full Name</label>
              <Input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Abebe Kebede"
                required
              />
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              required
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700">Password</label>
            <div className="relative">
              <Input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="pr-14"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-2.5 flex items-center text-xs font-medium text-slate-600 hover:text-slate-900"
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          {mode === "login" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                2FA Code <span className="font-normal text-slate-400">(admins if enabled)</span>
              </label>
              <Input
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="6-digit TOTP"
              />
            </div>
          )}

          {error && (
            <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </p>
          )}

          <Button type="submit" disabled={busy} className="w-full">
            {busy
              ? "Please wait..."
              : mode === "login"
                ? "Sign In"
                : mode === "invite"
                  ? "Activate Account"
                  : "Create Super Admin"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
