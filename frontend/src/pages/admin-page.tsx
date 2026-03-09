import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  adjustUserTokens,
  burnTokenPool,
  createInviteCodeBatch,
  createApiKey,
  createPasswordResetCode,
  createFinanceAccount,
  deleteAdminCycle,
  deleteAdminDaily,
  deleteAdminUser,
  exportAdminCsv,
  fetchAdminCycles,
  fetchAdminDaily,
  fetchAdminLatestDailyDate,
  fetchAdminUsers,
  fetchBotControlConfig,
  fetchBotWalletChanges,
  fetchFinanceAccounts,
  fetchInviteCodes,
  fetchApiKeys,
  fetchPasswordResetCodes,
  fetchTokenBalance,
  fetchTokenLedger,
  fetchTokenPoolLedger,
  fetchTokenPoolSummary,
  settleMindGuessNow,
  mintTokenPool,
  deleteApiKey,
  updateInviteCode,
  updateApiKey,
  updateBotControlConfig,
  updateAdminUser,
  updateAdminCycle,
  upsertAdminDaily,
} from "@/lib/api";
import { daysAgo, toISODate } from "@/lib/date";
import { formatLocalDate, formatLocalDateTime } from "@/lib/datetime";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { PhaseClockPanel } from "@/components/phase/phase-clock-panel";

interface EditValues {
  date: string;
  pain_score?: number;
  mood_score?: number;
  stress_score?: number;
  sleep_hours?: number;
  exercise_minutes?: number;
  caffeine?: number;
  notes?: string;
}

