/**
 * frontend/src/lib/api.ts
 * -----------------------
 * Strongly-typed FLEXIR.AI API Client for Next.js.
 * Handles automatic token hydration, 401 expiration handling, and full type safety.
 */

const rawApiUrl = (process.env.NEXT_PUBLIC_API_URL || "https://fexr-io.onrender.com/api/v1")
  .replace(/^\uFEFF/, "")
  .trim()
  .replace(/\/+$/, "");
export const API_BASE_URL = rawApiUrl.endsWith("/api/v1") ? rawApiUrl : `${rawApiUrl}/api/v1`;

export type PlanType = "free" | "starter" | "pro_monthly";
export type PaymentProvider = "dodo" | "paddle" | "stripe" | "tap";
export type ScoreStatus = "scored" | "insufficient_data";

export interface UserResponse {
  id: string;
  email: string;
  full_name?: string;
  role?: string;
  free_unlocks_used?: number;
  referral_code?: string | null;
  referral_count?: number;
  credits: number;
  vacancy_credits?: number;
  contact_credits?: number;
  wallet_balance?: number;
  subscription_tier: PlanType;
  subscription_expires_at?: string | null;
  is_admin?: boolean;
  is_super_admin?: boolean;
  email_verified?: boolean;
  created_at: string;
}

export interface CVParseResult {
  first_name: string;
  last_name: string;
  email?: string;
  current_location?: string;
  phone?: string;
  linkedin_url?: string;
  nationality?: string;
  visa_status?: string;
  target_country?: string;
  skills: string[];
  experience: string;
  education: string;
}

export type PhotoMode = "original" | "uploaded" | "none";

export interface ExperienceItem {
  id: string;
  job_title: string;
  employer: string;
  outlet_or_department?: string | null;
  location?: string | null;
  start_date: string;
  end_date: string;
  additional_date_ranges: string[];
  bullets: string[];
  needs_review: boolean;
  review_note?: string | null;
}

export interface CandidateProfile {
  full_name: string;
  headline_role: string;
  email: string;
  phone: string;
  location: string;
  summary: string;
  skills: string[];
  experience: ExperienceItem[];
  education: string[];
  languages: string[];
  photo_mode: PhotoMode;
  photo_url?: string | null;
}

export interface ParseCVResponse {
  session_id: string;
  profile: CandidateProfile;
  warnings: string[];
}

export interface NotificationPreferences {
  generation_complete_email: boolean;
  product_updates_email: boolean;
  gcc_market_alerts: boolean;
}

export interface QuestionItem {
  id: string;
  text: string;
  type: "text" | "textarea" | "boolean" | "select";
  options?: string[];
}

export interface ProfileIntakePayload {
  first_name: string;
  last_name: string;
  phone?: string;
  current_location?: string;
  linkedin_url?: string;
  portfolio_url?: string;
  target_countries: string[];
  target_country?: string;
  nationality?: string;
  visa_status?: string;
  notice_period_days?: number;
  is_fresher?: boolean;
  target_job_title?: string;
  target_company_type?: string;
  target_industry?: string;
  transferable_skills?: string[];
  photo_mode?: PhotoMode;
  photo_data?: string;
  verified_profile?: CandidateProfile | null;
  skills_raw: string;
  experience_raw: string;
  education_raw: string;
}

export interface ProfileResponse {
  id: string;
  first_name?: string;
  last_name?: string;
  phone?: string;
  current_location?: string;
  linkedin_url?: string;
  portfolio_url?: string;
  target_countries?: string[];
  target_country?: string;
  nationality?: string;
  visa_status?: string;
  notice_period_days?: number;
  target_job_title?: string;
  target_company_type?: string;
  target_industry?: string;
  transferable_skills?: string[];
  photo_mode?: PhotoMode;
  photo_data?: string;
  verified_profile?: CandidateProfile | null;
  completion_percentage: number;
  skills: string[];
  experience: Record<string, any>[];
  education: Record<string, any>[];
  updated_at: string;
  // Lifelong Career Vault (Phase 2)
  headline?: string | null;
  work_history?: Record<string, any>[];
  education_history?: Record<string, any>[];
  availability?: string | null;
  public_slug?: string | null;
  is_public_card?: boolean;
  cv_download_unlocked?: boolean;
}

export interface DefaultCVExperience {
  job_title: string;
  company: string;
  city?: string | null;
  period: string;
  highlights: string[];
}

export interface DefaultCVEducation {
  degree: string;
  institution: string;
  detail?: string | null;
}

export interface DefaultCVDocument {
  full_name: string;
  headline?: string | null;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  portfolio_url?: string | null;
  nationality?: string | null;
  target_job_title?: string | null;
  target_industry?: string | null;
  visa_status?: string | null;
  availability?: string | null;
  summary: string;
  skills: string[];
  experience: DefaultCVExperience[];
  education: DefaultCVEducation[];
  photo_mode?: PhotoMode;
  photo_data?: string | null;
  completion_percentage: number;
  has_content: boolean;
  cv_download_unlocked: boolean;
  download_price_aed: number;
}

export interface WorkHistoryItem {
  id?: string | null;
  job_title: string;
  company: string;
  city?: string | null;
  start_date: string;
  end_date?: string | null;
  is_current?: boolean;
  highlights?: string[];
}

export interface EducationHistoryItem {
  id?: string | null;
  degree: string;
  institution: string;
  year?: string | null;
  field_of_study?: string | null;
}

/** Fields accepted by PATCH /api/v1/profile/me */
export interface ProfileUpdate {
  photo_mode?: PhotoMode;
  photo_data?: string;
  verified_profile?: CandidateProfile | null;
  headline?: string;
  current_location?: string;
  visa_status?: string;
  availability?: string;
  linkedin_url?: string;
  target_job_title?: string;
  skills?: string[];
  education?: Record<string, any>[];
  education_history?: EducationHistoryItem[] | Record<string, any>[];
  work_history?: WorkHistoryItem[] | Record<string, any>[];
  phone?: string;
  nationality?: string;
  target_country?: string;
  target_countries?: string[];
  notice_period_days?: number;
  target_company_type?: string;
  target_industry?: string;
  transferable_skills?: string[];
  is_fresher?: boolean;
  portfolio_url?: string;
}

export interface MergeCVResponse {
  merged_roles: number;
  merged_skills: number;
  merged_education: number;
  updated_work_history: Record<string, any>[];
  updated_skills: string[];
  updated_education_history: Record<string, any>[];
}

export interface JobAnalyzePayload {
  job_title: string;
  company: string;
  jd_text: string;
  source_url: string;
}

export interface PreparedAsset {
  asset_type: "cv" | "cover_letter" | "prep_pack" | "brief";
  version: number;
  is_current: boolean;
  content_text?: string | null;
  content_json?: Record<string, any> | null;
  ats_score?: number | null;
  created_at: string;
}

export type ContactVerificationTier =
  | "source_verified"
  | "inferred_unverified"
  | "domain_mx_only"
  | "unavailable";

export interface JobApplication {
  id: string;
  status: "analyzing" | "matched" | "preparing" | "package_ready" | "outreach_sent" | "failed";
  fit_score?: number | null;
  job_fit_score?: number | null;
  ats_keyword_coverage?: number | null;
  baseline_ats_score?: number | null;
  tailored_ats_score?: number | null;
  score_status?: ScoreStatus;
  matched_keywords?: string[];
  matched_skills: string[];
  missing_skills: string[];
  predicted_assessments: Array<{ type: string; description?: string }>;
  line_manager_info?: {
    name?: string | null;
    manager_name?: string | null;
    title: string;
    linkedin_url?: string | null;
    linkedin_profile_url?: string | null;
    linkedin_search_url?: string | null;
    official_careers_url?: string | null;
    email?: string | null;
    manager_email?: string | null;
    contact_status?: string | null;
    verification_tier?: ContactVerificationTier | null;
    mx_valid?: boolean | null;
    mx_status_label?: string | null;
    email_pattern?: string | null;
    verification_status?: string | null;
    whatsapp?: string | null;
    outreach_sent_at?: string | null;
    is_fallback?: boolean;
    requires_payment?: boolean;
    price?: number;
    credit_refunded?: boolean;
    note?: string | null;
  } | null;
  has_unlocked_manager?: boolean;
  is_unlocked?: boolean;
  unlocked_at?: string | null;
  application_status?: "unlocked" | "applied" | "followup_sent" | "interview" | "offer";
  applied_at?: string | null;
  followup_due?: boolean;
  revision_count?: number;
  has_manager_addon?: boolean;
  apply_url?: string | null;
  job_posting?: {
    job_title: string;
    company_name: string;
    source_url?: string;
  };
  created_at: string;
}

