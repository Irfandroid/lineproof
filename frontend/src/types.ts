export interface Probs {
  home: number;
  draw: number;
  away: number;
  over25: number;
  under25: number;
}

export interface FairOdds {
  home: number;
  draw: number;
  away: number;
  over25: number;
  under25: number;
}

export interface MatchSummary {
  match_id: string;
  league: string;
  league_name: string;
  season: string;
  date: string;
  home_team: string;
  away_team: string;
  home_goals: number;
  away_goals: number;
  result: string;
  probs: Probs;
  fair_odds: FairOdds;
  market_close_1x2_probs: number[] | null;
  edge_home: number | null;
  ah_model_home: number | null;
  ah_market_home: number | null;
}

export interface MatchDetail extends MatchSummary {
  market: Record<string, any>;
  ah: Record<string, any>;
  ratings: Record<string, number>;
  model: { lambda_home: number; lambda_away: number; rho: number };
  scorelines: number[][];
  edge: { home: number; draw: number; away: number } | null;
  flags: { code: string; severity: string; label: string }[];
  flags_note: string;
  market_stats: Record<string, any>;
}

export interface PreviewParagraph {
  text: string;
  fact_ids: string[];
  doc_ids: string[];
}

export interface Preview {
  match_id?: string;
  headline: string;
  paragraphs: PreviewParagraph[];
  generator: string;
  citations: { id: string; title: string; text: string }[];
  used_facts: string[];
  disclaimer: string;
  verification: { valid: boolean; errors: string[]; checked_numbers: number };
  fallback_reason?: string;
  rejected_generator?: string;
}

export interface Meta {
  project: string;
  version: string;
  disclaimer: string;
  seasons: string[];
  leagues: { code: string; name: string; country: string }[];
  match_count: number;
  replay_count: number;
  model_version: string;
  generated_at: string;
  methods: string[];
}

export interface BacktestSummary {
  version: string;
  generated_at: string;
  methodology: Record<string, any>;
  folds: Record<string, any>[];
  metrics: Record<string, any>;
  j1_external: Record<string, any> | null;
}

export interface CalibrationResponse {
  calibration: Record<string, any>;
  xg: Record<string, any>;
  metrics_ece: Record<string, { model: number; market: number }>;
}

export interface StrategiesResponse {
  strategies: Record<string, any>;
  thresholds: Record<string, number>;
}

export interface ReplaySummary {
  replay_id: string;
  match_id: string;
  date: string;
  competition: string;
  home_team: string;
  away_team: string;
  final_score: { home: number; away: number };
  counts: { goals: number; red_cards: number; penalties: number; critical_events?: number };
  events_count: number;
  baseline: Record<string, any>;
  xg: Record<string, any> | null;
  pre_match_champion: Probs;
  pre_match_source?: string;
}

export interface ReplayEvent {
  minute: number;
  second: number;
  type: string;
  team: "home" | "away" | null;
  player: string | null;
  detail: string | null;
}

export interface ReplayDetail extends Omit<ReplaySummary, "events_count"> {
  events: ReplayEvent[];
  pre_match_source: string;
}

export interface LiveTick {
  type: "snapshot" | "tick" | "finished" | "control";
  minute: number;
  second: number;
  score: { home: number; away: number };
  red_cards: { home: number; away: number };
  status: "open" | "suspended" | "halftime" | "fulltime";
  suspended_until: number | null;
  last_event: ReplayEvent | null;
  ah_line: number;
  probabilities: {
    home: number; draw: number; away: number;
    over25: number; under25: number; ah_home: number; ah_away: number;
  };
  fair_odds: Record<string, number | null>;
  lambdas_remaining: { home: number; away: number };
  repricing_ms: number;
  events?: ReplayEvent[];
  replay?: ReplaySummary;
  control?: { speed: number; paused: boolean; max_speed?: number };
  clock_seconds?: number;
}

export interface ModelsResponse {
  registry: { models: Record<string, any>[]; updated_at?: string };
  champion: Record<string, any> | null;
  xg: Record<string, any>;
  xg_coefficients: { feature: string; coef: number }[];
  inplay_params: Record<string, any>;
}

export interface MonitoringResponse {
  monitoring: Record<string, any>;
  benchmark: Record<string, any>;
  calibration: Record<string, any>;
  metrics: Record<string, any>;
}