export function AdminPage() {
  const queryClient = useQueryClient();
  const [expandedSections, setExpandedSections] = useState({
    dailyList: false,
    editDaily: false,
    cycleManage: false,
    inviteManage: false,
    resetCodeManage: false,
    apiManage: false,
    poolManage: false,
    botControl: false,
    tokenTransfer: false,
    accountManage: false,
    financeAccount: false,
    phaseClock: false,
  });
  const [selectedLogUserId, setSelectedLogUserId] = useState<number | null>(null);
  const [selectedFinanceUserId, setSelectedFinanceUserId] = useState<number | null>(null);
  const [selectedAccountUserId, setSelectedAccountUserId] = useState<number | null>(null);
  const [fromDate, setFromDate] = useState(daysAgo(89));
  const [toDate, setToDate] = useState(toISODate(new Date()));
  const [rangeTouched, setRangeTouched] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [mindGuessSettleNotice, setMindGuessSettleNotice] = useState<{ type: "success" | "error" | "info"; text: string } | null>(null);
  const [editValues, setEditValues] = useState<EditValues>({ date: toISODate(new Date()) });
  const [cycleEdit, setCycleEdit] = useState<{ id: number | null; start: string; end: string }>({
    id: null,
    start: "",
    end: "",
  });
  const [poolAdjustAmount, setPoolAdjustAmount] = useState("100");
  const [poolReason, setPoolReason] = useState("管理员手动调整资金池");
  const [tokenAdjustAmount, setTokenAdjustAmount] = useState("10");
  const [tokenReason, setTokenReason] = useState("管理员手动调整");
  const [financeUsername, setFinanceUsername] = useState("");
  const [financePassword, setFinancePassword] = useState("");
  const [accountNewUsername, setAccountNewUsername] = useState("");
  const [inviteBatchCount, setInviteBatchCount] = useState(10);
  const [inviteExpireDays, setInviteExpireDays] = useState(30);
  const [invitePrefix, setInvitePrefix] = useState("");
  const [resetExpiresMinutes, setResetExpiresMinutes] = useState(30);
  const [apiProvider] = useState("deepseek");
  const [apiKeyName, setApiKeyName] = useState("");
  const [apiSecretKey, setApiSecretKey] = useState("");
  const [botControlForm, setBotControlForm] = useState({
    butler_login_reward: "1",
    butler_daily_save_reward: "4",
    butler_topup_request: "100",
    analytics_lucky_prob: "0.1",
    analytics_lucky_reward: "5",
    analytics_lucky_daily_max: "1",
    cycle_start_lucky_prob: "0.5",
    cycle_start_lucky_reward: "5",
    cycle_start_lucky_daily_max: "1",
    cycle_end_lucky_prob: "0.5",
    cycle_end_lucky_reward: "3",
    cycle_end_lucky_daily_max: "1",
    task_bot_daily_topup: "20",
    task_bot_wallet_cap: "100",
    game_bot_daily_topup: "10",
    game_bot_wallet_cap: "200",
    game_bot_low_balance_threshold: "50",
    task_bot_house_reserve_ratio: "0.25",
    task_bot_min_odds: "1.01",
    task_bot_max_odds: "8",
    task_bot_base_odds_l2: "1.20",
    task_bot_base_odds_l5: "1.55",
    task_bot_base_odds_l9: "2.30",
    task_bot_cap_odds_l2: "1.60",
    task_bot_cap_odds_l5: "2.20",
    task_bot_cap_odds_l9: "3.20",
    task_bot_max_negotiation_rounds: "4",
    task_bot_max_submission_rounds: "3",
    task_bot_prompt_l2: "短时、路径清晰、可直接验收的任务",
    task_bot_prompt_l5: "需要持续专注和中等复杂度执行的任务",
    task_bot_prompt_l9: "高难度、高不确定性、验收成本高的任务",
  });

  const usersQuery = useQuery({
    queryKey: ["admin", "users", "all"],
    queryFn: () => fetchAdminUsers(true),
  });

  const financeAccountsQuery = useQuery({
    queryKey: ["admin", "finance-accounts"],
    queryFn: fetchFinanceAccounts,
  });

  const inviteCodesQuery = useQuery({
    queryKey: ["admin", "invite-codes"],
    queryFn: () => fetchInviteCodes(true, true),
  });

  const resetCodesQuery = useQuery({
    queryKey: ["admin", "password-reset-codes", selectedAccountUserId],
    queryFn: () => fetchPasswordResetCodes(selectedAccountUserId ?? undefined, true),
    enabled: selectedAccountUserId !== null,
  });

  const apiKeysQuery = useQuery({
    queryKey: ["admin", "api-keys", apiProvider],
    queryFn: () => fetchApiKeys(apiProvider),
  });

  const botControlQuery = useQuery({
    queryKey: ["admin", "bots", "config"],
    queryFn: fetchBotControlConfig,
  });

  const taskBotWalletQuery = useQuery({
    queryKey: ["admin", "bots", "wallet", "task_bot"],
    queryFn: () => fetchBotWalletChanges("task_bot", 24),
  });

  const logUsers = useMemo(() => (usersQuery.data ?? []).filter((user) => !user.is_finance_only), [usersQuery.data]);
  const financeTargets = useMemo(() => usersQuery.data ?? [], [usersQuery.data]);
  const manageableUsers = useMemo(() => usersQuery.data ?? [], [usersQuery.data]);

  useEffect(() => {
    if (!selectedLogUserId && logUsers.length > 0) {
      setSelectedLogUserId(logUsers[0].id);
    }
  }, [selectedLogUserId, logUsers]);

  useEffect(() => {
    if (!selectedFinanceUserId && financeTargets.length > 0) {
      setSelectedFinanceUserId(financeTargets[0].id);
    }
  }, [selectedFinanceUserId, financeTargets]);

  useEffect(() => {
    if (!selectedAccountUserId && manageableUsers.length > 0) {
      setSelectedAccountUserId(manageableUsers[0].id);
    }
  }, [selectedAccountUserId, manageableUsers]);

  useEffect(() => {
    if (selectedLogUserId === null) return;
    setRangeTouched(false);
    setFromDate(daysAgo(89));
    setToDate(toISODate(new Date()));
  }, [selectedLogUserId]);

  const dailyQuery = useQuery({
    queryKey: ["admin", "daily", selectedLogUserId, fromDate, toDate],
    queryFn: () => fetchAdminDaily(selectedLogUserId as number, fromDate, toDate),
    enabled: selectedLogUserId !== null,
  });

  const cyclesQuery = useQuery({
    queryKey: ["admin", "cycles", selectedLogUserId],
    queryFn: () => fetchAdminCycles(selectedLogUserId as number),
    enabled: selectedLogUserId !== null,
  });

  const latestDailyDateQuery = useQuery({
    queryKey: ["admin", "daily-latest-date", selectedLogUserId],
    queryFn: () => fetchAdminLatestDailyDate(selectedLogUserId as number),
    enabled: selectedLogUserId !== null,
  });

  useEffect(() => {
    if (rangeTouched) return;
    const latest = latestDailyDateQuery.data;
    if (!latest) return;
    if (latest > toDate) setToDate(latest);
  }, [latestDailyDateQuery.data, rangeTouched, toDate]);

  const tokenPoolSummaryQuery = useQuery({
    queryKey: ["admin", "tokens", "pool", "summary"],
    queryFn: fetchTokenPoolSummary,
  });

  const tokenPoolLedgerQuery = useQuery({
    queryKey: ["admin", "tokens", "pool", "ledger"],
    queryFn: fetchTokenPoolLedger,
  });

  const tokenBalanceQuery = useQuery({
    queryKey: ["admin", "tokens", "balance", selectedFinanceUserId],
    queryFn: () => fetchTokenBalance(selectedFinanceUserId as number),
    enabled: selectedFinanceUserId !== null,
  });

  const tokenLedgerQuery = useQuery({
    queryKey: ["admin", "tokens", "ledger", selectedFinanceUserId],
    queryFn: () => fetchTokenLedger(selectedFinanceUserId ?? undefined),
    enabled: selectedFinanceUserId !== null,
  });

  const saveDailyMutation = useMutation({
    mutationFn: () => {
      if (selectedLogUserId === null) return Promise.reject(new Error("未选择用户"));
      const payload = {
        pain_score: numberOrUndefined(editValues.pain_score),
        mood_score: numberOrUndefined(editValues.mood_score),
        stress_score: numberOrUndefined(editValues.stress_score),
        sleep_hours: numberOrUndefined(editValues.sleep_hours),
        exercise_minutes: numberOrUndefined(editValues.exercise_minutes),
        caffeine: numberOrUndefined(editValues.caffeine),
        notes: editValues.notes ?? undefined,
      };
      return upsertAdminDaily(selectedLogUserId, editValues.date, payload);
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "日志保存成功。" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "daily"] });
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "日志保存失败。") }),
  });

  const deleteDailyMutation = useMutation({
    mutationFn: (targetDate: string) => {
      if (selectedLogUserId === null) return Promise.reject(new Error("未选择用户"));
      return deleteAdminDaily(selectedLogUserId, targetDate);
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "日志已删除。" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "daily"] });
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "删除失败。") }),
  });

  const updateCycleMutation = useMutation({
    mutationFn: () =>
      updateAdminCycle(cycleEdit.id as number, {
        period_start_date: cycleEdit.start,
        period_end_date: cycleEdit.end || null,
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "周期修改成功。" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "cycles"] });
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
      await queryClient.invalidateQueries({ queryKey: ["cycles"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "周期修改失败。") }),
  });

  const deleteCycleMutation = useMutation({
    mutationFn: (cycleId: number) => deleteAdminCycle(cycleId),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "周期已删除。" });
      setCycleEdit({ id: null, start: "", end: "" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "cycles"] });
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
      await queryClient.invalidateQueries({ queryKey: ["cycles"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "周期删除失败。") }),
  });

  const mintPoolMutation = useMutation({
    mutationFn: () => {
      const amount = parsePositiveAmount(poolAdjustAmount);
      if (amount === null) throw new Error("数量必须大于 0");
      return mintTokenPool(amount, poolReason);
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "资金池铸造成功。" });
      await invalidateFinanceTokenQueries(queryClient);
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "资金池铸造失败。") }),
  });

  const burnPoolMutation = useMutation({
    mutationFn: () => {
      const amount = parsePositiveAmount(poolAdjustAmount);
      if (amount === null) throw new Error("数量必须大于 0");
      return burnTokenPool(amount, poolReason);
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "资金池销毁成功。" });
      await invalidateFinanceTokenQueries(queryClient);
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "资金池销毁失败。") }),
  });

  const adjustTokenMutation = useMutation({
    mutationFn: (delta: number) => adjustUserTokens(selectedFinanceUserId as number, delta, tokenReason),
    onSuccess: async (row) => {
      const action = row.delta > 0 ? "发放" : "扣除";
      setFeedback({
        type: "success",
        text: `coin ${action}成功（${row.delta > 0 ? "+" : ""}${formatcoin(row.delta)}），用户余额 ${formatcoin(row.balance_after)}。`,
      });
      await invalidateFinanceTokenQueries(queryClient);
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "coin 调整失败。") }),
  });

  const updateBotControlMutation = useMutation({
    mutationFn: () =>
      updateBotControlConfig({
        butler_login_reward: parseNumberField(botControlForm.butler_login_reward),
        butler_daily_save_reward: parseNumberField(botControlForm.butler_daily_save_reward),
        butler_topup_request: parseNumberField(botControlForm.butler_topup_request),
        analytics_lucky_prob: parseNumberField(botControlForm.analytics_lucky_prob),
        analytics_lucky_reward: parseNumberField(botControlForm.analytics_lucky_reward),
        analytics_lucky_daily_max: Math.round(parseNumberField(botControlForm.analytics_lucky_daily_max)),
        cycle_start_lucky_prob: parseNumberField(botControlForm.cycle_start_lucky_prob),
        cycle_start_lucky_reward: parseNumberField(botControlForm.cycle_start_lucky_reward),
        cycle_start_lucky_daily_max: Math.round(parseNumberField(botControlForm.cycle_start_lucky_daily_max)),
        cycle_end_lucky_prob: parseNumberField(botControlForm.cycle_end_lucky_prob),
        cycle_end_lucky_reward: parseNumberField(botControlForm.cycle_end_lucky_reward),
        cycle_end_lucky_daily_max: Math.round(parseNumberField(botControlForm.cycle_end_lucky_daily_max)),
        task_bot_daily_topup: parseNumberField(botControlForm.task_bot_daily_topup),
        task_bot_wallet_cap: parseNumberField(botControlForm.task_bot_wallet_cap),
        game_bot_daily_topup: parseNumberField(botControlForm.game_bot_daily_topup),
        game_bot_wallet_cap: parseNumberField(botControlForm.game_bot_wallet_cap),
        game_bot_low_balance_threshold: parseNumberField(botControlForm.game_bot_low_balance_threshold),
        task_bot_house_reserve_ratio: parseNumberField(botControlForm.task_bot_house_reserve_ratio),
        task_bot_min_odds: parseNumberField(botControlForm.task_bot_min_odds),
        task_bot_max_odds: parseNumberField(botControlForm.task_bot_max_odds),
        task_bot_base_odds_l2: parseNumberField(botControlForm.task_bot_base_odds_l2),
        task_bot_base_odds_l5: parseNumberField(botControlForm.task_bot_base_odds_l5),
        task_bot_base_odds_l9: parseNumberField(botControlForm.task_bot_base_odds_l9),
        task_bot_cap_odds_l2: parseNumberField(botControlForm.task_bot_cap_odds_l2),
        task_bot_cap_odds_l5: parseNumberField(botControlForm.task_bot_cap_odds_l5),
        task_bot_cap_odds_l9: parseNumberField(botControlForm.task_bot_cap_odds_l9),
        task_bot_max_negotiation_rounds: Math.round(parseNumberField(botControlForm.task_bot_max_negotiation_rounds)),
        task_bot_max_submission_rounds: Math.round(parseNumberField(botControlForm.task_bot_max_submission_rounds)),
        task_bot_prompt_l2: botControlForm.task_bot_prompt_l2.trim(),
        task_bot_prompt_l5: botControlForm.task_bot_prompt_l5.trim(),
        task_bot_prompt_l9: botControlForm.task_bot_prompt_l9.trim(),
      }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "机器人参数已更新。" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "bots", "config"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "bots", "wallet"] });
      await invalidateFinanceTokenQueries(queryClient);
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "机器人参数更新失败。") }),
  });

  const settleMindGuessNowMutation = useMutation({
    mutationFn: () => settleMindGuessNow(true, false, true),
    retry: false,
    onMutate: () => {
      setMindGuessSettleNotice({ type: "info", text: "\u6b63\u5728\u7acb\u5373\u7ed3\u7b97\uff0c\u8bf7\u7a0d\u5019..." });
    },
    onSuccess: async (result) => {
      const message =
        result.message ??
        `\u7ade\u731c\u7acb\u5373\u7ed3\u7b97\u5b8c\u6210\uff1a\u5904\u7406 ${result.processed} \u5c40\uff08\u7ed3\u7b97 ${result.settled}\uff0c\u9000\u6b3e ${result.refunded}\uff09\u3002`;
      setMindGuessSettleNotice({
        type: result.processed > 0 ? "success" : "info",
        text: message,
      });
      setFeedback({ type: result.processed > 0 ? "success" : "error", text: message });
      await queryClient.invalidateQueries({ queryKey: ["explore", "mind-guess"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "bots", "wallet"] });
      await invalidateFinanceTokenQueries(queryClient);
    },
    onError: (error: unknown) => {
      const text = parseAxiosError(error, "\u7ade\u731c\u7acb\u5373\u7ed3\u7b97\u5931\u8d25\u3002");
      setMindGuessSettleNotice({ type: "error", text });
      setFeedback({ type: "error", text });
    },
  });

  const createFinanceAccountMutation = useMutation({
    mutationFn: () => createFinanceAccount(financeUsername.trim(), financePassword),
    onSuccess: async (row) => {
      setFinanceUsername("");
      setFinancePassword("");
      setFeedback({ type: "success", text: `金融账号 ${row.username} 创建成功。` });
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "finance-accounts"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "金融账号创建失败。") }),
  });

  const createInviteBatchMutation = useMutation({
    mutationFn: () => createInviteCodeBatch(inviteBatchCount, inviteExpireDays, invitePrefix.trim() || undefined),
    onSuccess: async (result) => {
      setFeedback({ type: "success", text: `已生成 ${result.generated.length} 个邀请码` });
      await queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "邀请码生成失败") }),
  });

  const toggleInviteMutation = useMutation({
    mutationFn: ({ inviteCodeId, isActive }: { inviteCodeId: number; isActive: boolean }) =>
      updateInviteCode(inviteCodeId, isActive),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "邀请码状态已更新" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "invite-codes"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "邀请码状态更新失败") }),
  });

  const createResetCodeMutation = useMutation({
    mutationFn: () => {
      if (selectedAccountUserId === null) return Promise.reject(new Error("未选择账号"));
      return createPasswordResetCode(selectedAccountUserId, resetExpiresMinutes);
    },
    onSuccess: async (row) => {
      setFeedback({ type: "success", text: `重置验证码已生成：${row.code}` });
      await queryClient.invalidateQueries({ queryKey: ["admin", "password-reset-codes"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "重置验证码生成失败") }),
  });

  const createApiKeyMutation = useMutation({
    mutationFn: () => createApiKey(apiKeyName.trim(), apiSecretKey.trim(), true, apiProvider),
    onSuccess: async () => {
      setApiKeyName("");
      setApiSecretKey("");
      setFeedback({ type: "success", text: "DeepSeek API Key 已创建" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "api-keys"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "DeepSeek API Key 创建失败") }),
  });

  const toggleApiKeyMutation = useMutation({
    mutationFn: ({ apiKeyId, isActive }: { apiKeyId: number; isActive: boolean }) => updateApiKey(apiKeyId, { is_active: isActive }),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "API Key 状态已更新" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "api-keys"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "API Key 状态更新失败") }),
  });

  const deleteApiKeyMutation = useMutation({
    mutationFn: (apiKeyId: number) => deleteApiKey(apiKeyId),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "API Key 已删除" });
      await queryClient.invalidateQueries({ queryKey: ["admin", "api-keys"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "API Key 删除失败") }),
  });

  const updateAccountMutation = useMutation({
    mutationFn: () => {
      if (selectedAccountUserId === null) return Promise.reject(new Error("未选择账号"));
      return updateAdminUser(selectedAccountUserId, accountNewUsername.trim());
    },
    onSuccess: async (row) => {
      setFeedback({ type: "success", text: `账号已更新为 ${row.username}` });
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "finance-accounts"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "账号改名失败") }),
  });

  const deleteAccountMutation = useMutation({
    mutationFn: () => {
      if (selectedAccountUserId === null) return Promise.reject(new Error("未选择账号"));
      return deleteAdminUser(selectedAccountUserId);
    },
    onSuccess: async () => {
      const deletedId = selectedAccountUserId;
      setFeedback({ type: "success", text: "账号已删除" });
      if (deletedId !== null) {
        if (selectedFinanceUserId === deletedId) setSelectedFinanceUserId(null);
        if (selectedLogUserId === deletedId) setSelectedLogUserId(null);
        if (selectedAccountUserId === deletedId) setSelectedAccountUserId(null);
      }
      await queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "finance-accounts"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "daily"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "cycles"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "balance"] });
      await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "ledger"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "users"] });
      await queryClient.invalidateQueries({ queryKey: ["mailbox", "conversations"] });
    },
    onError: (error: unknown) => setFeedback({ type: "error", text: parseAxiosError(error, "账号删除失败") }),
  });

  const selectedLogUser = useMemo(
    () => logUsers.find((item) => item.id === selectedLogUserId) ?? null,
    [logUsers, selectedLogUserId],
  );

  const selectedFinanceUser = useMemo(
    () => financeTargets.find((item) => item.id === selectedFinanceUserId) ?? null,
    [financeTargets, selectedFinanceUserId],
  );
  const selectedAccountUser = useMemo(
    () => manageableUsers.find((item) => item.id === selectedAccountUserId) ?? null,
    [manageableUsers, selectedAccountUserId],
  );

  useEffect(() => {
    setAccountNewUsername(selectedAccountUser?.username ?? "");
  }, [selectedAccountUser?.id, selectedAccountUser?.username]);

  useEffect(() => {
    const cfg = botControlQuery.data;
    if (!cfg) return;
    setBotControlForm({
      butler_login_reward: String(cfg.butler_login_reward),
      butler_daily_save_reward: String(cfg.butler_daily_save_reward),
      butler_topup_request: String(cfg.butler_topup_request),
      analytics_lucky_prob: String(cfg.analytics_lucky_prob),
      analytics_lucky_reward: String(cfg.analytics_lucky_reward),
      analytics_lucky_daily_max: String(cfg.analytics_lucky_daily_max),
      cycle_start_lucky_prob: String(cfg.cycle_start_lucky_prob),
      cycle_start_lucky_reward: String(cfg.cycle_start_lucky_reward),
      cycle_start_lucky_daily_max: String(cfg.cycle_start_lucky_daily_max),
      cycle_end_lucky_prob: String(cfg.cycle_end_lucky_prob),
      cycle_end_lucky_reward: String(cfg.cycle_end_lucky_reward),
      cycle_end_lucky_daily_max: String(cfg.cycle_end_lucky_daily_max),
      task_bot_daily_topup: String(cfg.task_bot_daily_topup),
      task_bot_wallet_cap: String(cfg.task_bot_wallet_cap),
      game_bot_daily_topup: String(cfg.game_bot_daily_topup),
      game_bot_wallet_cap: String(cfg.game_bot_wallet_cap),
      game_bot_low_balance_threshold: String(cfg.game_bot_low_balance_threshold),
      task_bot_house_reserve_ratio: String(cfg.task_bot_house_reserve_ratio),
      task_bot_min_odds: String(cfg.task_bot_min_odds),
      task_bot_max_odds: String(cfg.task_bot_max_odds),
      task_bot_base_odds_l2: String(cfg.task_bot_base_odds_l2),
      task_bot_base_odds_l5: String(cfg.task_bot_base_odds_l5),
      task_bot_base_odds_l9: String(cfg.task_bot_base_odds_l9),
      task_bot_cap_odds_l2: String(cfg.task_bot_cap_odds_l2),
      task_bot_cap_odds_l5: String(cfg.task_bot_cap_odds_l5),
      task_bot_cap_odds_l9: String(cfg.task_bot_cap_odds_l9),
      task_bot_max_negotiation_rounds: String(cfg.task_bot_max_negotiation_rounds),
      task_bot_max_submission_rounds: String(cfg.task_bot_max_submission_rounds),
      task_bot_prompt_l2: cfg.task_bot_prompt_l2,
      task_bot_prompt_l5: cfg.task_bot_prompt_l5,
      task_bot_prompt_l9: cfg.task_bot_prompt_l9,
    });
  }, [botControlQuery.data]);

  const poolBalance = tokenPoolSummaryQuery.data?.pool_balance ?? 0;
  const circulatingSupply = tokenPoolSummaryQuery.data?.circulating_supply ?? 0;
  const totalMinted = poolBalance + circulatingSupply;
  const parsedPoolAdjustAmount = parsePositiveAmount(poolAdjustAmount);
  const parsedTokenAdjustAmount = parsePositiveAmount(tokenAdjustAmount);

  const toggleSection = (key: keyof typeof expandedSections) => {
    setExpandedSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const exportSelected = async () => {
    try {
      if (selectedLogUserId === null) return;
      const blob = await exportAdminCsv(selectedLogUserId);
      downloadBlob(blob, `管理员导出_用户_${selectedLogUserId}.csv`);
      setFeedback({ type: "success", text: "按用户导出成功。" });
    } catch (error: unknown) {
      setFeedback({ type: "error", text: parseAxiosError(error, "导出失败。") });
    }
  };

  const exportAll = async () => {
    try {
      const blob = await exportAdminCsv();
      downloadBlob(blob, "管理员导出_全用户.csv");
      setFeedback({ type: "success", text: "全量导出成功。" });
    } catch (error: unknown) {
      setFeedback({ type: "error", text: parseAxiosError(error, "导出失败。") });
    }
  };

  return (
    <div className="space-y-5">
      <Card>
        <CardTitle>管理员后台</CardTitle>
        <CardDescription>日志管理与金融系统分离；资金池支持铸造/销毁，用户发放/回收统一走资金池。</CardDescription>
        {feedback ? (
          <p className={`mt-3 text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>
            {feedback.text}
          </p>
        ) : null}
      </Card>

      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
        <Card>
          <CardTitle>日志用户工作区</CardTitle>
          <CardDescription>仅显示可记录健康日志的账号。</CardDescription>
          <div className="mt-4 grid grid-cols-1 items-end gap-3 2xl:grid-cols-[minmax(240px,320px)_170px_170px_minmax(260px,1fr)]">
            <div>
              <Label>选择日志用户</Label>
              <select
                className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                value={selectedLogUserId ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedLogUserId(Number.isNaN(id) ? null : id);
                  setFeedback(null);
                  setCycleEdit({ id: null, start: "", end: "" });
                }}
              >
                {logUsers.map((user) => (
                  <option key={user.id} value={user.id}>
                    #{user.id} {user.username} {user.is_admin ? "（管理员）" : ""}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>起始日期</Label>
              <Input
                type="date"
                value={fromDate}
                onChange={(e) => {
                  setRangeTouched(true);
                  setFromDate(e.target.value);
                }}
              />
            </div>
            <div>
              <Label>结束日期</Label>
              <Input
                type="date"
                value={toDate}
                onChange={(e) => {
                  setRangeTouched(true);
                  setToDate(e.target.value);
                }}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={exportSelected} disabled={selectedLogUserId === null}>
                导出当前用户
              </Button>
              <Button onClick={exportAll}>导出全量用户</Button>
            </div>
          </div>
        </Card>

        <Card>
          <CardTitle>金融系统工作区</CardTitle>
          <CardDescription>独立选择金融目标账号（含金融专用账号）。</CardDescription>
          <div className="mt-4 grid grid-cols-1 gap-3 xl:grid-cols-[minmax(280px,1.2fr)_minmax(160px,1fr)_minmax(160px,1fr)]">
            <div>
              <Label>选择金融目标账号</Label>
              <select
                className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                value={selectedFinanceUserId ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedFinanceUserId(Number.isNaN(id) ? null : id);
                }}
              >
                {financeTargets.map((user) => (
                  <option key={user.id} value={user.id}>
                    #{user.id} {user.username} {getAccountTypeLabel(user)}
                  </option>
                ))}
              </select>
            </div>
            <div className="rounded-xl border border-border/70 px-3 py-2">
              <p className="text-sm text-mutedForeground">资金池余额</p>
              <p className="text-2xl font-semibold">{formatcoin(poolBalance)}</p>
            </div>
            <div className="rounded-xl border border-border/70 px-3 py-2">
              <p className="text-sm text-mutedForeground">流通 coin 总额</p>
              <p className="text-2xl font-semibold">{formatcoin(circulatingSupply)}</p>
            </div>
          </div>
          <div className="mt-3 rounded-xl border border-border/70 p-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-sm font-semibold">任务账户 钱包变化（小窗）</p>
              <Button
                size="sm"
                variant="outline"
                onClick={() => taskBotWalletQuery.refetch()}
                disabled={taskBotWalletQuery.isFetching}
              >
                刷新
              </Button>
            </div>
            <p className="mt-1 text-xs text-mutedForeground">
              {taskBotWalletQuery.data?.bot_username ?? "task_bot"} · 当前余额{" "}
              {formatcoin(taskBotWalletQuery.data?.current_balance ?? 0)}
            </p>
            <div className="mt-2 max-h-[140px] overflow-auto rounded-lg border border-border/60 p-2 text-xs">
              {(taskBotWalletQuery.data?.entries ?? []).length === 0 ? (
                <p className="text-mutedForeground">暂无钱包变化</p>
              ) : (
                (taskBotWalletQuery.data?.entries ?? []).map((row) => (
                  <div key={row.id} className="mb-1 rounded border border-border/50 px-2 py-1">
                    <p>
                      {row.delta > 0 ? "+" : ""}
                      {formatcoin(row.delta)} → {formatcoin(row.balance_after)}
                    </p>
                    <p className="line-clamp-1 text-mutedForeground">{row.reason}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-[minmax(760px,1fr)_380px]">
        <Card className={expandedSections.dailyList ? "min-h-[520px] overflow-auto" : ""}>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>用户日志列表</CardTitle>
              <CardDescription>当前用户：{selectedLogUser ? `#${selectedLogUser.id} ${selectedLogUser.username}` : "未选择"}</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("dailyList")}>
              {expandedSections.dailyList ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.dailyList ? (
            <table className="mt-4 w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border text-left text-mutedForeground">
                  <th className="py-2">日期</th>
                  <th className="py-2">经期</th>
                  <th className="py-2">疼痛</th>
                  <th className="py-2">心情</th>
                  <th className="py-2">压力</th>
                  <th className="py-2">操作</th>
                </tr>
              </thead>
              <tbody>
                {(dailyQuery.data ?? []).map((row) => (
                  <tr key={`${row.user_id}-${row.date}`} className="border-b border-border/50">
                    <td className="py-2">{row.date}</td>
                    <td className="py-2">{row.is_period ? "是" : "否"}</td>
                    <td className="py-2">{row.pain_score ?? "-"}</td>
                    <td className="py-2">{row.mood_score ?? "-"}</td>
                    <td className="py-2">{row.stress_score ?? "-"}</td>
                    <td className="py-2">
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            setEditValues({
                              date: row.date,
                              pain_score: row.pain_score ?? undefined,
                              mood_score: row.mood_score ?? undefined,
                              stress_score: row.stress_score ?? undefined,
                              sleep_hours: row.sleep_hours ?? undefined,
                              exercise_minutes: row.exercise_minutes ?? undefined,
                              caffeine: row.caffeine ?? undefined,
                              notes: row.notes ?? "",
                            })
                          }
                        >
                          编辑
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => deleteDailyMutation.mutate(row.date)}
                          disabled={deleteDailyMutation.isPending}
                        >
                          删除
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </Card>

        <Card className={expandedSections.editDaily ? "min-h-[520px]" : ""}>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>编辑日志</CardTitle>
              <CardDescription>可新增或更新某一天日志。</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("editDaily")}>
              {expandedSections.editDaily ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.editDaily ? (
            <div className="mt-4 space-y-3">
              <div>
                <Label>日期</Label>
                <Input
                  type="date"
                  value={editValues.date}
                  onChange={(e) => setEditValues((prev) => ({ ...prev, date: e.target.value }))}
                />
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <InputField label="疼痛（0-10）" value={editValues.pain_score} onChange={(v) => setEditValues((p) => ({ ...p, pain_score: v }))} />
                <InputField label="心情（1-5）" value={editValues.mood_score} onChange={(v) => setEditValues((p) => ({ ...p, mood_score: v }))} />
                <InputField label="压力（1-5）" value={editValues.stress_score} onChange={(v) => setEditValues((p) => ({ ...p, stress_score: v }))} />
                <InputField label="睡眠小时" value={editValues.sleep_hours} onChange={(v) => setEditValues((p) => ({ ...p, sleep_hours: v }))} />
                <InputField label="运动分钟" value={editValues.exercise_minutes} onChange={(v) => setEditValues((p) => ({ ...p, exercise_minutes: v }))} />
                <InputField label="咖啡因（杯）" value={editValues.caffeine} onChange={(v) => setEditValues((p) => ({ ...p, caffeine: v }))} />
              </div>
              <div>
                <Label>备注</Label>
                <Textarea
                  value={editValues.notes ?? ""}
                  onChange={(e) => setEditValues((prev) => ({ ...prev, notes: e.target.value }))}
                />
              </div>
              <Button className="w-full" onClick={() => saveDailyMutation.mutate()} disabled={saveDailyMutation.isPending || selectedLogUserId === null}>
                {saveDailyMutation.isPending ? "保存中..." : "保存日志"}
              </Button>
            </div>
          ) : null}
        </Card>
      </div>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>机器人参数控制面板</CardTitle>
            <CardDescription>管理员可调整任务账户、服务账户与游戏账户的奖励、补给与风控参数。</CardDescription>
            <p className="mt-1 text-xs text-mutedForeground">
              简介：服务账户负责行为奖励；任务账户负责任务协商与结算；游戏账户负责游乐厅资金补给。可调参数会实时生效。
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("botControl")}>
            {expandedSections.botControl ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.botControl ? (
          <>
            <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
              <div className="rounded-xl border border-border/70 p-3">
                <p className="mb-2 text-sm font-semibold">服务账户</p>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <Label>每日登录奖励</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.butler_login_reward}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, butler_login_reward: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>首次保存奖励</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.butler_daily_save_reward}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, butler_daily_save_reward: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>补给申请额度</Label>
                    <Input
                      type="number"
                      min={0.01}
                      step={0.01}
                      value={botControlForm.butler_topup_request}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, butler_topup_request: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>分析提问概率</Label>
                    <Input
                      type="number"
                      min={0}
                      max={1}
                      step={0.01}
                      value={botControlForm.analytics_lucky_prob}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, analytics_lucky_prob: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>分析提问奖励</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.analytics_lucky_reward}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, analytics_lucky_reward: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>分析提问每日上限</Label>
                    <Input
                      type="number"
                      min={0}
                      max={20}
                      step={1}
                      value={botControlForm.analytics_lucky_daily_max}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, analytics_lucky_daily_max: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>开始经期概率</Label>
                    <Input
                      type="number"
                      min={0}
                      max={1}
                      step={0.01}
                      value={botControlForm.cycle_start_lucky_prob}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_start_lucky_prob: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>开始经期奖励</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.cycle_start_lucky_reward}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_start_lucky_reward: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>开始经期每日上限</Label>
                    <Input
                      type="number"
                      min={0}
                      max={20}
                      step={1}
                      value={botControlForm.cycle_start_lucky_daily_max}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_start_lucky_daily_max: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>结束经期概率</Label>
                    <Input
                      type="number"
                      min={0}
                      max={1}
                      step={0.01}
                      value={botControlForm.cycle_end_lucky_prob}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_end_lucky_prob: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>结束经期奖励</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.cycle_end_lucky_reward}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_end_lucky_reward: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>结束经期每日上限</Label>
                    <Input
                      type="number"
                      min={0}
                      max={20}
                      step={1}
                      value={botControlForm.cycle_end_lucky_daily_max}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, cycle_end_lucky_daily_max: e.target.value }))}
                    />
                  </div>
                </div>
              </div>
              <div className="rounded-xl border border-border/70 p-3">
                <p className="mb-2 text-sm font-semibold">游戏账户</p>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <Label>每日补给 x</Label>
                    <Input
                      type="number"
                      min={0.01}
                      step={0.01}
                      value={botControlForm.game_bot_daily_topup}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, game_bot_daily_topup: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>钱包容量上限</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.game_bot_wallet_cap}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, game_bot_wallet_cap: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>低余额阈值 y</Label>
                    <Input
                      type="number"
                      min={0}
                      step={0.01}
                      value={botControlForm.game_bot_low_balance_threshold}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, game_bot_low_balance_threshold: e.target.value }))}
                    />
                  </div>
                </div>
                <p className="mt-3 text-xs text-mutedForeground">当余额低于 y 时，系统按 2x 执行当日补给；并受钱包容量上限约束。</p>
              </div>
              <div className="rounded-xl border border-border/70 p-3">
                <p className="mb-2 text-sm font-semibold">任务账户</p>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <Label>每日补给额度</Label>
                    <Input
                      type="number"
                      min={0.01}
                      step={0.01}
                      value={botControlForm.task_bot_daily_topup}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_daily_topup: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>钱包上限</Label>
                    <Input
                      type="number"
                      min={0.01}
                      step={0.01}
                      value={botControlForm.task_bot_wallet_cap}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_wallet_cap: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>储备金比例</Label>
                    <Input
                      type="number"
                      min={0}
                      max={0.95}
                      step={0.01}
                      value={botControlForm.task_bot_house_reserve_ratio}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_house_reserve_ratio: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>最小赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_min_odds}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_min_odds: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>最大赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_max_odds}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_max_odds: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>2级基准赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_base_odds_l2}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_base_odds_l2: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>5级基准赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_base_odds_l5}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_base_odds_l5: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>9级基准赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_base_odds_l9}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_base_odds_l9: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>2级封顶赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_cap_odds_l2}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_cap_odds_l2: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>5级封顶赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_cap_odds_l5}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_cap_odds_l5: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>9级封顶赔率</Label>
                    <Input
                      type="number"
                      min={1}
                      step={0.01}
                      value={botControlForm.task_bot_cap_odds_l9}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_cap_odds_l9: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>最大协商轮次</Label>
                    <Input
                      type="number"
                      min={1}
                      max={20}
                      step={1}
                      value={botControlForm.task_bot_max_negotiation_rounds}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_max_negotiation_rounds: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>最大交付轮次</Label>
                    <Input
                      type="number"
                      min={2}
                      max={3}
                      step={1}
                      value={botControlForm.task_bot_max_submission_rounds}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_max_submission_rounds: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="mt-3 grid grid-cols-1 gap-3">
                  <div>
                    <Label>2级场景基准提示</Label>
                    <Textarea
                      rows={2}
                      value={botControlForm.task_bot_prompt_l2}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_prompt_l2: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>5级场景基准提示</Label>
                    <Textarea
                      rows={2}
                      value={botControlForm.task_bot_prompt_l5}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_prompt_l5: e.target.value }))}
                    />
                  </div>
                  <div>
                    <Label>9级场景基准提示</Label>
                    <Textarea
                      rows={2}
                      value={botControlForm.task_bot_prompt_l9}
                      onChange={(e) => setBotControlForm((prev) => ({ ...prev, task_bot_prompt_l9: e.target.value }))}
                    />
                  </div>
                </div>
              </div>
            </div>
            <div className="mt-3 flex items-center justify-between gap-3">
              <p className="text-xs text-mutedForeground">
                最近更新：{formatLocalDateTime(botControlQuery.data?.updated_at)}
              </p>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  onClick={() => settleMindGuessNowMutation.mutate()}
                  disabled={settleMindGuessNowMutation.isPending}
                >
                  {settleMindGuessNowMutation.isPending ? "结算中..." : "立即结算竞猜（调试）"}
                </Button>
                <Button onClick={() => updateBotControlMutation.mutate()} disabled={updateBotControlMutation.isPending}>
                  {updateBotControlMutation.isPending ? "保存中..." : "保存机器人参数"}
                </Button>
              </div>
            </div>
            {mindGuessSettleNotice ? (
              <p
                className={`mt-2 text-xs ${
                  mindGuessSettleNotice.type === "success"
                    ? "text-emerald-600"
                    : mindGuessSettleNotice.type === "error"
                      ? "text-rose-600"
                      : "text-mutedForeground"
                }`}
              >
                {mindGuessSettleNotice.text}
              </p>
            ) : null}
          </>
        ) : null}
      </Card>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>周期管理（管理员）</CardTitle>
            <CardDescription>可修改或删除当前用户的周期记录。</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("cycleManage")}>
            {expandedSections.cycleManage ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.cycleManage ? (
          <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[minmax(260px,1fr)_1fr_1fr_auto_auto]">
            <div>
              <Label>选择周期</Label>
              <select
                className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                value={cycleEdit.id ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  const cycle = (cyclesQuery.data ?? []).find((item) => item.id === id);
                  if (!cycle) return;
                  setCycleEdit({
                    id: cycle.id,
                    start: cycle.period_start_date,
                    end: cycle.period_end_date ?? "",
                  });
                }}
              >
                <option value="">请选择</option>
                {(cyclesQuery.data ?? []).map((cycle) => (
                  <option key={cycle.id} value={cycle.id}>
                    #{cycle.id} {cycle.period_start_date} ~ {cycle.period_end_date ?? "进行中"}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>开始日期</Label>
              <Input
                type="date"
                value={cycleEdit.start}
                onChange={(e) => setCycleEdit((prev) => ({ ...prev, start: e.target.value }))}
              />
            </div>
            <div>
              <Label>结束日期</Label>
              <Input
                type="date"
                value={cycleEdit.end}
                onChange={(e) => setCycleEdit((prev) => ({ ...prev, end: e.target.value }))}
              />
            </div>
            <Button onClick={() => updateCycleMutation.mutate()} disabled={updateCycleMutation.isPending || !cycleEdit.id || !cycleEdit.start}>
              {updateCycleMutation.isPending ? "保存中..." : "保存周期"}
            </Button>
            <Button
              variant="outline"
              onClick={() => deleteCycleMutation.mutate(cycleEdit.id as number)}
              disabled={deleteCycleMutation.isPending || !cycleEdit.id}
            >
              {deleteCycleMutation.isPending ? "删除中..." : "删除周期"}
            </Button>
          </div>
        ) : null}
      </Card>

      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
        <Card>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>资金池管理（管理员）</CardTitle>
              <CardDescription>只有管理员可执行铸造和销毁，作用对象是资金池本身。</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("poolManage")}>
              {expandedSections.poolManage ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.poolManage ? (
            <>
              <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-border/70 px-3 py-2">
                  <p className="text-sm text-mutedForeground">资金池余额</p>
                  <p className="text-2xl font-semibold">{formatcoin(poolBalance)}</p>
                </div>
                <div className="rounded-xl border border-border/70 px-3 py-2">
                  <p className="text-sm text-mutedForeground">流通 coin</p>
                  <p className="text-2xl font-semibold">{formatcoin(circulatingSupply)}</p>
                </div>
                <div className="rounded-xl border border-border/70 px-3 py-2">
                  <p className="text-sm text-mutedForeground">总铸造量（池+流通）</p>
                  <p className="text-2xl font-semibold">{formatcoin(totalMinted)}</p>
                </div>
              </div>
              <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[120px_minmax(260px,1fr)_auto_auto]">
                <div>
                  <Label>数量</Label>
                  <Input
                    type="number"
                    min={0.01}
                    step={0.01}
                    value={poolAdjustAmount}
                    onChange={(e) => setPoolAdjustAmount(e.target.value)}
                  />
                </div>
                <div>
                  <Label>原因</Label>
                  <Input value={poolReason} onChange={(e) => setPoolReason(e.target.value)} />
                </div>
                <Button
                  className="whitespace-nowrap"
                  onClick={() => mintPoolMutation.mutate()}
                  disabled={mintPoolMutation.isPending || !poolReason.trim() || parsedPoolAdjustAmount === null}
                >
                  铸造
                </Button>
                <Button
                  className="whitespace-nowrap"
                  variant="outline"
                  onClick={() => burnPoolMutation.mutate()}
                  disabled={burnPoolMutation.isPending || !poolReason.trim() || parsedPoolAdjustAmount === null}
                >
                  销毁
                </Button>
              </div>
              <div className="mt-3 max-h-[220px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
                {(tokenPoolLedgerQuery.data ?? []).length === 0 ? (
                  <p className="text-mutedForeground">暂无资金池流水</p>
                ) : (
                  (tokenPoolLedgerQuery.data ?? []).map((item) => (
                    <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                      <p>
                        [{item.action}] {item.delta > 0 ? "+" : ""}
                        {formatcoin(item.delta)} · 资金池余额 {formatcoin(item.balance_after)}
                      </p>
                      <p className="text-xs text-mutedForeground">{item.reason}</p>
                    </div>
                  ))
                )}
              </div>
            </>
          ) : null}
        </Card>

        <Card>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>池-用户 coin 转账</CardTitle>
              <CardDescription>原“发放/收回 coin”已改为“资金池 ↔ 目标用户”。</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("tokenTransfer")}>
              {expandedSections.tokenTransfer ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.tokenTransfer ? (
            <>
              <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[120px_minmax(260px,1fr)_auto_auto]">
                <div>
                  <Label>数量</Label>
                  <Input
                    type="number"
                    min={0.01}
                    step={0.01}
                    value={tokenAdjustAmount}
                    onChange={(e) => setTokenAdjustAmount(e.target.value)}
                  />
                </div>
                <div>
                  <Label>原因</Label>
                  <Input value={tokenReason} onChange={(e) => setTokenReason(e.target.value)} />
                </div>
                <Button
                  className="whitespace-nowrap"
                  onClick={() => {
                    if (parsedTokenAdjustAmount === null) return;
                    adjustTokenMutation.mutate(parsedTokenAdjustAmount);
                  }}
                  disabled={
                    adjustTokenMutation.isPending ||
                    selectedFinanceUserId === null ||
                    !tokenReason.trim() ||
                    parsedTokenAdjustAmount === null
                  }
                >
                  发放（池→用户）
                </Button>
                <Button
                  className="whitespace-nowrap"
                  variant="outline"
                  onClick={() => {
                    if (parsedTokenAdjustAmount === null) return;
                    adjustTokenMutation.mutate(-parsedTokenAdjustAmount);
                  }}
                  disabled={
                    adjustTokenMutation.isPending ||
                    selectedFinanceUserId === null ||
                    !tokenReason.trim() ||
                    parsedTokenAdjustAmount === null
                  }
                >
                  扣除（用户→池）
                </Button>
              </div>
              <div className="mt-3 rounded-xl border border-border/70 px-3 py-2">
                <p className="text-sm text-mutedForeground">当前目标余额</p>
                <p className="text-2xl font-semibold">{formatcoin(tokenBalanceQuery.data?.token_balance ?? 0)}</p>
                <p className="text-xs text-mutedForeground">{selectedFinanceUser?.username ?? "-"}</p>
              </div>
              <div className="mt-3 max-h-[220px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
                {(tokenLedgerQuery.data ?? []).length === 0 ? (
                  <p className="text-mutedForeground">暂无用户流水</p>
                ) : (
                  (tokenLedgerQuery.data ?? []).map((item) => (
                    <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                      <p>
                        {item.delta > 0 ? "+" : ""}
                        {formatcoin(item.delta)} · 余额 {formatcoin(item.balance_after)}
                      </p>
                      <p className="text-xs text-mutedForeground">{item.reason}</p>
                    </div>
                  ))
                )}
              </div>
            </>
          ) : null}
        </Card>
      </div>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>API 管理（DeepSeek）</CardTitle>
            <CardDescription>用于维护 DeepSeek API Key：新增、启用/停用、删除。</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("apiManage")}>
            {expandedSections.apiManage ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.apiManage ? (
          <>
            <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[minmax(220px,1fr)_minmax(320px,1fr)_auto]">
              <div>
                <Label>Key 名称</Label>
                <Input value={apiKeyName} onChange={(e) => setApiKeyName(e.target.value)} placeholder="例如：主生产 Key" />
              </div>
              <div>
                <Label>Secret Key</Label>
                <Input
                  type="password"
                  value={apiSecretKey}
                  onChange={(e) => setApiSecretKey(e.target.value)}
                  placeholder="粘贴 DeepSeek API Key"
                />
              </div>
              <Button
                onClick={() => createApiKeyMutation.mutate()}
                disabled={createApiKeyMutation.isPending || !apiKeyName.trim() || !apiSecretKey.trim()}
              >
                {createApiKeyMutation.isPending ? "创建中..." : "新增 Key"}
              </Button>
            </div>
            <div className="mt-3 max-h-[240px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
              {(apiKeysQuery.data ?? []).length === 0 ? (
                <p className="text-mutedForeground">暂无 DeepSeek API Key</p>
              ) : (
                (apiKeysQuery.data ?? []).map((item) => (
                  <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold">
                        {item.name} · {item.masked_key}
                      </p>
                      <p className="text-xs text-mutedForeground">
                        {item.is_active ? "启用中" : "已停用"} · {item.provider}
                      </p>
                    </div>
                    <p className="text-xs text-mutedForeground">更新于 {formatLocalDateTime(item.updated_at)}</p>
                    <div className="mt-2 flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => toggleApiKeyMutation.mutate({ apiKeyId: item.id, isActive: !item.is_active })}
                        disabled={toggleApiKeyMutation.isPending}
                      >
                        {item.is_active ? "停用" : "启用"}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          const ok = window.confirm(`确认删除 API Key「${item.name}」吗？`);
                          if (ok) deleteApiKeyMutation.mutate(item.id);
                        }}
                        disabled={deleteApiKeyMutation.isPending}
                      >
                        删除
                      </Button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </>
        ) : null}
      </Card>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>账号管理</CardTitle>
            <CardDescription>支持改名与移除账号。管理员账号仅支持查看，不支持删除。</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("accountManage")}>
            {expandedSections.accountManage ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.accountManage ? (
          <div className="mt-4 space-y-2">
            <div className="grid grid-cols-1 items-end gap-3 xl:grid-cols-[minmax(260px,1fr)_minmax(260px,1fr)_auto_auto]">
              <div>
                <Label>目标账号</Label>
                <select
                  className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                  value={selectedAccountUserId ?? ""}
                  onChange={(e) => {
                    const id = Number(e.target.value);
                    setSelectedAccountUserId(Number.isNaN(id) ? null : id);
                  }}
                >
                  {manageableUsers.map((user) => (
                    <option key={user.id} value={user.id}>
                      #{user.id} {user.username} {getAccountTypeLabel(user)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <Label>新用户名</Label>
                <Input
                  value={accountNewUsername}
                  onChange={(e) => setAccountNewUsername(e.target.value)}
                  placeholder="输入新用户名"
                />
              </div>
              <Button
                onClick={() => updateAccountMutation.mutate()}
                disabled={
                  updateAccountMutation.isPending ||
                  selectedAccountUserId === null ||
                  !accountNewUsername.trim() ||
                  selectedAccountUser?.is_admin
                }
              >
                {updateAccountMutation.isPending ? "保存中..." : "保存改名"}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  if (!selectedAccountUserId || !selectedAccountUser) return;
                  const ok = window.confirm(`确认删除账号 #${selectedAccountUser.id} ${selectedAccountUser.username} 吗？`);
                  if (ok) deleteAccountMutation.mutate();
                }}
                disabled={deleteAccountMutation.isPending || selectedAccountUserId === null || selectedAccountUser?.is_admin}
              >
                {deleteAccountMutation.isPending ? "删除中..." : "删除账号"}
              </Button>
            </div>
            {selectedAccountUser?.is_admin ? (
              <p className="text-xs text-mutedForeground">管理员账号不支持改名和删除，仅可用于金融转账目标。</p>
            ) : null}
          </div>
        ) : null}
      </Card>

      <div className="grid grid-cols-1 gap-5 2xl:grid-cols-2">
        <Card>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>邀请码管理</CardTitle>
              <CardDescription>批量生成一次性邀请码，并可启用/停用。</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("inviteManage")}>
              {expandedSections.inviteManage ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.inviteManage ? (
            <>
              <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[120px_120px_minmax(180px,1fr)_auto]">
                <div>
                  <Label>数量</Label>
                  <Input
                    type="number"
                    min={1}
                    max={200}
                    value={inviteBatchCount}
                    onChange={(e) => setInviteBatchCount(Math.max(1, Math.min(200, Number(e.target.value) || 1)))}
                  />
                </div>
                <div>
                  <Label>有效天数</Label>
                  <Input
                    type="number"
                    min={1}
                    max={3650}
                    value={inviteExpireDays}
                    onChange={(e) => setInviteExpireDays(Math.max(1, Math.min(3650, Number(e.target.value) || 1)))}
                  />
                </div>
                <div>
                  <Label>前缀（可选）</Label>
                  <Input value={invitePrefix} onChange={(e) => setInvitePrefix(e.target.value)} placeholder="例如 VG" />
                </div>
                <Button onClick={() => createInviteBatchMutation.mutate()} disabled={createInviteBatchMutation.isPending}>
                  {createInviteBatchMutation.isPending ? "生成中..." : "生成邀请码"}
                </Button>
              </div>
              <div className="mt-3 max-h-[240px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
                {(inviteCodesQuery.data ?? []).length === 0 ? (
                  <p className="text-mutedForeground">暂无邀请码</p>
                ) : (
                  (inviteCodesQuery.data ?? []).map((item) => {
                    const used = item.used_by_user_id !== null;
                    const statusText = used ? "已使用" : item.is_active ? "可用" : "已停用";
                    return (
                      <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="font-semibold">{item.code}</p>
                          <p className="text-xs text-mutedForeground">{statusText}</p>
                        </div>
                        <p className="text-xs text-mutedForeground">到期：{item.expires_at ? formatLocalDate(item.expires_at) : "长期"}</p>
                        {!used ? (
                          <div className="mt-2">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => toggleInviteMutation.mutate({ inviteCodeId: item.id, isActive: !item.is_active })}
                              disabled={toggleInviteMutation.isPending}
                            >
                              {item.is_active ? "停用" : "启用"}
                            </Button>
                          </div>
                        ) : null}
                      </div>
                    );
                  })
                )}
              </div>
            </>
          ) : null}
        </Card>

        <Card>
          <div className="flex items-start justify-between gap-3">
            <div>
              <CardTitle>重置验证码管理</CardTitle>
              <CardDescription>为指定账号生成密码重置验证码。</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => toggleSection("resetCodeManage")}>
              {expandedSections.resetCodeManage ? "收起" : "展开"}
            </Button>
          </div>
          {expandedSections.resetCodeManage ? (
            <>
              <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[minmax(220px,1fr)_140px_auto]">
                <div>
                  <Label>目标账号</Label>
                  <select
                    className="h-10 w-full rounded-xl border border-border bg-background px-3 text-sm"
                    value={selectedAccountUserId ?? ""}
                    onChange={(e) => {
                      const id = Number(e.target.value);
                      setSelectedAccountUserId(Number.isNaN(id) ? null : id);
                    }}
                  >
                    {manageableUsers.map((user) => (
                      <option key={user.id} value={user.id}>
                        #{user.id} {user.username} {getAccountTypeLabel(user)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <Label>有效分钟</Label>
                  <Input
                    type="number"
                    min={5}
                    max={1440}
                    value={resetExpiresMinutes}
                    onChange={(e) => setResetExpiresMinutes(Math.max(5, Math.min(1440, Number(e.target.value) || 30)))}
                  />
                </div>
                <Button onClick={() => createResetCodeMutation.mutate()} disabled={createResetCodeMutation.isPending || selectedAccountUserId === null}>
                  {createResetCodeMutation.isPending ? "生成中..." : "生成重置码"}
                </Button>
              </div>
              <div className="mt-3 max-h-[240px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
                {(resetCodesQuery.data ?? []).length === 0 ? (
                  <p className="text-mutedForeground">暂无可用重置验证码</p>
                ) : (
                  (resetCodesQuery.data ?? []).map((item) => (
                    <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                      <p className="font-semibold">{item.code}</p>
                      <p className="text-xs text-mutedForeground">
                        用户 #{item.user_id} · 到期 {formatLocalDateTime(item.expires_at)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </>
          ) : null}
        </Card>
      </div>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>金融专用账号</CardTitle>
            <CardDescription>用于收发转账/消息，不参与日志记录。创建后会出现在金融目标账号列表。</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("financeAccount")}>
            {expandedSections.financeAccount ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.financeAccount ? (
          <>
            <div className="mt-4 grid grid-cols-1 items-end gap-3 xl:grid-cols-[1fr_1fr_auto]">
              <div>
                <Label>用户名</Label>
                <Input value={financeUsername} onChange={(e) => setFinanceUsername(e.target.value)} placeholder="finance_bot_01" />
              </div>
              <div>
                <Label>密码</Label>
                <Input type="password" value={financePassword} onChange={(e) => setFinancePassword(e.target.value)} placeholder="至少 6 位" />
              </div>
              <Button
                onClick={() => createFinanceAccountMutation.mutate()}
                disabled={createFinanceAccountMutation.isPending || financeUsername.trim().length < 3 || financePassword.length < 6}
              >
                创建金融账号
              </Button>
            </div>
            <div className="mt-3 max-h-[220px] overflow-auto rounded-xl border border-border/70 p-3 text-sm">
              {(financeAccountsQuery.data ?? []).length === 0 ? (
                <p className="text-mutedForeground">暂无金融账号</p>
              ) : (
                (financeAccountsQuery.data ?? []).map((item) => (
                  <div key={item.id} className="mb-2 rounded-lg border border-border/60 px-3 py-2">
                    <p className="font-semibold">
                      #{item.id} {item.username}
                    </p>
                    <p className="text-xs text-mutedForeground">余额 {formatcoin(item.token_balance)}</p>
                  </div>
                ))
              )}
            </div>
          </>
        ) : null}
      </Card>

      <Card>
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle>用户例假时钟（管理员视角）</CardTitle>
            <CardDescription>按当前选中的日志用户查看。</CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => toggleSection("phaseClock")}>
            {expandedSections.phaseClock ? "收起" : "展开"}
          </Button>
        </div>
        {expandedSections.phaseClock && selectedLogUserId !== null ? <PhaseClockPanel userId={selectedLogUserId} title="" /> : null}
      </Card>
    </div>
  );
}

function getAccountTypeLabel(user: { is_admin: boolean; is_finance_only: boolean }) {
  if (user.is_admin) return "（管理员）";
  if (user.is_finance_only) return "（金融专用）";
  return "（普通）";
}

function InputField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number | undefined;
  onChange: (value: number | undefined) => void;
}) {
  return (
    <div>
      <Label>{label}</Label>
      <Input
        type="number"
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))}
      />
    </div>
  );
}

function numberOrUndefined(value: number | undefined) {
  return value === undefined || Number.isNaN(value) ? undefined : value;
}

function parsePositiveAmount(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return null;
  const rounded = Math.round(parsed * 100) / 100;
  return rounded > 0 ? rounded : null;
}

function parseNumberField(value: string): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    throw new Error("参数必须是数字");
  }
  return parsed;
}

function formatcoin(value: number): string {
  return Number(value).toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

async function invalidateFinanceTokenQueries(queryClient: ReturnType<typeof useQueryClient>) {
  await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "pool", "summary"] });
  await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "pool", "ledger"] });
  await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "balance"] });
  await queryClient.invalidateQueries({ queryKey: ["admin", "tokens", "ledger"] });
  await queryClient.invalidateQueries({ queryKey: ["mailbox", "wallet", "topbar"] });
}

function parseAxiosError(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) return error.response?.data?.detail ?? fallback;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function downloadBlob(blob: Blob, filename: string) {
  const blobUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = blobUrl;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(blobUrl);
}