export interface ApplicationDetail extends JobApplication {
  assets: PreparedAsset[];
}

export interface ManagerPreviewResponse {
  name?: string | null;
  manager_name?: string | null;
  title: string;
  contact_status?: string | null;
  verification_tier?: ContactVerificationTier | null;
  official_careers_url?: string | null;
  linkedin_search_url?: string | null;
  is_fallback: boolean;
  note?: string | null;
  has_unlocked_manager?: boolean;
}

export interface LineManagerFindResponse {
  name?: string | null;
  manager_name?: string | null;
  title: string;
  linkedin_url: string | null;
  linkedin_profile_url?: string | null;
  linkedin_search_url?: string | null;
  official_careers_url?: string | null;
  email: string | null;
  manager_email?: string | null;
  contact_status?: string | null;
  verification_tier?: ContactVerificationTier | null;
  mx_valid?: boolean | null;
  mx_status_label?: string | null;
  email_pattern?: string | null;
  verification_status?: string | null;
  is_fallback?: boolean;
  requires_payment?: boolean;
  price?: number;
  note?: string | null;
}

export interface InstantMatchItem {
  job_title: string;
  company_name: string;
  location: string;
  platform: string;
  ats_fit_estimate?: number | null;
  job_fit_score?: number | null;
  ats_keyword_coverage?: number | null;
  score_status?: ScoreStatus;
  decision_maker_title: string;
  decision_maker_preview: string;
  outreach_subject: string;
  outreach_preview: string;
  why_fit: string;
  source_board?: string | null;
  posted_date?: string | null;
  work_mode?: string | null;
  salary_range?: string | null;
  description_snippet?: string | null;
  full_description?: string | null;
  company_careers_url?: string | null;
  apply_url_masked?: boolean;
}

export interface InstantMatchResponse {
  source: string;
  candidate_name?: string | null;
  inferred_role: string;
  inferred_skills: string[];
  linkedin_url?: string | null;
  company_name?: string | null;
  enrichment_sources?: string[];
  total_matches: number;
  matches: InstantMatchItem[];
}

export interface LinkedInPipelineResponse {
  linkedin_url: string;
  linkedin_slug: string;
  candidate_name: string;
  inferred_role: string;
  inferred_skills: string[];
  enrichment_sources: string[];
  decision_gate_passed: boolean;
  vacancies_found: number;
  jobs: HunterJob[];
  line_manager?: {
    name?: string;
    title?: string;
    linkedin_url?: string;
    email?: string;
    is_fallback?: boolean;
  } | null;
  email_verification_status?: string | null;
  outreach_subject?: string | null;
  outreach_body?: string | null;
  dispatch_result?: { sent?: boolean; provider?: string } | null;
  connector_status: Record<string, boolean>;
  message: string;
}

export interface ManagerUnlockResponse {
  name?: string | null;
  manager_name?: string | null;
  title: string;
  linkedin_url?: string | null;
  linkedin_profile_url?: string | null;
  linkedin_search_url?: string | null;
  official_careers_url?: string | null;
  email?: string | null;
  manager_email?: string | null;
  contact_status?: string | null;
  verification_tier?: ContactVerificationTier | null;
  mx_valid?: boolean | null;
  mx_status_label?: string | null;
  email_pattern?: string | null;
  verification_status?: string | null;
  drafted_message: string;
  followup_message?: string | null;
  is_fallback: boolean;
  credit_refunded?: boolean;
  message?: string | null;
  transaction_id?: string | null;
}

export interface CommunityPost {
  id: string;
  user_id: string;
  title: string;
  company: string;
  description: string;
  location?: string | null;
  created_at: string;
}

export interface CommunityPostCreate {
  title: string;
  company: string;
  description: string;
  location?: string;
}

