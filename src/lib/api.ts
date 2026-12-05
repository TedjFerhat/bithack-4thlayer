export type UserRole =
  | "ADMIN"
  | "A1"
  | "A2"
  | "A3"
  | "N1"
  | "N2"
  | "N3"
  | "N4";

export type RoomSpaceType =
  | "amphitheatre"
  | "td"
  | "tp"
  | "labo_pedagogique"
  | "reunion"
  | "visioconference"
  | "espace_sportif";

export type RoomStatus = "disponible" | "maintenance";

export type ReservationUsageType =
  | "cours_regulier"
  | "examen"
  | "evenement"
  | "manifestation"
  | "soutenance"
  | "reunion"
  | "usage_libre";

export type ReservationStatus =
  | "demandee"
  | "en_arbitrage"
  | "confirmee"
  | "refusee"
  | "annulee"
  | "terminee";

export type EquipmentKey = "vp" | "tbi" | "clim" | "pmr" | "reseau";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  sub_role?: string | null;
  unit_id: string | null;
  department_id?: string | null;
  faculty_id?: string | null;
  totp_enabled: boolean;
}

export interface AuthTokenResponse {
  mfa_required: boolean;
  mfa_setup_required: boolean;
  mfa_token?: string | null;
  otpauth_uri?: string | null;
  qr_code?: string | null;
  qr_png_base64?: string | null;
  totp_secret?: string | null;
  access_token?: string | null;
  refresh_token?: string | null;
  token_type: string;
  user?: UserProfile | null;
}

export interface MfaSetupResponse {
  secret: string;
  totp_secret?: string;
  otpauth_uri: string;
  qr_png_base64: string;
  qr_code?: string;
}

export interface PropertyUnitOut {
  id: string;
  parent_id: string | null;
  type: string;
  code: string;
  name: string;
}

export interface RoomOut {
  id: string;
  code: string;
  name: string;
  unit_id: string;
  building_id: string;
  floor_level: number;
  space_type: RoomSpaceType;
  nominal_capacity: number;
  max_capacity: number;
  exam_capacity?: number;
  owner_scope?: string;
  equipment: Record<string, boolean>;
  diploma_programs: string[];
  responsible_user_id: string | null;
  status: RoomStatus;
  qr_passport_token: string;
}

export interface RoomCreatePayload {
  code: string;
  name: string;
  unit_id: string;
  building_id: string;
  floor_level: number;
  space_type: RoomSpaceType;
  nominal_capacity: number;
  max_capacity: number;
  equipment: Record<EquipmentKey, boolean>;
  diploma_programs: string[];
  status: RoomStatus;
}

export interface RoomUpdatePayload {
  name?: string;
  floor_level?: number;
  space_type?: RoomSpaceType;
  nominal_capacity?: number;
  max_capacity?: number;
  equipment?: Record<EquipmentKey, boolean>;
  diploma_programs?: string[];
  status?: RoomStatus;
}

export interface RoomSearchResponse {
  items: RoomOut[];
  total: number;
  cache_hit: boolean;
}

export interface UpcomingReservationSummary {
  id: string;
  start_time: string;
  end_time: string;
  motif: string;
  usage_type: ReservationUsageType;
  priority_rank: number;
  status: ReservationStatus;
}

export interface RoomDetailOut extends RoomOut {
  building_code: string;
  building_name: string;
  opening_hours?: Record<string, unknown> | null;
  inventory_count?: number;
  maintenance_cost_total?: number | string;
  currently_occupied: boolean;
  upcoming_reservations: UpcomingReservationSummary[];
}

export interface AlternativeSlotOut {
  room_id: string;
  room_code: string;
  room_name: string;
  building_id: string;
  max_capacity: number;
  equipment: Record<string, boolean>;
  proposed_start: string;
  proposed_end: string;
  same_building: boolean;
  same_time_slot: boolean;
}

export interface ReservationOut {
  id: string;
  room_id: string;
  requester_id: string;
  start_time: string;
  end_time: string;
  motif: string;
  usage_type: ReservationUsageType;
  priority_rank: number;
  headcount: number;
  required_equipment: Record<string, boolean>;
  status: ReservationStatus;
  rejection_reason?: string | null;
  series_id?: string | null;
  source: string;
  attendance_opened?: boolean | null;
  usage_status?: "oui" | "non" | "inconnu";
  activity_mode?: string | null;
  idempotency_key?: string | null;
  qr_access_token: string;
  validated_by?: string | null;
  created_at: string;
  updated_at: string;
  can_validate?: boolean;
  room_code?: string | null;
  room_name?: string | null;
  bloc_name?: string | null;
  room_capacity?: number | null;
  room_exam_capacity?: number | null;
  requester_role?: string | null;
}

export interface ReservationCreateOutcome {
  arbitrage_required: boolean;
  idempotent_replay: boolean;
  reservation: ReservationOut;
  displaced_reservation_id?: string | null;
  arbitrage_proposal_id?: string | null;
  alternatives: AlternativeSlotOut[];
}

export interface RecurringConflictOut {
  start_time: string;
  end_time: string;
  reason: string;
  alternatives: AlternativeSlotOut[];
}

