/** Centralized, typed API client for the NewsIntel backend.
 *  Uses the Next.js rewrite proxy (/api/v1 -> backend) in the browser. */

const API_BASE = process.env.NEXT_PUBLIC_API_URL
  ? `${process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "")}/api/v1`
  : "/api/v1";

export const TOKEN_KEY = "newsintel-token";
export const REFRESH_KEY = "abbad-refresh-token";
export const SESSION_EXPIRED_EVENT = "abbad:session-expired";

function storageOf(key: string): Storage | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(key) !== null
    ? window.localStorage
    : window.sessionStorage.getItem(key) !== null
      ? window.sessionStorage
      : null;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY) ?? window.sessionStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  // Refresh tokens live in sessionStorage only (critical fix 5). The
  // localStorage read is a one-time migration fallback for tokens stored
  // there before this change; the next rotation rewrites to session.
  return window.sessionStorage.getItem(REFRESH_KEY) ?? window.localStorage.getItem(REFRESH_KEY);
}

export function setToken(token: string | null, refreshToken?: string | null, remember = true): void {
  if (typeof window === "undefined") return;
  const target = remember ? window.localStorage : window.sessionStorage;
  const other = remember ? window.sessionStorage : window.localStorage;
  if (token) {
    target.setItem(TOKEN_KEY, token);
    other.removeItem(TOKEN_KEY);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
    window.sessionStorage.removeItem(TOKEN_KEY);
  }
  if (refreshToken !== undefined) {
    // Critical fix 5: the long-lived refresh credential is NEVER kept in
    // localStorage (persistent, script-readable across sessions). It goes
    // to sessionStorage only — closing the tab ends the refresh chain
    // even though the short-lived access token may remain for its TTL.
    // Server-side sessions (Redis) make logout/password-change/suspension
    // revoke it for real; storage is no longer the trust boundary.
    window.localStorage.removeItem(REFRESH_KEY);
    if (refreshToken) {
      window.sessionStorage.setItem(REFRESH_KEY, refreshToken);
    } else {
      window.sessionStorage.removeItem(REFRESH_KEY);
    }
  }
}

/** Whether the access token currently sits in the persistent tier. */
function accessTokenRemembered(): boolean {
  return typeof window !== "undefined" && storageOf(TOKEN_KEY) === window.localStorage;
}

export function clearTokens(): void {
  setToken(null, null);
}

let refreshInFlight: Promise<RefreshOutcome> | null = null;  // Batch 78: tri-state refresh

/** Silent access-token rotation (Part 22): exchange the stored refresh
 *  token for a fresh pair. The access token keeps its remember-me tier;
 *  the rotated refresh token is stored in sessionStorage only and the
 *  presented one is consumed server-side (one-time rotation). */
export type RefreshOutcome = "ok" | "rejected" | "transient";

/** Batch 78: tri-state refresh. "transient" = network error / timeout /
 *  5xx while the free-tier backend sleeps or restarts — the session must
 *  survive that (previously any failed refresh wiped the tokens and the
 *  platform appeared to "disconnect suddenly" mid-session). Only a
 *  definitive 401/403 from the refresh endpoint means session death. */
export function refreshAccessTokenDetailed(): Promise<RefreshOutcome> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async (): Promise<RefreshOutcome> => {
    const refresh = getRefreshToken();
    if (!refresh) return "rejected";
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 30000);
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
        signal: ctrl.signal,
      });
      if (res.ok) {
        const tokens = (await res.json()) as { access_token: string; refresh_token: string };
        setToken(tokens.access_token, tokens.refresh_token, accessTokenRemembered());
        return "ok";
      }
      return res.status === 401 || res.status === 403 ? "rejected" : "transient";
    } catch {
      return "transient";
    } finally {
      clearTimeout(timer);
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export async function refreshAccessToken(): Promise<boolean> {
  return (await refreshAccessTokenDetailed()) === "ok";
}

function notifySessionExpired(): void {
  clearTokens();
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  }
}

export class ApiError extends Error {
  status: number;
  retryAfter?: number;  // Batch 86: Retry-After seconds (429)
  constructor(status: number, message: string, retryAfter?: number) {
    super(message);
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

/* -------- Batch 78: ride out free-tier backend sleep / restarts --------
 * Render free web services sleep after ~15 min idle; waking takes
 * 30-60s+. Previously: no fetch timeout, no retry at this layer, and
 * React Query gave up after 1 retry → instant dead-end error screens
 * ("غير متصل / FAULT / حدث خطأ") while the user's internet was fine.
 * Now idempotent requests retry internally with backoff, and every
 * fetch has a hard timeout so a hung wake-up cannot freeze the UI. */

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  const callerSignal = init.signal;
  const onCallerAbort = () => ctrl.abort();
  if (callerSignal) {
    if (callerSignal.aborted) ctrl.abort();
    else callerSignal.addEventListener("abort", onCallerAbort, { once: true });
  }
  try {
    return await fetch(url, { ...init, signal: ctrl.signal });
  } catch (e) {
    if (callerSignal?.aborted) throw e; // genuine cancellation (unmount) — never retry
    if (ctrl.signal.aborted) throw new ApiError(0, "Request timed out");
    throw e;
  } finally {
    clearTimeout(timer);
    if (callerSignal) callerSignal.removeEventListener("abort", onCallerAbort);
  }
}

/** True for failures that usually heal themselves: timeouts, network
 *  errors, and gateway/availability statuses while a backend wakes. */
export function isTransientApiError(error: unknown): boolean {
  if (error instanceof ApiError) return [0, 408, 425, 429, 500, 502, 503, 504].includes(error.status);
  return error instanceof TypeError; // fetch network failure
}

const TRANSIENT_STATUSES = new Set([502, 503, 504]);

async function fetchTransientRetry(url: string, init: RequestInit, idempotent: boolean, timeoutOverride?: number): Promise<Response> {
  const maxAttempts = idempotent ? 3 : 1;
  const timeoutMs = timeoutOverride ?? (idempotent ? 25000 : 45000);  // Batch 87: chat gets 60s to ride out a cold wake (was 45s)
  let lastError: unknown = null;
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      const res = await fetchWithTimeout(url, init, timeoutMs);
      if (!TRANSIENT_STATUSES.has(res.status) || attempt === maxAttempts - 1) return res;
      lastError = new ApiError(res.status, res.statusText);
    } catch (e) {
      if (init.signal?.aborted) throw e;
      if ((e instanceof ApiError && e.status === 0) || e instanceof TypeError) lastError = e;
      else throw e;
      if (attempt === maxAttempts - 1) throw lastError;
    }
    await sleep(attempt === 0 ? 2000 : 5000);
  }
  throw lastError ?? new ApiError(503, "Service unavailable");
}

const AUTH_ENTRY = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/password-reset"];

