import axios from "axios";
import type {
  AdminUser,
  AssistantContentMode,
  AssistantAskResponse,
  AssistantChartCapabilityResponse,
  AssistantHistoryResponse,
  AssistantSuggestionResponse,
  AssistantTone,
  ConversationSummary,
  BotControlConfig,
  BotWalletChanges,
  CorrelationResponse,
  Cycle,
  CycleDetailResponse,
  CycleUpdatePayload,
  DailyRecord,
  DailyUpsertPayload,
  ExternalApiKey,
  FinanceAccount,
  LadderGameSpec,
  LadderSession,
  MindGuessStatusResponse,
  MindGuessSettleNowResponse,
  ExploreBurnResponse,
  ExploreContract,
  ExploreContractDetail,
  ExploreTaskBoardResponse,
  ExploreDailyDrawResponse,
  EquitySeriesResponse,
  ExploreHouseBalanceResponse,
  ExploreOverviewResponse,
  ExploreTask,
  InviteCode,
  InviteCodeBatchCreateResponse,
  MailTokenLedgerEntry,
  MailboxTransferResponse,
  MailUserSummary,
  MailboxMessage,
  PasswordResetCode,
  PhaseClockResponse,
  PhaseInitRange,
  TokenBalance,
  TokenLedgerEntry,
  TokenPoolLedgerEntry,
  TokenPoolSummary,
  TokenBurnRecord,
  TokenResponse,
  TrendsResponse,
  User,
  WalletResponse,
} from "@/types/api";

function normalizeApiBaseUrl(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  return trimmed.replace(/\/+$/, "");
}

const RAW_API_BASE_URL = String(import.meta.env.VITE_API_BASE_URL ?? "");
const FALLBACK_API_BASE_URL = "http://localhost:8000/period-management/api/v1";
const API_BASE_URL = normalizeApiBaseUrl(RAW_API_BASE_URL) || FALLBACK_API_BASE_URL;
const TOKEN_KEY = "period-token";