export interface SupportTicket {
  id: string;
  user_id: string;
  user_email?: string;
  application_id?: string | null;
  unlock_transaction_id?: string | null;
  subject: string;
  message: string;
  status: string;
  admin_notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SupportTicketCreate {
  subject: string;
  message: string;
  application_id?: string;
  transaction_id?: string;
}

export interface SupportTicketResolve {
  admin_notes?: string;
  refund: boolean;
}

export interface ApplicationUnlockResponse {
  application_id: string;
  is_unlocked: boolean;
  is_free: boolean;
  free_unlocks_used: number;
  apply_url?: string | null;
  has_manager_addon: boolean;
  payment_required: boolean;
  checkout_url?: string | null;
  wallet_balance: number;
  message: string;
}

export interface TopUpPayload {
  tier: string;
  provider?: PaymentProvider | "dodo" | "paddle" | "stripe" | "tap";
}

export interface CheckoutPayload {
  plan_type: PlanType | "starter" | "pro_monthly";
  provider: PaymentProvider | "dodo" | "paddle" | "stripe" | "tap";
  amount: number;
  currency: string;
  credits: number;
  purchase_tier?: string;
  application_id?: string | null;
  add_manager?: boolean;
  return_path?: string | null;
}

export interface CheckoutResponse {
  checkout_url: string;
  transaction_id: string;
  provider: string;
}

export interface AdminUserItem {
  id: string;
  email: string;
  credits: number;
  vacancy_credits?: number;
  contact_credits?: number;
  is_admin: boolean;
  is_super_admin?: boolean;
  role?: string;
  subscription_tier: string;
  created_at?: string;
  flashedGreen?: boolean;
}

export interface AdminActivityEvent {
  id: string;
  event_type: string;
  user_id?: string | null;
  user_email?: string | null;
  actor_user_id?: string | null;
  actor_email?: string | null;
  page_path?: string | null;
  country?: string | null;
  city?: string | null;
  created_at: string;
  expires_at?: string | null;
}

export interface AdminFunnelSummary {
  window_days: number;
  match_completed: number;
  signup_completed: number;
  first_pack_generated: number;
  checkout_started: number;
  payment_succeeded: number;
  pack_downloaded: number;
  match_to_signup_pct: number;
  signup_to_first_pack_pct: number;
  checkout_to_payment_pct: number;
}

export interface AdminSystemMonitorError {
  id: string;
  timestamp: string;
  route: string;
  method: string;
  status_code: number;
  error_type: string;
  message: string;
  duration_ms: number | null;
  resolved: boolean;
  resolved_at: string | null;
  source: string;
  context: string | null;
}

export interface AdminSystemMonitorSnapshot {
  status: string;
  timestamp: string;
  uptime_seconds: number;
  process: {
    pid: number;
    platform: string;
    python_version: string;
    threads: number;
    memory_mb: number | null;
    cpu_percent: number | null;
  };
  database: {
    status: string;
    latency_ms: number;
    error?: string;
  };
  connectors: Record<string, boolean>;
  traffic: {
    total_requests: number;
    avg_latency_ms: number;
    slow_requests: number;
    slow_requests_last_5m: number;
    requests_last_minute: number;
    slow_threshold_ms: number;
    heavy_traffic_spike: boolean;
    server_errors: number;
    client_errors: number;
    bot_failures: number;
  };
  spikes: {
    heavy_traffic: boolean;
    error_burst: boolean;
    slow_requests_last_5m: number;
    errors_last_5m: number;
  };
  errors: {
    open: number;
    resolved: number;
    total: number;
    capacity: number;
    items: AdminSystemMonitorError[];
  };
}

export interface AdminCandidateProfile {
  id: string;
  email: string;
  created_at: string;
  profile: ProfileResponse | null;
  applications: ApplicationDetail[];
}

export interface AdminUserUpdatePayload {
  credits_to_add?: number;
  is_admin?: boolean;
}

export interface ReviewCommentItem {
  id: string;
  review_id: string;
  user_id: string;
  display_name: string;
  role_badge?: string | null;
  comment_text: string;
  created_at: string;
}

export interface UserReviewItem {
  id: string;
  user_id: string;
  display_name: string;
  target_role: string;
  city: string;
  rating: number;
  comment_text: string;
  is_featured: boolean;
  created_at: string;
  comments: ReviewCommentItem[];
}

export interface PublicReviewsResponse {
  average_rating: number;
  total_reviews: number;
  featured_count: number;
  reviews: UserReviewItem[];
}

export interface CreateReviewPayload {
  display_name?: string;
  target_role: string;
  city: string;
  rating: number;
  comment_text: string;
}

export interface CreateReviewCommentPayload {
  display_name?: string;
  comment_text: string;
}

export interface AuthResponse {
  access_token?: string | null;
  refresh_token?: string | null;
  token_type?: string;
  expires_in_minutes?: number;
  is_admin?: boolean;
  is_super_admin?: boolean;
  role?: string;
  is_new_user?: boolean;
  requires_otp?: boolean;
  email?: string;
  message?: string;
  dev_otp?: string | null;
}


export interface MatchedJobVacancy {
  id: string;
  job_title: string;
  company_name: string;
  platform: string;
  location: string;
  posted_at: string;
  ats_fit_score?: number | null;
  job_fit_score?: number | null;
  ats_keyword_coverage?: number | null;
  score_status?: ScoreStatus;
  salary_range?: string;
  source_url: string;
  company_careers_url?: string;
  required_skills: string[];
  transferable_strengths: string[];
  description_snippet: string;
  full_description: string;
  hiring_manager_teaser?: string;
}

export interface MatchedJobsResponse {
  candidate_name: string;
  candidate_headline: string;
  total_matched: number;
  vacancies: MatchedJobVacancy[];
}

export interface CandidateOverridePayload {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  target_job_title: string;
  raw_cv_text: string;
  skills: string[];
  experience_summary?: string | null;
  photo_mode?: PhotoMode;
  photo_data?: string | null;
  verified_profile?: CandidateProfile | null;
}

export interface AdminProxyParseResponse {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  target_job_title: string;
  raw_cv_text: string;
  skills: string[];
  experience_summary?: string | null;
  verified_profile?: CandidateProfile | null;
  warnings?: string[];
}

export interface AdminProxySearchRequest {
  target_job_title: string;
  location?: string;
  worldwide?: boolean;
  skills?: string[];
  limit?: number;
}

export interface AdminProxyGenerateRequest {
  job_title: string;
  company_name: string;
  location?: string;
  job_description?: string;
  apply_url?: string;
  source?: string;
  include_manager_addon?: boolean;
  language?: "en" | "ar" | "bilingual";
  delivery_email?: string | null;
  candidate_override: CandidateOverridePayload;
}

export interface DiscoveryGeneratePayload {
  job_title: string;
  company_name: string;
  job_description?: string;
  source_url?: string | null;
  publisher?: string | null;
  location?: string | null;
  add_manager?: boolean;
  provider?: "dodo" | "paddle" | "stripe" | "tap";
  language?: "en" | "ar" | "bilingual";
  delivery_email?: string | null;
  candidate_override?: CandidateOverridePayload | null;
  cv_visa_label?: string | null;
  cv_availability?: string | null;
  cv_languages?: string | null;
  confirmed_skills?: string[];
}

export interface GratuitySalaryEstimateRequest {
  basic_salary_aed: number;
  years_of_service: number;
  contract_type?: string;
  target_role?: string;
  target_country?: string;
  experience_level?: string;
}

export interface GratuitySalaryEstimateResponse {
  basic_salary_aed: number;
  years_of_service: number;
  contract_type: string;
  daily_basic_wage_aed: number;
  first_five_years_aed: number;
  post_five_years_aed: number;
  total_gratuity_aed: number;
  capped_at_two_years: boolean;
  legal_note: string;
  salary_benchmark: {
    target_role: string;
    target_country: string;
    monthly_total_low_aed: number;
    monthly_total_high_aed: number;
    monthly_midpoint_aed: number;
    basic_salary_aed: number;
    housing_allowance_aed: number;
    transport_allowance_aed: number;
    benchmark_range_aed: string;
    recommended_split: string;
    counter_offer_script: string;
  };
}

export interface DiscoveryGenerateResponse {
  application_id: string;
  status: string;
  is_unlocked: boolean;
  is_free: boolean;
  free_unlocks_used: number;
  application_status?: "unlocked" | "applied" | "followup_sent" | "interview" | "offer";
  applied_at?: string | null;
  language?: "en" | "ar" | "bilingual";
  apply_url?: string | null;
  has_manager_addon: boolean;
  payment_required: boolean;
  checkout_url?: string | null;
  wallet_balance: number;
  fit_score?: number | null;
  job_fit_score?: number | null;
  ats_keyword_coverage?: number | null;
  baseline_ats_score?: number | null;
  tailored_ats_score?: number | null;
  score_status?: ScoreStatus;
  matched_keywords?: string[];
  added_keywords?: string[];
  diff_highlights?: string[];
  matched_skills: string[];
  missing_skills: string[];
  suggested_skills?: string[];
  assets: PreparedAsset[];
  revision_count?: number;
  revisions_remaining?: number;
  verification_warnings?: string[];
  unlocked_at?: string | null;
  visa_feasibility_note?: string | null;
  company_brief_cached?: boolean;
  line_manager?: {
    name?: string | null;
    manager_name?: string | null;
    title?: string;
    linkedin_url?: string | null;
    linkedin_profile_url?: string | null;
    linkedin_search_url?: string | null;
    official_careers_url?: string | null;
    email?: string | null;
    manager_email?: string | null;
    contact_status?: string | null;
    verification_tier?: ContactVerificationTier | null;
    mx_valid?: boolean | null;
    mx_status_label?: string | null;
    email_pattern?: string | null;
    verification_status?: string | null;
    credit_refunded?: boolean;
  } | null;
  drafted_message?: string | null;
  followup_message?: string | null;
  delivery_email?: string | null;
  message: string;
}

export interface SimulatorQuestionItem {
  index: number;
  category: string;
  question: string;
}

export interface SimulatorEvaluationItem {
  question_index: number;
  question: string;
  answer_text: string;
  audio_duration_seconds?: number | null;
  score: number;
  strengths: string[];
  improvement_tip: string;
  star_rewrite: string;
}

export interface SimulatorSummary {
  overall_score: number;
  readiness_label: string;
  clarity_score: number;
  confidence_score: number;
  executive_summary: string;
  evaluations: SimulatorEvaluationItem[];
}

export interface SimulatorStartResponse {
  session_id: string;
  application_id?: string | null;
  target_role: string;
  company_name: string;
  difficulty: string;
  total_questions: number;
  current_question_number: number;
  current_question: SimulatorQuestionItem;
  questions: SimulatorQuestionItem[];
  status: string;
}

export interface SimulatorAnswerResponse {
  session_id: string;
  question_index: number;
  evaluation: SimulatorEvaluationItem;
  is_completed: boolean;
  total_questions: number;
  current_question_number: number;
  next_question?: SimulatorQuestionItem | null;
  overall_score?: number | null;
  summary?: SimulatorSummary | null;
}

export interface SimulatorSessionResponse {
  session_id: string;
  application_id?: string | null;
  target_role: string;
  company_name: string;
  difficulty: string;
  status: string;
  total_questions: number;
  current_question_number: number;
  current_question?: SimulatorQuestionItem | null;
  questions: SimulatorQuestionItem[];
  evaluations: SimulatorEvaluationItem[];
  overall_score?: number | null;
  summary?: SimulatorSummary | null;
}

export interface HunterJob {
  job_title: string;
  company_name: string;
  job_url?: string;
  apply_url?: string;
  external_job_id?: string | null;
  source_board?: string | null;
  source_badge?: string | null;
  work_mode?: string | null;
  job_description: string;
  publisher: string;
  posted_date?: string;
  location?: string;
  is_unlocked?: boolean;
  vacancy_status?: "Open" | "Expired" | "Unverified";
  verified_live_at?: string | null;
  verified_live_label?: string | null;
  eligibility_tier?: "likely_eligible" | "uncertain" | "restricted" | string | null;
  expat_eligibility_badge?: string | null;
  visa_feasibility_note?: string | null;
  warning_flags?: string[];
  match_rationale?: string | null;
  company_careers_url?: string | null;
}

export class ApiStructuredError extends Error {
  status: number;
  code?: string;
  redirectTo?: string;
  suggestedSkills?: string[];
  detail?: unknown;

  constructor(
    message: string,
    options: {
      status: number;
      code?: string;
      redirectTo?: string;
      suggestedSkills?: string[];
      detail?: unknown;
    }
  ) {
    super(message);
    this.name = "ApiStructuredError";
    this.status = options.status;
    this.code = options.code;
    this.redirectTo = options.redirectTo;
    this.suggestedSkills = options.suggestedSkills;
    this.detail = options.detail;
    Object.setPrototypeOf(this, ApiStructuredError.prototype);
  }
}

class ApiClient {
  private token: string | null = null;
  private refreshToken: string | null = null;

  constructor() {
    this.hydrateToken();
  }

  private hydrateToken(): void {
    if (typeof window !== "undefined") {
      const legacyToken = localStorage.getItem("fexr_token");
      const legacyRefresh = localStorage.getItem("fexr_refresh_token");
      this.token = localStorage.getItem("flexir_token") || legacyToken;
      this.refreshToken = localStorage.getItem("flexir_refresh_token") || legacyRefresh;
      if (this.token && !localStorage.getItem("flexir_token")) {
        localStorage.setItem("flexir_token", this.token);
      }
      if (this.refreshToken && !localStorage.getItem("flexir_refresh_token")) {
        localStorage.setItem("flexir_refresh_token", this.refreshToken);
      }
    }
  }

