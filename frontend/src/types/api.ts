export interface User {
  id: number;
  username: string;
  email: string;
  is_admin: boolean;
  is_finance_only: boolean;
  tz_iana: string;
  token_balance: number;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface Cycle {
  id: number;
  user_id: number;
  period_start_date: string;
  period_end_date: string | null;
  period_length: number | null;
  cycle_length: number | null;
  max_pain_score: number | null;
  total_pain_days: number;
}

export interface CycleUpdatePayload {
  period_start_date: string;
  period_end_date: string | null;
}

export interface CyclePainPoint {
  cycle_day: number;
  avg_pain: number | null;
  sample_count: number;
}

export interface CycleDetailResponse {
  cycle: Cycle;
  pain_distribution: CyclePainPoint[];
}

export interface DailyRecord {
  id: number;
  user_id: number;
  date: string;
  cycle_id: number | null;
  cycle_day: number | null;
  is_period: boolean;
  period_observed: boolean | null;
  is_premenstrual: boolean;
  days_since_period_start: number | null;
  days_until_next_period: number | null;
  mood_score: number | null;
  stress_score: number | null;
  energy_score: number | null;
  pain_score: number | null;
  bloating: number | null;
  lower_back_pain: number | null;
  bowel_change: number | null;
  sleep_hours: number | null;
  sleep_quality: number | null;
  exercise_minutes: number | null;
  exercise_intensity: number | null;
  caffeine: number | null;
  high_fat: boolean | null;
  high_sugar: boolean | null;
  diet_items: string | null;
  alcohol: number | null;
  nsaid_mg: number | null;
  symptoms: string | null;
  medication: string | null;
  notes: string | null;
}

export interface CorrelationResponse {
  pain_vs_sleep: number | null;
  pain_vs_stress: number | null;
  pain_vs_exercise: number | null;
  pain_vs_caffeine: number | null;
}

export interface TrendRow {
  date: string;
  pain_score: number | null;
  sleep_hours: number | null;
  stress_score: number | null;
  mood_score: number | null;
  exercise_minutes: number | null;
  caffeine: number | null;
  cycle_day: number | null;
  is_period: boolean;
  is_premenstrual: boolean;
  days_until_next_period: number | null;
}

export interface TrendsResponse {
  from_date: string;
  to_date: string;
  rows: TrendRow[];
  metrics: {
    avg_mood_7d: number | null;
    avg_stress_7d: number | null;
    total_exercise_7d: number;
    avg_sleep_7d: number | null;
    streak_days: number;
  };
  status: {
    today: string;
    cycle_day: number | null;
    is_period: boolean;
    is_premenstrual: boolean;
    days_until_next_period: number | null;
  };
}

export interface AssistantChartSpec {
  chart_id: string;
  title: string;
  chart_type: "line" | "bar" | "scatter" | "pie";
  x_key: string;
  y_key: string;
  x_label: string | null;
  y_label: string | null;
  description: string | null;
  data: Array<Record<string, string | number | boolean | null>>;
}

export interface AssistantMessage {
  id: number;
  role: "user" | "assistant" | string;
  content: string;
  chart_specs: AssistantChartSpec[];
  suggested_questions: string[];
  created_at: string;
}

export interface AssistantHistoryResponse {
  messages: AssistantMessage[];
}

export interface AssistantAskResponse {
  answer: string;
  suggested_questions: string[];
  chart_specs: AssistantChartSpec[];
  used_context_messages: number;
  from_date: string;
  to_date: string;
}

export type AssistantTone = "gentle" | "neutral" | "serious";
export type AssistantContentMode = "popular_science" | "balanced" | "data_focused";

export interface AssistantSuggestionResponse {
  suggestions: string[];
  source: string;
  from_date: string;
  to_date: string;
}

export interface AssistantChartCapabilityResponse {
  chart_types: string[];
  required_fields: string[];
  notes: string[];
}

export interface DailyUpsertPayload {
  period_observed?: boolean | null;
  mood_score?: number | null;
  stress_score?: number | null;
  energy_score?: number | null;
  pain_score?: number | null;
  bloating?: number | null;
  lower_back_pain?: number | null;
  bowel_change?: number | null;
  sleep_hours?: number | null;
  sleep_quality?: number | null;
  exercise_minutes?: number | null;
  exercise_intensity?: number | null;
  caffeine?: number | null;
  high_fat?: boolean | null;
  high_sugar?: boolean | null;
  diet_items?: string | null;
  alcohol?: number | null;
  nsaid_mg?: number | null;
  symptoms?: string | null;
  medication?: string | null;
  notes?: string | null;
}

export interface PhaseSegment {
  name: string;
  length: number;
  start_day: number;
  end_day: number;
  start_date: string | null;
  color: string;
}

export interface PhaseClockResponse {
  user_id: number;
  today: string;
  phase_name: string;
  cycle_day: number | null;
  current_cycle_start: string | null;
  predicted_cycle_length: number;
  predicted_period_length: number;
  days_until_next_period: number | null;
  pre_period_alert: boolean;
  pre_period_message: string | null;
  segments: PhaseSegment[];
  training_stats: {
    init_period_days: number;
    log_period_days: number;
    merged_period_days: number;
    observed_cycles: number;
  };
}

export interface PhaseInitRange {
  start_date: string;
  end_date: string;
}

export type AdminUser = User;

export interface InviteCode {
  id: number;
  code: string;
  is_active: boolean;
  created_by_admin_id: number | null;
  used_by_user_id: number | null;
  created_at: string;
  used_at: string | null;
  expires_at: string | null;
}

export interface InviteCodeBatchCreateResponse {
  generated: InviteCode[];
}

export interface PasswordResetCode {
  id: number;
  user_id: number;
  code: string;
  expires_at: string | null;
}

export interface ExternalApiKey {
  id: number;
  provider: string;
  name: string;
  masked_key: string;
  is_active: boolean;
  created_by_admin_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface TokenLedgerEntry {
  id: number;
  user_id: number;
  delta: number;
  balance_after: number;
  reason: string;
  created_by_user_id: number | null;
  message_id: number | null;
  created_at: string;
}

export interface TokenBalance {
  user_id: number;
  username: string;
  token_balance: number;
}

export interface MailUserSummary {
  id: number;
  username: string;
  is_admin: boolean;
  is_finance_only: boolean;
}

export interface MailboxMessage {
  id: number;
  sender_id: number;
  receiver_id: number;
  sender_username: string;
  receiver_username: string;
  content: string;
  created_at: string;
  read_at: string | null;
  related_token_delta: number | null;
}

export interface ConversationSummary {
  partner_id: number;
  partner_username: string;
  partner_is_admin: boolean;
  partner_is_finance_only: boolean;
  last_message: string;
  last_message_at: string;
  unread_count: number;
}

export interface WalletResponse {
  user_id: number;
  username: string;
  token_balance: number;
}

export interface MailboxTransferResponse {
  message: MailboxMessage;
  sender_balance: number;
  receiver_balance: number;
}

export type MailTokenLedgerEntry = TokenLedgerEntry;

export interface TokenPoolSummary {
  pool_balance: number;
  circulating_supply: number;
  burned_total: number;
}

export interface TokenPoolLedgerEntry {
  id: number;
  action: string;
  delta: number;
  balance_after: number;
  counterparty_user_id: number | null;
  reason: string;
  created_by_admin_id: number | null;
  created_at: string;
}

export interface FinanceAccount {
  id: number;
  username: string;
  is_finance_only: boolean;
  token_balance: number;
  created_at: string;
}

export interface BotControlConfig {
  butler_login_reward: number;
  butler_daily_save_reward: number;
  butler_topup_request: number;
  analytics_lucky_prob: number;
  analytics_lucky_reward: number;
  analytics_lucky_daily_max: number;
  cycle_start_lucky_prob: number;
  cycle_start_lucky_reward: number;
  cycle_start_lucky_daily_max: number;
  cycle_end_lucky_prob: number;
  cycle_end_lucky_reward: number;
  cycle_end_lucky_daily_max: number;
  task_bot_daily_topup: number;
  task_bot_wallet_cap: number;
  game_bot_daily_topup: number;
  game_bot_wallet_cap: number;
  game_bot_low_balance_threshold: number;
  task_bot_house_reserve_ratio: number;
  task_bot_min_odds: number;
  task_bot_max_odds: number;
  task_bot_base_odds_l2: number;
  task_bot_base_odds_l5: number;
  task_bot_base_odds_l9: number;
  task_bot_cap_odds_l2: number;
  task_bot_cap_odds_l5: number;
  task_bot_cap_odds_l9: number;
  task_bot_max_negotiation_rounds: number;
  task_bot_max_submission_rounds: number;
  task_bot_prompt_l2: string;
  task_bot_prompt_l5: string;
  task_bot_prompt_l9: string;
  updated_at: string;
}

export interface BotWalletEntry {
  id: number;
  delta: number;
  balance_after: number;
  reason: string;
  created_at: string;
}

export interface BotWalletChanges {
  bot_key: string;
  bot_username: string;
  current_balance: number;
  entries: BotWalletEntry[];
}

export interface ExploreCurvePoint {
  date: string;
  balance: number;
  timestamp?: string | null;
}

export interface ExploreUserCurve {
  user_id: number;
  username: string;
  timezone: string;
  recent_earnings: number;
  burned_total: number;
  curve: ExploreCurvePoint[];
}

export interface ExploreOverviewResponse {
  from_date: string;
  to_date: string;
  users: ExploreUserCurve[];
  total_burned: number;
}

export interface EquitySeriesPointResponse {
  timestamp_utc: string;
  balance: number;
}

export interface EquitySeriesUserResponse {
  user_id: number;
  username: string;
  timezone: string;
  latest_balance: number;
  points: EquitySeriesPointResponse[];
}

export interface EquitySeriesResponse {
  bucket_size_sec: number;
  from_utc: string;
  to_utc: string;
  users: EquitySeriesUserResponse[];
}

export interface ExploreHouseBalancePoint {
  created_at: string;
  balance_after: number;
  delta: number;
}

export interface ExploreHouseBalanceResponse {
  bot_key: string;
  bot_username: string;
  current_balance: number;
  wallet_cap: number;
  balance_ratio: number;
  points: ExploreHouseBalancePoint[];
}

export interface LadderGameSpec {
  game_id: string;
  name: string;
  version: string;
  house_edge_bps: number;
  house_return: number;
  min_bet: number;
  max_bet: number;
  max_steps: number;
  max_payout: number;
  cooldown_seconds: number;
  daily_loss_limit_per_user: number;
  daily_profit_limit_per_user: number;
  state_machine: string[];
}

export interface LadderHistoryItem {
  step: number;
  nonce: number;
  coin: "H" | "T";
  win: boolean;
  created_at: string;
}

export interface LadderReveal {
  server_seed: string;
  nonce_start: number;
}

export interface LadderSession {
  session_id: number;
  game_id: string;
  state: string;
  bet_amount: number;
  max_steps: number;
  current_step: number;
  cashout_value: number;
  multiplier_table: number[];
  commit_hash: string;
  theme: string | null;
  reveal: LadderReveal | null;
  payout: number;
  created_at: string;
  updated_at: string;
  history: LadderHistoryItem[];
}

export interface MindGuessParticipantPublic {
  user_id: number;
  username: string;
  seat_no: number;
  submitted_at: string;
  is_current_user: boolean;
  bet_amount: number | null;
  choice: "A" | "B" | null;
  prediction: "A" | "B" | null;
  odds_at_bet: number | null;
}

export interface MindGuessYesterdayResult {
  user_id: number;
  username: string;
  seat_no: number;
  bet_amount: number;
  choice: "A" | "B";
  prediction: "A" | "B";
  odds_at_bet: number;
  odds_after: number;
  pnl: number;
  result: "win" | "lose" | "refund";
}

export interface MindGuessYesterdaySection {
  has_data: boolean;
  round_date: string | null;
  question_text: string | null;
  option_a: string | null;
  option_b: string | null;
  status: "settled" | "refunded" | null;
  summary_text: string | null;
  results: MindGuessYesterdayResult[];
}

export interface MindGuessTodaySection {
  round_id: number;
  round_date: string;
  question_text: string;
  option_a: string;
  option_b: string;
  status: string;
  slots_filled: number;
  seats_remaining: number;
  is_full: boolean;
  current_user_joined: boolean;
  current_user_odds: number;
  can_submit: boolean;
  spectator_mode: boolean;
  my_bet: MindGuessParticipantPublic | null;
  participants: MindGuessParticipantPublic[];
}

export interface MindGuessStatusResponse {
  yesterday_section: MindGuessYesterdaySection;
  today_section: MindGuessTodaySection;
  available_bet_options: number[];
}

export interface MindGuessSettleNowResponse {
  processed: number;
  settled: number;
  refunded: number;
  processed_round_ids: number[];
  open_today_after: boolean;
  active_round_id?: number;
  active_round_date?: string;
  message?: string;
}

export interface ExploreTask {
  id: number;
  user_id: number;
  title: string;
  description: string | null;
  stake_amount: number;
  reward_amount: number;
  status: "active" | "completed" | "cancelled" | string;
  created_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
}

export interface ExploreTaskTurn {
  id: number;
  role: "user" | "house" | "system";
  phase: "proposal" | "negotiation" | "verification" | "settlement";
  content: string;
  structured: Record<string, unknown> | null;
  created_at: string;
}

export interface ExploreRiskAssessment {
  difficulty: "easy" | "medium" | "hard";
  success_probability: number;
  risk_factors: string[];
  fatigue_indicator: string | null;
  trend_indicator: string | null;
  similar_task_reference: string | null;
}

export interface ExploreOfferDecision {
  action: "offer" | "refuse";
  stake: number | null;
  odds: number | null;
  verification_requirements: string[];
  milestones: string[];
  max_profit_cap: number | null;
  special_clauses: string[];
}

export interface ExploreSettlementDecision {
  completion_ratio: number;
  result: "pass" | "partial" | "fail" | "need_clarification";
  clarification_question: string | null;
  bonus: number;
  settlement_message: string | null;
}

export interface ExploreHouseDecision {
  interpretation: string;
  risk_assessment: ExploreRiskAssessment;
  offer: ExploreOfferDecision | null;
  settlement: ExploreSettlementDecision | null;
  negotiation_message: string;
  ready_to_finalize: boolean;
}

export interface ExploreContract {
  id: number;
  user_id: number;
  title: string;
  description: string | null;
  status: string;
  deadline_hours: number;
  desired_odds: number | null;
  offered_stake: number | null;
  offered_odds: number | null;
  max_profit_cap: number | null;
  ready_to_finalize: boolean;
  negotiation_round: number;
  negotiation_max_rounds: number;
  submission_round: number;
  submission_max_rounds: number;
  reserved_profit_amount: number;
  contract_finalized_at: string | null;
  deadline_at: string | null;
  completion_ratio: number | null;
  settlement_result: string | null;
  settlement_refund_amount: number;
  settlement_profit_amount: number;
  settlement_bonus_amount: number;
  settlement_message: string | null;
  clarification_question: string | null;
  clarification_used: boolean;
  house_interpretation: string | null;
  house_risk_assessment: string | null;
  house_negotiation_message: string | null;
  verification_requirements: string[];
  milestones: string[];
  special_clauses: string[];
  latest_decision: ExploreHouseDecision | null;
  created_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
}

export interface ExploreContractDetail {
  contract: ExploreContract;
  turns: ExploreTaskTurn[];
}

export interface ExploreNegotiationNumericStep {
  round_index: number;
  phase: string;
  action: string | null;
  stake: number | null;
  odds: number | null;
  success_probability: number | null;
  max_profit_cap: number | null;
  completion_ratio: number | null;
  bonus: number | null;
}

export interface ExploreTaskBoardItem {
  task_id: number;
  user_id: number;
  username: string;
  title: string;
  status: string;
  created_at: string;
  completed_at: string | null;
  deadline_at: string | null;
  negotiation_round: number;
  negotiation_max_rounds: number;
  submission_round: number;
  submission_max_rounds: number;
  current_stake: number | null;
  current_odds: number | null;
  completion_ratio: number | null;
  settlement_result: string | null;
  timeline: ExploreNegotiationNumericStep[];
}

export interface ExploreTaskBoardResponse {
  in_progress: ExploreTaskBoardItem[];
  completed: ExploreTaskBoardItem[];
}

export interface TokenBurnRecord {
  id: number;
  user_id: number;
  amount: number;
  reason: string;
  created_by_user_id: number | null;
  created_at: string;
}

export interface ExploreBurnResponse {
  burned_amount: number;
  balance_after: number;
  user_burned_total: number;
  pool_burned_total: number;
}

export interface ExploreDailyDrawResponse {
  reward_amount: number;
  balance_after: number;
  remaining_today: number;
  message: string;
}