async function request<T>(path: string, init: RequestInit = {}, auth = false): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = getToken();
  if ((auth || token) && token) headers.Authorization = `Bearer ${token}`;
  const method = (init.method ?? "GET").toUpperCase();
  const idempotent = method === "GET" || method === "HEAD";
  const buildInit = (): RequestInit => ({ ...init, headers: { ...headers, ...(init.headers as object) } });
  let res = await fetchTransientRetry(`${API_BASE}${path}`, buildInit(), idempotent, path.startsWith("/ai/chat") ? 60000 : undefined)  // Batch 87;  // Batch 78
  if (res.status === 401 && token && !AUTH_ENTRY.some((p) => path.startsWith(p))) {
    const outcome = await refreshAccessTokenDetailed();  // Batch 78: tri-state
    if (outcome === "ok") {
      headers.Authorization = `Bearer ${getToken()}`;
      res = await fetchTransientRetry(`${API_BASE}${path}`, buildInit(), idempotent, path.startsWith("/ai/chat") ? 60000 : undefined)  // Batch 87;
    } else if (outcome === "rejected") {
      notifySessionExpired();
    } else {
      // Backend asleep/restarting: keep the session, let React Query retry.
      throw new ApiError(503, "Backend unreachable (waking up); session preserved");
    }
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? body);
    } catch { /* keep statusText */ }
    const ra = Number(res.headers.get("retry-after") || "");
    throw new ApiError(res.status, detail, Number.isFinite(ra) && ra > 0 ? ra : undefined);  // Batch 86
  }
  try {
    return await res.json() as Promise<T>;
  } catch {
    return (null as unknown) as T;
  }
}

/* ---------------- Types ---------------- */

export interface SourceBrief { id: number; name: string; type: string; url: string; language: string | null }
export interface CountryRef { id: number; code: string; name_en: string; name_ar: string | null; region: string | null }
export interface CategoryRef { id: number; name: string; slug: string; color: string | null }
export interface LocationRef {
  id: number; city: string | null; place_name: string | null; country_id: number | null;
  latitude: number | null; longitude: number | null;
  precision?: string | null; coordinate_source?: string | null; verification_status?: string | null;
}

export interface NewsArticle {
  id: number;
  title: string;
  summary: string | null;
  content: string | null;
  url: string;
  author: string | null;
  language: string | null;
  title_ar: string | null;
  summary_ar: string | null;
  published_at: string | null;
  published_at_source: string | null;
  source_updated_at: string | null;
  first_seen_at: string | null;
  fetched_at: string | null;
  last_checked_at: string | null;
  collection_delay_seconds: number | null;
  is_breaking: boolean;
  verification_status: string;
  threat_score: number | null;
  threat_level: string | null;
  importance_score: number | null;
  region_class: string | null;
  geo_matched_country?: string | null;
  threat_factors: Record<string, unknown> | null;
  threat_manual: boolean;
  dedup_group_id: number | null;
  dedup_count: number;
  bookmarked: boolean;
  thumbnail_url: string | null;
  source: SourceBrief | null;
  country: CountryRef | null;
  category: CategoryRef | null;
  location: LocationRef | null;
}

export interface NewsListResponse { items: NewsArticle[]; total: number; page: number; size: number }
export interface NewsDetailResponse { article: NewsArticle; related: NewsArticle[] }

export interface NewsQuery {
  page?: number; size?: number;
  country_id?: number; country_code?: string; category_id?: number; source_id?: number;
  is_breaking?: boolean; language?: string;
  q?: string; date_from?: string; date_to?: string;
  verification_status?: string; region_class?: string;
  threat_level?: string; min_threat_score?: number; has_geo?: boolean;
  sort?: "date_desc" | "date_asc" | "threat_desc" | "importance_desc" | "fetched_desc";
}

export interface UserRead {
  id: number; email: string; username: string | null; full_name: string | null;
  is_active: boolean; is_superuser: boolean;
  account_status: string; must_change_password: boolean;
  roles: string[]; last_login: string | null; avatar_url: string | null; created_at: string;
}

export interface AdminUserItem {
  id: number; email: string; username: string | null; full_name: string | null;
  is_active: boolean; is_superuser: boolean; account_status: string;
  must_change_password: boolean; roles: string[]; last_login: string | null; created_at: string;
}

export interface AuditLogItem {
  id: number; user_id: number | null; action: string;
  resource_type: string | null; resource_id: number | null;
  details: Record<string, unknown> | null; ip_address: string | null; created_at: string;
}

export interface Source {
  id: number;
  name: string;
  type: string;
  url: string;
  language: string | null;
  country_id: number | null;
  is_active: boolean;
  config: Record<string, unknown> | null;
  sync_status: string | null;
  last_sync_at: string | null;
  error_count: number;
  status?: string;
  last_error?: string | null;
  last_success_at?: string | null;
  consecutive_failures?: number;
  last_checked_at?: string | null;
  collect_interval_seconds?: number | null;
}

export interface SourceInput {
  name: string;
  type: string;
  url: string;
  language?: string | null;
  country_id?: number | null;
  is_active?: boolean;
  config?: Record<string, unknown> | null;
  collect_interval_seconds?: number | null;
}

export interface CollectSummary {
  source_id: number; status: string; inserted: number; skipped: number; error: string | null; job_id?: number;
}