export interface RecurringReservationOutcome {
  series_id: string;
  booked: ReservationOut[];
  arbitrage: ReservationCreateOutcome[];
  conflicts: RecurringConflictOut[];
}

export interface CalendarEventOut {
  id: string;
  room_id: string;
  room_code: string;
  room_name: string;
  building_id: string;
  start_time: string;
  end_time: string;
  motif: string;
  usage_type: ReservationUsageType;
  priority_rank: number;
  status: ReservationStatus;
  source: string;
  series_id?: string | null;
  color_key: string;
  accent_hex: string;
}

export interface MaintenanceRoomOut {
  room_id: string;
  room_code: string;
  room_name: string;
}

export interface CalendarResponse {
  window_start: string;
  window_end: string;
  events: CalendarEventOut[];
  maintenance_rooms: MaintenanceRoomOut[];
}

export interface ArbitrageProposalDetailOut {
  id: string;
  trigger_type: "priority_override" | "maintenance_block";
  trigger_ref_id: string;
  status: "pending" | "approved" | "rejected";
  created_at: string;
  resolved_by?: string | null;
  displaced_reservation_id: string;
  displaced_usage_type: ReservationUsageType;
  displaced_motif: string;
  displaced_headcount: number;
  original_room_id: string;
  original_room_code: string;
  original_start: string;
  original_end: string;
  proposed_room_id: string;
  proposed_room_code: string;
  proposed_room_max_capacity: number;
  proposed_start: string;
  proposed_end: string;
  same_building: boolean;
  ai_reasoning: string;
  priority_motif?: string | null;
  priority_usage_type?: ReservationUsageType | null;
  priority_headcount?: number | null;
  original_bloc_name?: string | null;
  proposed_bloc_name?: string | null;
  proposed_room_equipment?: Record<string, boolean>;
  displaced_requester_role?: string | null;
  priority_requester_role?: string | null;
}

export interface ArbitrageExecuteResponse {
  proposal_id: string;
  status: "pending" | "approved" | "rejected";
  displaced_reservation_id: string;
  relocated_room_id: string;
}

export interface NotificationOut {
  id: string;
  user_id: string;
  channel: string;
  title: string;
  body: string;
  metadata: Record<string, unknown>;
  target_url?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationFeedResponse {
  items: NotificationOut[];
  unread_count: number;
}

export interface CopilotParsedFilters {
  min_capacity?: number | null;
  equipment: string[];
  space_type?: RoomSpaceType | null;
  available_start?: string | null;
  available_end?: string | null;
  usage_type: ReservationUsageType;
}

export interface CopilotRoomOut {
  id: string;
  code: string;
  name: string;
  building_id: string;
  space_type: RoomSpaceType;
  max_capacity: number;
  equipment: Record<string, boolean>;
  status: RoomStatus;
}

export interface CopilotSuggestedBooking {
  room_id: string;
  room_code: string;
  start_time: string;
  end_time: string;
  headcount: number;
  usage_type: ReservationUsageType;
  required_equipment: Record<string, boolean>;
}

export interface CopilotResponse {
  intent: string;
  provider: "llm" | "deterministic_fallback";
  parsed_filters: CopilotParsedFilters;
  rooms: CopilotRoomOut[];
  suggested_booking?: CopilotSuggestedBooking | null;
  assistant_message: string;
}

export class ApiError extends Error {
  status: number;
  code: string;
  ruleCode: string | null;
  alternatives: AlternativeSlotOut[];
  rawDetail: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    alternatives: AlternativeSlotOut[] = [],
    rawDetail: unknown = null,
    ruleCode: string | null = null,
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.ruleCode = ruleCode;
    this.alternatives = alternatives;
    this.rawDetail = rawDetail;
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL;
  if (configured && configured.trim().length > 0) {
    return configured.replace(/\/+$/, "");
  }
  return "http://localhost:8000/api/v1";
}

export function getStoredAccessToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem("r13_access_token");
}

