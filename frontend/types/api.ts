export type UserRole = "super_admin" | "admin" | "user";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  totp_enabled: boolean;
  telegram_chat_id: string | null;
  daily_ai_limit: number | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface CVDocument {
  id: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  version: number;
  created_at: string;
}

export interface CVProfile {
  id: string;
  cv_document_id: string | null;
  profile_name: string;
  target_role: string;
  summary: string;
  education_level: string;
  experience_years: number;
  preferred_locations: string[];
  score_threshold: number;
  score_weights: Record<string, number>;
  skills: string[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface JobSummary {
  id: string;
  source_id: string;
  title: string;
  company: string;
  location: string;
  is_remote: boolean;
  deadline: string | null;
  education_requirement: string | null;
  experience_years_min: number | null;
  application_url: string | null;
  posted_at: string | null;
  created_at: string;
}

export interface JobDetail extends JobSummary {
  raw_text: string;
  fingerprint: string;
  skills: string[];
}

export interface JobMatch {
  id: string;
  profile_id: string;
  job_id: string;
  eligible: boolean;
  ineligible_reasons: string[];
  score: number;
  score_breakdown: Record<string, number>;
  ai_explanation: string | null;
  missing_skills: string[];
  recommendation: string | null;
  created_at: string;
  job_title: string | null;
  company: string | null;
  location: string | null;
  is_remote: boolean | null;
  deadline: string | null;
  application_url: string | null;
  source_name: string | null;
}

export interface SavedJob {
  id: string;
  job_id: string;
  notes: string;
  created_at: string;
  job_title: string | null;
  company: string | null;
  location: string | null;
  application_url: string | null;
}

export interface ApplicationItem {
  id: string;
  job_id: string;
  status: string;
  applied_at: string | null;
  notes: string;
  history: Array<{ status: string; at: string; notes?: string }>;
  created_at: string;
  updated_at: string;
  job_title: string | null;
  company: string | null;
}

export interface NotificationItem {
  id: string;
  job_match_id: string;
  channel: string;
  delivered: boolean;
  telegram_message_id: string | null;
  error_message: string | null;
  sent_at: string | null;
  created_at: string;
  job_title: string | null;
  score: number | null;
}

export interface JobSource {
  id: string;
  name: string;
  source_type: string;
  identifier: string;
  enabled: boolean;
  keyword_filters: string[];
  last_message_id: string | null;
  last_checked_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface UserSource {
  source_id: string;
  name: string;
  source_type: string;
  identifier: string;
  system_enabled: boolean;
  subscribed: boolean;
  keyword_filters: string[];
}

export interface DashboardOverview {
  collected_jobs: number;
  eligible_matches: number;
  saved_jobs: number;
  applications: number;
  delivered_notifications: number;
  source_metrics: Array<{
    source_name: string;
    total_jobs: number;
    eligible_matches: number;
    avg_score: number;
  }>;
}

export interface InvitationItem {
  id: string;
  code: string;
  email: string | null;
  role: string;
  expires_at: string;
  used_at: string | null;
  created_at: string;
}

export interface SystemHealth {
  total_users: number;
  active_sources: number;
  paused_sources: number;
  sources_with_errors: number;
  total_jobs: number;
}

export interface GlobalSettings {
  daily_ai_limit_per_user: number;
  open_registration: boolean;
}

export interface UserAIUsage {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  ai_calls_today: number;
  daily_limit: number;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}