  public getToken(): string | null {
    if (!this.token && typeof window !== "undefined") {
      this.hydrateToken();
    }
    return this.token;
  }

  public getRefreshToken(): string | null {
    if (!this.refreshToken && typeof window !== "undefined") {
      this.hydrateToken();
    }
    return this.refreshToken;
  }

  public setToken(token: string, refreshToken?: string): void {
    this.token = token;
    if (typeof window !== "undefined") {
      localStorage.setItem("flexir_token", token);
      localStorage.removeItem("fexr_token");
      if (refreshToken) {
        this.refreshToken = refreshToken;
        localStorage.setItem("flexir_refresh_token", refreshToken);
        localStorage.removeItem("fexr_refresh_token");
      }
    }
  }

  public clearToken(): void {
    this.token = null;
    this.refreshToken = null;
    if (typeof window !== "undefined") {
      localStorage.removeItem("flexir_token");
      localStorage.removeItem("flexir_refresh_token");
      localStorage.removeItem("fexr_token");
      localStorage.removeItem("fexr_refresh_token");
    }
  }

  private refreshPromise: Promise<string | null> | null = null;
  private slowRequestCount = 0;

  private async fetchWithColdStartMonitor(url: string, options: RequestInit = {}): Promise<Response> {
    let triggeredSlow = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;

    if (typeof window !== "undefined") {
      timerId = setTimeout(() => {
        triggeredSlow = true;
        this.slowRequestCount += 1;
        window.dispatchEvent(new CustomEvent("flexir:cold-start", { detail: { active: true } }));
      }, 3500);
    }

    try {
      return await fetch(url, options);
    } finally {
      if (timerId !== null) {
        clearTimeout(timerId);
      }
      if (triggeredSlow && typeof window !== "undefined") {
        this.slowRequestCount = Math.max(0, this.slowRequestCount - 1);
        if (this.slowRequestCount === 0) {
          window.dispatchEvent(new CustomEvent("flexir:cold-start", { detail: { active: false } }));
        }
      }
    }
  }

  public isAuthenticated(): boolean {
    return !!this.getToken();
  }

  public async refreshSession(): Promise<string | null> {
    if (this.refreshPromise) {
      return this.refreshPromise;
    }

    this.refreshPromise = (async () => {
      const currentRefresh = this.getRefreshToken();
      if (!currentRefresh) {
        return null;
      }

      try {
        const refreshRes = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: currentRefresh.trim() }),
        });