export interface SocialPost {
  id: number;
  platform: string;
  platform_id: string;
  account_name: string;
  account_id: string | null;
  post_text: string | null;
  url: string;
  published_at: string;
  created_at: string | null;
  language: string | null;
  engagement: Record<string, unknown> | null;
  hashtags: string[] | null;
  media_urls: string[] | null;
  country_id: number | null;
}
export interface SocialListResponse { items: SocialPost[]; total: number; page: number; size: number }
export interface SocialQuery {
  page?: number; size?: number; platform?: string; q?: string; hashtag?: string;
  language?: string; account?: string; date_from?: string; date_to?: string;
  sort?: "date_desc" | "date_asc";
}
export interface PlatformStatus {
  platform: string; configured: boolean; env_var: string; methods: string[];
  permission_required: boolean; notes: string; healthy?: boolean | null;
}
export interface SocialStats {
  total_posts: number; collected_24h: number; distinct_accounts: number;
  latest_published_at: string | null;
  by_platform: { platform: string; count: number }[];
  by_language: { language: string; count: number }[];
  platforms: PlatformStatus[];
}
export interface SocialJob {
  id: number; source_id: number | null; source_name: string | null; source_type: string | null;
  monitoring_rule_id: number | null; job_type: string; status: string;
  started_at: string | null; finished_at: string | null; items_collected: number;
  error_message: string | null;
}
export interface SocialCollectInput {
  platform: string; query?: string | null; subreddit?: string | null; hashtags?: string[];
  channel_id?: string | null; language?: string | null; country?: string | null; limit?: number;
}
export interface SocialDetailResponse {
  post: SocialPost;
  country: CountryRef | null;
  media_assets: MediaAsset[];
  same_account_recent: SocialPost[];
}
export interface MediaAsset {
  id: number; type: string; url: string; thumbnail_url: string | null;
  platform: string | null; caption: string | null; mime_type: string | null;
  duration_seconds: number | null; size_bytes: number | null;
  source_id: number | null; news_article_id: number | null; social_post_id: number | null;
  created_at: string | null;
}
export interface MediaListResponse { items: MediaAsset[]; total: number; page: number; size: number }
export interface MediaQuery {
  page?: number; size?: number; type?: string; platform?: string; q?: string;
  date_from?: string; date_to?: string; sort?: "date_desc" | "date_asc";
}
export interface MediaStats {
  total_assets: number;
  by_type: { type: string; count: number }[];
  by_platform: { platform: string; count: number }[];
  linked_articles: number; linked_social_posts: number; latest_collected_at: string | null;
}
export interface MediaDetailResponse {
  asset: MediaAsset;
  related_article: { id: number; title: string; url: string; published_at: string } | null;
  related_social_post: { id: number; platform: string; account_name: string; url: string; published_at: string; post_text: string | null } | null;
  metadata: Record<string, unknown>;
}
export interface MonitoringRule {
  id: number; name: string; keywords: string[]; hashtags: string[]; platforms: string[];
  languages: string[]; config: Record<string, unknown> | null; interval_minutes: number;
  is_enabled: boolean; last_run_at: string | null; last_run_status: string | null;
  created_at: string | null; updated_at: string | null;
}
export interface RuleInput {
  name: string; keywords?: string[]; hashtags?: string[]; platforms?: string[];
  languages?: string[]; config?: Record<string, unknown> | null;
  interval_minutes?: number; is_enabled?: boolean;
}
export interface RuleRunSummary {
  monitoring_rule_id: number; status: string; inserted: number;
  results: { platform: string; status: string; inserted: number; skipped: number; error?: string | null }[];
}
export interface AiProviderStatus { name: string; configured: boolean; model: string | null; active: boolean; healthy: boolean | null }
export interface AiStatus {
  selection: string; active_provider: string | null; active_model: string | null;
  configured: boolean; status: string; providers: AiProviderStatus[];
  timeout_seconds: number; max_tokens: number; job_batch_size: number;
  worker_concurrency: number; max_attempts: number;
  semantic_search: { available: boolean; reason: string; mode: string };
}
export interface AiJob {
  id: number; job_type: string; status: string;
  news_article_id: number | null; social_post_id: number | null;
  target_language: string | null; provider: string | null; model: string | null;
  attempts: number; error_message: string | null;
  created_at: string | null; started_at: string | null; finished_at: string | null;
}
export interface AiStats {
  entities_total: number;
  entities_by_type: { type: string; count: number }[];
  events_total: number; events_active: number;
  articles_processed: number; social_posts_processed: number; articles_total: number;
  summaries_total: number; translations_total: number; claims_total: number;
  claims_by_status: Record<string, number>;
  ai_jobs: { pending: number; running: number; failed: number; completed: number };
  recent_jobs: AiJob[];
}
export interface EntityBrief {
  id: number; entity_type: string; value: string; normalized_value: string;
  language: string | null; aliases: string[];
  article_count: number; social_post_count: number; canonical_entity_id: number | null;
}
export interface EntityListResponse { items: EntityBrief[]; total: number; page: number; size: number }
export interface EventBrief {
  id: number; title: string; description: string | null;
  country_id: number | null; location_id: number | null; category_id: number | null;
  start_at: string; end_at: string | null; is_confirmed: boolean;
  confidence_score: number; verification_status: string; event_status: string;
  ai_summary: string | null; article_count: number; social_post_count: number; source_count: number;
}
export interface EventListResponse { items: EventBrief[]; total: number; page: number; size: number }

export interface CorrelationMatch {
  news_article_id: number;
  news_article_title: string;
  event_id: number;
  event_title: string;
  confidence: {
    spatial: string;
    temporal: string;
    overall: string;
    distance_km: number | null;
    time_diff_hours: number | null;
  };
  match_reason: string;
}
export interface CorrelationPersistResponse {
  event_id: number;
  article_id: number;
  confidence: string;
  confidence_float: number;
  spatial: string;
  temporal: string;
  reason: string;
  review_status: string;
}
export interface EventCorrelationItem {
  id: number;
  news_article_id: number;
  relation: string;
  confidence: number | null;
  reason: string | null;
  review_status: string;
}

export interface ArticleSummary {
  id: number; news_article_id: number; short_summary: string | null;
  detailed_summary: string | null; key_points: string[]; main_entities: unknown[];
  important_dates: unknown[]; important_locations: unknown[]; related_developments: unknown[];
  language: string | null; input_scope: string; provider: string | null;
  model: string | null; generated_at: string | null;
}
export interface ClaimItem {
  id: number; news_article_id: number | null; social_post_id: number | null;
  claim_text: string; language: string | null; status: string;
  provider: string | null; model: string | null; extracted_at: string;
  evidence: Record<string, unknown> | null;
}
export interface AiChatResponse {
  status: string; answer: string | null; ai_generated?: boolean;
  citations?: { index?: number; kind?: string; id?: number; title?: string; url?: string | null }[];
  evidence?: unknown[];
  [k: string]: unknown;
}
export interface AiSearchItem {
  kind: string; id: number; title: string; url: string | null;
  published_at: string | null; language: string | null; article_id?: number;
}
export interface MapPoint {
  id: number; kind: string; title: string; url: string | null; time: string | null;
  latitude: number; longitude: number; precision: string; coordinate_source: string;
  verification_status: string; approx: boolean;
  country_id?: number | null; category_id?: number | null; source_id?: number | null;
  source_name?: string | null; language?: string | null; is_breaking?: boolean;
  event_status?: string; confidence_score?: number; platform?: string;
  city?: string | null; place_name?: string | null; time_type?: string;
  description?: string | null; ai_summary?: string | null;
  [k: string]: unknown;
}

/* --- Cameras (Part 35 Phase D Batch 4/5) --- */
export interface CameraItem {
  id: number;
  source_id: number;
  provider_camera_id: string;
  name: string;
  description: string | null;
  source_url: string | null;
  stream_url: string | null;  // Batch 43: HLS video URL when the camera streams
  metadata_url: string | null;
  content_type: string;
  camera_type: string;
  latitude: number | null;
  longitude: number | null;
  location_name: string | null;
  country_code: string | null;
  region: string | null;
  status: string;
  verification_status: string | null;
  is_enabled: boolean;
  metadata: Record<string, unknown> | null;
  last_checked_at: string | null;
  last_seen_at: string | null;
}
export interface CameraSourceItem {
  id: number;
  name: string;
  provider: string;
  base_url: string | null;
  is_enabled: boolean;
  sync_status: string | null;
  error_count: number;
  last_error: string | null;
  last_success_at: string | null;
  consecutive_failures: number;
  last_checked_at: string | null;
}
export interface CameraListResponse { items: CameraItem[]; meta: { page: number; size: number; total: number; pages: number } }
export interface CameraQuery {
  page?: number; size?: number;
  source_id?: number; status?: string; content_type?: string;
  camera_type?: string; country_code?: string; region?: string;
  enabled_only?: boolean;
  verification_status?: string;
}

/* --- JSON Sources (PART41) --- */
export type JSONSourceCategory =
  | "news" | "events" | "social" | "geolocation"
  | "cameras" | "satellites" | "maritime" | "aviation"
  | "disasters" | "weather" | "environment" | "other";

