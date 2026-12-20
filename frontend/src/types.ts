export type ItemType = 'BLANKET' | 'JACKET' | 'THERMAL_KIT';
export type BundleStatus = 'AVAILABLE' | 'CLAIMED' | 'DELIVERED';
export type Urgency = 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type ShelterType = 'NIGHT_SHELTER' | 'RAILWAY_STATION' | 'NGO_HUB';
export type LangCode = 'en' | 'hi' | 'ta';

export interface Volunteer {
  id: 'vol_a' | 'vol_b' | 'vol_c';
  name: string;
  city: string;
}

export const VOLUNTEERS: Volunteer[] = [
  { id: 'vol_a', name: 'Aarav', city: 'Chennai' },
  { id: 'vol_b', name: 'Priya', city: 'Delhi' },
  { id: 'vol_c', name: 'Karthik', city: 'Lucknow' },
];

export interface HealthInfo {
  status: string;
  mode: 'local' | 'aws';
  region: string;
  tables: {
    donations: string;
    shelters: string;
    activity_log: string;
  };
  version: string;
  git_sha?: string | null;
  claim_ttl_seconds: number;
}

export interface Bundle {
  bundle_id: string;
  collection_point_name: string;
  area: string;
  city: string;
  lat: number;
  lon: number;
  item_type: ItemType;
  quantity_total: number;
  quantity_remaining: number;
  status: BundleStatus;
  claimed_by: string | null;
  claimed_by_name: string | null;
  claimed_at: string | null;
  claim_expires_at: number | null;
  seconds_left: number | null;
  target_shelter_id: string | null;
  urgency_at_claim: Urgency | null;
  version: number;
  updated_at: string;
}

export interface ScoreBreakdown {
  cold: number;
  cold_pts: number;
  unmet: number;
  unmet_pts: number;
  wait: number;
  wait_pts: number;
  scale: number;
  scale_pts: number;
  hours_waiting: number;
  temp_c: number;
}

export interface Shelter {
  shelter_id: string;
  name: string;
  area: string;
  city: string;
  lat: number;
  lon: number;
  type: ShelterType;
  needed_total: number;
  fulfilled: number;
  remaining_needed: number;
  urgency: Urgency;
  temp_c: number;
  last_need_change_at: string;
  version: number;
  updated_at: string;
  priority_score: number;
  score_breakdown: ScoreBreakdown;
}

export interface Stats {
  available_bundles: number;
  active_deliveries: number;
  urgent_shelters: number;
  people_covered: number;
  warmth_nights: number;
  total_bundles: number;
  total_shelters: number;
}

export interface ImpactData {
  total_delivered: number;
  people_covered: number;
  warmth_nights: number;
  total_remaining_needed: number;
  shelters_helped: number;
  total_shelters: number;
  cities_count: number;
  cities: string[];
  delivered_bundles: number;
  available_items: number;
}

export interface ActiveAlert {
  type: 'NEED_FULFILLED' | 'URGENCY_SPIKE';
  message: string;
}

export interface ActiveDelivery {
  bundle: Bundle;
  shelter: Shelter | null;
  alert: ActiveAlert | null;
  suggested_shelter: Shelter | null;
  seconds_left: number | null;
}

export interface RecommendedShelter {
  shelter_id: string;
  shelter_name: string;
  city: string;
  match_score: number;
  fit: number;
  proximity: number;
  distance_km: number;
  priority_score: number;
  deliverable_qty: number;
  leftover_qty: number;
  explanation: string;
}

export interface MatchSuggestion {
  bundle_id: string;
  collection_point_name: string;
  city: string;
  item_type: ItemType;
  quantity_remaining: number;
  recommended_shelter: RecommendedShelter;
}

export interface PlanStep {
  order: number;
  bundle_id: string;
  collection_point_name: string;
  bundle_city: string;
  item_type: ItemType;
  quantity_remaining: number;
  shelter_id: string;
  shelter_name: string;
  shelter_city: string;
  shelter_urgency: Urgency;
  match_score: number;
  deliverable_qty: number;
  leftover_qty: number;
  explanation: string;
}

export interface ActivityEvent {
  pk: string;
  sk: string;
  timestamp: string;
  kind: string;
  message: string;
  actor: string;
  bundle_id?: string | null;
  shelter_id?: string | null;
  http_status: number;
  db_result: string;
  condition_expression?: string | null;
  version_before?: number | null;
  version_after?: number | null;
  winner_name?: string | null;
  latency_ms: number;
  request_id: string;
}

export interface ApiErrorDetails {
  bundle_id?: string;
  shelter_id?: string;
  claimed_by_name?: string;
  claimed_at?: string;
  condition_expression?: string;
  version_before?: number;
  version_after?: number;
  db_result?: string;
  remaining_needed?: number;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: ApiErrorDetails;
}

export interface RaceResultItem {
  lane?: number;
  volunteer_id: string;
  volunteer_name: string;
  http_status: number;
  outcome: 'WINNER' | 'CONFLICT';
  db_result: string;
  latency_ms: number;
  version?: number;
  message?: string;
  error?: ApiErrorPayload;
}

export interface RaceSimulationResponse {
  bundle_id: string;
  shelter_id: string;
  winner: RaceResultItem | null;
  loser: RaceResultItem | null;
  results: RaceResultItem[];
  wins: number;
  conflicts: number;
}

export interface StormSimulationResponse {
  bundle_id: string;
  shelter_id: string;
  contenders: number;
  winner: RaceResultItem | null;
  wins: number;
  conflicts: number;
  results: RaceResultItem[];
}

export interface DeliverResponse {
  delivered_qty: number;
  leftover_qty: number;
  bundle: Bundle;
  shelter: Shelter;
  request_id: string;
  idempotency_replayed?: boolean;
}

export interface ToastMessage {
  id: string;
  tone: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message: string;
  httpStatus?: number;
  underTheHood?: {
    code: string;
    conditionExpression?: string;
    versionBefore?: number;
    versionAfter?: number;
    winnerName?: string;
    dbResult?: string;
  };
}
