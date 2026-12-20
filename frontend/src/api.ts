import type {
  ActiveDelivery,
  ActivityEvent,
  ApiErrorPayload,
  Bundle,
  DeliverResponse,
  HealthInfo,
  ImpactData,
  MatchSuggestion,
  PlanStep,
  RaceSimulationResponse,
  Shelter,
  Stats,
  StormSimulationResponse,
  Urgency,
} from './types';

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || 'http://localhost:8000'
).replace(/\/+$/, '');

export class ApiError extends Error {
  status: number;
  code: string;
  details: ApiErrorPayload['details'];
  requestId: string | null;

  constructor(status: number, payload: ApiErrorPayload, requestId: string | null) {
    super(payload.message);
    this.name = 'ApiError';
    this.status = status;
    this.code = payload.code;
    this.details = payload.details;
    this.requestId = requestId;
  }
}

export function makeIdempotencyKey(prefix: string): string {
  const rand =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  return `${prefix}-${rand}`;
}

let lastRequestId: string | null = null;
export function getLastRequestId(): string | null {
  return lastRequestId;
}

async function request<T>(
  path: string,
  options: {
    method?: string;
    volunteerId?: string;
    body?: unknown;
    idempotencyKey?: string;
  } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.volunteerId) {
    headers['X-Volunteer-Id'] = options.volunteerId;
  }
  if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (options.idempotencyKey) {
    headers['Idempotency-Key'] = options.idempotencyKey;
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });

  const reqId = res.headers.get('x-request-id') || res.headers.get('x-amzn-requestid');
  if (reqId) {
    lastRequestId = reqId;
  }

  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const errObj =
      data && typeof data === 'object' && 'error' in data
        ? (data as { error: ApiErrorPayload }).error
        : { code: `HTTP_${res.status}`, message: `Request failed with status ${res.status}` };
    throw new ApiError(res.status, errObj, reqId);
  }

  return data as T;
}

export const api = {
  health: () => request<HealthInfo>('/health'),
  bundles: (status?: string, itemType?: string) => {
    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (itemType) params.set('item_type', itemType);
    const qs = params.toString();
    return request<{ bundles: Bundle[]; count: number }>(`/bundles${qs ? `?${qs}` : ''}`);
  },
  shelters: () => request<{ shelters: Shelter[]; count: number }>('/shelters'),
  stats: () => request<Stats>('/stats'),
  impact: () => request<ImpactData>('/impact'),
  activity: (limit = 50) =>
    request<{ events: ActivityEvent[]; count: number }>(`/activity?limit=${limit}`),
  activeDeliveries: (volunteerId: string) =>
    request<{ active: ActiveDelivery[]; count: number }>('/volunteers/me/active', {
      volunteerId,
    }),
  matches: () =>
    request<{ suggestions: MatchSuggestion[]; count: number }>('/match/suggest'),
  plan: (volunteerId: string, limit = 3) =>
    request<{ plan: PlanStep[]; count: number }>('/plan', {
      method: 'POST',
      volunteerId,
      body: { limit },
    }),
  claim: (bundleId: string, shelterId: string, volunteerId: string, idempotencyKey?: string) =>
    request<{ bundle: Bundle; shelter: Shelter; request_id: string }>(
      `/bundles/${encodeURIComponent(bundleId)}/claim`,
      {
        method: 'POST',
        volunteerId,
        idempotencyKey: idempotencyKey ?? makeIdempotencyKey(`claim-${bundleId}`),
        body: { shelter_id: shelterId },
      },
    ),
  release: (bundleId: string, volunteerId: string) =>
    request<{ bundle: Bundle; request_id: string }>(
      `/bundles/${encodeURIComponent(bundleId)}/release`,
      { method: 'POST', volunteerId, body: {} },
    ),
  deliver: (bundleId: string, volunteerId: string, idempotencyKey?: string) =>
    request<DeliverResponse>(`/bundles/${encodeURIComponent(bundleId)}/deliver`, {
      method: 'POST',
      volunteerId,
      idempotencyKey: idempotencyKey ?? makeIdempotencyKey(`deliver-${bundleId}`),
      body: {},
    }),
  redirect: (bundleId: string, newShelterId: string, volunteerId: string) =>
    request<{ bundle: Bundle; shelter: Shelter; request_id: string }>(
      `/bundles/${encodeURIComponent(bundleId)}/redirect`,
      { method: 'POST', volunteerId, body: { new_shelter_id: newShelterId } },
    ),
  patchShelter: (
    shelterId: string,
    payload: { remaining_needed?: number; urgency?: Urgency; temp_c?: number },
    volunteerId: string,
  ) =>
    request<{ shelter: Shelter; request_id: string }>(
      `/shelters/${encodeURIComponent(shelterId)}`,
      { method: 'PATCH', volunteerId, body: payload },
    ),
  simulateRace: (bundleId?: string, shelterId?: string) =>
    request<RaceSimulationResponse>('/simulate/race', {
      method: 'POST',
      body: { bundle_id: bundleId, shelter_id: shelterId },
    }),
  simulateStorm: (bundleId?: string, shelterId?: string, contenders = 20) =>
    request<StormSimulationResponse>('/simulate/storm', {
      method: 'POST',
      body: { bundle_id: bundleId, shelter_id: shelterId, contenders },
    }),
  reset: (claimTtlSeconds?: number) =>
    request<{ status: string; claim_ttl_seconds: number }>('/admin/reset', {
      method: 'POST',
      body: claimTtlSeconds ? { claim_ttl_seconds: claimTtlSeconds } : {},
    }),
};
