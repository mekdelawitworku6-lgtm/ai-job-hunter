import { expect, type Page } from "@playwright/test";
import type { JobSource, JobSummary, User } from "../types/api";

export const users: Record<"regular" | "admin" | "superAdmin", User> = {
  regular: {
    id: "user-1",
    email: "user@example.com",
    full_name: "Abebe Kebede",
    role: "user",
    is_active: true,
    totp_enabled: false,
    telegram_chat_id: null,
    daily_ai_limit: 20,
    created_at: "2026-01-01T00:00:00Z",
  },
  admin: {
    id: "admin-1",
    email: "admin@example.com",
    full_name: "Admin User",
    role: "admin",
    is_active: true,
    totp_enabled: false,
    telegram_chat_id: null,
    daily_ai_limit: 20,
    created_at: "2026-01-01T00:00:00Z",
  },
  superAdmin: {
    id: "super-1",
    email: "super@example.com",
    full_name: "Super Admin",
    role: "super_admin",
    is_active: true,
    totp_enabled: false,
    telegram_chat_id: null,
    daily_ai_limit: 50,
    created_at: "2026-01-01T00:00:00Z",
  },
};

export const overview = {
  collected_jobs: 42,
  eligible_matches: 12,
  saved_jobs: 3,
  applications: 2,
  delivered_notifications: 7,
  source_metrics: [
    { source_name: "GeezJobs", total_jobs: 42, eligible_matches: 12, avg_score: 78 },
  ],
};

export const job: JobSummary = {
  id: "job-1",
  source_id: "source-1",
  title: "Backend Engineer",
  company: "Ethio Tech",
  location: "Addis Ababa",
  is_remote: true,
  deadline: "2026-12-31",
  education_requirement: "BSc",
  experience_years_min: 2,
  application_url: "https://example.com/apply",
  posted_at: "2026-12-01T00:00:00Z",
  created_at: "2026-12-01T00:00:00Z",
};

export const source: JobSource = {
  id: "source-1",
  name: "GeezJobs",
  source_type: "telegram_channel",
  identifier: "@geezjobs",
  enabled: true,
  keyword_filters: [],
  last_message_id: "10",
  last_checked_at: "2026-12-01T00:00:00Z",
  last_error: null,
  created_at: "2026-01-01T00:00:00Z",
};

export type Responses = Record<string, unknown>;

/** Stub the API so dashboard flows are deterministic and backend-independent. */
export async function mockApi(page: Page, responses: Responses): Promise<void> {
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace(/^\/api\/v1/, "");
    const key = `${request.method()} ${path}`;
    const json = key in responses ? responses[key] : {};
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(json),
    });
  });
}

/** Sign in through the UI with stubbed auth and overview endpoints. */
export async function signIn(
  page: Page,
  user: User,
  extraResponses: Responses = {},
): Promise<void> {
  await mockApi(page, {
    "GET /auth/bootstrap-status": { needs_bootstrap: false },
    "POST /auth/login": { access_token: "e2e-token", token_type: "bearer", user },
    "GET /auth/me": user,
    "GET /analytics/overview": overview,
    ...extraResponses,
  });
  await page.goto("/");
  await page.getByPlaceholder("you@example.com").fill(user.email);
  await page.getByPlaceholder("Enter password").fill("Password123!");
  await page.locator('form button[type="submit"]').click();
  await expect(page.getByRole("button", { name: "All jobs" })).toBeVisible();
}
