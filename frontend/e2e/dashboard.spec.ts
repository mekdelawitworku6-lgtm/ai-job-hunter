import { expect, test } from "@playwright/test";
import {
  job,
  mockApi,
  overview,
  signIn,
  source,
  users,
  type Responses,
} from "./helpers";

const savedJob = {
  id: "saved-1",
  job_id: job.id,
  notes: "",
  created_at: "2026-12-01T00:00:00Z",
  job_title: job.title,
  company: job.company,
  location: job.location,
  application_url: job.application_url,
};

const application = {
  id: "app-1",
  job_id: job.id,
  status: "applied",
  applied_at: "2026-12-02T00:00:00Z",
  notes: "",
  history: [{ status: "applied", at: "2026-12-02T00:00:00Z" }],
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-02T00:00:00Z",
  job_title: job.title,
  company: job.company,
};

test("unauthenticated visitor is sent to the auth gate", async ({ page }) => {
  await mockApi(page, { "GET /auth/bootstrap-status": { needs_bootstrap: false } });

  await page.goto("/");

  await expect(page.getByText("Private vacancy matching & Telegram alerts")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign In" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "All jobs" })).toHaveCount(0);
});

test("user can sign in, see the overview, and sign out", async ({ page }) => {
  await signIn(page, users.regular);

  await expect(page.getByText(users.regular.email)).toBeVisible();
  await expect(page.getByText("Collected Jobs").first()).toBeVisible();
  await expect(page.getByText("GeezJobs")).toBeVisible();
  await expect(page.getByText("42").first()).toHaveText("42");
  await expect(page.getByRole("button", { name: "Users & invites" })).toHaveCount(0);
  await expect(page.getByText("Super Admin", { exact: true })).toHaveCount(0);

  await page.getByRole("button", { name: "Sign Out" }).click();

  await expect(page.getByRole("button", { name: "Sign In" }).first()).toBeVisible();
});

const adminResponses: Responses = {
  "GET /admin/users": [users.regular],
  "GET /sources": [source],
  "GET /admin/system-health": {
    total_users: 2,
    active_sources: 1,
    paused_sources: 0,
    sources_with_errors: 0,
    total_jobs: 42,
  },
};

test("admin can review users, sources, and system health", async ({ page }) => {
  await signIn(page, users.admin, adminResponses);

  await page.getByRole("button", { name: "Users & invites" }).click();
  await expect(page.getByRole("heading", { name: "Create Invitation" })).toBeVisible();
  await expect(page.getByText(users.regular.full_name)).toBeVisible();

  await page.getByRole("button", { name: "Sources" }).click();
  await expect(page.getByRole("heading", { name: "System Sources" })).toBeVisible();
  await expect(page.getByText(source.identifier)).toBeVisible();

  await page.getByRole("button", { name: "System health" }).click();
  await expect(page.getByText("Total Users")).toBeVisible();
  await expect(page.getByText("2").first()).toHaveText("2");
  await expect(page.getByText("Super Admin", { exact: true })).toHaveCount(0);
});

test("super admin sees global controls and audit log", async ({ page }) => {
  await signIn(page, users.superAdmin, {
    ...adminResponses,
    "GET /superadmin/settings": { daily_ai_limit_per_user: 50, open_registration: false },
    "GET /superadmin/ai-usage": [
      {
        user_id: users.regular.id,
        email: users.regular.email,
        full_name: users.regular.full_name,
        role: "user",
        ai_calls_today: 3,
        daily_limit: 20,
      },
    ],
    "GET /superadmin/audit-logs": [
      {
        id: "audit-1",
        actor_user_id: users.superAdmin.id,
        action: "login",
        target_type: null,
        target_id: null,
        details: {},
        ip_address: "127.0.0.1",
        created_at: "2026-12-02T00:00:00Z",
      },
    ],
  });

  await expect(page.getByText("Super Admin", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Global & AI usage" }).click();
  await expect(page.getByText(users.regular.email)).toBeVisible();
  await page.getByRole("button", { name: "Audit log" }).click();
  await expect(page.getByText("login")).toBeVisible();
});

test("user can inspect a vacancy, save it, and track an application", async ({ page }) => {
  await signIn(page, users.regular, {
    "GET /jobs": [job],
    [`GET /jobs/${job.id}`]: {
      ...job,
      raw_text: "We are hiring a backend engineer in Addis Ababa.",
      fingerprint: "fp-1",
      skills: ["Python"],
    },
    [`POST /jobs/${job.id}/save`]: savedJob,
    "POST /applications": application,
    "GET /saved-jobs": [savedJob],
    "GET /applications": [application],
  });

  await page.getByRole("button", { name: "All jobs" }).click();
  await expect(page.getByRole("heading", { name: job.title })).toBeVisible();

  await page.getByRole("button", { name: "Original Text" }).click();
  await expect(page.getByText("Original Vacancy Text")).toBeVisible();
  await expect(page.getByText("Python").first()).toBeVisible();

  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved to bookmarks.")).toBeVisible();

  await page.getByRole("button", { name: "Track Applied" }).click();
  await expect(page.getByText("Application tracked.")).toBeVisible();

  await page.getByRole("button", { name: "Saved jobs" }).click();
  await expect(page.getByRole("heading", { name: job.title })).toBeVisible();
  await page.getByRole("button", { name: "Applications" }).click();
  await expect(page.getByText(job.company)).toBeVisible();
});

test("overview reflects API data", async ({ page }) => {
  await signIn(page, users.regular);
  await expect(page.getByText(String(overview.eligible_matches)).first()).toBeVisible();
  await expect(page.getByText("Source Performance")).toBeVisible();
});