export interface JSONFieldMapping {
  source_path: string;
  target_field: string;
  required?: boolean;
  transform?: "iso8601" | "float" | "int" | "strip" | null;
}

export interface JSONSourceCreate {
  name: string;
  category: JSONSourceCategory;
  endpoint: string;
  method?: "GET" | "POST";
  headers?: Record<string, string>;
  auth_type?: "bearer" | "basic" | "api_key" | null;
  auth_config?: Record<string, string>;
  record_path?: string;
  field_mappings?: JSONFieldMapping[];
  pagination?: Record<string, unknown> | null;
  refresh_interval_seconds?: number;
  max_records_per_fetch?: number;
  max_nesting_depth?: number;
  max_response_bytes?: number;
  enabled?: boolean;
}

export interface JSONSourceUpdate {
  name?: string;
  category?: JSONSourceCategory;
  endpoint?: string;
  method?: "GET" | "POST";
  headers?: Record<string, string>;
  auth_type?: "bearer" | "basic" | "api_key" | null;
  auth_config?: Record<string, string>;
  record_path?: string;
  field_mappings?: JSONFieldMapping[];
  pagination?: Record<string, unknown> | null;
  refresh_interval_seconds?: number;
  max_records_per_fetch?: number;
  max_nesting_depth?: number;
  max_response_bytes?: number;
  enabled?: boolean;
}

export interface JSONSourceRead {
  id: number;
  name: string;
  category: string;
  endpoint: string;
  method: string;
  auth_type: string | null;
  // Header NAME only (for the edit form); the secret value is never returned.
  auth_header_name?: string | null;
  auth_configured: boolean;
  record_path: string;
  field_mappings: JSONFieldMapping[];
  refresh_interval_seconds: number;
  max_records_per_fetch: number;
  max_nesting_depth: number;
  max_response_bytes: number;
  enabled: boolean;
  last_sync_at: string | null;
  sync_status: string | null;
  error_count: number;
  last_error: string | null;
  last_checked_at: string | null;
  collect_interval_seconds: number | null;
}

export interface JSONConnectorMeta {
  available_connectors: string[];
  json_connector: string;
  supported_categories: JSONSourceCategory[];
  default_config: Record<string, unknown>;
  security: { ssrf_protected: boolean; auth_secrets_not_returned: boolean; max_response_bytes: number };
}

export interface JSONTestResult {
  connected: boolean;
  endpoint: string;
  status_code?: number;
  content_type?: string;
  total_records_found?: number;
  sample_records?: Record<string, unknown>[];
  field_mappings_applied?: number;
  record_path?: string;
  max_depth_used?: number;
  error?: string;
}

