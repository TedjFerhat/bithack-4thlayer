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
  unit_id: string | null;
  totp_enabled: boolean;
}

export interface AuthTokenResponse {
  mfa_required: boolean;
  mfa_setup_required: boolean;
  mfa_token?: string | null;
  access_token?: string | null;
  refresh_token?: string | null;
  token_type: string;
  user?: UserProfile | null;
}

export interface MfaSetupResponse {
  secret: string;
  otpauth_uri: string;
  qr_png_base64: string;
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
  idempotency_key?: string | null;
  qr_access_token: string;
  validated_by?: string | null;
  created_at: string;
  updated_at: string;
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
  alternatives: AlternativeSlotOut[];
  rawDetail: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    alternatives: AlternativeSlotOut[] = [],
    rawDetail: unknown = null,
  ) {
    super(message);
    this.status = status;
    this.code = code;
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
  const message =
    typeof detail.message === "string"
      ? detail.message
      : typeof record.detail === "string"
        ? record.detail
        : `Erreur API (${status})`;
  const alternatives = Array.isArray(detail.alternatives)
    ? (detail.alternatives as AlternativeSlotOut[])
    : [];
  return new ApiError(status, code, message, alternatives, body);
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
  const suffix = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
  const res = await apiRequest<ReservationOut[]>(`/reservations${suffix}`);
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
  } | null;
  active_tickets_count: number;
  next_exam_in_minutes: number | null;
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
  total_booked_hours: number;
  rooms: Array<{
    room_id: string;
    room_code: string;
    room_name: string;
    space_type: RoomSpaceType;
    status: RoomStatus;
    booked_hours: number;
    occupancy_rate_pct: number;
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

export async function listMaintenanceTicketsApi() {
  const res = await apiRequest<MaintenanceTicketOut[]>("/maintenance/tickets");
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
  availability: "libre" | "occupe" | "maintenance";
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