export const api = axios.create({
  baseURL: API_BASE_URL,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export async function register(username: string, password: string, inviteCode: string) {
  const { data } = await api.post<User>("/auth/register", { username, password, invite_code: inviteCode });
  return data;
}

export async function login(username: string, password: string) {
  const { data } = await api.post<TokenResponse>("/auth/login", { username, password });
  return data;
}

export async function resetPassword(username: string, resetCode: string, newPassword: string) {
  const { data } = await api.post<{ status: string }>("/auth/reset-password", {
    username,
    reset_code: resetCode,
    new_password: newPassword,
  });
  return data;
}

export async function me() {
  const { data } = await api.get<User>("/me");
  return data;
}

export async function startCycle(date: string) {
  const { data } = await api.post<Cycle>("/cycles/start", { date });
  return data;
}

export async function endCycle(date: string) {
  const { data } = await api.post<Cycle>("/cycles/end", { date });
  return data;
}

export async function fetchCycles() {
  const { data } = await api.get<Cycle[]>("/cycles");
  return data;
}

export async function fetchLatestCycle() {
  const { data } = await api.get<Cycle | null>("/cycles/latest");
  return data;
}

export async function fetchCycleDetail(cycleId: number) {
  const { data } = await api.get<CycleDetailResponse>(`/cycles/${cycleId}`);
  return data;
}

export async function updateCycle(cycleId: number, payload: CycleUpdatePayload) {
  const { data } = await api.patch<Cycle>(`/cycles/${cycleId}`, payload);
  return data;
}

export async function deleteCycle(cycleId: number) {
  const { data } = await api.delete<{ status: string }>(`/cycles/${cycleId}`);
  return data;
}

export async function fetchDailyByDate(date: string) {
  const { data } = await api.get<DailyRecord | null>(`/daily/${date}`);
  return data;
}

export async function upsertDaily(date: string, payload: DailyUpsertPayload) {
  const { data } = await api.put<DailyRecord>(`/daily/${date}`, payload);
  return data;
}

export async function fetchDailyRange(from: string, to: string) {
  const { data } = await api.get<DailyRecord[]>("/daily", { params: { from, to } });
  return data;
}

export async function fetchCorrelation(from?: string, to?: string) {
  const params = new URLSearchParams();
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  const { data } = await api.get<CorrelationResponse>("/analytics/correlation", { params });
  return data;
}

export async function fetchTrends(from?: string, to?: string) {
  const params = new URLSearchParams();
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  const { data } = await api.get<TrendsResponse>("/analytics/trends", { params });
  return data;
}

export async function fetchAssistantHistory(limit = 40) {
  const { data } = await api.get<AssistantHistoryResponse>("/analytics/assistant/history", {
    params: { limit },
  });
  return data;
}

export async function clearAssistantHistory() {
  const { data } = await api.delete<{ status: string; deleted: number }>("/analytics/assistant/history");
  return data;
}

export async function fetchAssistantSuggestions(
  from?: string,
  to?: string,
  contentMode: AssistantContentMode = "balanced",
  refreshNonce?: number,
) {
  const params = new URLSearchParams();
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  params.set("content_mode", contentMode);
  if (refreshNonce !== undefined) params.set("refresh_nonce", String(refreshNonce));
  const { data } = await api.get<AssistantSuggestionResponse>("/analytics/assistant/suggestions", { params });
  return data;
}

export async function askAssistant(
  question: string,
  from?: string,
  to?: string,
  tone: AssistantTone = "neutral",
  contentMode: AssistantContentMode = "balanced",
) {
  const payload: {
    question: string;
    from_date?: string;
    to_date?: string;
    tone: AssistantTone;
    content_mode: AssistantContentMode;
  } = { question, tone, content_mode: contentMode };
  if (from) payload.from_date = from;
  if (to) payload.to_date = to;
  const { data } = await api.post<AssistantAskResponse>("/analytics/assistant/ask", payload);
  return data;
}

export async function fetchAssistantChartCapabilities() {
  const { data } = await api.get<AssistantChartCapabilityResponse>("/analytics/assistant/chart-capabilities");
  return data;
}

export async function fetchPhaseClock(userId?: number, targetDate?: string) {
  const params = new URLSearchParams();
  if (userId !== undefined) params.set("user_id", String(userId));
  if (targetDate) params.set("target_date", targetDate);
  const { data } = await api.get<PhaseClockResponse>("/phase/clock", { params });
  return data;
}

export async function initializePhaseData(ranges: PhaseInitRange[], userId?: number, replaceExisting = true) {
  const payload: { ranges: PhaseInitRange[]; replace_existing: boolean; user_id?: number } = {
    ranges,
    replace_existing: replaceExisting,
  };
  if (userId !== undefined) payload.user_id = userId;
  const { data } = await api.post("/phase/init", payload);
  return data;
}

export async function fetchAdminUsers(includeFinanceOnly = true) {
  const { data } = await api.get<AdminUser[]>("/admin/users", {
    params: { include_finance_only: includeFinanceOnly },
  });
  return data;
}

export async function updateAdminUser(userId: number, username: string) {
  const { data } = await api.patch<AdminUser>(`/admin/users/${userId}`, { username });
  return data;
}

export async function deleteAdminUser(userId: number) {
  const { data } = await api.delete<{ status: string }>(`/admin/users/${userId}`);
  return data;
}

export async function fetchFinanceAccounts() {
  const { data } = await api.get<FinanceAccount[]>("/admin/finance-accounts");
  return data;
}

export async function createFinanceAccount(username: string, password: string) {
  const { data } = await api.post<FinanceAccount>("/admin/finance-accounts", { username, password });
  return data;
}

export async function fetchAdminDaily(userId: number, from: string, to: string) {
  const { data } = await api.get<DailyRecord[]>("/admin/daily", {
    params: { user_id: userId, from, to },
  });
  return data;
}

export async function fetchAdminLatestDailyDate(userId: number) {
  const { data } = await api.get<{ latest_date: string | null }>("/admin/daily/latest-date", {
    params: { user_id: userId },
  });
  return data.latest_date;
}

export async function fetchAdminCycles(userId: number) {
  const { data } = await api.get<Cycle[]>("/admin/cycles", { params: { user_id: userId } });
  return data;
}

export async function updateAdminCycle(cycleId: number, payload: CycleUpdatePayload) {
  const { data } = await api.patch<Cycle>(`/admin/cycles/${cycleId}`, payload);
  return data;
}

export async function deleteAdminCycle(cycleId: number) {
  const { data } = await api.delete<{ status: string }>(`/admin/cycles/${cycleId}`);
  return data;
}

export async function upsertAdminDaily(userId: number, targetDate: string, payload: DailyUpsertPayload) {
  const { data } = await api.put<DailyRecord>(`/admin/daily/${userId}/${targetDate}`, payload);
  return data;
}

export async function deleteAdminDaily(userId: number, targetDate: string) {
  const { data } = await api.delete<{ status: string }>(`/admin/daily/${userId}/${targetDate}`);
  return data;
}

export async function exportAdminCsv(userId?: number) {
  const params = new URLSearchParams();
  if (userId !== undefined) params.set("user_id", String(userId));
  const { data } = await api.get<Blob>("/admin/export/csv", { responseType: "blob", params });
  return data;
}

export async function createInviteCodeBatch(count: number, expiresDays = 30, prefix?: string) {
  const { data } = await api.post<InviteCodeBatchCreateResponse>("/admin/invite-codes/batch", {
    count,
    expires_days: expiresDays,
    prefix: prefix || undefined,
  });
  return data;
}

export async function fetchInviteCodes(includeUsed = true, includeInactive = true) {
  const { data } = await api.get<InviteCode[]>("/admin/invite-codes", {
    params: {
      include_used: includeUsed,
      include_inactive: includeInactive,
    },
  });
  return data;
}

export async function updateInviteCode(inviteCodeId: number, isActive: boolean) {
  const { data } = await api.patch<InviteCode>(`/admin/invite-codes/${inviteCodeId}`, { is_active: isActive });
  return data;
}

export async function createPasswordResetCode(userId: number, expiresMinutes = 30) {
  const { data } = await api.post<PasswordResetCode>("/admin/password-reset-codes", {
    user_id: userId,
    expires_minutes: expiresMinutes,
  });
  return data;
}

export async function fetchPasswordResetCodes(userId?: number, onlyActive = false) {
  const { data } = await api.get<PasswordResetCode[]>("/admin/password-reset-codes", {
    params: {
      user_id: userId,
      only_active: onlyActive,
    },
  });
  return data;
}

export async function fetchApiKeys(provider = "deepseek") {
  const { data } = await api.get<ExternalApiKey[]>("/admin/api-keys", { params: { provider } });
  return data;
}

export async function createApiKey(name: string, secretKey: string, isActive = true, provider = "deepseek") {
  const { data } = await api.post<ExternalApiKey>("/admin/api-keys", {
    provider,
    name,
    secret_key: secretKey,
    is_active: isActive,
  });
  return data;
}

export async function updateApiKey(apiKeyId: number, payload: { name?: string; secret_key?: string; is_active?: boolean }) {
  const { data } = await api.patch<ExternalApiKey>(`/admin/api-keys/${apiKeyId}`, payload);
  return data;
}

export async function deleteApiKey(apiKeyId: number) {
  const { data } = await api.delete<{ status: string }>(`/admin/api-keys/${apiKeyId}`);
  return data;
}

export async function adjustUserTokens(userId: number, delta: number, reason: string) {
  const { data } = await api.post<TokenLedgerEntry>("/admin/tokens/adjust", {
    user_id: userId,
    delta,
    reason,
  });
  return data;
}

export async function fetchTokenPoolSummary() {
  const { data } = await api.get<TokenPoolSummary>("/admin/tokens/pool");
  return data;
}

export async function mintTokenPool(amount: number, reason: string) {
  const { data } = await api.post<TokenPoolLedgerEntry>("/admin/tokens/pool/mint", {
    amount,
    reason,
  });
  return data;
}

export async function burnTokenPool(amount: number, reason: string) {
  const { data } = await api.post<TokenPoolLedgerEntry>("/admin/tokens/pool/burn", {
    amount,
    reason,
  });
  return data;
}

export async function fetchTokenPoolLedger() {
  const { data } = await api.get<TokenPoolLedgerEntry[]>("/admin/tokens/pool/ledger");
  return data;
}

export async function fetchTokenLedger(userId?: number) {
  const { data } = await api.get<TokenLedgerEntry[]>("/admin/tokens/ledger", {
    params: { user_id: userId },
  });
  return data;
}

export async function fetchTokenBalance(userId: number) {
  const { data } = await api.get<TokenBalance>(`/admin/tokens/balance/${userId}`);
  return data;
}

export async function fetchBotControlConfig() {
  const { data } = await api.get<BotControlConfig>("/admin/bots/config");
  return data;
}

export async function updateBotControlConfig(payload: Partial<BotControlConfig>) {
  const { data } = await api.patch<BotControlConfig>("/admin/bots/config", payload);
  return data;
}

export async function fetchBotWalletChanges(botKey: "task_bot" | "butler_bot" | "game_bot" = "task_bot", limit = 40) {
  const { data } = await api.get<BotWalletChanges>(`/admin/bots/${botKey}/wallet-changes`, { params: { limit } });
  return data;
}

export async function exportCsv() {
  const { data } = await api.get<string>("/export/csv", { responseType: "text" });
  return data;
}

export async function fetchMailboxUsers() {
  const { data } = await api.get<MailUserSummary[]>("/mailbox/users");
  return data;
}

export async function fetchMailboxConversations() {
  const { data } = await api.get<ConversationSummary[]>("/mailbox/conversations");
  return data;
}

export async function fetchMailboxMessages(partnerId: number) {
  const { data } = await api.get<MailboxMessage[]>(`/mailbox/messages/${partnerId}`);
  return data;
}

export async function sendMailboxMessage(receiverId: number, content: string) {
  const { data } = await api.post<MailboxMessage>("/mailbox/messages", { receiver_id: receiverId, content });
  return data;
}

export async function transferMailboxTokens(receiverId: number, amount: number, note?: string) {
  const { data } = await api.post<MailboxTransferResponse>("/mailbox/transfer", {
    receiver_id: receiverId,
    amount,
    note,
  });
  return data;
}

export async function fetchWallet() {
  const { data } = await api.get<WalletResponse>("/mailbox/wallet");
  return data;
}

export async function fetchMyTokenLedger() {
  const { data } = await api.get<MailTokenLedgerEntry[]>("/mailbox/token-ledger");
  return data;
}

export async function fetchExploreOverview(
  from?: string,
  to?: string,
  period: "all" | "1d" | "4h" | "1h" | "10m" = "1d",
) {
  const params = new URLSearchParams();
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  params.set("period", period);
  const { data } = await api.get<ExploreOverviewResponse>("/explore/overview", { params });
  return data;
}

export async function fetchEquitySeries(period: "all" | "1d" | "4h" | "1h" | "10m" = "1d") {
  const { data } = await api.get<EquitySeriesResponse>("/explore/equity-series", {
    params: { period },
  });
  return data;
}

export async function fetchExploreHouseBalance(botKey: "task_bot" | "game_bot" = "task_bot", hours = 72, limit = 120) {
  const { data } = await api.get<ExploreHouseBalanceResponse>("/explore/house/balance", {
    params: { bot_key: botKey, hours, limit },
  });
  return data;
}

export async function fetchLadderSpec() {
  const { data } = await api.get<LadderGameSpec>("/explore/games/ladder/spec");
  return data;
}

export async function fetchLadderSessions(limit = 40) {
  const { data } = await api.get<LadderSession[]>("/explore/games/ladder/sessions", { params: { limit } });
  return data;
}

export async function fetchLadderSession(sessionId: number) {
  const { data } = await api.get<LadderSession>(`/explore/games/ladder/session/${sessionId}`);
  return data;
}

export async function startLadderSession(payload: { bet_amount: number; max_steps: number }) {
  const { data } = await api.post<LadderSession>("/explore/games/ladder/start", payload);
  return data;
}

export async function stepLadderSession(session_id: number) {
  const { data } = await api.post<LadderSession>("/explore/games/ladder/step", { session_id });
  return data;
}

export async function cashoutLadderSession(session_id: number) {
  const { data } = await api.post<LadderSession>("/explore/games/ladder/cashout", { session_id });
  return data;
}

export async function fetchMindGuessTodayStatus() {
  const { data } = await api.get<MindGuessStatusResponse>("/explore/games/mind-guess/today-status");
  return data;
}

export async function submitMindGuessBet(payload: { bet_amount: number; choice: "A" | "B"; prediction: "A" | "B" }) {
  const { data } = await api.post<MindGuessStatusResponse>("/explore/games/mind-guess/submit-bet", payload);
  return data;
}

export async function settleMindGuessNow(includeToday = true, includeFuture = true, resetToToday = true) {
  const { data } = await api.post<MindGuessSettleNowResponse>("/admin/explore/mind-guess/settle-now", null, {
    params: { include_today: includeToday, include_future: includeFuture, reset_to_today: resetToToday },
  });
  return data;
}

export async function fetchExploreTasks() {
  const { data } = await api.get<ExploreTask[]>("/explore/tasks");
  return data;
}

export async function fetchExploreContracts(limit = 80) {
  const { data } = await api.get<ExploreContract[]>("/explore/contracts", { params: { limit } });
  return data;
}

export async function fetchExploreTaskBoard(limit = 200) {
  const { data } = await api.get<ExploreTaskBoardResponse>("/explore/contracts/board", { params: { limit } });
  return data;
}

export async function fetchExploreContractDetail(taskId: number) {
  const { data } = await api.get<ExploreContractDetail>(`/explore/contracts/${taskId}`);
  return data;
}

export async function proposeExploreContract(payload: {
  task_description: string;
  deadline_hours: number;
  stake: number;
  desired_odds?: number;
}) {
  const { data } = await api.post<ExploreContractDetail>("/explore/contracts/propose", payload);
  return data;
}

export async function negotiateExploreContract(
  taskId: number,
  payload: {
    message: string;
    desired_stake?: number;
    desired_odds?: number;
  },
) {
  const { data } = await api.post<ExploreContractDetail>(`/explore/contracts/${taskId}/negotiate`, payload);
  return data;
}

export async function finalizeExploreContract(taskId: number, accept: boolean) {
  const { data } = await api.post<ExploreContractDetail>(`/explore/contracts/${taskId}/finalize`, { accept });
  return data;
}

export async function submitExploreContract(taskId: number, completionText: string) {
  const { data } = await api.post<ExploreContractDetail>(`/explore/contracts/${taskId}/submit`, {
    completion_text: completionText,
  });
  return data;
}

export async function clarifyExploreContract(taskId: number, clarificationAnswer: string) {
  const { data } = await api.post<ExploreContractDetail>(`/explore/contracts/${taskId}/clarify`, {
    clarification_answer: clarificationAnswer,
  });
  return data;
}

export async function createExploreTask(payload: {
  title: string;
  description?: string;
  stake_amount: number;
  reward_amount: number;
}) {
  const { data } = await api.post<ExploreTask>("/explore/tasks", payload);
  return data;
}

export async function completeExploreTask(taskId: number) {
  const { data } = await api.post<ExploreTask>(`/explore/tasks/${taskId}/complete`);
  return data;
}

export async function cancelExploreTask(taskId: number) {
  const { data } = await api.post<ExploreTask>(`/explore/tasks/${taskId}/cancel`);
  return data;
}

export async function burnExploreTokens(payload: { amount: number; reason: string; confirm_text: string }) {
  const { data } = await api.post<ExploreBurnResponse>("/explore/burn", payload);
  return data;
}

export async function fetchMyBurnHistory(limit = 100) {
  const { data } = await api.get<TokenBurnRecord[]>("/explore/burn/history", { params: { limit } });
  return data;
}

export async function playExploreDailyDraw() {
  const { data } = await api.post<ExploreDailyDrawResponse>("/explore/games/daily-draw");
  return data;
}