        if (refreshRes.ok) {
          const data: AuthResponse = await refreshRes.json();
          if (data.access_token) {
            this.setToken(data.access_token, data.refresh_token || undefined);
            return data.access_token;
          }
        }
      } catch (err) {
        console.error("Automatic session refresh failed:", err);
      } finally {
        this.refreshPromise = null;
      }
      return null;
    })();

    return this.refreshPromise;
  }

  private async buildApiError(response: Response, fallback: string): Promise<ApiStructuredError> {
    const errorData: Record<string, unknown> = await response.json().catch(() => ({}));
    const rawDetail = errorData.detail;

    let message = "";
    if (typeof rawDetail === "string" && rawDetail.trim()) {
      message = rawDetail;
    } else if (Array.isArray(rawDetail)) {
      const joined = rawDetail
        .map((item: unknown) => {
          if (typeof item === "string") return item;
          if (item && typeof item === "object") {
            const rec = item as Record<string, unknown>;
            const field = Array.isArray(rec.loc) ? rec.loc.slice(1).join(".") : "";
            const itemMsg =
              (typeof rec.msg === "string" && rec.msg) ||
              (typeof rec.message === "string" && rec.message) ||
              JSON.stringify(item);
            return field ? `${field}: ${itemMsg}` : itemMsg;
          }
          return String(item);
        })
        .join(" | ");
      if (joined) message = joined;
    } else if (rawDetail && typeof rawDetail === "object") {
      const detailObj = rawDetail as Record<string, unknown>;
      message =
        (typeof detailObj.msg === "string" && detailObj.msg) ||
        (typeof detailObj.message === "string" && detailObj.message) ||
        JSON.stringify(rawDetail);
    }

    if (!message) {
      message =
        (typeof errorData.message === "string" && errorData.message) ||
        fallback ||
        `API Error (${response.status}): ${response.statusText}`;
    }

    const structuredSource =
      rawDetail && typeof rawDetail === "object" && !Array.isArray(rawDetail)
        ? (rawDetail as Record<string, unknown>)
        : errorData;

    const code = typeof structuredSource.code === "string" ? structuredSource.code : undefined;
    const redirectTo =
      typeof structuredSource.redirect_to === "string"
        ? structuredSource.redirect_to
        : typeof structuredSource.redirectTo === "string"
          ? structuredSource.redirectTo
          : undefined;
    const rawSkills = structuredSource.suggested_skills ?? structuredSource.suggestedSkills;
    const suggestedSkills = Array.isArray(rawSkills)
      ? rawSkills.filter((skill): skill is string => typeof skill === "string" && skill.trim().length > 0)
      : undefined;

    return new ApiStructuredError(message, {
      status: response.status,
      code,
      redirectTo,
      suggestedSkills,
      detail: rawDetail !== undefined ? rawDetail : errorData,
    });
  }

  private async extractErrorMessage(response: Response, fallback: string): Promise<string> {
    const apiError = await this.buildApiError(response, fallback);
    return apiError.message;
  }

  private async fetchWithAuthRetry(
    targetUrl: string,
    options: RequestInit = {},
    monitorColdStart: boolean = false
  ): Promise<Response> {
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string>),
    };
    const token = this.getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const doFetch = (reqHeaders: Record<string, string>) =>
      monitorColdStart
        ? this.fetchWithColdStartMonitor(targetUrl, { ...options, headers: reqHeaders })
        : fetch(targetUrl, { ...options, headers: reqHeaders });

    let response = await doFetch(headers);
    if (response.status === 401) {
      const newAccessToken = await this.refreshSession();
      if (newAccessToken) {
        headers["Authorization"] = `Bearer ${newAccessToken}`;
        response = await fetch(targetUrl, { ...options, headers });
      }
      if (response.status === 401) {
        this.clearToken();
        if (typeof window !== "undefined" && !window.location.pathname.includes("/login")) {
          const returnTo = `${window.location.pathname}${window.location.search}`;
          window.location.href = `/login?expired=true&next=${encodeURIComponent(returnTo)}`;
          return new Promise<never>(() => {});
        }
      }
    }
    return response;
  }

  private filenameFromDisposition(response: Response, fallback: string): string {
    const cd = response.headers.get("content-disposition") || "";
    const match = /filename\*?=(?:UTF-8''|")?([^";\n]+)/i.exec(cd);
    if (match && match[1]) {
      const raw = match[1].replace(/"$/, "").trim();
      try {
        return decodeURIComponent(raw);
      } catch {
        return raw;
      }
    }
    return fallback;
  }

  private triggerBlobDownload(blob: Blob, filename: string): void {
    const blobUrl = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => window.URL.revokeObjectURL(blobUrl), 1500);
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string>),
    };

    const token = this.getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const cleanEndpoint = endpoint.startsWith("/") ? endpoint : `/${endpoint}`;
    const targetUrl = `${API_BASE_URL}${cleanEndpoint}`;

    let response = await this.fetchWithColdStartMonitor(targetUrl, {
      ...options,
      headers,
    });

    const isPublicAuthRoute = [
      "/auth/login",
      "/auth/login/json",
      "/auth/register",
      "/auth/refresh",
      "/auth/logout",
      "/auth/request-otp",
      "/auth/verify-otp",
      "/auth/google",
    ].includes(cleanEndpoint);

    if (response.status === 401 && !isPublicAuthRoute) {
      const newAccessToken = await this.refreshSession();
      if (newAccessToken) {
        headers["Authorization"] = `Bearer ${newAccessToken}`;
        response = await fetch(targetUrl, { ...options, headers });
        if (response.ok) {
          if (response.status === 204) return {} as T;
          return response.json();
        }
      }

      // Only clear session & redirect if the request is still unauthorized (401)
      if (response.status === 401) {
        this.clearToken();
        if (typeof window !== "undefined" && !window.location.pathname.includes("/login")) {
          const returnTo = `${window.location.pathname}${window.location.search}`;
          window.location.href = `/login?expired=true&next=${encodeURIComponent(returnTo)}`;
          return new Promise<never>(() => {});
        }
      }
    }

    if (!response.ok) {
      throw await this.buildApiError(
        response,
        `API Error (${response.status}): ${response.statusText}`
      );
    }

    if (response.status === 204) {
      return {} as T;
    }

    return response.json();
  }

  async register(email: string, password: string, referralCode?: string | null): Promise<AuthResponse> {
    const payload: Record<string, string> = {
      email: email.trim().toLowerCase(),
      password,
    };
    const storedRef =
      (referralCode || (typeof window !== "undefined" ? localStorage.getItem("flexir_referral_code") : "") || "").trim();
    if (storedRef) {
      payload.referral_code = storedRef.toUpperCase();
    }
    const res = await this.request<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (res.access_token) {
      this.setToken(res.access_token, res.refresh_token || undefined);
      if (typeof window !== "undefined") localStorage.removeItem("flexir_referral_code");
    }
    return res;
  }

  async login(email: string, password: string): Promise<AuthResponse> {
    const res = await this.request<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
    });
    if (res.access_token) {
      this.setToken(res.access_token, res.refresh_token || undefined);
    }
    return res;
  }

  async requestOtp(email: string): Promise<{ message: string; email: string; dev_otp?: string }> {
    return this.request<{ message: string; email: string; dev_otp?: string }>("/auth/request-otp", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase() }),
    });
  }

  async verifyOtp(
    email: string,
    code: string,
    password?: string,
    referralCode?: string | null
  ): Promise<AuthResponse> {
    const payload: Record<string, string> = {
      email: email.trim().toLowerCase(),
      code: code.trim(),
    };
    if (password && password.length >= 6) {
      payload.password = password;
    }
    const storedRef =
      (referralCode || (typeof window !== "undefined" ? localStorage.getItem("flexir_referral_code") : "") || "").trim();
    if (storedRef) {
      payload.referral_code = storedRef.toUpperCase();
    }
    const res = await this.request<AuthResponse>("/auth/verify-otp", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (res.access_token) {
      this.setToken(res.access_token, res.refresh_token || undefined);
      if (typeof window !== "undefined") localStorage.removeItem("flexir_referral_code");
    }
    return res;
  }

  async loginWithGoogle(token: string, referralCode?: string | null): Promise<AuthResponse> {
    const payload: Record<string, string> = { token };
    const storedRef =
      (referralCode || (typeof window !== "undefined" ? localStorage.getItem("flexir_referral_code") : "") || "").trim();
    if (storedRef) {
      payload.referral_code = storedRef.toUpperCase();
    }
    const res = await this.request<AuthResponse>("/auth/google", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (res.access_token) {
      this.setToken(res.access_token, res.refresh_token || undefined);
      if (typeof window !== "undefined") localStorage.removeItem("flexir_referral_code");
    }
    return res;
  }

  async logout(): Promise<void> {
    const currentRefresh = this.getRefreshToken();
    if (currentRefresh) {
      try {
        await fetch(`${API_BASE_URL}/auth/logout`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: currentRefresh }),
        });
      } catch {
        // Ignore network failure during logout
      }
    }
    this.clearToken();
    if (typeof window !== "undefined") {
      window.location.href = "/login";
    }
  }

  async getMe(): Promise<UserResponse> {
    return this.request<UserResponse>("/auth/me");
  }

  async recordPageView(pagePath: string): Promise<void> {
    await this.request("/analytics/page-view", {
      method: "POST",
      body: JSON.stringify({ page_path: pagePath }),
    });
  }

  async recordFunnelEvent(
    eventType:
      | "match_completed"
      | "signup_completed"
      | "first_pack_generated"
      | "checkout_started"
      | "payment_succeeded"
      | "pack_downloaded",
    pagePath?: string,
    country?: string
  ): Promise<void> {
    try {
      await this.request("/analytics/event", {
        method: "POST",
        body: JSON.stringify({
          event_type: eventType,
          page_path: pagePath || null,
          country: country || null,
        }),
      });
    } catch {
      // Non-blocking telemetry
    }
  }

  async getIntakeQuestions(): Promise<QuestionItem[]> {
    return this.request<QuestionItem[]>("/intake/questions");
  }

  async parseCV(file: File): Promise<CVParseResult> {
    return this.parseCv(file);
  }

  async parseCv(file: File): Promise<CVParseResult> {
    const formData = new FormData();
    formData.append("file", file);

    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/intake/parse-cv`,
      { method: "POST", body: formData },
      true
    );

    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Failed to parse CV."));
    }

    return response.json();
  }

  async parseCvVerified(
    file: File,
    options?: { photoData?: string | null; photoMode?: PhotoMode }
  ): Promise<ParseCVResponse> {
    const formData = new FormData();
    formData.append("file", file);
    if (options?.photoData) {
      formData.append("photo_data", options.photoData);
    }
    if (options?.photoMode) {
      formData.append("photo_mode", options.photoMode);
    }

    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/intake/parse-cv/verified`,
      { method: "POST", body: formData },
      true
    );

    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Failed to verify CV details."));
    }

    return response.json();
  }

  async submitIntake(payload: ProfileIntakePayload): Promise<ProfileResponse> {
    return this.request<ProfileResponse>("/intake/submit", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getProfile(): Promise<ProfileResponse> {
    return this.request<ProfileResponse>("/intake/profile");
  }

  async getPreferences(): Promise<NotificationPreferences> {
    return this.request<NotificationPreferences>("/users/me/preferences");
  }

  async updatePreferences(
    preferences: Partial<NotificationPreferences>
  ): Promise<NotificationPreferences> {
    return this.request<NotificationPreferences>("/users/me/preferences", {
      method: "PATCH",
      body: JSON.stringify(preferences),
    });
  }

  async deleteAccount(): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>("/users/me", {
      method: "DELETE",
    });
  }

  async analyzeJob(payload: JobAnalyzePayload): Promise<JobApplication> {
    return this.request<JobApplication>("/applications/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async prepareApplication(applicationId: string): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>(`/applications/${applicationId}/prepare`, {
      method: "POST",
    });
  }

  async listApplications(): Promise<JobApplication[]> {
    return this.request<JobApplication[]>("/applications");
  }

  async getApplicationDetail(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/applications/${applicationId}`);
  }

  async previewLineManager(applicationId: string): Promise<ManagerPreviewResponse> {
    return this.request<ManagerPreviewResponse>(`/applications/${applicationId}/preview-manager`, {
      method: "POST",
    });
  }

  async unlockLineManager(applicationId: string): Promise<ManagerUnlockResponse> {
    return this.request<ManagerUnlockResponse>(`/applications/${applicationId}/unlock-manager`, {
      method: "POST",
    });
  }

  async findLineManager(applicationId: string): Promise<LineManagerFindResponse> {
    return this.request<LineManagerFindResponse>(`/applications/${applicationId}/find-manager`, {
      method: "POST",
    });
  }

  async draftManagerMessage(applicationId: string): Promise<{ message: string; followup_message?: string | null; line_manager: any }> {
    return this.request<{ message: string; followup_message?: string | null; line_manager: any }>(`/applications/${applicationId}/draft-manager-message`, {
      method: "POST",
    });
  }

  async markOutreachSent(
    applicationId: string
  ): Promise<{ status: string; outreach_sent_at: string; message: string }> {
    return this.request<{ status: string; outreach_sent_at: string; message: string }>(
      `/applications/${applicationId}/mark-outreach`,
      {
        method: "POST",
      }
    );
  }

  async deepResearch(payload: { company_name: string; department: string; job_title?: string }): Promise<any> {
    return this.request<any>("/admin/deep-research", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listCommunityPosts(skip: number = 0, limit: number = 20): Promise<CommunityPost[]> {
    return this.request<CommunityPost[]>(`/community/posts?skip=${skip}&limit=${limit}`);
  }

  async createCommunityPost(payload: CommunityPostCreate): Promise<CommunityPost> {
    return this.request<CommunityPost>("/community/posts", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async analyzeCommunityPost(postId: string): Promise<JobApplication> {
    return this.request<JobApplication>(`/community/posts/${postId}/analyze`, {
      method: "POST",
    });
  }

  async createSupportTicket(payload: SupportTicketCreate): Promise<SupportTicket> {
    return this.request<SupportTicket>("/support/ticket", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listMySupportTickets(): Promise<SupportTicket[]> {
    return this.request<SupportTicket[]>("/support/tickets");
  }

  async listAdminSupportTickets(status?: string): Promise<SupportTicket[]> {
    return this.adminGetTickets(status);
  }

  async adminGetUsers(): Promise<AdminUserItem[]> {
    return this.request<AdminUserItem[]>("/admin/users");
  }

  async adminGetActivity(limit = 200): Promise<AdminActivityEvent[]> {
    return this.request<AdminActivityEvent[]>(`/admin/activity?limit=${limit}`);
  }

  async adminGetFunnelSummary(windowDays = 30): Promise<AdminFunnelSummary> {
    return this.request<AdminFunnelSummary>(`/admin/funnel-summary?window_days=${windowDays}`);
  }

  async adminGetSystemMonitor(): Promise<AdminSystemMonitorSnapshot> {
    return this.request<AdminSystemMonitorSnapshot>("/admin/system-monitor");
  }

  async adminResolveSystemMonitorError(
    errorId: string,
    resolved = true
  ): Promise<{ updated: boolean; error: AdminSystemMonitorError }> {
    return this.request<{ updated: boolean; error: AdminSystemMonitorError }>(
      `/admin/system-monitor/errors/${encodeURIComponent(errorId)}/resolve?resolved=${resolved}`,
      { method: "PATCH" }
    );
  }

  async adminClearResolvedSystemMonitorErrors(): Promise<{ cleared: number }> {
    return this.request<{ cleared: number }>("/admin/system-monitor/clear-resolved", {
      method: "POST",
    });
  }

  async adminGetCandidateProfile(userId: string): Promise<AdminCandidateProfile> {
    return this.request<AdminCandidateProfile>(`/admin/users/${userId}/profile`);
  }

  async adminUpdateUser(
    userId: string,
    payload: AdminUserUpdatePayload
  ): Promise<AdminUserItem> {
    return this.request<AdminUserItem>(`/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  async adminPromoteByEmail(email: string): Promise<AdminUserItem> {
    return this.request<AdminUserItem>("/admin/users/promote", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase() }),
    });
  }

  async adminDemoteByEmail(email: string): Promise<AdminUserItem> {
    return this.request<AdminUserItem>("/admin/users/demote", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase() }),
    });
  }

  async adminRemoveAdmin(userId: string): Promise<AdminUserItem> {
    return this.request<AdminUserItem>(`/admin/admins/${userId}`, {
      method: "DELETE",
    });
  }

  async adminGetTickets(status?: string): Promise<SupportTicket[]> {
    const query = status ? `?status_filter=${status}` : "";
    return this.request<SupportTicket[]>(`/admin/support/tickets${query}`);
  }

  async emailPackage(
    applicationId: string
  ): Promise<{ status: string; message: string; application_id: string }> {
    return this.sendPackageEmail(applicationId);
  }

  async sendPackageEmail(
    appId: string
  ): Promise<{ status: string; message: string; application_id: string }> {
    return this.request<{ status: string; message: string; application_id: string }>(
      `/applications/${appId}/email`,
      {
        method: "POST",
      }
    );
  }

  async downloadAssetPdf(
    appId: string,
    assetType: string,
    filename?: string
  ): Promise<void> {
    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/applications/${appId}/download-pdf/${assetType}`,
      { method: "GET" }
    );
    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Failed to download asset PDF."));
    }
    const blob = await response.blob();
    this.triggerBlobDownload(blob, this.filenameFromDisposition(response, filename || `${assetType}.pdf`));
  }

  async downloadAssetDocx(
    appId: string,
    assetType: "cv" | "cover_letter",
    filename?: string
  ): Promise<void> {
    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/applications/${appId}/download-docx/${assetType}`,
      { method: "GET" }
    );
    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Failed to download asset DOCX."));
    }
    const blob = await response.blob();
    this.triggerBlobDownload(blob, this.filenameFromDisposition(response, filename || `${assetType}.docx`));
  }

  async updateApplicationStatus(
    appId: string,
    applicationStatus: "unlocked" | "applied" | "followup_sent" | "interview" | "offer"
  ): Promise<JobApplication> {
    return this.request<JobApplication>(`/applications/${appId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ application_status: applicationStatus }),
    });
  }

  async reviseApplication(
    appId: string,
    language: "en" | "ar" | "bilingual" = "en"
  ): Promise<DiscoveryGenerateResponse> {
    return this.request<DiscoveryGenerateResponse>(`/applications/${appId}/revise`, {
      method: "POST",
      body: JSON.stringify({ language }),
    });
  }

  async resolveSupportTicket(ticketId: string, payload: SupportTicketResolve): Promise<SupportTicket> {
    return this.request<SupportTicket>(`/admin/support/tickets/${ticketId}/resolve`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async confirmPendingCheckout(): Promise<boolean> {
    const id = sessionStorage.getItem("pendingCheckout");
    if (!id) return false;
    for (let attempt = 0; attempt < 10; attempt++) {
      const result = await this.paymentStatus(id).catch(() => null);
      if (sessionStorage.getItem("pendingCheckout") !== id) return false;
      if (result?.settled) {
        sessionStorage.removeItem("pendingCheckout");
        return true;
      }
      if (result?.status === "failed" || result?.status === "refunded") break;
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    return false;
  }

  async paymentMethods(tier: string) {
    return this.request<{ providers: string[] }>(
      `/payments/methods?purchase_tier=${encodeURIComponent(tier)}`
    );
  }

  async paymentStatus(id: string) {
    return this.request<{ settled: boolean; status: string }>(`/payments/transactions/${encodeURIComponent(id)}`);
  }

  async createCheckout(payload: CheckoutPayload): Promise<CheckoutResponse> {
    return this.request<CheckoutResponse>("/payments/checkout", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async unlockApplication(
    applicationId: string,
    payload: { add_manager?: boolean; provider?: "dodo" | "paddle" | "stripe" | "tap" } = {}
  ): Promise<ApplicationUnlockResponse> {
    return this.request<ApplicationUnlockResponse>(`/applications/${applicationId}/unlock`, {
      method: "POST",
      body: JSON.stringify({
        add_manager: payload.add_manager ?? false,
        provider: payload.provider ?? "stripe",
      }),
    });
  }

  async topUpWallet(payload: TopUpPayload): Promise<CheckoutResponse> {
    return this.request<CheckoutResponse>("/payments/topup", {
      method: "POST",
      body: JSON.stringify({
        tier: payload.tier,
        provider: payload.provider ?? "stripe",
      }),
    });
  }

async startVoiceSimulator(payload: {
    application_id?: string;
    target_role?: string;
    company_name?: string;
    job_description?: string;
    difficulty?: string;
  }): Promise<SimulatorStartResponse> {
    return this.request<SimulatorStartResponse>("/simulator/start", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async submitVoiceAnswer(
    sessionId: string,
    payload: { answer_text: string; audio_duration_seconds?: number }
  ): Promise<SimulatorAnswerResponse> {
    return this.request<SimulatorAnswerResponse>(`/simulator/${sessionId}/answer`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getSimulatorSession(sessionId: string): Promise<SimulatorSessionResponse> {
    return this.request<SimulatorSessionResponse>(`/simulator/${sessionId}`);
  }

  async simulateReply(
    applicationId: string,
    payload: { user_message: string; conversation_history: Array<{ role: string; content: string }> }
  ): Promise<{ response: string; application_id: string }> {
    return this.request<{ response: string; application_id: string }>(
      `/applications/${applicationId}/simulate-reply`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  async generateApplicationFromDiscovery(
    payload: DiscoveryGeneratePayload
  ): Promise<DiscoveryGenerateResponse> {
    return this.request<DiscoveryGenerateResponse>("/applications/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async searchJobs(
    query: string,
    country: string = "ae",
    linkedinId?: string,
    company?: string,
    sourceType: string = "all",
    workMode: string = "all"
  ): Promise<HunterJob[]> {
    const searchParams = new URLSearchParams();
    searchParams.set("query", query);
    searchParams.set("country", country);
    if (linkedinId && linkedinId.trim()) searchParams.set("linkedin_id", linkedinId.trim());
    if (company && company.trim()) searchParams.set("company", company.trim());
    if (sourceType && sourceType !== "all") searchParams.set("source_type", sourceType);
    if (workMode && workMode !== "all") searchParams.set("work_mode", workMode);
    return this.request<HunterJob[]>(`/applications/search?${searchParams.toString()}`);
  }

  async runLinkedInPipeline(payload: {
    linkedin_id: string;
    company_name?: string;
    target_role?: string;
    country?: string;
    send_outreach?: boolean;
  }): Promise<LinkedInPipelineResponse> {
    return this.request<LinkedInPipelineResponse>("/applications/pipeline", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getMatchedJobs(params?: {
    query?: string;
    platform?: string;
    location?: string;
  }): Promise<MatchedJobsResponse> {
    const searchParams = new URLSearchParams();
    if (params?.query) searchParams.set("query", params.query);
    if (params?.platform) searchParams.set("platform", params.platform);
    if (params?.location) searchParams.set("location", params.location);
    const qs = searchParams.toString();
    return this.request<MatchedJobsResponse>(`/applications/matched-jobs${qs ? `?${qs}` : ""}`);
  }

  async publicInstantMatch(payload: {
    linkedin_url?: string;
    target_role?: string;
    company_name?: string;
    experience_level?: string;
    work_mode?: string;
    country?: string;
    skills?: string[];
  }): Promise<InstantMatchResponse> {
    return this.request<InstantMatchResponse>("/public/instant-match", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async publicInstantMatchFromResume(
    file: File,
    country: string = "ae",
    workMode: string = "either"
  ): Promise<InstantMatchResponse> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("country", country);
    formData.append("work_mode", workMode);
    const res = await this.fetchWithColdStartMonitor(`${API_BASE_URL}/public/instant-match/from-resume`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed with status ${res.status}`);
    }
    return data as InstantMatchResponse;
  }
  async adminProxyParseCv(file: File): Promise<AdminProxyParseResponse> {
    const formData = new FormData();
    formData.append("file", file);
    const res = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/admin/proxy/parse-cv`,
      { method: "POST", body: formData },
      true
    );
    if (!res.ok) {
      throw new Error(
        await this.extractErrorMessage(res, `Proxy CV parse failed with status ${res.status}`)
      );
    }
    return res.json();
  }

  async adminProxySearchJobs(payload: AdminProxySearchRequest): Promise<HunterJob[]> {
    return this.request<HunterJob[]>("/admin/proxy/search-jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async adminProxyGenerateBundle(payload: AdminProxyGenerateRequest): Promise<DiscoveryGenerateResponse> {
    return this.request<DiscoveryGenerateResponse>("/admin/proxy/generate-bundle", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async estimateGratuityAndSalary(
    payload: GratuitySalaryEstimateRequest
  ): Promise<GratuitySalaryEstimateResponse> {
    return this.request<GratuitySalaryEstimateResponse>("/public/gratuity-estimate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async getPublicReviews(limit: number = 12): Promise<PublicReviewsResponse> {
    return this.request<PublicReviewsResponse>(`/public/reviews?limit=${limit}`);
  }

  async listCommunityReviews(skip: number = 0, limit: number = 25): Promise<UserReviewItem[]> {
    return this.request<UserReviewItem[]>(`/community/reviews?skip=${skip}&limit=${limit}`);
  }

  async createCommunityReview(payload: CreateReviewPayload): Promise<UserReviewItem> {
    return this.request<UserReviewItem>("/community/reviews", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async createReviewComment(
    reviewId: string,
    payload: CreateReviewCommentPayload
  ): Promise<ReviewCommentItem> {
    return this.request<ReviewCommentItem>(`/community/reviews/${reviewId}/comments`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async adminListReviews(skip: number = 0, limit: number = 50): Promise<UserReviewItem[]> {
    return this.request<UserReviewItem[]>(`/admin/reviews?skip=${skip}&limit=${limit}`);
  }

  async adminFeatureReview(reviewId: string, isFeatured?: boolean): Promise<UserReviewItem> {
    return this.request<UserReviewItem>(`/admin/reviews/${reviewId}/feature`, {
      method: "PATCH",
      body: JSON.stringify(
        typeof isFeatured === "boolean" ? { is_featured: isFeatured } : {}
      ),
    });
  }

  async adminDeleteReview(
    reviewId: string
  ): Promise<{ deleted: boolean; review_id: string }> {
    return this.request<{ deleted: boolean; review_id: string }>(
      `/admin/reviews/${reviewId}`,
      {
        method: "DELETE",
      }
    );
  }

  // ---------------------------------------------------------------------------
  // Lifelong Career Profile (/api/v1/profile)
  // ---------------------------------------------------------------------------

  /** GET /profile/me — full lifelong career vault for the signed-in user. */
  async getCareerProfile(): Promise<ProfileResponse> {
    return this.request<ProfileResponse>("/profile/me");
  }

  /** GET /profile/me/cv — free read-only default CV composed from the profile. */
  async getDefaultCv(): Promise<DefaultCVDocument> {
    return this.request<DefaultCVDocument>("/profile/me/cv");
  }

  async emailDefaultCv(): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>("/profile/me/cv/email", {
      method: "POST",
    });
  }

  /**
   * GET /profile/me/cv.pdf — exports the default CV.
   * Returns a payment-required result instead of throwing so the caller can
   * open the checkout modal without parsing an exception message.
   */
  async downloadDefaultCv(): Promise<
    | { status: "downloaded" }
    | { status: "payment_required"; tier: string; amount: number; message: string }
  > {
    const response = await this.fetchWithAuthRetry(`${API_BASE_URL}/profile/me/cv.pdf`, {
      method: "GET",
    });

    if (response.status === 402) {
      const body = await response.json().catch(() => ({}));
      const detail = body?.detail && typeof body.detail === "object" ? body.detail : {};
      return {
        status: "payment_required",
        tier: String(detail.tier || "tier_cv_download_10"),
        amount: Number(detail.amount || 10),
        message: String(
          detail.message || "Unlock CV download once to export it as PDF. Viewing stays free."
        ),
      };
    }

    if (!response.ok) {
      throw new Error(
        await this.extractErrorMessage(response, "We could not prepare your CV download.")
      );
    }

    const blob = await response.blob();
    this.triggerBlobDownload(blob, this.filenameFromDisposition(response, "Candidate_CV.pdf"));

    return { status: "downloaded" };
  }

  /** PATCH /profile/me — partial update of profile, work history and education. */
  async updateProfile(payload: ProfileUpdate): Promise<ProfileResponse> {
    return this.request<ProfileResponse>("/profile/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  /** POST /profile/merge-cv — merge a newly uploaded CV into the existing profile. */
  async mergeProfileCV(file: File): Promise<MergeCVResponse> {
    const formData = new FormData();
    formData.append("file", file);

    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/profile/merge-cv`,
      { method: "POST", body: formData },
      true
    );

    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Failed to merge CV into profile."));
    }

    return response.json();
  }

  /** POST /profile/public — flip public visibility of the white-label candidate card. */
  async togglePublicProfile(): Promise<ProfileResponse> {
    return this.request<ProfileResponse>("/profile/public", {
      method: "POST",
    });
  }

  // ---------------------------------------------------------------------------
  // Recruiter Portal (/api/v1/recruiter)
  // ---------------------------------------------------------------------------

  /** GET /recruiter/me — company profile plus pipeline statistics. */
  async getRecruiterMe(): Promise<RecruiterMe> {
    return this.request<RecruiterMe>("/recruiter/me");
  }

  /** POST /recruiter/onboard — create or update the company profile. */
  async onboardRecruiter(payload: RecruiterProfileUpsert): Promise<RecruiterProfile> {
    return this.request<RecruiterProfile>("/recruiter/onboard", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** GET /recruiter/jobs — list job postings owned by the current recruiter. */
  async listRecruiterJobs(): Promise<RecruiterJob[]> {
    return this.request<RecruiterJob[]>("/recruiter/jobs");
  }

  /** POST /recruiter/jobs — create a job posting. */
  async createRecruiterJob(payload: RecruiterJobCreate): Promise<RecruiterJob> {
    return this.request<RecruiterJob>("/recruiter/jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** GET /recruiter/jobs/{jobId} — job detail with its candidate pipeline. */
  async getRecruiterJob(jobId: string): Promise<RecruiterJobDetail> {
    return this.request<RecruiterJobDetail>(`/recruiter/jobs/${jobId}`);
  }

  /** PATCH /recruiter/jobs/{jobId} — partial update of a job posting. */
  async updateRecruiterJob(
    jobId: string,
    payload: Partial<RecruiterJobCreate>
  ): Promise<RecruiterJob> {
    return this.request<RecruiterJob>(`/recruiter/jobs/${jobId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  /** DELETE /recruiter/jobs/{jobId} — delete a job posting and its pipeline. */
  async deleteRecruiterJob(jobId: string): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>(`/recruiter/jobs/${jobId}`, {
      method: "DELETE",
    });
  }

  /** POST /recruiter/jobs/{jobId}/candidates — invite a user into a pipeline by email. */
  async inviteRecruiterCandidate(
    jobId: string,
    payload: { email: string; note?: string | null }
  ): Promise<RecruiterCandidate> {
    return this.request<RecruiterCandidate>(`/recruiter/jobs/${jobId}/candidates`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  /** PATCH /recruiter/candidates/{linkId} — move a candidate between stages. */
  async updateRecruiterCandidateStage(
    linkId: string,
    payload: { stage: CandidateStage; note?: string | null }
  ): Promise<RecruiterCandidate> {
    return this.request<RecruiterCandidate>(`/recruiter/candidates/${linkId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  /**
   * POST /recruiter/candidates/{linkId}/unlock — reveal a candidate's contact.
   * Costs 1 contact credit. On 402 this resolves to a payment_required result
   * (rather than throwing) so the caller can open the checkout modal directly.
   */
  async unlockRecruiterCandidate(linkId: string): Promise<
    | { status: "unlocked"; candidate: RecruiterCandidate }
    | { status: "payment_required"; message: string }
  > {
    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/recruiter/candidates/${linkId}/unlock`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      }
    );

    if (response.status === 402) {
      const body = await response.json().catch(() => ({}));
      return {
        status: "payment_required",
        message:
          typeof body?.detail === "string"
            ? body.detail
            : "Unlocking a candidate contact costs 1 contact credit.",
      };
    }

    if (!response.ok) {
      throw new Error(
        await this.extractErrorMessage(response, "Could not unlock this candidate.")
      );
    }

    const candidate = (await response.json()) as RecruiterCandidate;
    return { status: "unlocked", candidate };
  }

  // ---------------------------------------------------------------------------
  // 8-Rule ATS CV Builder & /ats-check Engine (/api/v1/ats-check)
  // ---------------------------------------------------------------------------

  async createAtsSession(params: {
    file: File;
    targetRole?: string;
    targetMarket?: string;
    pageMode?: "1-page" | "2-page";
    jobDescription?: string;
  }): Promise<CVSessionResponse> {
    const formData = new FormData();
    formData.append("file", params.file);
    if (params.targetRole?.trim()) formData.append("target_role", params.targetRole.trim());
    formData.append("target_market", params.targetMarket || "UAE/GCC");
    formData.append("page_mode", params.pageMode || "1-page");
    if (params.jobDescription?.trim()) formData.append("job_description", params.jobDescription.trim());

    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/ats-check/sessions`,
      { method: "POST", body: formData },
      false
    );

    if (!response.ok) {
      throw new Error(await this.extractErrorMessage(response, "Could not scan your CV right now."));
    }
    return response.json();
  }

  async getAtsSession(sessionId: string): Promise<CVSessionResponse> {
    return this.request<CVSessionResponse>(`/ats-check/sessions/${encodeURIComponent(sessionId)}`);
  }

  async clarifyAtsSession(
    sessionId: string,
    payload: CVClarifyPayload
  ): Promise<CVSessionResponse> {
    return this.request<CVSessionResponse>(
      `/ats-check/sessions/${encodeURIComponent(sessionId)}/clarify`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  async regenerateAtsSession(
    sessionId: string,
    payload: {
      page_mode?: "1-page" | "2-page";
      target_role?: string;
      target_market?: string;
      job_description?: string;
    }
  ): Promise<CVSessionResponse> {
    return this.request<CVSessionResponse>(
      `/ats-check/sessions/${encodeURIComponent(sessionId)}/regenerate`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  }

  async downloadAtsExport(
    sessionId: string,
    format: "pdf" | "docx",
    pageMode: "1-page" | "2-page"
  ): Promise<void> {
    const ext = format === "docx" ? "docx" : "pdf";
    const response = await this.fetchWithAuthRetry(
      `${API_BASE_URL}/ats-check/sessions/${encodeURIComponent(sessionId)}/export.${ext}?page_mode=${encodeURIComponent(pageMode)}`,
      { method: "GET" },
      false
    );
    if (!response.ok) {
      throw new Error(
        await this.extractErrorMessage(response, `Could not export ${ext.toUpperCase()} right now.`)
      );
    }
    const blob = await response.blob();
    this.triggerBlobDownload(
      blob,
      this.filenameFromDisposition(response, `ATS_Resume.${ext}`)
    );
  }
}

// ---------------------------------------------------------------------------
// Recruiter Portal (/api/v1/recruiter)
// ---------------------------------------------------------------------------

export type RecruiterJobStatus = "draft" | "open" | "paused" | "closed";

export type CandidateStage =
  | "new"
  | "shortlisted"
  | "interview"
  | "offer"
  | "hired"
  | "rejected";

export interface RecruiterProfile {
  id: string;
  company_name: string;
  company_website?: string | null;
  industry?: string | null;
  company_size?: string | null;
  location?: string | null;
  about?: string | null;
  logo_url?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  is_verified: boolean;
  created_at: string;
}

export interface RecruiterStats {
  total_jobs: number;
  open_jobs: number;
  total_candidates: number;
  new_candidates: number;
  shortlisted: number;
  in_interview: number;
  hired: number;
}

export interface RecruiterMe {
  has_profile: boolean;
  role: string;
  profile?: RecruiterProfile | null;
  stats: RecruiterStats;
}

export interface RecruiterProfileUpsert {
  company_name: string;
  company_website?: string | null;
  industry?: string | null;
  company_size?: string | null;
  location?: string | null;
  about?: string | null;
  logo_url?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
}

export interface RecruiterJob {
  id: string;
  title: string;
  company_name: string;
  location?: string | null;
  work_mode: string;
  employment_type: string;
  seniority: string;
  salary_min_aed?: number | null;
  salary_max_aed?: number | null;
  description: string;
  requirements: string[];
  status: RecruiterJobStatus;
  candidate_count: number;
  created_at: string;
}

export interface RecruiterJobCreate {
  title: string;
  location?: string | null;
  work_mode?: string;
  employment_type?: string;
  seniority?: string;
  salary_min_aed?: number | null;
  salary_max_aed?: number | null;
  description: string;
  requirements?: string[];
  status?: RecruiterJobStatus;
}

export interface RecruiterCandidateContact {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  headline?: string | null;
  target_job_title?: string | null;
  skills: string[];
}

export interface RecruiterCandidate {
  id: string;
  job_id: string;
  stage: CandidateStage;
  source: string;
  match_score: number;
  note?: string | null;
  is_unlocked: boolean;
  applied_at?: string | null;
  created_at: string;
  contact?: RecruiterCandidateContact | null;
  contact_locked: boolean;
}

export interface RecruiterJobDetail {
  job: RecruiterJob;
  candidates: RecruiterCandidate[];
}

export const api = new ApiClient();

// ---------------------------------------------------------------------------
// 8-Rule ATS CV Builder & /ats-check Types
// ---------------------------------------------------------------------------

export type ATSControlType =
  | "radio_track"
  | "skill_chips"
  | "date_picker"
  | "number_input"
  | "gcc_contact_update"
  | "linkedin_3_option";

export interface LockedFacts {
  full_name: string;
  phone: string;
  email: string;
  location: string;
  company_names: string[];
  school_names: string[];
  linkedin_url?: string | null;
  portfolio_url?: string | null;
  visa_status?: string | null;
  relocation_tag?: string | null;
}

export interface AuditIssue {
  id: string;
  rule: string;
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  auto_fixed: boolean;
  fix_action_id?: string | null;
}

export interface HITLQuestionOption {
  value: string;
  label: string;
  description?: string | null;
  recommended: boolean;
}

export interface HITLQuestion {
  id: string;
  rule: string;
  control_type: ATSControlType;
  title: string;
  prompt: string;
  required: boolean;
  allow_skip: boolean;
  score_preview_delta: number;
  options: HITLQuestionOption[];
  suggestions: string[];
  current_value?: unknown;
  metadata?: Record<string, unknown>;
}

export interface DimensionScore {
  key: string;
  label: string;
  weight: number;
  before_score: number;
  after_score: number;
  max_score: number;
  notes: string;
}

export interface DeductionCard {
  id: string;
  dimension: string;
  points_lost: number;
  reason: string;
  fix_action_id?: string | null;
  boost_preview?: string | null;
  resolved: boolean;
}

export interface ScoreBreakdown {
  before_total: number;
  after_total: number;
  before_label: string;
  after_label: string;
  ats_invisible_initial: boolean;
  keyword_stuffing_flags: string[];
  dimensions: DimensionScore[];
  deductions: DeductionCard[];
}

export interface CVSessionResponse {
  session_id: string;
  status: string;
  target_role?: string | null;
  target_market: string;
  page_mode: "1-page" | "2-page";
  original_filename?: string | null;
  ocr_rescued: boolean;
  page_count: number;
  words_per_page: number;
  locked_facts: LockedFacts;
  raw_cv: Record<string, unknown>;
  audit_issues: AuditIssue[];
  hitl_questions: HITLQuestion[];
  user_answers: Record<string, unknown>;
  final_cv: Record<string, unknown>;
  score_breakdown: ScoreBreakdown;
  highlight_test_passed: boolean;
  highlight_test_details: Record<string, unknown>;
  ats_extracted_text?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface CVClarifyPayload {
  answers: Record<string, unknown>;
  focus_action_id?: string | null;
  target_role?: string;
  target_market?: string;
  job_description?: string;
  page_mode?: "1-page" | "2-page";
}