/* --- Satellites (Part 35 Phase D Batch 6 — backend types only, no UI) --- */
export interface SatelliteBoundingBox {
  west: number;
  south: number;
  east: number;
  north: number;
}
export interface SatelliteSceneItem {
  id: number;
  provider_id: string | null;
  provider_scene_id: string | null;
  product_id: string | null;
  collection_id: string | null;
  satellite_name: string | null;
  sensor_name: string | null;
  product_type: string | null;
  source_url: string | null;
  metadata_url: string | null;
  bounding_box: SatelliteBoundingBox | Record<string, unknown> | null;
  geometry: Record<string, unknown> | null;
  coordinate_reference_system: string | null;
  spatial_resolution_meters: number | null;
  acquisition_time: string | null;
  published_time: string | null;
  fetched_at: string | null;
  processing_time: number | null;
  cloud_cover_percentage: number | null;
  band_information: unknown[] | null;
  processing_level: string | null;
  quality_indicators: Record<string, unknown> | null;
  availability_status: string | null;
  acquisition_type: string | null;
  acquisition_evidence: string | null;
  verification_status: string | null;
  license: string | null;
  usage_constraints: string | null;
  metadata_verified_at: string | null;
  last_checked_at: string | null;
  source_status: string | null;
  extra: Record<string, unknown> | null;
}
export interface SatelliteSearchQuery {
  bbox?: { west: number; south: number; east: number; north: number };
  datetime_from?: string;
  datetime_to?: string;
  provider_id?: string;
  satellite?: string;
  sensor?: string;
  collection?: string;
  max_cloud_cover?: number;
  min_spatial_resolution?: number;
  max_spatial_resolution?: number;
  acquisition_type?: string;
  availability_status?: string;
  verification_status?: string;
  page?: number;
  size?: number;
}
export interface SatelliteSearchResponse {
  items: SatelliteSceneItem[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
  filters_applied: Record<string, unknown>;
}
export interface SatelliteProviderItem {
  name: string;
  provider_type: string;
  configured: boolean;
  supports_search: boolean;
  supports_bbox_filter: boolean;
  supports_datetime_filter: boolean;
  supports_collection_filter: boolean;
  supports_satellite_sensor_filter: boolean;
  supports_cloud_cover_filter: boolean;
  supports_resolution_filter: boolean;
  supports_product_type_filter: boolean;
  supports_sorting: boolean;
}
export interface MapOverview {
  counts: Record<string, number>;
  sources: { id: number; name: string }[];
  note: string;
}
export interface AlertRuleItem {
  id: number; name: string; keywords: string[]; hashtags: string[]; country_ids: number[];
  cities: string[]; category_ids: number[]; entity_names: string[]; source_ids: number[];
  platforms: string[]; event_statuses: string[]; min_confidence: number | null;
  breaking_only: boolean; channels: string[]; is_enabled: boolean;
  last_evaluated_at: string | null; created_at: string;
}
export interface AlertRuleInput {
  name: string; keywords?: string[]; hashtags?: string[]; country_ids?: number[];
  cities?: string[]; category_ids?: number[]; entity_names?: string[]; source_ids?: number[];
  platforms?: string[]; event_statuses?: string[]; min_confidence?: number | null;
  breaking_only?: boolean; channels?: string[]; is_enabled?: boolean;
}
export interface AlertMatchItem {
  id: number; rule_id: number; rule_name: string | null; record_type: string;
  record_id: number; match_reason: string; notification_id: number | null;
  is_read: boolean; is_archived: boolean; created_at: string;
}
export interface NotificationItem {
  id: number; type: string; title: string; message: string; is_read: boolean;
  read_at: string | null; is_archived: boolean; related_id: number | null;
  related_type: string | null; payload: Record<string, unknown> | null; created_at: string;
}
export interface ReportTemplate { key: string; title_en: string; title_ar: string; default_days: number }
export interface ReportBrief {
  id: number; template_key: string; title: string; status: string;
  filters: Record<string, unknown> | null; period_start: string | null;
  period_end: string | null; generated_at: string | null; created_at: string;
}
export interface ReportScheduleItem {
  id: number; name: string; template_key: string; filters: Record<string, unknown> | null;
  frequency: string; is_enabled: boolean; next_run_at: string | null;
  last_run_at: string | null; last_status: string | null; last_error: string | null;
  created_at: string;
  last_execution: { id: number; status: string; report_id: number | null; error_message: string | null; finished_at: string | null } | null;
}
export interface Meta {
  countries: CountryRef[];
  categories: CategoryRef[];
  languages: string[];
  sources: { id: number; name: string; type: string; is_active: boolean }[];
}

export interface StorageSummary {
  articles: number;
  social_posts: number;
  media_assets: number;
  bookmarks: number;
  active_sources: number;
  oldest_article_at: string | null;
  newest_article_at: string | null;
  retention_enabled: boolean;
  retention_max_age_days: number;
  retention_cutoff: string | null;
}

export interface DashboardStats {
  total_articles: number;
  breaking_articles: number;
  latest_24h: number;
  active_sources: number;
  inactive_sources: number;
  total_sources: number;
  failed_jobs_24h: number;
  last_successful_collection: string | null;
  by_country: { code: string; name_en: string; name_ar: string | null; count: number }[];
  by_category: { id: number; name: string; slug: string; color: string | null; count: number }[];
  by_language: { language: string; count: number }[];
  sources: { id: number; name: string; type: string; is_active: boolean; sync_status: string | null; last_sync_at: string | null; error_count: number }[];
  recent_jobs: { id: number; source_id: number; source_name: string | null; job_type: string; status: string; started_at: string | null; finished_at: string | null; items_collected: number; error_message: string | null }[];
}

/* ---------------- Endpoints ---------------- */

export const api = {
  getNews: (query: NewsQuery = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== "" && v !== null) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<NewsListResponse>(`/news${qs ? `?${qs}` : ""}`);
  },
  getNewsDetail: (id: number) => request<NewsDetailResponse>(`/news/${id}`),
  listBookmarks: (page = 1, size = 20) =>
    request<NewsListResponse>(`/news/bookmarks?page=${page}&size=${size}`, {}, true),
  bookmarkArticle: (id: number) =>
    request<{ article_id: number; bookmarked: boolean }>(`/news/${id}/bookmark`, { method: "POST" }, true),
  removeBookmark: (id: number) =>
    request<{ article_id: number; bookmarked: boolean }>(`/news/${id}/bookmark`, { method: "DELETE" }, true),
  reviewArticle: (id: number, input: { verification_status?: string; manual_threat_score?: number; manual_threat_level?: string; clear_manual_threat?: boolean }) =>
    request<NewsArticle>(`/news/${id}/verification`, { method: "PATCH", body: JSON.stringify(input) }, true),
  getStats: () => request<DashboardStats>("/stats/dashboard"),
  getStorage: () => request<StorageSummary>("/stats/storage"),
  getMeta: () => request<Meta>("/meta"),
  getSources: () => request<Source[]>("/sources"),
  getConnectors: () => request<{ connectors: string[] }>("/sources/connectors"),
  // --- JSON Sources (PART41) ---
  getJsonSources: (activeOnly = false) =>
    request<JSONSourceRead[]>(`/json-sources/${activeOnly ? "?active_only=true" : ""}`),
  getJsonConnectorsMeta: () => request<JSONConnectorMeta>("/json-sources/connectors"),
  createJsonSource: (input: JSONSourceCreate) =>
    request<JSONSourceRead>("/json-sources", { method: "POST", body: JSON.stringify(input) }, true),
  getJsonSource: (id: number) => request<JSONSourceRead>(`/json-sources/${id}`),
  updateJsonSource: (id: number, input: JSONSourceUpdate) =>
    request<JSONSourceRead>(`/json-sources/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteJsonSource: (id: number) =>
    request<{ id: number; is_active: boolean; detail: string }>(`/json-sources/${id}`, { method: "DELETE" }, true),
  testJsonSource: (id: number) =>
    request<JSONTestResult>(`/json-sources/${id}/test`, { method: "POST" }, true),
  previewJsonSource: (id: number, limit = 10) =>
    request<JSONTestResult>(`/json-sources/${id}/preview?limit=${limit}`, { method: "POST" }, true),
  createSource: (input: SourceInput) =>
    request<Source>("/sources", { method: "POST", body: JSON.stringify(input) }, true),
  updateSource: (id: number, input: Partial<SourceInput>) =>
    request<Source>(`/sources/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteSource: (id: number) =>
    request<{ id: number; is_active: boolean }>(`/sources/${id}`, { method: "DELETE" }, true),
  collectSource: (id: number) =>
    request<CollectSummary>(`/sources/${id}/collect`, { method: "POST" }, true),
  login: async (loginId: string, password: string, remember = true) => {
    const tokens = await request<{ access_token: string; refresh_token: string; must_change_password: boolean; account_status: string }>(
      "/auth/login", { method: "POST", body: JSON.stringify({ login_id: loginId, password }) });
    setToken(tokens.access_token, tokens.refresh_token, remember);
    return tokens;
  },
  register: (input: { email: string; username?: string | null; full_name?: string | null; password: string }) =>
    request<UserRead>("/auth/register", { method: "POST", body: JSON.stringify(input) }),
  // Batch 85: real-email verification-code registration flow
  authPolicy: () =>
    request<{ verification_required: boolean; mail_configured: boolean }>("/auth/registration-policy"),
  requestRegisterCode: (email: string) =>
    request<{ status: string; verification_required: boolean }>(
      "/auth/register/request-code", { method: "POST", body: JSON.stringify({ email }) }),
  registerVerify: (input: { email: string; code: string; username?: string | null; full_name?: string | null; password: string }) =>
    request<UserRead>("/auth/register/verify", { method: "POST", body: JSON.stringify(input) }),
  logout: async () => {
    // Present the refresh token so the server revokes the session for
    // real (critical fix 5) instead of relying on client-side discard.
    const refreshToken = getRefreshToken();
    try {
      await request<{ ok: boolean }>("/auth/logout", {
        method: "POST",
        body: refreshToken ? JSON.stringify({ refresh_token: refreshToken }) : undefined,
      }, true);
    } catch { /* server revocation is best-effort; local discard still happens */ }
    clearTokens();
  },
  changePassword: async (currentPassword: string, newPassword: string) => {
    const tokens = await request<{ access_token: string; refresh_token: string; must_change_password: boolean; account_status: string }>("/auth/change-password",
      { method: "POST", body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }, true);
    // The server revoked every session on the credential change and
    // returned a fresh pair for this caller — store it to stay logged in.
    if (tokens?.access_token) {
      setToken(tokens.access_token, tokens.refresh_token, accessTokenRemembered());
    }
    return tokens;
  },
  requestPasswordReset: (loginId: string) =>
    request<{ ok: boolean; message: string }>("/auth/password-reset/request",
      { method: "POST", body: JSON.stringify({ login_id: loginId }) }),
  confirmPasswordReset: (token: string, newPassword: string) =>
    request<{ ok: boolean }>("/auth/password-reset/confirm",
      { method: "POST", body: JSON.stringify({ token, new_password: newPassword }) }),
  me: () => request<UserRead>("/auth/me", {}, true),
  // --- Admin: user management & audit (Part 22) ---
  listUsers: (query: { page?: number; size?: number; q?: string; account_status?: string } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<{ items: AdminUserItem[]; total: number; page: number; size: number }>(`/auth/users${qs ? `?${qs}` : ""}`, {}, true);
  },
  updateUser: (id: number, input: { is_active?: boolean; roles?: string[]; account_status?: string }) =>
    request<{ id: number; account_status: string; roles: string[] | null }>(`/auth/users/${id}`,
      { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteUser: (id: number) =>
    request<{ id: number; deleted: boolean }>(`/auth/users/${id}`, { method: "DELETE" }, true),
  issueResetToken: (id: number) =>
    request<{ token: string; expires_in_minutes: number }>(`/auth/users/${id}/password-reset-token`, { method: "POST" }, true),
  listAuditLogs: (query: { page?: number; size?: number; action?: string } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<{ items: AuditLogItem[]; total: number; page: number; size: number }>(`/auth/audit-logs${qs ? `?${qs}` : ""}`, {}, true);
  },
  // --- System health (Part 22 Stage F) ---
  getHealth: () => request<{ status: string; version: string; environment: string }>("/health"),
  getHealthFast: async () => { const res = await fetchWithTimeout(`${API_BASE}/health`, {}, 8000); if (!res.ok) throw new ApiError(res.status, "health check failed"); return (await res.json()) as { status: string; version: string; environment: string }; },  // Batch 87: single-shot poll for the topbar (request() stacks 3 retries × 25s per failure)
  getHealthReady: () => request<{ status: string; checks: { name: string; healthy: boolean; detail: string }[]; version: string }>("/health/ready"),
  // --- Social monitoring ---
  getSocial: (query: SocialQuery = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== "" && v !== null) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<SocialListResponse>(`/social${qs ? `?${qs}` : ""}`);
  },
  getSocialDetail: (id: number) => request<SocialDetailResponse>(`/social/${id}`),
  getSocialPlatforms: (health = false) =>
    request<{ platforms: PlatformStatus[] }>(`/social/platforms${health ? "?health=true" : ""}`),
  getSocialStats: () => request<SocialStats>("/social/stats"),
  getSocialJobs: (limit = 20) => request<{ jobs: SocialJob[] }>(`/social/jobs?limit=${limit}`),
  collectSocial: (input: SocialCollectInput) =>
    request<CollectSummary & { platform?: string; media_inserted?: number }>(
      "/social/collect", { method: "POST", body: JSON.stringify(input) }, true),
  // --- Media center ---
  getMedia: (query: MediaQuery = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== "" && v !== null) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<MediaListResponse>(`/media${qs ? `?${qs}` : ""}`);
  },
  getMediaDetail: (id: number) => request<MediaDetailResponse>(`/media/${id}`),
  getMediaStats: () => request<MediaStats>("/media/stats"),
  getMediaTypes: () => request<{ types: { type: string; count: number }[] }>("/media/types"),
  // --- Monitoring rules ---
  getRules: () => request<MonitoringRule[]>("/monitoring/rules", {}, true),
  createRule: (input: RuleInput) =>
    request<MonitoringRule>("/monitoring/rules", { method: "POST", body: JSON.stringify(input) }, true),
  updateRule: (id: number, input: Partial<RuleInput>) =>
    request<MonitoringRule>(`/monitoring/rules/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteRule: (id: number) =>
    request<{ id: number; deleted: boolean }>(`/monitoring/rules/${id}`, { method: "DELETE" }, true),
  runRule: (id: number) =>
    request<RuleRunSummary>(`/monitoring/rules/${id}/run`, { method: "POST" }, true),
  // --- AI intelligence ---
  getAiStatus: (health = false) => request<AiStatus>(`/ai/status${health ? "?health=true" : ""}`),
  getAiStats: () => request<AiStats>("/ai/stats"),
  getAiJobs: (limit = 25) => request<{ jobs: AiJob[] }>(`/ai/jobs?limit=${limit}`, {}, true),
  processAi: (input: { job_type: string; article_id?: number; social_post_id?: number; target_language?: string; limit?: number }) =>
    request<AiJob & { created: boolean; note?: string }>("/ai/process", { method: "POST", body: JSON.stringify(input) }, true),
  summarizeArticle: (articleId: number) =>
    request<AiJob>(`/ai/summarize/${articleId}`, { method: "POST" }, true),
  translateArticle: (articleId: number, targetLanguage: string) =>
    request<AiJob>(`/ai/translate/${articleId}`, { method: "POST", body: JSON.stringify({ target_language: targetLanguage }) }, true),
  getTranslation: (articleId: number, targetLanguage: string) =>
    request<{ available: boolean; article_id: number; source_language: string; target_language: string; translated_title: string | null; translated_summary: string | null; translated_content: string | null; provider: string | null; model: string | null; created_at: string | null }>(
      `/ai/translation/${articleId}?target_language=${encodeURIComponent(targetLanguage)}`, { method: "GET" }, true),
  analyzeArticle: (articleId: number) =>
    request<AiJob>(`/ai/analyze/${articleId}`, { method: "POST" }, true),
  getAiSummaries: (page = 1, size = 20) =>
    request<{ total: number; page: number; size: number; items: { summary: ArticleSummary; article_title: string; article_url: string }[] }>(`/ai/summaries?page=${page}&size=${size}`),
  getAiClaims: (page = 1, size = 20, status?: string) =>
    request<{ total: number; page: number; size: number; items: ClaimItem[] }>(`/ai/claims?page=${page}&size=${size}${status ? `&status=${status}` : ""}`),
  aiChat: (message: string, history: { role: string; content: string }[] = [], signal?: AbortSignal) =>
    request<AiChatResponse & { window_hours?: number | null; window_label?: string | null; window_yemen?: boolean; generated_at?: string }>(
      "/ai/chat", { method: "POST", body: JSON.stringify({ message, history }), signal }, true),
  aiChatSources: (q: string) =>
    request<{ query: string; evidence: unknown[]; evidence_found: boolean }>(`/ai/chat/sources?q=${encodeURIComponent(q)}`),
  aiSearch: (query: { q?: string; scope?: string; page?: number; size?: number; language?: string; country_id?: number; category_id?: number; date_from?: string; date_to?: string }) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<{ query: string | null; scope: string; mode: string; semantic: { available: boolean; reason: string; mode: string }; items: AiSearchItem[] }>(`/ai/search${qs ? `?${qs}` : ""}`);
  },
  getEntities: (query: { page?: number; size?: number; type?: string; q?: string; language?: string; sort?: string } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<EntityListResponse>(`/entities${qs ? `?${qs}` : ""}`);
  },
  getEntityDetail: (id: number) => request<Record<string, unknown>>(`/entities/${id}`),
  getEntityArticles: (id: number, page = 1, size = 20) =>
    request<{ entity_id: number; total: number; page: number; size: number; items: Record<string, unknown>[] }>(`/entities/${id}/articles?page=${page}&size=${size}`),
  mergeEntity: (id: number, into_entity_id: number) =>
    request<Record<string, unknown>>(`/entities/${id}/merge`, { method: "POST", body: JSON.stringify({ into_entity_id }) }, true),
  getEvents: (query: { page?: number; size?: number; q?: string; country_id?: number; category_id?: number; event_status?: string; verification_status?: string; date_from?: string; date_to?: string; sort?: string } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<EventListResponse>(`/events${qs ? `?${qs}` : ""}`);
  },
  getEventDetail: (id: number) => request<Record<string, unknown>>(`/events/${id}`),
  reviewEventSource: (eventId: number, articleId: number, review_status: string) =>
    request<Record<string, unknown>>(`/events/${eventId}/sources/${articleId}`, { method: "PATCH", body: JSON.stringify({ review_status }) }, true),
  attachArticleToEvent: (eventId: number, article_id: number) =>
    request<Record<string, unknown>>(`/events/${eventId}/sources`, { method: "POST", body: JSON.stringify({ article_id }) }, true),
  // --- Phase 6: map ---
  getMapOverview: (query: { date_from?: string; date_to?: string; country_id?: number; category_id?: number; source_id?: number; event_status?: string; language?: string } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<MapOverview>(`/map/overview${qs ? `?${qs}` : ""}`);
  },
  getMapPoints: (kind: "news" | "events" | "social", query: Record<string, string | number | undefined> = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<{ points: MapPoint[]; total_geolocated: number; items_considered: number }>(`/map/${kind}${qs ? `?${qs}` : ""}`);
  },
  getMapUnlocated: (kind = "all", page = 1, size = 20) =>
    request<{ items: { kind: string; id: number; title: string; url: string | null; time: string | null; reason: string }[]; total: number; page: number; size: number }>(`/map/unlocated?kind=${kind}&page=${page}&size=${size}`),
  // Batch 50: live map updates via API endpoints
  getMapLiveNews: (limit?: number) =>
    request<{ points: MapPoint[]; total_geolocated: number; items_considered: number }>(`/map/live-news${limit !== undefined ? `?limit=${limit}` : ""}`),
  getMapLiveEvents: (limit?: number) =>
    request<{ points: MapPoint[]; total_geolocated: number; items_considered: number }>(`/map/live-events${limit !== undefined ? `?limit=${limit}` : ""}`),
  getMapLiveSocial: (limit?: number) =>
    request<{ points: MapPoint[]; total_geolocated: number; items_considered: number }>(`/map/live-social${limit !== undefined ? `?limit=${limit}` : ""}`),
  getMapLiveCameras: (enabledOnly?: boolean, limit?: number) =>
    request<{ points: MapPoint[]; total_geolocated: number; items_considered: number }>(
      `/map/live-cameras${enabledOnly !== undefined ? `?enabled_only=${enabledOnly}` : ""}${
        limit !== undefined ? `&limit=${limit}` : ""
      }`,
    ),
  // --- Phase 35 Batch 4/5: cameras ---
  getCameraSources: (query: { active_only?: boolean } = {}) => {
    const qs = query.active_only !== undefined ? `?active_only=${query.active_only ? "true" : "false"}` : "";
    return request<CameraSourceItem[]>(`/cameras/sources${qs}`);
  },
  getCameras: (query: CameraQuery = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && (typeof v === "string" ? v !== "" : v != null)) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<CameraListResponse>(`/cameras${qs ? `?${qs}` : ""}`);
  },
  getCameraDetail: (id: number) => request<CameraItem>(`/cameras/${id}`),
  // Batch 41: snapshot bytes proxied by the API (authed blob fetch).
  getCameraSnapshot: async (id: number): Promise<Blob> => {
    const doFetch = () => {
      const token = getToken();
      return fetch(`${API_BASE}/cameras/${id}/snapshot`, {
        cache: "no-store",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    };
    let res = await doFetch();
    if (res.status === 401 && (await refreshAccessToken())) res = await doFetch();
    if (!res.ok) throw new ApiError(res.status, res.statusText);
    return res.blob();
  },
  // Batch 40: resolve a channel's current live videoId (live_stream embeds are dead).
  resolveLiveStream: (channelId: string) =>
    request<{ channel_id: string; video_id: string | null; live: boolean }>(`/live/resolve/${channelId}`),
  // Batch 51: OSIRIS-style globe layers proxied by /geo.
  getFlights: () => request<{ lat: number; lon: number; alt: number; flight: string; mil?: boolean; atype?: string }[]>("/geo/flights", {}, true),
  getCables: () => request<{ name: string; coords: [number, number][] }[]>("/geo/cables", {}, true),
  getWeather: () => request<{ name: string; lat: number; lon: number; temp: number; precip_mm?: number; wind_kmh?: number; wind_dir?: number; code?: number }[]>("/geo/weather", {}, true),
  getPorts: () => request<{ name: string; lat: number; lon: number }[]>("/geo/ports", {}, true),  // Batch 53
  getWind: () => request<{ coords: [number, number][]; spd: number; kind?: string }[]>("/geo/wind", {}, true),  // Batch 54
  getAqi: () => request<{ name: string; lat: number; lon: number; aqi: number; pm25: number }[]>("/geo/aqi", {}, true),  // Batch 54
  getChokepoints: () => request<{ name: string; lat: number; lon: number }[]>("/geo/chokepoints", {}, true),  // Batch 55
  getKp: () => request<{ kp: number; time: string | null }>("/geo/kp", {}, true),  // Batch 55
  getWaves: () => request<{ lat: number; lon: number; h: number; dir: number; period: number }[]>("/geo/waves", {}, true),  // Batch 55
  getTicker: () => request<{ quakes: { mag: number; place: string; time: number | null }[]; prices: { symbol: string; price: number; change_24h: number }[] }>("/geo/ticker", {}, true),  // Batch 52
  createCameraSource: (payload: {
    name: string; provider: string; base_url?: string | null;
    config?: Record<string, unknown> | null; is_enabled?: boolean;
  }) => request<CameraSourceItem>(`/cameras/sources`, {
    method: "POST", body: JSON.stringify(payload),
  }, true),
  createCamera: (payload: {
    source_id: number; provider_camera_id: string; name: string;
    description?: string | null; source_url?: string | null;
    metadata_url?: string | null; content_type: string; camera_type: string;
    latitude?: number | null; longitude?: number | null;
    location_name?: string | null; country_code?: string | null;
    region?: string | null; status?: string | null;
    verification_status?: string | null; is_enabled?: boolean;
    metadata?: Record<string, unknown> | null;
  }) => request<CameraItem>(`/cameras`, {
    method: "POST", body: JSON.stringify(payload),
  }, true),
  updateCamera: (id: number, payload: Partial<{
    name: string; description: string | null; source_url: string | null;
    metadata_url: string | null; content_type: string; camera_type: string;
    latitude: number | null; longitude: number | null;
    location_name: string | null; country_code: string | null;
    region: string | null; status: string | null;
    verification_status: string | null; is_enabled: boolean;
    metadata: Record<string, unknown> | null;
  }>) => request<CameraItem>(`/cameras/${id}`, {
    method: "PATCH", body: JSON.stringify(payload),
  }, true),
  deleteCamera: (id: number) => request<{ id: number; is_enabled: boolean }>(`/cameras/${id}`, {
    method: "DELETE",
  }, true),
  // --- Phase 35 Batch 6: satellites (backend types only, no UI yet) ---
  getSatelliteProviders: () =>
    request<SatelliteProviderItem[]>("/satellites/providers", {}, true),
  searchSatellites: (query: SatelliteSearchQuery = {}) => {
    const params = new URLSearchParams();
    if (query.bbox) {
      params.set("bbox_west", String(query.bbox.west));
      params.set("bbox_south", String(query.bbox.south));
      params.set("bbox_east", String(query.bbox.east));
      params.set("bbox_north", String(query.bbox.north));
    }
    for (const [k, v] of Object.entries(query)) {
      if (k === "bbox" || v === undefined || v === "") continue;
      params.set(k, String(v));
    }
    const qs = params.toString();
    return request<SatelliteSearchResponse>(`/satellites${qs ? `?${qs}` : ""}`, {}, true);
  },
  getSatellite: (id: number) =>
    request<SatelliteSceneItem>(`/satellites/${id}`, {}, true),
  upsertSatellite: (payload: Record<string, unknown>) =>
    request<{ id: number; provider_id: string | null; detail: string }>(
      "/satellites", { method: "POST", body: JSON.stringify(payload) }, true),
  getSatelliteHealth: () => request<Record<string, unknown>>("/satellites/health", {}, true),
  // --- Phase 6: alerts & notifications ---
  getAlertRules: () => request<AlertRuleItem[]>("/alerts/rules", {}, true),
  createAlertRule: (input: AlertRuleInput) =>
    request<AlertRuleItem>("/alerts/rules", { method: "POST", body: JSON.stringify(input) }, true),
  updateAlertRule: (id: number, input: AlertRuleInput) =>
    request<AlertRuleItem>(`/alerts/rules/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteAlertRule: (id: number) =>
    request<{ id: number; deleted: boolean }>(`/alerts/rules/${id}`, { method: "DELETE" }, true),
  getAlerts: (page = 1, size = 20, record_type?: string) =>
    request<{ items: AlertMatchItem[]; total: number; page: number; size: number }>(`/alerts?page=${page}&size=${size}${record_type ? `&record_type=${record_type}` : ""}`, {}, true),
  readAlert: (id: number) => request<Record<string, unknown>>(`/alerts/${id}/read`, { method: "POST" }, true),
  readAllAlerts: () => request<{ marked_read: number }>("/alerts/read-all", { method: "POST" }, true),
  archiveAlert: (id: number) => request<Record<string, unknown>>(`/alerts/${id}/archive`, { method: "POST" }, true),
  getNotifications: (query: { page?: number; size?: number; type?: string; unread_only?: boolean } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== "") params.set(k, String(v));
    const qs = params.toString();
    return request<{ items: NotificationItem[]; total: number; page: number; size: number }>(`/notifications${qs ? `?${qs}` : ""}`, {}, true);
  },
  getUnreadCount: () => request<{ unread: number }>("/notifications/unread-count", {}, true),
  readNotification: (id: number) => request<Record<string, unknown>>(`/notifications/${id}/read`, { method: "POST" }, true),
  readAllNotifications: () => request<{ marked_read: number }>("/notifications/read-all", { method: "POST" }, true),
  archiveNotification: (id: number) => request<Record<string, unknown>>(`/notifications/${id}/archive`, { method: "POST" }, true),
  getNotificationPrefs: () => request<Record<string, unknown>>("/notifications/preferences", {}, true),
  updateNotificationPrefs: (input: { in_app_enabled: boolean; browser_enabled: boolean; email_enabled?: boolean; email_address?: string | null }) =>
    request<Record<string, unknown>>("/notifications/preferences", { method: "PUT", body: JSON.stringify(input) }, true),
  // --- Phase 35 Batch 8: correlation ---
  getNewsToEvents: (query: { spatial_threshold_km?: number; temporal_window_hours?: number } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && (typeof v === "string" ? v !== "" : v != null)) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<{ matches: CorrelationMatch[] }>(`/correlation/news-to-events${qs ? `?${qs}` : ""}`, {}, true);
  },
  getSourcesToEvents: (query: { spatial_threshold_km?: number; temporal_window_hours?: number } = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && (typeof v === "string" ? v !== "" : v != null)) params.set(k, String(v));
    }
    const qs = params.toString();
    return request<{ matches: CorrelationMatch[] }>(`/correlation/sources-to-events${qs ? `?${qs}` : ""}`, {}, true);
  },
  persistCorrelation: (payload: {
    event_id: number;
    article_id: number;
    relation?: string;
    spatial_threshold_km?: number;
    temporal_window_hours?: number;
  }) =>
    request<CorrelationPersistResponse>("/correlation/persist", { method: "POST", body: JSON.stringify(payload) }, true),
  reviewCorrelation: (eventId: number, articleId: number, review_status: "confirmed" | "rejected" | "auto") =>
    request<{ event_id: number; article_id: number; review_status: string }>(
      `/correlation/${eventId}/sources/${articleId}/review`, { method: "PATCH", body: JSON.stringify({ review_status }) }, true),
  listEventCorrelations: (eventId: number) =>
    request<{ event_id: number; items: EventCorrelationItem[] }>(`/correlation/events/${eventId}/correlations`, {}, true),
  // --- Phase 6: reports ---
  getReportTemplates: () => request<{ templates: ReportTemplate[] }>("/reports/templates"),
  generateReport: (input: { template_key: string; title?: string; filters?: Record<string, unknown> }) =>
    request<ReportBrief & { summary?: Record<string, unknown>; payload?: Record<string, unknown> }>("/reports/generate", { method: "POST", body: JSON.stringify(input) }, true),
  getReports: (page = 1, size = 20) =>
    request<{ items: ReportBrief[]; total: number; page: number; size: number }>(`/reports?page=${page}&size=${size}`, {}, true),
  getReportDetail: (id: number) =>
    request<ReportBrief & { payload: Record<string, unknown> | null; error_message: string | null }>(`/reports/${id}`, {}, true),
  exportReport: async (id: number, format: "pdf" | "csv" | "xlsx"): Promise<Blob> => {
    const doFetch = () => {
      const token = getToken();
      return fetch(`${API_BASE}/reports/${id}/export/${format}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    };
    let res = await doFetch();
    if (res.status === 401 && (await refreshAccessToken())) res = await doFetch();
    if (!res.ok) throw new ApiError(res.status, res.statusText);
    return res.blob();
  },
  getReportSchedules: () => request<ReportScheduleItem[]>("/reports/schedules", {}, true),
  createReportSchedule: (input: { name: string; template_key: string; filters?: Record<string, unknown>; frequency: string; is_enabled?: boolean }) =>
    request<ReportScheduleItem>("/reports/schedules", { method: "POST", body: JSON.stringify(input) }, true),
  updateReportSchedule: (id: number, input: { name: string; template_key: string; filters?: Record<string, unknown>; frequency: string; is_enabled?: boolean }) =>
    request<ReportScheduleItem>(`/reports/schedules/${id}`, { method: "PATCH", body: JSON.stringify(input) }, true),
  deleteReportSchedule: (id: number) =>
    request<{ id: number; deleted: boolean }>(`/reports/schedules/${id}`, { method: "DELETE" }, true),
};