function parseApiError(status: number, body: unknown): ApiError {
  const record =
    typeof body === "object" && body !== null
      ? (body as Record<string, unknown>)
      : {};
  const detail =
    typeof record.detail === "object" && record.detail !== null
      ? (record.detail as Record<string, unknown>)
      : record;
  const code =
    typeof detail.code === "string" ? detail.code : `HTTP_${status}`;
  const ruleCode =
    typeof detail.rule_code === "string"
      ? detail.rule_code
      : code.startsWith("RG")
        ? code.replace(/^(RG)(\d{2}).*/, "$1-$2")
        : null;
  const message =
    typeof detail.message === "string"
      ? detail.message
      : typeof record.detail === "string"
        ? record.detail
        : `Erreur API (${status})`;
  const alternatives = Array.isArray(detail.alternatives)
    ? (detail.alternatives as AlternativeSlotOut[])
    : [];
  return new ApiError(status, code, message, alternatives, body, ruleCode);
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    token?: string | null;
    idempotencyKey?: string;
    signal?: AbortSignal;
  } = {},
): Promise<{ data: T; status: number; latencyMs: number }> {
  const baseUrl = getApiBaseUrl();
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const headers: Record<string, string> = {};

  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const activeToken =
    options.token !== undefined ? options.token : getStoredAccessToken();
  if (activeToken) {
    headers["Authorization"] = `Bearer ${activeToken}`;
  }
  if (options.idempotencyKey) {
    headers["Idempotency-Key"] = options.idempotencyKey;
  }

  const startedAt = performance.now();
  const response = await fetch(`${baseUrl}${normalizedPath}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });
  const latencyMs = Math.round(performance.now() - startedAt);

  let parsedBody: unknown = null;
  const text = await response.text();
  if (text.length > 0) {
    try {
      parsedBody = JSON.parse(text);
    } catch {
      parsedBody = { detail: text };
    }
  }

  if (!response.ok) {
    throw parseApiError(response.status, parsedBody);
  }

  return {
    data: parsedBody as T,
    status: response.status,
    latencyMs,
  };
}

export async function loginApi(payload: {
  email: string;
  password: string;
  turnstile_token: string;
}) {
  const res = await apiRequest<AuthTokenResponse>("/auth/login", {
    method: "POST",
    body: payload,
    token: null,
  });
  return res.data;
}

export async function registerApi(payload: {
  email: string;
  password: string;
  full_name: string;
  turnstile_token: string;
}) {
  const res = await apiRequest<AuthTokenResponse>("/auth/register", {
    method: "POST",
    body: payload,
    token: null,
  });
  return res.data;
}

export async function mfaSetupApi(mfaToken: string) {
  const res = await apiRequest<MfaSetupResponse>("/auth/mfa/setup", {
    method: "POST",
    token: mfaToken,
  });
  return res.data;
}

export async function mfaVerifyApi(mfaToken: string, code: string) {
  const res = await apiRequest<AuthTokenResponse>("/auth/mfa/verify", {
    method: "POST",
    body: { code },
    token: mfaToken,
  });
  return res.data;
}

export async function getMeApi(token?: string | null) {
  const res = await apiRequest<UserProfile>("/auth/me", { token });
  return res.data;
}

export async function getPropertyUnitsApi(type?: string) {
  const query = type ? `?type=${encodeURIComponent(type)}` : "";
  const res = await apiRequest<PropertyUnitOut[]>(`/property-units${query}`);
  return res.data;
}

export interface RoomSearchParams {
  space_type?: string;
  building_id?: string;
  min_capacity?: number;
  capacity_mode?: "normal" | "exam";
  equipment?: EquipmentKey[];
  diploma?: string;
  status?: string;
  available_start?: string;
  available_end?: string;
}

export async function searchRoomsApi(params: RoomSearchParams) {
  const qs = new URLSearchParams();
  if (params.space_type) qs.set("space_type", params.space_type);
  if (params.building_id) qs.set("building_id", params.building_id);
  if (params.min_capacity && params.min_capacity > 0) {
    qs.set("min_capacity", String(params.min_capacity));
  }
  if (params.capacity_mode) qs.set("capacity_mode", params.capacity_mode);
  if (params.equipment && params.equipment.length > 0) {
    for (const eq of params.equipment) {
      qs.append("equipment", eq);
    }
  }
  if (params.diploma) qs.set("diploma", params.diploma);
  if (params.status) qs.set("status", params.status);
  if (params.available_start) qs.set("available_start", params.available_start);
  if (params.available_end) qs.set("available_end", params.available_end);

  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<RoomSearchResponse>(`/rooms${suffix}`);
}

export async function createRoomApi(payload: RoomCreatePayload) {
  const res = await apiRequest<RoomOut>("/rooms", {
    method: "POST",
    body: payload,
  });
  return res.data;
}

export async function updateRoomApi(
  roomId: string,
  payload: RoomUpdatePayload,
) {
  const res = await apiRequest<RoomOut>(`/rooms/${roomId}`, {
    method: "PATCH",
    body: payload,
  });
  return res.data;
}

export interface QrVerifyResponse {
  valid: boolean;
  window_state: "active" | "upcoming" | "expired" | "revoked";
  checked_at: string;
  reservation_id: string;
  status: ReservationStatus;
  usage_type: ReservationUsageType;
  motif: string;
  start_time: string;
  end_time: string;
  requester_role: UserRole;
  room: {
    id: string;
    code: string;
    name: string;
    status: RoomStatus;
  };
}

export async function verifyReservationQrApi(qrToken: string) {
  const res = await apiRequest<QrVerifyResponse>(
    `/reservations/verify-qr/${encodeURIComponent(qrToken)}`,
  );
  return res.data;
}

export async function getRoomDetailApi(roomId: string) {
  const res = await apiRequest<RoomDetailOut>(`/rooms/${roomId}`);
  return res.data;
}

export async function createReservationApi(
  payload: {
    room_id: string;
    start_time: string;
    end_time: string;
    motif: string;
    usage_type: ReservationUsageType;
    headcount: number;
    required_equipment: Record<string, boolean>;
  },
  idempotencyKey: string,
) {
  return apiRequest<ReservationCreateOutcome>("/reservations", {
    method: "POST",
    body: payload,
    idempotencyKey,
  });
}

export async function createRecurringReservationApi(
  payload: {
    room_id: string;
    motif: string;
    usage_type: ReservationUsageType;
    headcount: number;
    required_equipment: Record<string, boolean>;
    start_date: string;
    end_date: string;
    days_of_week: number[];
    start_clock: string;
    end_clock: string;
    tz_offset_minutes: number;
  },
  idempotencyKey: string,
) {
  return apiRequest<RecurringReservationOutcome>("/reservations/recurring", {
    method: "POST",
    body: payload,
    idempotencyKey,
  });
}

export async function listReservationsApi(statusFilter?: ReservationStatus) {
  const qs = new URLSearchParams({ limit: "200" });
  if (statusFilter) qs.set("status", statusFilter);
  const res = await apiRequest<ReservationOut[]>(
    `/reservations?${qs.toString()}`,
  );
  return res.data;
}

export async function decideReservationApi(
  reservationId: string,
  payload: { action: "confirm" | "refuse" | "cancel"; reason?: string },
) {
  const res = await apiRequest<ReservationOut>(
    `/reservations/${reservationId}/decision`,
    {
      method: "POST",
      body: payload,
    },
  );
  return res.data;
}

export async function getCalendarApi(params: {
  start: string;
  end: string;
  building_id?: string;
  room_id?: string;
  usage_type?: string;
  status?: string[];
}) {
  const qs = new URLSearchParams({
    start: params.start,
    end: params.end,
  });
  if (params.building_id) qs.set("building_id", params.building_id);
  if (params.room_id) qs.set("room_id", params.room_id);
  if (params.usage_type) qs.set("usage_type", params.usage_type);
  if (params.status && params.status.length > 0) {
    for (const st of params.status) {
      qs.append("status", st);
    }
  }
  const res = await apiRequest<CalendarResponse>(`/calendar?${qs.toString()}`);
  return res.data;
}

export async function listArbitrageProposalsApi(
  statusFilter: "pending" | "approved" | "rejected" = "pending",
) {
  const res = await apiRequest<ArbitrageProposalDetailOut[]>(
    `/arbitrage/proposals?status=${statusFilter}`,
  );
  return res.data;
}

export async function executeArbitrageProposalApi(
  proposalId: string,
  action: "approve" | "reject",
  reason?: string,
) {
  const res = await apiRequest<ArbitrageExecuteResponse>(
    `/arbitrage/proposals/${proposalId}/execute`,
    {
      method: "POST",
      body: { action, reason },
    },
  );
  return res.data;
}

export async function getNotificationsApi() {
  const res = await apiRequest<NotificationFeedResponse>("/notifications");
  return res.data;
}

export async function markNotificationReadApi(notificationId: string) {
  const res = await apiRequest<NotificationOut>(
    `/notifications/${notificationId}/read`,
    { method: "PATCH" },
  );
  return res.data;
}

export async function markAllNotificationsReadApi() {
  const res = await apiRequest<{ updated: number }>(
    "/notifications/read-all",
    { method: "PATCH" },
  );
  return res.data;
}

export async function copilotSearchApi(
  query: string,
  locale: "fr" | "ar" | "en",
) {
  return apiRequest<CopilotResponse>("/ai/copilot", {
    method: "POST",
    body: { query, locale },
  });
}

export type MaintenanceUrgency = "basse" | "moyenne" | "haute" | "critique";
export type MaintenanceStatus =
  | "declare"
  | "planifie"
  | "en_cours"
  | "resolu"
  | "cloture";
export type MaintenanceProviderType = "interne" | "externe";
export type R7BudgetStatus = "pending" | "approved" | "rejected";

export interface PublicCampusRoomOut {
  id: string;
  code: string;
  name: string;
  building_code: string;
  building_name: string;
  floor_level: number;
  space_type: RoomSpaceType;
  max_capacity: number;
  equipment: Record<string, boolean>;
  diploma_programs: string[];
  status: RoomStatus;
  qr_passport_token: string;
  is_occupied_now?: boolean;
  current_motif?: string | null;
  current_requester_role?: string | null;
  current_end_time?: string | null;
  today_reservations_count?: number;
}

export interface RoomPassportResponse {
  room: {
    id: string;
    code: string;
    name: string;
    building_code: string;
    building_name: string;
    space_type: RoomSpaceType;
    max_capacity: number;
    equipment: Record<string, boolean>;
    diploma_programs: string[];
    status: RoomStatus;
  };
  access_pass: {
    valid: boolean;
    reservation_id: string;
    qr_access_token: string;
    usage_type: ReservationUsageType;
    start_time: string;
    end_time: string;
    checked_in_real?: boolean;
    usage_status?: string | null;
  } | null;
  active_tickets_count: number;
  next_exam_in_minutes: number | null;
  is_occupied_now?: boolean;
  today_schedule?: Array<{
    id: string;
    motif: string;
    usage_type: ReservationUsageType;
    status: ReservationStatus;
    start_time: string;
    end_time: string;
    requester_role: string;
    is_current: boolean;
  }>;
}

export interface VisionTriageResponse {
  provider: string;
  room_id: string;
  room_code: string;
  fault_category: string;
  description_fr: string;
  urgency: MaintenanceUrgency;
  exam_escalation_flag: boolean;
  upcoming_session_type?: string | null;
  photo_url?: string | null;
  r7_estimated_cost: string;
  r7_budget_precheck: "approved" | "review_needed";
}

export interface TimelineStepOut {
  step: string;
  timestamp: string;
  progress_pct?: number | null;
  actor_id?: string | null;
}

export interface MaintenanceTicketOut {
  id: string;
  ticket_number: string;
  room_id: string;
  room_code?: string | null;
  reporter_id: string;
  description: string;
  photos: Array<{ url: string; mime_type?: string; captured_at?: string }>;
  urgency: MaintenanceUrgency;
  status: MaintenanceStatus;
  progress_pct: number;
  provider_type?: MaintenanceProviderType | null;
  provider_name?: string | null;
  quote_amount?: string | null;
  final_cost?: string | null;
  r7_budget_status?: R7BudgetStatus | null;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  ai_triage_result?: Record<string, unknown> | null;
  exam_escalation_flag: boolean;
  inventory_item_id?: string | null;
  due_at?: string;
  escalation_level?: number;
  is_blocking?: boolean;
  is_recurring_alert?: boolean;
  created_at: string;
  updated_at: string;
  timeline: TimelineStepOut[];
}

export interface BudgetCheckResponse {
  ticket_id: string;
  quote_amount: string;
  r7_budget_status: R7BudgetStatus;
  approved: boolean;
  r7_reference: string;
  reason: string;
}

export interface OccupancyReportResponse {
  month: string;
  available_hours_per_room: number;
  total_rooms: number;
  average_occupancy_pct: number;
  real_occupancy_pct?: number;
  total_booked_hours: number;
  total_real_occupied_hours?: number;
  unopened_r2_sessions_count?: number;
  declared_unused_count?: number;
  rooms: Array<{
    room_id: string;
    room_code: string;
    room_name: string;
    space_type: RoomSpaceType;
    status: RoomStatus;
    booked_hours: number;
    real_occupied_hours?: number;
    occupancy_rate_pct: number;
    real_occupancy_rate_pct?: number;
    reservations_count: number;
  }>;
  ghost_rooms: Array<{
    room_id: string;
    room_code: string;
    room_name: string;
    occupancy_rate_pct: number;
  }>;
  peak_hours_histogram: Array<{
    hour: string;
    confirmed_slots: number;
  }>;
}

export interface HeritageUnitNode {
  id: string;
  code: string;
  name: string;
  type: string;
  surface_m2?: string | null;
  condition_state?: string | null;
  estimated_value?: string | null;
  rooms_count: number;
  maintenance_rooms_count: number;
  cumulative_maintenance_cost_dzd: string;
  rooms: Array<{
    id: string;
    code: string;
    name: string;
    space_type: RoomSpaceType;
    max_capacity: number;
    status: RoomStatus;
    cumulative_maintenance_cost_dzd: string;
  }>;
  children: HeritageUnitNode[];
}

export interface AnnualStateReportResponse {
  year: number;
  total_units: number;
  total_rooms: number;
  maintenance_rooms: number;
  total_surface_m2: string;
  total_estimated_value_dzd: string;
  units_by_condition: Record<string, number>;
  incurred_final_cost_dzd: string;
  approved_quotes_pending_completion_dzd: string;
  pending_r7_quotes_dzd: string;
  preventive_reserve_dzd: string;
  estimated_annual_budget_dzd: string;
  priority_works: Array<{
    kind: string;
    reference: string;
    description: string;
    urgency: string;
    estimated_cost_dzd: string;
  }>;
}

export async function fetchPublicCampusRoomsApi(params: {
  q?: string;
  building_code?: string;
  diploma?: string;
} = {}) {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.building_code) qs.set("building_code", params.building_code);
  if (params.diploma) qs.set("diploma", params.diploma);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiRequest<PublicCampusRoomOut[]>(
    `/public/campus-rooms${suffix}`,
    { token: null },
  );
  return res.data;
}

export async function getRoomPassportApi(token: string) {
  const res = await apiRequest<RoomPassportResponse>(
    `/rooms/passport/${encodeURIComponent(token)}`,
  );
  return res.data;
}

export async function visionTriageApi(formData: FormData) {
  const baseUrl = getApiBaseUrl();
  const token = getStoredAccessToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const response = await fetch(`${baseUrl}/ai/vision-triage`, {
    method: "POST",
    headers,
    body: formData,
  });
  const body = await response.json();
  if (!response.ok) {
    throw parseApiError(response.status, body);
  }
  return body as VisionTriageResponse;
}

export async function createMaintenanceTicketApi(formData: FormData) {
  const baseUrl = getApiBaseUrl();
  const token = getStoredAccessToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const response = await fetch(`${baseUrl}/maintenance/tickets`, {
    method: "POST",
    headers,
    body: formData,
  });
  const body = await response.json();
  if (!response.ok) {
    throw parseApiError(response.status, body);
  }
  return body as {
    receipt_confirmed: boolean;
    receipt_reference: string;
    ticket: MaintenanceTicketOut;
  };
}

export async function listMaintenanceTicketsApi(
  view: "active" | "archive" | "all" = "active",
) {
  const res = await apiRequest<MaintenanceTicketOut[]>(
    `/maintenance/tickets?view=${view}`,
  );
  return res.data;
}

export async function getMaintenanceTicketApi(id: string) {
  const res = await apiRequest<MaintenanceTicketOut>(
    `/maintenance/tickets/${id}`,
  );
  return res.data;
}

export async function planMaintenanceTicketApi(
  id: string,
  payload: {
    scheduled_start?: string;
    scheduled_end?: string;
    provider_type: MaintenanceProviderType;
    provider_name?: string;
    quote_amount?: string;
  },
) {
  const res = await apiRequest<{
    ticket: MaintenanceTicketOut;
    room_status: RoomStatus;
    impacted_reservations_count: number;
  }>(`/maintenance/tickets/${id}/plan`, {
    method: "POST",
    body: payload,
  });
  return res.data;
}

export async function progressMaintenanceTicketApi(
  id: string,
  payload: {
    status: "en_cours" | "resolu" | "cloture";
    progress_pct?: number;
    final_cost?: string;
    note?: string;
  },
) {
  const res = await apiRequest<MaintenanceTicketOut>(
    `/maintenance/tickets/${id}/progress`,
    { method: "PATCH", body: payload },
  );
  return res.data;
}

export async function budgetCheckMaintenanceTicketApi(
  id: string,
  quote_amount?: string,
) {
  const res = await apiRequest<BudgetCheckResponse>(
    `/maintenance/tickets/${id}/budget-check`,
    { method: "POST", body: quote_amount ? { quote_amount } : {} },
  );
  return res.data;
}

export interface InteropRoomAvailability {
  room_id: string;
  room_code: string;
  availability: "libre" | "occupee" | "occupe" | "maintenance" | "fermee" | "jour_ferie";
  rule_code?: string | null;
  max_capacity: number;
  conflicts: Array<{
    reservation_id: string;
    usage_type: ReservationUsageType;
    priority_rank: number;
    start_time: string;
    end_time: string;
    source: string;
  }>;
}

export async function interopAvailabilityApi(payload: {
  start_time: string;
  end_time: string;
  min_capacity?: number;
  equipment?: string[];
  room_ids?: string[];
}) {
  return apiRequest<{
    start_time: string;
    end_time: string;
    rooms: InteropRoomAvailability[];
  }>("/interop/availability", {
    method: "POST",
    body: payload,
  });
}

export async function interopReserveApi(
  payload: {
    source: "R2" | "R6";
    room_id: string;
    start_time: string;
    end_time: string;
    motif: string;
    usage_type: ReservationUsageType;
    headcount: number;
    required_equipment: Record<string, boolean>;
  },
  idempotencyKey: string,
) {
  return apiRequest<ReservationCreateOutcome>("/interop/reservations", {
    method: "POST",
    body: payload,
    idempotencyKey,
  });
}

export interface ReportsAnalyticsResponse {
  month: string;
  reserved_occupancy_pct: number;
  real_occupancy_pct: number;
  no_show_gap_pct: number;
  r2_unopened_count: number;
  total_booked_hours: number;
  sla_compliance_pct: number;
  cumulative_maintenance_cost_dzd: number;
  blocs: Array<{
    code: string;
    name: string;
    rooms_count: number;
    normal_seats: number;
    exam_seats: number;
    open_tickets: number;
    reserved_occupancy_pct: number;
    real_occupancy_pct: number;
  }>;
  space_types: Array<{ key: string; count: number; hours: number }>;
  usage_types: Array<{ key: string; count: number; hours: number }>;
  peak_hours: Array<{ hour: string; confirmed_slots: number }>;
  top_rooms: Array<{
    room_id: string;
    code: string;
    name: string;
    space_type: RoomSpaceType;
    occupancy_pct: number;
    real_occupancy_pct: number;
    booked_hours: number;
  }>;
  bottom_rooms: Array<{
    room_id: string;
    code: string;
    name: string;
    space_type: RoomSpaceType;
    occupancy_pct: number;
    real_occupancy_pct: number;
    booked_hours: number;
  }>;
}

export async function getReportsAnalyticsApi(month: string) {
  const res = await apiRequest<ReportsAnalyticsResponse>(
    `/reports/analytics?month=${encodeURIComponent(month)}`,
  );
  return res.data;
}

export async function getOccupancyReportApi(month: string) {
  const res = await apiRequest<OccupancyReportResponse>(
    `/reports/occupancy?month=${encodeURIComponent(month)}&format=json`,
  );
  return res.data;
}

export async function getHeritageTreeApi() {
  const res = await apiRequest<HeritageUnitNode[]>("/heritage/tree");
  return res.data;
}

export async function getAnnualStateReportApi(year: number) {
  const res = await apiRequest<AnnualStateReportResponse>(
    `/reports/annual-state?year=${year}&format=json`,
  );
  return res.data;
}

export async function downloadReportBlobApi(path: string, filename: string) {
  const baseUrl = getApiBaseUrl();
  const token = getStoredAccessToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const response = await fetch(`${baseUrl}${path}`, { headers });
  if (!response.ok) {
    throw new Error(`Export failed (${response.status})`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export interface SharedSlotItem {
  day: "sun" | "mon" | "tue" | "wed" | "thu";
  start: string;
  end: string;
  department_id: string;
}

export interface AttributionItemOut {
  room_id: string;
  room_code: string;
  room_name: string;
  building_id: string;
  building_code: string;
  building_name: string;
  space_type: string;
  nominal_capacity: number;
  exam_capacity: number;
  owner_scope: string;
  semester: string;
  attribution_id?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  shared_slots: SharedSlotItem[];
  status: string;
  published_at?: string | null;
}

export async function listAttributionsApi(params: {
  semester?: string;
  building_id?: string;
  department_id?: string;
} = {}) {
  const qs = new URLSearchParams();
  if (params.semester) qs.set("semester", params.semester);
  if (params.building_id) qs.set("building_id", params.building_id);
  if (params.department_id) qs.set("department_id", params.department_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiRequest<AttributionItemOut[]>(`/attributions${suffix}`);
  return res.data;
}

export async function copyAttributionsApi(
  source_semester: string,
  target_semester: string,
) {
  const res = await apiRequest<{ copied_count: number; semester: string }>(
    "/attributions/copy",
    { method: "POST", body: { source_semester, target_semester } },
  );
  return res.data;
}

export async function upsertAttributionApi(
  roomId: string,
  payload: {
    semester: string;
    department_id: string | null;
    shared_slots: SharedSlotItem[];
  },
) {
  const res = await apiRequest<AttributionItemOut>(`/attributions/${roomId}`, {
    method: "PUT",
    body: payload,
  });
  return res.data;
}

export async function publishAttributionsApi(semester: string) {
  const res = await apiRequest<{
    published_count: number;
    notified_n1_count: number;
  }>("/attributions/publish", {
    method: "POST",
    body: { semester },
  });
  return res.data;
}

export async function bulkUpdateAttributionsApi(payload: {
  semester: string;
  room_ids: string[];
  department_id: string | null;
}) {
  const res = await apiRequest<{
    updated_count: number;
    semester: string;
    department_id: string | null;
    notified_n1_count: number;
  }>("/attributions/bulk", {
    method: "POST",
    body: payload,
  });
  return res.data;
}

export type InventoryCondition = "neuf" | "bon" | "usure" | "hors_service";

export interface InventoryItemOut {
  id: string;
  inventory_number: string;
  designation: string;
  category: string;
  condition: InventoryCondition;
  room_id: string;
  room_code: string;
  entry_date: string;
}

export interface InventoryMovementOut {
  id: string;
  item_id: string;
  from_room_id?: string | null;
  from_room_code?: string | null;
  to_room_id: string;
  to_room_code: string;
  moved_by_id: string;
  reason: string;
  moved_at: string;
}

export async function listInventoryApi(params: {
  room_id?: string;
  building_id?: string;
  condition?: InventoryCondition;
  q?: string;
  limit?: number;
} = {}) {
  const qs = new URLSearchParams();
  if (params.room_id) qs.set("room_id", params.room_id);
  if (params.building_id) qs.set("building_id", params.building_id);
  if (params.condition) qs.set("condition", params.condition);
  if (params.q) qs.set("q", params.q);
  if (params.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  const res = await apiRequest<InventoryItemOut[]>(`/inventory${suffix}`);
  return res.data;
}

export async function createInventoryItemApi(payload: {
  inventory_number: string;
  designation: string;
  category: string;
  condition: InventoryCondition;
  room_id: string;
  entry_date: string;
}) {
  const res = await apiRequest<InventoryItemOut>("/inventory", {
    method: "POST",
    body: payload,
  });
  return res.data;
}

export async function updateInventoryItemApi(
  itemId: string,
  payload: {
    inventory_number?: string;
    designation?: string;
    category?: string;
    condition?: InventoryCondition;
    room_id?: string;
    entry_date?: string;
    reason?: string;
  },
) {
  const res = await apiRequest<InventoryItemOut>(`/inventory/${itemId}`, {
    method: "PATCH",
    body: payload,
  });
  return res.data;
}

export async function deleteInventoryItemApi(itemId: string, reason?: string) {
  const suffix = reason ? `?reason=${encodeURIComponent(reason)}` : "";
  const res = await apiRequest<{
    deleted: boolean;
    id: string;
    inventory_number: string;
  }>(`/inventory/${itemId}${suffix}`, {
    method: "DELETE",
  });
  return res.data;
}

export async function moveInventoryItemApi(
  itemId: string,
  payload: { to_room_id: string; reason: string },
) {
  const res = await apiRequest<{ item: InventoryItemOut; movement_id: string }>(
    `/inventory/${itemId}/move`,
    { method: "POST", body: payload },
  );
  return res.data;
}

export async function listInventoryMovementsApi(itemId: string) {
  const res = await apiRequest<InventoryMovementOut[]>(
    `/inventory/${itemId}/movements`,
  );
  return res.data;
}

export interface AdvanceClockResponse {
  effective_now: string;
  total_offset_hours: number;
  escalated_level_1: string[];
  escalated_level_2: string[];
  pending_48h_reminders_sent: number;
  emails_dispatched: number;
}

export async function advanceMaintenanceClockApi(hours: number) {
  const res = await apiRequest<AdvanceClockResponse>(
    "/maintenance/advance-clock",
    { method: "POST", body: { hours } },
  );
  return res.data;
}

export async function declareReservationUsageApi(
  reservationId: string,
  payload: { usage_status: "oui" | "non"; attendance_opened?: boolean },
) {
  const res = await apiRequest<ReservationOut>(
    `/reservations/${reservationId}/declare-usage`,
    { method: "PATCH", body: payload },
  );
  return res.data;
}

export interface AccessibleRoomOut {
  room_id: string;
  room_code: string;
  room_name: string;
  space_type: RoomSpaceType;
  nominal_capacity: number;
  max_capacity: number;
  exam_capacity: number;
  access_mode: "exclusive" | "shared";
  shared_slots: SharedSlotItem[];
}

export async function interopAccessibleRoomsApi(
  departmentId: string,
  semester = "2026-S1",
) {
  const res = await apiRequest<AccessibleRoomOut[]>(
    `/interop/accessible-rooms?department_id=${encodeURIComponent(departmentId)}&semester=${encodeURIComponent(semester)}`,
  );
  return res.data;
}

export interface InteropSeriesResponse {
  series_id: string;
  idempotent_replay: boolean;
  created: ReservationOut[];
  skipped_holidays: Array<{ date: string; label: string; rule_code: string }>;
  conflicts: RecurringConflictOut[];
}

export async function interopSeriesApi(
  payload: {
    room_id: string;
    department_id?: string;
    semester?: string;
    motif: string;
    usage_type: ReservationUsageType;
    activity_mode?: string;
    headcount: number;
    required_equipment: Record<string, boolean>;
    start_date: string;
    end_date: string;
    days_of_week: number[];
    start_clock: string;
    end_clock: string;
    tz_offset_minutes: number;
  },
  idempotencyKey: string,
) {
  return apiRequest<InteropSeriesResponse>("/interop/series", {
    method: "POST",
    body: payload,
    idempotencyKey,
  });
}

export interface DashboardSummaryResponse {
  dashboard_code: "TB-01" | "TB-02" | "TB-03" | "TB-04" | "TB-PUBLIC";
  role: UserRole;
  sub_role?: string | null;
  effective_now: string;
  metrics: Record<string, unknown>;
}

export interface DashboardBlocRow {
  building_id: string;
  building_code: string;
  building_name: string;
  surface_m2: number;
  construction_year: number | null;
  floors_count: number;
  condition_state: string;
  opening_hours: string;
  rooms_count: number;
  rooms_total: number;
  rooms_available: number;
  rooms_maintenance: number;
  nominal_capacity_total: number;
  exam_capacity_total: number;
  reserved_hours: number;
  real_occupied_hours: number;
  reserved_pct: number;
  real_pct: number;
  inventory_items_count: number;
  open_tickets_count: number;
  overdue_tickets_count: number;
  maintenance_cost_dzd: number;
}

export interface DashboardBlocsResponse {
  role: UserRole;
  effective_now: string;
  blocs: DashboardBlocRow[];
  shared_amphis: Array<{
    room_id: string;
    room_code: string;
    room_name: string;
    building_code: string;
    slots: SharedSlotItem[];
  }>;
}

export async function getDashboardSummaryApi() {
  const res = await apiRequest<DashboardSummaryResponse>("/dashboards/summary");
  return res.data;
}

export async function getDashboardBlocsApi() {
  const res = await apiRequest<DashboardBlocsResponse>("/dashboards/blocs");
  return res.data;
}

export async function downloadRoomSheetPdfApi(roomId: string, roomCode: string) {
  return downloadReportBlobApi(
    `/reports/room-sheet/${roomId}.pdf`,
    `fiche-salle-${roomCode}.pdf`,
  );
}

export async function downloadRoomPlanPdfApi(
  roomId: string,
  roomCode: string,
  weekStart?: string,
) {
  const suffix = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return downloadReportBlobApi(
    `/reports/room-plan/${roomId}.pdf${suffix}`,
    `planning-${roomCode}.pdf`,
  );
}

export async function downloadInventoryPdfApi() {
  return downloadReportBlobApi("/reports/inventory.pdf", "inventaire-r7.pdf");
}

export async function downloadInventoryCsvApi() {
  return downloadReportBlobApi("/reports/inventory.csv", "inventaire-r7.csv");
}

export async function downloadAttributionsPdfApi(semester = "2026-S1") {
  return downloadReportBlobApi(
    `/reports/attributions.pdf?semester=${encodeURIComponent(semester)}`,
    `attributions-${semester}.pdf`,
  );
}
