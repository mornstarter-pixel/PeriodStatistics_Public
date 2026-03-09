import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AnimatePresence, motion } from "framer-motion";

import {
  cashoutLadderSession,
  burnExploreTokens,
  clarifyExploreContract,
  fetchExploreContractDetail,
  fetchExploreContracts,
  fetchEquitySeries,
  fetchExploreHouseBalance,
  fetchLadderSessions,
  fetchMindGuessTodayStatus,
  fetchExploreTaskBoard,
  fetchMyBurnHistory,
  finalizeExploreContract,
  me,
  negotiateExploreContract,
  proposeExploreContract,
  startLadderSession,
  stepLadderSession,
  submitMindGuessBet,
  submitExploreContract,
} from "@/lib/api";
import type { ExploreTaskTurn, LadderSession, MindGuessStatusResponse } from "@/types/api";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { formatLocalBucketLabel, formatLocalDateTime } from "@/lib/datetime";

interface TempTurn {
  id: string;
  role: "user" | "house";
  phase: "negotiation" | "verification";
  content: string;
  created_at: string;
  structured: Record<string, unknown> | null;
  isThinking?: boolean;
}

type ChatTurn = ExploreTaskTurn | TempTurn;

export function ExplorePage() {
  const queryClient = useQueryClient();
  const detailCardRef = useRef<HTMLDivElement | null>(null);
  const [displayPeriod, setDisplayPeriod] = useState<"all" | "1d" | "4h" | "1h" | "10m">("1d");
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const [proposalDescription, setProposalDescription] = useState("");
  const [proposalDeadlineHours, setProposalDeadlineHours] = useState("1");
  const [proposalStake, setProposalStake] = useState("5");

  const [selectedContractId, setSelectedContractId] = useState<number | null>(null);
  const [negotiateMessage, setNegotiateMessage] = useState("");
  const [pendingTurn, setPendingTurn] = useState<{
    content: string;
    ts: string;
    phase: "negotiation" | "verification";
    thinkingPrefix: string;
  } | null>(null);
  const [thinkingStep, setThinkingStep] = useState(0);

  const [burnAmount, setBurnAmount] = useState("1");
  const [burnReason, setBurnReason] = useState("");
  const [burnConfirm, setBurnConfirm] = useState("");
  const [activeLadderSessionId, setActiveLadderSessionId] = useState<number | null>(null);
  const [coinFace, setCoinFace] = useState<"H" | "T">("H");
  const [coinFlipping, setCoinFlipping] = useState(false);
  const [fxState, setFxState] = useState<"none" | "win" | "bust">("none");
  const [arcadeFeedback, setArcadeFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [mindGuessBetAmount, setMindGuessBetAmount] = useState<number>(2);
  const [mindGuessChoice, setMindGuessChoice] = useState<"A" | "B">("A");
  const [mindGuessPrediction, setMindGuessPrediction] = useState<"A" | "B">("A");

  const [boardTab, setBoardTab] = useState<"in_progress" | "completed">("in_progress");
  const [deliveryDrafts, setDeliveryDrafts] = useState<Record<number, string>>({});

  const meQuery = useQuery({ queryKey: ["me"], queryFn: me });
  const equitySeriesQuery = useQuery({
    queryKey: ["explore", "equity-series", displayPeriod],
    queryFn: () => fetchEquitySeries(displayPeriod),
  });
  const contractsQuery = useQuery({
    queryKey: ["explore", "contracts"],
    queryFn: () => fetchExploreContracts(120),
  });
  const taskHouseBalanceQuery = useQuery({
    queryKey: ["explore", "house-balance", "task_bot"],
    queryFn: () => fetchExploreHouseBalance("task_bot", 72, 120),
    refetchInterval: 15000,
  });
  const gameHouseBalanceQuery = useQuery({
    queryKey: ["explore", "house-balance", "game_bot"],
    queryFn: () => fetchExploreHouseBalance("game_bot", 72, 120),
    refetchInterval: 15000,
  });
  const ladderSessionsQuery = useQuery({
    queryKey: ["explore", "ladder", "sessions"],
    queryFn: () => fetchLadderSessions(30),
    refetchInterval: 15000,
  });
  const mindGuessStatusQuery = useQuery({
    queryKey: ["explore", "mind-guess", "today-status"],
    queryFn: fetchMindGuessTodayStatus,
    refetchInterval: 15000,
  });
  const boardQuery = useQuery({
    queryKey: ["explore", "task-board"],
    queryFn: () => fetchExploreTaskBoard(260),
  });
  const detailQuery = useQuery({
    queryKey: ["explore", "contract-detail", selectedContractId],
    queryFn: () => fetchExploreContractDetail(selectedContractId as number),
    enabled: selectedContractId !== null,
  });
  const burnHistoryQuery = useQuery({
    queryKey: ["explore", "burn-history"],
    queryFn: () => fetchMyBurnHistory(100),
  });

  useEffect(() => {
    if (selectedContractId !== null) return;
    const first = contractsQuery.data?.[0];
    if (first) setSelectedContractId(first.id);
  }, [contractsQuery.data, selectedContractId]);

  useEffect(() => {
    if (activeLadderSessionId !== null) return;
    const sessions = ladderSessionsQuery.data ?? [];
    if (sessions.length === 0) return;
    const running = sessions.find((session) => session.state === "active");
    setActiveLadderSessionId((running ?? sessions[0]).session_id);
  }, [ladderSessionsQuery.data, activeLadderSessionId]);

  useEffect(() => {
    if (activeLadderSessionId === null) return;
    const sessions = ladderSessionsQuery.data ?? [];
    if (sessions.length === 0) return;
    if (!sessions.some((session) => session.session_id === activeLadderSessionId)) {
      const running = sessions.find((session) => session.state === "active");
      setActiveLadderSessionId((running ?? sessions[0]).session_id);
    }
  }, [ladderSessionsQuery.data, activeLadderSessionId]);

  useEffect(() => {
    if (!pendingTurn) {
      setThinkingStep(0);
      return;
    }
    const timer = window.setInterval(() => setThinkingStep((prev) => (prev + 1) % 3), 450);
    return () => window.clearInterval(timer);
  }, [pendingTurn]);

  const proposeMutation = useMutation({
    mutationFn: () =>
      proposeExploreContract({
        task_description: proposalDescription.trim(),
        deadline_hours: Math.max(1, Math.min(336, Math.round(parseNumber(proposalDeadlineHours)))),
        stake: Math.max(0.01, parseNumber(proposalStake)),
      }),
    onSuccess: async (res) => {
      setFeedback({ type: "success", text: "新盘口已开，任务账户给出首轮报价。" });
      setSelectedContractId(res.contract.id);
      setProposalDescription("");
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "开盘失败") }),
  });

  const negotiateMutation = useMutation({
    mutationFn: (message: string) =>
      negotiateExploreContract(selectedContractId as number, {
        message,
      }),
    onMutate: (message) => {
      setPendingTurn({
        content: message,
        ts: new Date().toISOString(),
        phase: "negotiation",
        thinkingPrefix: "任务账户 思考中",
      });
    },
    onSuccess: async () => {
      setFeedback({ type: "success", text: "还价已送达，任务账户正在回盘。" });
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "协商失败") }),
    onSettled: () => {
      setPendingTurn(null);
    },
  });

  const finalizeMutation = useMutation({
    mutationFn: (accept: boolean) => finalizeExploreContract(selectedContractId as number, accept),
    onSuccess: async (_, accept) => {
      setFeedback({ type: "success", text: accept ? "任务已确认，质押已入场。" : "已放弃本次协商。" });
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "操作失败") }),
  });

  const submitEvidenceMutation = useMutation({
    mutationFn: ({ taskId, text, mode }: { taskId: number; text: string; mode: "submit" | "clarify" }) =>
      mode === "clarify" ? clarifyExploreContract(taskId, text) : submitExploreContract(taskId, text),
    onMutate: ({ text }) => {
      setPendingTurn({
        content: text,
        ts: new Date().toISOString(),
        phase: "verification",
        thinkingPrefix: "任务账户 核验中",
      });
    },
    onSuccess: async (_, vars) => {
      setFeedback({ type: "success", text: vars.mode === "clarify" ? "补证据已提交，任务账户已重算。" : "交付已提交，任务账户开始结算。" });
      setDeliveryDrafts((prev) => ({ ...prev, [vars.taskId]: "" }));
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "交付失败") }),
    onSettled: () => {
      setPendingTurn(null);
    },
  });

  const burnMutation = useMutation({
    mutationFn: () => burnExploreTokens({ amount: parseNumber(burnAmount), reason: burnReason.trim(), confirm_text: burnConfirm.trim() }),
    onSuccess: async (result) => {
      setBurnAmount("1");
      setBurnReason("");
      setBurnConfirm("");
      setFeedback({ type: "success", text: `已燃烧 ${formatcoin(result.burned_amount)}，当前余额 ${formatcoin(result.balance_after)}。` });
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "燃烧失败") }),
  });

  const startLadderMutation = useMutation({
    mutationFn: (stake: 1 | 2 | 5) =>
      startLadderSession({
        bet_amount: stake,
        max_steps: 5,
      }),
    onSuccess: async (session) => {
      queryClient.setQueryData(["explore", "ladder", "sessions"], (old: LadderSession[] | undefined) =>
        upsertLadderSessionList(old ?? [], session),
      );
      setActiveLadderSessionId(session.session_id);
      setCoinFace("H");
      setFxState("none");
      setArcadeFeedback({ type: "success", text: `新局已开启，下注 ${formatcoin(session.bet_amount)}。` });
      setFeedback({ type: "success", text: `新局已开启，下注 ${formatcoin(session.bet_amount)}。` });
      await invalidateExplore(queryClient);
    },
    onError: (error) => {
      const msg = parseAxiosError(error, "开局失败");
      setArcadeFeedback({ type: "error", text: msg });
      setFeedback({ type: "error", text: msg });
    },
  });

  const stepLadderMutation = useMutation({
    mutationFn: (sessionId: number) => stepLadderSession(sessionId),
    onSuccess: async (session) => {
      queryClient.setQueryData(["explore", "ladder", "sessions"], (old: LadderSession[] | undefined) =>
        upsertLadderSessionList(old ?? [], session),
      );
      setActiveLadderSessionId(session.session_id);
      const latest = session.history.at(-1);
      if (latest) setCoinFace(latest.coin);
      setCoinFlipping(false);
      const nextFeedback = {
        type: session.state === "busted" ? "error" : "success",
        text: session.state === "busted" ? "爆掉了！本局归零。" : `命中！当前可兑现 ${formatcoin(session.cashout_value)}。`,
      } as const;
      setArcadeFeedback(nextFeedback);
      setFeedback(nextFeedback);
      if (session.state === "busted") {
        setFxState("bust");
      } else {
        setFxState("win");
      }
      await invalidateExplore(queryClient);
    },
    onError: (error) => {
      setCoinFlipping(false);
      const msg = parseAxiosError(error, "翻硬币失败");
      setArcadeFeedback({ type: "error", text: msg });
      setFeedback({ type: "error", text: msg });
    },
  });

  const cashoutLadderMutation = useMutation({
    mutationFn: (sessionId: number) => cashoutLadderSession(sessionId),
    onSuccess: async (session) => {
      queryClient.setQueryData(["explore", "ladder", "sessions"], (old: LadderSession[] | undefined) =>
        upsertLadderSessionList(old ?? [], session),
      );
      setActiveLadderSessionId(session.session_id);
      setCoinFlipping(false);
      setFxState(session.payout > 0 ? "win" : "bust");
      const msg = `已终止本局，结算 ${formatcoin(session.payout)} coin。`;
      setArcadeFeedback({ type: "success", text: msg });
      setFeedback({ type: "success", text: msg });
      await invalidateExplore(queryClient);
    },
    onError: (error) => {
      setCoinFlipping(false);
      const msg = parseAxiosError(error, "终止失败");
      setArcadeFeedback({ type: "error", text: msg });
      setFeedback({ type: "error", text: msg });
    },
  });

  const submitMindGuessMutation = useMutation({
    mutationFn: (payload: { bet_amount: number; choice: "A" | "B"; prediction: "A" | "B" }) => submitMindGuessBet(payload),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "竞猜提交成功，已锁定今日局。" });
      await invalidateExplore(queryClient);
    },
    onError: (error) => setFeedback({ type: "error", text: parseAxiosError(error, "竞猜提交失败") }),
  });

  const chartData = useMemo(() => {
    const users = equitySeriesQuery.data?.users ?? [];
    const map = new Map<string, { date: string; timestamp: string | null; [key: string]: string | number | null }>();
    for (const user of users) {
      const key = `${user.username}#${user.user_id}`;
      for (const point of user.points) {
        const bucketKey = point.timestamp_utc;
        const row =
          map.get(bucketKey) ??
          ({
            date: formatLocalBucketLabel(point.timestamp_utc, displayPeriod, point.timestamp_utc),
            timestamp: point.timestamp_utc,
          } as { date: string; timestamp: string | null; [key: string]: string | number | null });
        row[key] = point.balance;
        map.set(bucketKey, row);
      }
    }
    return Array.from(map.values()).sort((a, b) => {
      if (a.timestamp && b.timestamp) return a.timestamp.localeCompare(b.timestamp);
      return String(a.date).localeCompare(String(b.date));
    });
  }, [equitySeriesQuery.data?.users, displayPeriod]);

  const userLines = useMemo(
    () => (equitySeriesQuery.data?.users ?? []).map((user) => ({ key: `${user.username}#${user.user_id}`, label: user.username })),
    [equitySeriesQuery.data?.users],
  );
  const taskHouseWalletPieData = useMemo(() => buildWalletPieData(taskHouseBalanceQuery.data?.balance_ratio), [taskHouseBalanceQuery.data?.balance_ratio]);
  const gameHouseWalletPieData = useMemo(() => buildWalletPieData(gameHouseBalanceQuery.data?.balance_ratio), [gameHouseBalanceQuery.data?.balance_ratio]);
  const ladderSessions = ladderSessionsQuery.data ?? [];
  const mindGuessStatus: MindGuessStatusResponse | null = mindGuessStatusQuery.data ?? null;
  const activeLadderSession = useMemo<LadderSession | null>(() => {
    if (ladderSessions.length === 0) return null;
    if (activeLadderSessionId !== null) {
      const selected = ladderSessions.find((session) => session.session_id === activeLadderSessionId);
      if (selected) return selected;
    }
    const running = ladderSessions.find((session) => session.state === "active");
    return running ?? ladderSessions[0];
  }, [ladderSessions, activeLadderSessionId]);

  useEffect(() => {
    if (!activeLadderSession) {
      setCoinFace("H");
      setCoinFlipping(false);
      return;
    }
    const latest = activeLadderSession.history.at(-1);
    setCoinFace(latest?.coin === "T" ? "T" : "H");
    if (activeLadderSession.state !== "active") {
      setCoinFlipping(false);
    }
  }, [activeLadderSession]);

  const contract = detailQuery.data?.contract ?? null;
  const turns = detailQuery.data?.turns ?? [];
  const latest = contract?.latest_decision ?? null;
  const pricingDelta = useMemo(() => detectHousePricingDelta(turns), [turns]);
  const remainingRounds = contract ? Math.max(0, contract.negotiation_max_rounds - contract.negotiation_round) : 0;
  const isLastRound = Boolean(contract && contract.status === "negotiating" && remainingRounds <= 1);
  const selfUserId = meQuery.data?.id ?? null;
  const currentDeliveryDraft = selectedContractId === null ? "" : (deliveryDrafts[selectedContractId] ?? "");

  const renderedTurns = useMemo<ChatTurn[]>(() => {
    if (!pendingTurn) return turns;
    const dots = "...".slice(0, thinkingStep + 1);
    const tempUser: TempTurn = {
      id: "pending-user",
      role: "user",
      phase: pendingTurn.phase,
      content: pendingTurn.content,
      created_at: pendingTurn.ts,
      structured: null,
    };
    const tempHouse: TempTurn = {
      id: "pending-house",
      role: "house",
      phase: pendingTurn.phase,
      content: `${pendingTurn.thinkingPrefix}${dots}`,
      created_at: new Date().toISOString(),
      structured: null,
      isThinking: true,
    };
    return [...turns, tempUser, tempHouse];
  }, [turns, pendingTurn, thinkingStep]);

  useEffect(() => {
    if (fxState === "none") return;
    const timer = window.setTimeout(() => setFxState("none"), 1400);
    return () => window.clearTimeout(timer);
  }, [fxState]);

  const boardItems = boardTab === "in_progress" ? boardQuery.data?.in_progress ?? [] : boardQuery.data?.completed ?? [];
  const ladderIsActive = activeLadderSession?.state === "active";
  const ladderStartDisabled =
    ladderIsActive ||
    coinFlipping ||
    startLadderMutation.isPending ||
    stepLadderMutation.isPending ||
    cashoutLadderMutation.isPending;
  const ladderRemainingFlips = Math.max(0, (activeLadderSession?.max_steps ?? 0) - (activeLadderSession?.current_step ?? 0));

  const handleConfirmTask = () => {
    if (!selectedContractId || !contract) {
      setFeedback({ type: "error", text: "当前未选中任务，无法确认。" });
      return;
    }
    if (!contract.ready_to_finalize) {
      setFeedback({ type: "error", text: "当前还不能确认任务：请继续协商，直到庄家给出可确认条款。" });
      return;
    }
    finalizeMutation.mutate(true);
  };

  const jumpToDelivery = (taskId: number) => {
    setSelectedContractId(taskId);
    window.requestAnimationFrame(() => {
      detailCardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  };

  const handleFlipCoin = () => {
    if (!activeLadderSessionId || !activeLadderSession) return;
    if (!ladderIsActive) {
      setArcadeFeedback({ type: "error", text: "当前没有进行中的对局，请先开始新局。" });
      return;
    }
    if (coinFlipping || stepLadderMutation.isPending || cashoutLadderMutation.isPending) return;
    if (ladderRemainingFlips <= 0) {
      setArcadeFeedback({ type: "error", text: "已达到最大翻转次数，请终止本局结算。" });
      return;
    }

    const nextStep = (activeLadderSession.current_step ?? 0) + 1;
    const nextMultiplier = activeLadderSession.multiplier_table[nextStep] ?? 0;
    const nextRaw = Math.floor(activeLadderSession.bet_amount * nextMultiplier * 100) / 100;
    const nextCashout = Math.max(0, nextRaw);
    const gameBotBalance = gameHouseBalanceQuery.data?.current_balance ?? 0;

    if (nextCashout > gameBotBalance + 1e-9) {
      setArcadeFeedback({
        type: "error",
        text: `下次翻转若命中可兑现 ${formatcoin(nextCashout)}，将超过游戏账户余额 ${formatcoin(gameBotBalance)}，请先终止本局或等待补给。`,
      });
      return;
    }

    setArcadeFeedback({ type: "success", text: "硬币翻转中…悬念拉满，请屏住呼吸。" });
    setCoinFlipping(true);
    window.setTimeout(() => {
      stepLadderMutation.mutate(activeLadderSessionId);
    }, 1600);
  };

  const handleSubmitMindGuess = () => {
    submitMindGuessMutation.mutate({
      bet_amount: mindGuessBetAmount,
      choice: mindGuessChoice,
      prediction: mindGuessPrediction,
    });
  };

  return (
    <div className="space-y-5">
      <div className="grid gap-4 xl:grid-cols-[1.7fr_1fr]">
        <Card className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <CardTitle>资金曲线</CardTitle>
            <div className="inline-flex rounded-lg border border-border/60 bg-muted/30 p-1">
              {(
                [
                  { key: "all", label: "ALL" },
                  { key: "1d", label: "1D" },
                  { key: "4h", label: "4H" },
                  { key: "1h", label: "1H" },
                  { key: "10m", label: "10M" },
                ] as const
              ).map((option) => (
                <button
                  key={option.key}
                  type="button"
                  onClick={() => setDisplayPeriod(option.key)}
                  className={`rounded-md px-3 py-1 text-sm transition ${
                    displayPeriod === option.key
                      ? "bg-primary text-primary-foreground"
                      : "text-mutedForeground hover:bg-primary/10 hover:text-primary"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
          <div className="h-[240px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" />
                <YAxis />
                <Tooltip />
                <Legend />
                {userLines.map((line, index) => (
                  <Line key={line.key} type="monotone" dataKey={line.key} name={line.label} stroke={COLOR_SET[index % COLOR_SET.length]} strokeWidth={2} dot={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <div className="grid gap-4">
          <Card className="space-y-1">
            <div className="flex items-center justify-between">
              <CardTitle>任务账户</CardTitle>
              <p className="text-xs text-mutedForeground">
                {formatOptionalcoin(taskHouseBalanceQuery.data?.current_balance)} / {formatOptionalcoin(taskHouseBalanceQuery.data?.wallet_cap)}
              </p>
            </div>
            <div className="h-[120px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Tooltip />
                  <Pie data={taskHouseWalletPieData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={30} outerRadius={46} paddingAngle={2}>
                    <Cell fill="#2fa68e" />
                    <Cell fill="#d8e3e0" />
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs font-semibold text-foreground">充满度：{((taskHouseBalanceQuery.data?.balance_ratio ?? 0) * 100).toFixed(1)}%</p>
          </Card>

          <Card className="space-y-1">
            <div className="flex items-center justify-between">
              <CardTitle>游戏账户</CardTitle>
              <p className="text-xs text-mutedForeground">
                {formatOptionalcoin(gameHouseBalanceQuery.data?.current_balance)} / {formatOptionalcoin(gameHouseBalanceQuery.data?.wallet_cap)}
              </p>
            </div>
            <div className="h-[120px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Tooltip />
                  <Pie data={gameHouseWalletPieData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={30} outerRadius={46} paddingAngle={2}>
                    <Cell fill="#4e79a7" />
                    <Cell fill="#d8e3e0" />
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
            </div>
            <p className="text-xs font-semibold text-foreground">充满度：{((gameHouseBalanceQuery.data?.balance_ratio ?? 0) * 100).toFixed(1)}%</p>
          </Card>
        </div>
      </div>

      <Card className="space-y-3">
        <div>
          <CardTitle>游乐厅</CardTitle>
          <CardDescription>硬币升级规则：开局仅支持 1/2/5 币，最多翻转 5 次；命中可继续，爆掉归零，可随时终止本局结算。</CardDescription>
        </div>

        <div className="grid gap-4 xl:grid-cols-[280px_1fr]">
          <div className="space-y-3 rounded-xl border border-border/70 p-3">
            <p className="text-sm font-semibold">开始新局</p>
            <div className="grid grid-cols-3 gap-2">
              <Button onClick={() => startLadderMutation.mutate(1)} disabled={ladderStartDisabled}>
                1 币
              </Button>
              <Button onClick={() => startLadderMutation.mutate(2)} disabled={ladderStartDisabled}>
                2 币
              </Button>
              <Button onClick={() => startLadderMutation.mutate(5)} disabled={ladderStartDisabled}>
                5 币
              </Button>
            </div>
            <Button
              className="w-full"
              onClick={handleFlipCoin}
              disabled={!ladderIsActive || coinFlipping || stepLadderMutation.isPending || cashoutLadderMutation.isPending}
            >
              {coinFlipping || stepLadderMutation.isPending ? "翻转中..." : "翻转"}
            </Button>
            <Button
              variant="outline"
              className="w-full"
              onClick={() => activeLadderSessionId && cashoutLadderMutation.mutate(activeLadderSessionId)}
              disabled={!activeLadderSessionId || cashoutLadderMutation.isPending || !ladderIsActive}
            >
              {cashoutLadderMutation.isPending ? "终止中..." : "终止本局"}
            </Button>
            <p className="text-xs text-mutedForeground">剩余可翻转次数：{ladderRemainingFlips} / {activeLadderSession?.max_steps ?? 0}</p>
            {arcadeFeedback ? (
              <p className={`text-xs ${arcadeFeedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>{arcadeFeedback.text}</p>
            ) : null}
          </div>

          <div className="relative flex min-h-[220px] items-center justify-center overflow-hidden rounded-xl border border-border/70 bg-gradient-to-br from-slate-100 via-cyan-50 to-slate-200">
            {coinFlipping ? (
              <motion.div
                initial={{ opacity: 0, y: -8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.25 }}
                className="pointer-events-none absolute top-3 z-[55] rounded-full bg-slate-900/85 px-4 py-1 text-sm font-bold text-white shadow-xl"
              >
                命运硬币翻转中...
              </motion.div>
            ) : null}
            <AnimatePresence>
              {fxState !== "none" ? (
                <motion.div
                  key={fxState}
                  initial={{ opacity: 0, scale: 0.5 }}
                  animate={{ opacity: 1, scale: 1.2 }}
                  exit={{ opacity: 0, scale: 1.6 }}
                  transition={{ duration: 0.7 }}
                  className={`pointer-events-none absolute inset-0 z-50 flex items-center justify-center text-5xl font-black ${
                    fxState === "win" ? "bg-emerald-500/25 text-emerald-700" : "bg-rose-500/30 text-rose-700"
                  }`}
                >
                  {fxState === "win" ? "暴击命中!" : "爆掉归零!"}
                </motion.div>
              ) : null}
            </AnimatePresence>

            <motion.div
              animate={{
                rotateY: coinFlipping ? 1440 : 0,
                scale: coinFlipping ? 1.18 : 1,
              }}
              transition={{ duration: 2.2, ease: "easeInOut" }}
              className={`z-20 flex h-36 w-36 items-center justify-center rounded-full border-4 text-4xl font-black shadow-xl ${
                coinFace === "H" ? "border-amber-500 bg-amber-100 text-amber-700" : "border-sky-500 bg-sky-100 text-sky-700"
              }`}
            >
              {coinFace}
            </motion.div>
          </div>
        </div>

        <div className="space-y-3 border-t border-border/60 pt-4">
        <div>
          <CardTitle>猜猜我在想什么</CardTitle>
          <CardDescription>每日仅前 2 位可参与：选自己的 A/B，并预测对方会选哪一项。</CardDescription>
        </div>
        {mindGuessStatusQuery.isLoading || !mindGuessStatus ? (
          <p className="text-sm text-mutedForeground">加载今日题目中...</p>
        ) : (
          <div className="grid gap-4 xl:grid-cols-2">
            <div className="rounded-xl border border-border/70 p-3">
              <p className="text-sm font-semibold text-mutedForeground">上次结算</p>
              {mindGuessStatus.yesterday_section.has_data ? (
                <div className="mt-2 space-y-2">
                  <p className="text-sm font-semibold">
                    {mindGuessStatus.yesterday_section.round_date} · {mindGuessStatus.yesterday_section.question_text}
                  </p>
                  {(() => {
                    const results = mindGuessStatus.yesterday_section.results;
                    const meId = meQuery.data?.id ?? null;
                    const myResult = results.find((item) => item.user_id === meId) ?? results[0] ?? null;
                    const opponentResult = myResult ? (results.find((item) => item.user_id !== myResult.user_id) ?? null) : null;
                    if (!myResult || !opponentResult) {
                      return <p className="text-xs text-mutedForeground">上次结算记录不完整，无法展示双人对照。</p>;
                    }
                    const myChoice = resolveMindGuessOptionLabel(myResult.choice, mindGuessStatus.yesterday_section);
                    const opponentChoice = resolveMindGuessOptionLabel(opponentResult.choice, mindGuessStatus.yesterday_section);
                    const myPrediction = resolveMindGuessOptionLabel(myResult.prediction, mindGuessStatus.yesterday_section);
                    const opponentPrediction = resolveMindGuessOptionLabel(opponentResult.prediction, mindGuessStatus.yesterday_section);
                    const myPredictionHit = myResult.prediction === opponentResult.choice;
                    const opponentPredictionHit = opponentResult.prediction === myResult.choice;
                    const myCounterpartBorderClass = myPredictionHit
                      ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                      : "border-rose-500 bg-rose-50 text-rose-700";
                    const opponentCounterpartBorderClass = opponentPredictionHit
                      ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                      : "border-rose-500 bg-rose-50 text-rose-700";
                    return (
                      <div className="space-y-3">
                        <div className="rounded-lg border border-border/60 bg-muted/10 p-3">
                          <p className="text-sm font-semibold">
                            我认为对方选择“{myPrediction}”
                            <span className={`ml-2 inline-flex rounded-md border px-2 py-0.5 text-xs font-semibold ${myCounterpartBorderClass}`}>
                              对方实际选择“{opponentChoice}”
                            </span>
                          </p>
                          <p className="mt-2 text-sm font-semibold">
                            对方认为我选择“{opponentPrediction}”
                            <span className={`ml-2 inline-flex rounded-md border px-2 py-0.5 text-xs font-semibold ${opponentCounterpartBorderClass}`}>
                              我实际选择“{myChoice}”
                            </span>
                          </p>
                          <div className="mt-3 flex flex-wrap gap-3 text-sm font-semibold">
                            <span className={mindGuessPnlClassName(myResult.result)}>{formatMindGuessSettlementLine("我", myResult.result, myResult.pnl)}</span>
                            <span className={mindGuessPnlClassName(opponentResult.result)}>
                              {formatMindGuessSettlementLine("对方", opponentResult.result, opponentResult.pnl)}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })()}
                </div>
              ) : (
                <p className="mt-2 text-sm text-mutedForeground">暂无已结算数据。</p>
              )}
            </div>

            <div className="rounded-xl border border-border/70 p-3">
              <p className="text-sm font-semibold text-mutedForeground">今日题目</p>
              <p className="mt-2 text-base font-semibold">
                {mindGuessStatus.today_section.round_date} · {mindGuessStatus.today_section.question_text}
              </p>
              <p className="text-xs text-mutedForeground">
                名额 {mindGuessStatus.today_section.slots_filled}/2 · 剩余 {mindGuessStatus.today_section.seats_remaining} · 我的当前赔率{" "}
                {mindGuessStatus.today_section.current_user_odds.toFixed(1)}
              </p>

              <div className="mt-3 grid gap-3 md:grid-cols-2">
                <div>
                  <p className="mb-1 text-xs font-semibold">我选</p>
                  <div className="grid grid-cols-2 gap-2">
                    <Button variant={mindGuessChoice === "A" ? "default" : "outline"} onClick={() => setMindGuessChoice("A")}>
                      A · {mindGuessStatus.today_section.option_a}
                    </Button>
                    <Button variant={mindGuessChoice === "B" ? "default" : "outline"} onClick={() => setMindGuessChoice("B")}>
                      B · {mindGuessStatus.today_section.option_b}
                    </Button>
                  </div>
                </div>
                <div>
                  <p className="mb-1 text-xs font-semibold">我猜对方会选</p>
                  <div className="grid grid-cols-2 gap-2">
                    <Button variant={mindGuessPrediction === "A" ? "default" : "outline"} onClick={() => setMindGuessPrediction("A")}>
                      A · {mindGuessStatus.today_section.option_a}
                    </Button>
                    <Button variant={mindGuessPrediction === "B" ? "default" : "outline"} onClick={() => setMindGuessPrediction("B")}>
                      B · {mindGuessStatus.today_section.option_b}
                    </Button>
                  </div>
                </div>
              </div>

              <div className="mt-3">
                <p className="mb-1 text-xs font-semibold">下注</p>
                <div className="flex flex-wrap gap-2">
                  {mindGuessStatus.available_bet_options.map((option) => (
                    <Button key={option} variant={mindGuessBetAmount === option ? "default" : "outline"} onClick={() => setMindGuessBetAmount(option)}>
                      {formatcoin(option)}
                    </Button>
                  ))}
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button
                  onClick={handleSubmitMindGuess}
                  disabled={!mindGuessStatus.today_section.can_submit || submitMindGuessMutation.isPending}
                >
                  {submitMindGuessMutation.isPending ? "提交中..." : "提交今日竞猜"}
                </Button>
                {mindGuessStatus.today_section.status === "open" && mindGuessStatus.today_section.current_user_joined ? (
                  <span className="text-xs text-emerald-700">你今天已提交，等待次日结算。</span>
                ) : null}
                {mindGuessStatus.today_section.status === "open" && mindGuessStatus.today_section.spectator_mode ? (
                  <span className="text-xs text-mutedForeground">今日名额已满，你当前是围观模式。</span>
                ) : null}
                {mindGuessStatus.today_section.status === "settled" ? (
                  <span className="text-xs text-emerald-700">本局已结算。可刷新后查看最新结果。</span>
                ) : null}
                {mindGuessStatus.today_section.status === "refunded" ? (
                  <span className="text-xs text-amber-700">本局已按规则退款。</span>
                ) : null}
              </div>

              <div className="mt-3 space-y-1 rounded-lg border border-border/60 bg-muted/20 p-2 text-xs">
                <p className="font-semibold">今日参与状态</p>
                {mindGuessStatus.today_section.participants.length === 0 ? (
                  <p className="text-mutedForeground">还没人提交，快来抢首位。</p>
                ) : (
                  mindGuessStatus.today_section.participants.map((item) => (
                    <p key={`${item.user_id}-${item.seat_no}`} className="text-mutedForeground">
                      {item.seat_no}号位 · {item.username}
                      {item.is_current_user && item.choice && item.prediction
                        ? `（你：选 ${item.choice} / 猜 ${item.prediction} / 下注 ${formatcoin(item.bet_amount ?? 0)}）`
                        : "（已提交）"}
                    </p>
                  ))
                )}
              </div>
            </div>
          </div>
        )}
        </div>
      </Card>

      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <div>
          <Card className="space-y-3">
          <CardTitle>创建一个新任务吧！</CardTitle>
          <div>
            <CardDescription>任务描述</CardDescription>
            <Textarea rows={4} value={proposalDescription} onChange={(e) => setProposalDescription(e.target.value)} placeholder="例如：完成一篇论文阅读" />
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <CardDescription>截止小时</CardDescription>
              <Input
                type="number"
                min={1}
                max={336}
                step={1}
                value={proposalDeadlineHours}
                onChange={(e) => setProposalDeadlineHours(e.target.value)}
              />
            </div>
            <div>
              <CardDescription>质押</CardDescription>
              <Input value={proposalStake} onChange={(e) => setProposalStake(e.target.value)} />
            </div>
          </div>
          <Button onClick={() => proposeMutation.mutate()} disabled={proposeMutation.isPending || !proposalDescription.trim()}>
            {proposeMutation.isPending ? "任务账户算价中..." : "让任务账户开价"}
          </Button>

          <div className="max-h-[280px] space-y-2 overflow-auto rounded-xl border border-border/70 p-2">
            {(contractsQuery.data ?? []).map((item) => (
              <button key={item.id} type="button" onClick={() => setSelectedContractId(item.id)} className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${selectedContractId === item.id ? "border-primary bg-primary/10" : "border-border/60"}`}>
                <p className="font-semibold">{item.title}</p>
                <p className="text-xs text-mutedForeground">
                  {formatContractStatus(item.status)} · 第 {item.negotiation_round}/{item.negotiation_max_rounds} 轮
                </p>
              </button>
            ))}
          </div>
          </Card>
        </div>

        <div ref={detailCardRef}>
          <Card className="space-y-3">
          <CardTitle>任务账户对话框</CardTitle>
          {!contract ? (
            <p className="text-sm text-mutedForeground">先选一个合约，或者先创建新任务。</p>
          ) : (
            <>
              {contract.status === "negotiating" ? (
                <div className="grid gap-2 md:grid-cols-3 xl:grid-cols-6">
                  <MetricChip label="状态" value={formatContractStatus(contract.status)} />
                  <MetricChip label="难度" value={latest?.risk_assessment?.difficulty ?? "-"} />
                  <MetricChip label="成功率" value={latest?.risk_assessment ? `${(latest.risk_assessment.success_probability * 100).toFixed(1)}%` : "-"} />
                  <MetricChip
                    label="当前质押"
                    value={formatOptionalcoin(contract.offered_stake)}
                    valueClassName={pricingDelta.stakeChanged ? "text-rose-800 dark:text-rose-400" : undefined}
                  />
                  <MetricChip
                    label="当前赔率"
                    value={formatOptionalcoin(contract.offered_odds)}
                    valueClassName={pricingDelta.oddsChanged ? "text-rose-800 dark:text-rose-400" : undefined}
                  />
                  <MetricChip
                    label="轮次"
                    value={`${contract.negotiation_round}/${contract.negotiation_max_rounds}`}
                    valueClassName={isLastRound ? "text-rose-800 dark:text-rose-400" : undefined}
                  />
                </div>
              ) : (
                <div className="grid gap-2 md:grid-cols-3 xl:grid-cols-6">
                  <MetricChip label="状态" value={formatContractStatus(contract.status)} />
                  <MetricChip label="当前质押" value={formatOptionalcoin(contract.offered_stake)} />
                  <MetricChip label="当前赔率" value={formatOptionalcoin(contract.offered_odds)} />
                  <MetricChip label="剩余时间" value={formatRemainingTime(contract.deadline_at, contract.status)} />
                  <MetricChip label="完成率" value={formatCompletionRatio(contract.completion_ratio)} />
                  <MetricChip label="交付轮次" value={`${contract.submission_round}/${contract.submission_max_rounds}`} />
                </div>
              )}

              <div className="max-h-[340px] space-y-2 overflow-auto rounded-xl border border-border/70 bg-muted/20 p-3">
                {renderedTurns.map((t, idx) => {
                  const isUser = t.role === "user";
                  const isHouse = t.role === "house";
                  return (
                    <div key={`${t.role}-${t.created_at}-${idx}`} className={`flex ${isUser ? "justify-end" : isHouse ? "justify-start" : "justify-center"}`}>
                      <div
                        className={`max-w-[80%] rounded-2xl px-3 py-2 text-sm ${
                          isUser
                            ? "border border-primary/40 bg-primary/10"
                            : isHouse
                              ? "border border-border/70 bg-card"
                              : "border border-border/50 bg-muted text-muted-foreground"
                        }`}
                      >
                        <p className="text-[11px] text-mutedForeground">
                          {formatTurnRole(t.role)} · {formatTurnPhase(t.phase)} · {formatLocalDateTime(t.created_at)}
                        </p>
                        <p className={`mt-1 whitespace-pre-wrap ${"isThinking" in t && t.isThinking ? "animate-pulse" : ""}`}>{t.content}</p>
                      </div>
                    </div>
                  );
                })}
              </div>

              {contract.status === "negotiating" ? (
                <div className="space-y-2 rounded-xl border border-border/70 p-3">
                  <Textarea rows={3} value={negotiateMessage} onChange={(e) => setNegotiateMessage(e.target.value)} placeholder="直接说你的想法，例如：这单更难，赔率加到 1.45 我就签。" />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      onClick={() => {
                        const message = negotiateMessage.trim();
                        if (!message) return;
                        setNegotiateMessage("");
                        negotiateMutation.mutate(message);
                      }}
                      disabled={negotiateMutation.isPending || !negotiateMessage.trim()}
                    >
                      {negotiateMutation.isPending ? "任务账户回盘中..." : "发给Bot"}
                    </Button>
                    <Button variant="outline" onClick={handleConfirmTask} disabled={finalizeMutation.isPending}>
                      {finalizeMutation.isPending ? "处理中..." : "确认任务"}
                    </Button>
                    <Button variant="outline" onClick={() => finalizeMutation.mutate(false)} disabled={finalizeMutation.isPending}>
                      放弃协商
                    </Button>
                  </div>
                  {!contract.ready_to_finalize ? <p className="text-xs text-mutedForeground">当前还未到可确认条款，继续和任务账户协商即可。</p> : null}
                  {feedback ? (
                    <p className={`text-xs ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>{feedback.text}</p>
                  ) : null}
                </div>
              ) : null}

              {contract.status === "active" || contract.status === "needs_clarification" ? (
                <div className="space-y-2 rounded-xl border border-border/70 p-3">
                  {contract.status === "needs_clarification" ? (
                    <p className="text-xs text-mutedForeground">任务账户追问：{contract.clarification_question ?? "请补充关键证据。"}</p>
                  ) : (
                    <p className="text-xs text-mutedForeground">请提交交付说明，任务账户会立即进行核验与结算。</p>
                  )}
                  <Textarea
                    rows={3}
                    value={currentDeliveryDraft}
                    onChange={(e) =>
                      setDeliveryDrafts((prev) => ({
                        ...prev,
                        [selectedContractId as number]: e.target.value,
                      }))
                    }
                    placeholder={contract.status === "needs_clarification" ? "补充最关键的新证据" : "描述你完成任务的证据"}
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      onClick={() => {
                        if (!selectedContractId) return;
                        const text = currentDeliveryDraft.trim();
                        if (!text) return;
                        submitEvidenceMutation.mutate({
                          taskId: selectedContractId,
                          text,
                          mode: contract.status === "needs_clarification" ? "clarify" : "submit",
                        });
                      }}
                      disabled={submitEvidenceMutation.isPending || !currentDeliveryDraft.trim()}
                    >
                      {submitEvidenceMutation.isPending ? "提交中..." : contract.status === "needs_clarification" ? "提交补充证据" : "提交交付"}
                    </Button>
                    <p className="text-xs text-mutedForeground">
                      交付轮次 {contract.submission_round}/{contract.submission_max_rounds}，达到 100% 会立即结算。
                    </p>
                  </div>
                </div>
              ) : null}
            </>
          )}
          </Card>
        </div>
      </div>

      <Card className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <CardTitle>任务板</CardTitle>
          <div className="inline-flex rounded-lg border border-border/60 bg-muted/30 p-1">
            <button
              type="button"
              className={`rounded-md px-3 py-1 text-sm ${boardTab === "in_progress" ? "bg-primary text-primaryForeground" : "text-mutedForeground"}`}
              onClick={() => setBoardTab("in_progress")}
            >
              正在进行
            </button>
            <button
              type="button"
              className={`rounded-md px-3 py-1 text-sm ${boardTab === "completed" ? "bg-primary text-primaryForeground" : "text-mutedForeground"}`}
              onClick={() => setBoardTab("completed")}
            >
              已完成
            </button>
          </div>
        </div>
        <CardDescription>仅展示协商数值轨迹，不展示对话内容。</CardDescription>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {boardItems.length === 0 ? <p className="text-sm text-mutedForeground">暂无任务</p> : null}
          {boardItems.map((item) => {
            const isOwner = selfUserId !== null && item.user_id === selfUserId;
            return (
              <div key={item.task_id} className="rounded-xl border border-border/70 bg-card p-3 shadow-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="line-clamp-1 text-sm font-semibold">{item.title}</p>
                    <p className="text-xs text-mutedForeground">{item.username}</p>
                  </div>
                  <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-mutedForeground">{formatContractStatus(item.status)}</span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
                  <MiniMetric label="质押" value={formatOptionalcoin(item.current_stake)} />
                  <MiniMetric label="赔率" value={formatOptionalcoin(item.current_odds)} />
                  <MiniMetric label="轮次" value={`${item.negotiation_round}/${item.negotiation_max_rounds}`} />
                  <MiniMetric label="完成率" value={formatCompletionRatio(item.completion_ratio)} />
                  <MiniMetric label="交付轮次" value={`${item.submission_round}/${item.submission_max_rounds}`} />
                  <MiniMetric label="剩余时间" value={formatRemainingTime(item.deadline_at, item.status)} />
                </div>

                <div className="mt-2 rounded-md border border-border/60 bg-muted/20 p-2">
                  <p className="mb-1 text-[11px] text-mutedForeground">协商数值轨迹</p>
                  <div className="flex flex-wrap gap-1">
                    {item.timeline.length === 0 ? <span className="text-xs text-mutedForeground">暂无</span> : null}
                    {item.timeline.slice(-6).map((step) => (
                      <span key={`${item.task_id}-${step.round_index}`} className="rounded border border-border/60 bg-card px-1.5 py-0.5 text-[11px]">
                        R{step.round_index} {formatPhaseShort(step.phase)} {formatShortOffer(step.stake, step.odds)} {step.completion_ratio !== null ? `完${(step.completion_ratio * 100).toFixed(0)}%` : ""}
                      </span>
                    ))}
                  </div>
                </div>

                {(item.status === "active" || item.status === "needs_clarification") && isOwner ? (
                  <div className="mt-2">
                    <Button size="sm" onClick={() => jumpToDelivery(item.task_id)}>
                      交付任务
                    </Button>
                  </div>
                ) : null}

                {(item.status === "active" || item.status === "needs_clarification") && !isOwner ? (
                  <p className="mt-2 text-xs text-mutedForeground">仅任务拥有者可交付任务。</p>
                ) : null}
              </div>
            );
          })}
        </div>
      </Card>

      <Card className="space-y-3">
        <CardTitle>coin 燃烧</CardTitle>
        <CardDescription>现实物资发放时执行燃烧，需要二次确认。</CardDescription>
        <Input value={burnAmount} onChange={(e) => setBurnAmount(e.target.value)} placeholder="燃烧数量" />
        <Textarea rows={2} value={burnReason} onChange={(e) => setBurnReason(e.target.value)} placeholder="燃烧原因" />
        <Input value={burnConfirm} onChange={(e) => setBurnConfirm(e.target.value)} placeholder="输入：确认燃烧" />
        <Button variant="outline" onClick={() => burnMutation.mutate()} disabled={burnMutation.isPending || burnConfirm.trim() !== "确认燃烧" || !burnReason.trim()}>
          {burnMutation.isPending ? "燃烧中..." : "执行燃烧"}
        </Button>
        <div className="max-h-[220px] space-y-2 overflow-auto rounded-xl border border-border/70 p-2 text-sm">
          {(burnHistoryQuery.data ?? []).map((item) => (
            <div key={item.id} className="rounded-lg border border-border/60 p-2">
              <p className="font-semibold">-{formatcoin(item.amount)} coin</p>
              <p className="text-mutedForeground">{item.reason}</p>
            </div>
          ))}
        </div>
      </Card>

      {feedback ? <p className={`text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>{feedback.text}</p> : null}
    </div>
  );
}

function MetricChip({ label, value, valueClassName }: { label: string; value: string; valueClassName?: string }) {
  return (
    <div className="rounded-lg border border-border/60 bg-muted/30 px-2 py-1">
      <p className="text-[11px] text-mutedForeground">{label}</p>
      <p className={`text-sm font-semibold ${valueClassName ?? ""}`}>{value}</p>
    </div>
  );
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border/60 bg-muted/20 px-2 py-1">
      <p className="text-[10px] text-mutedForeground">{label}</p>
      <p className="text-xs font-semibold">{value}</p>
    </div>
  );
}

const COLOR_SET = ["#2fa68e", "#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc949"];

function parseNumber(value: string): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return 0;
  return Math.round(parsed * 100) / 100;
}

function formatcoin(value: number): string {
  return Number(value).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function resolveMindGuessOptionLabel(choice: "A" | "B", section: MindGuessStatusResponse["yesterday_section"]): string {
  return choice === "A" ? section.option_a ?? "A" : section.option_b ?? "B";
}

function mindGuessPnlClassName(result: "win" | "lose" | "refund"): string {
  if (result === "win") return "text-emerald-700";
  if (result === "lose") return "text-rose-700";
  return "text-amber-700";
}

function formatMindGuessSettlementLine(roleLabel: string, result: "win" | "lose" | "refund", pnl: number): string {
  const absPnl = formatcoin(Math.abs(pnl));
  if (result === "win") return `${roleLabel}赢了 +${absPnl} coin`;
  if (result === "lose") return `${roleLabel}输了 -${absPnl} coin`;
  return `${roleLabel}已退款 +0.00 coin`;
}

function formatOptionalcoin(value: number | null | undefined): string {
  if (value === null || value === undefined) return "-";
  return formatcoin(value);
}

function formatCompletionRatio(value: number | null | undefined): string {
  if (value === null || value === undefined) return "未交付";
  return `${Math.max(0, Math.min(100, value * 100)).toFixed(0)}%`;
}

function formatContractStatus(status: string): string {
  const map: Record<string, string> = {
    negotiating: "协商中",
    active: "进行中",
    needs_clarification: "待补证据",
    settled: "已完成",
    cancelled: "已撤盘",
  };
  return map[status] ?? status;
}

function formatTurnRole(role: string): string {
  const map: Record<string, string> = {
    user: "你",
    house: "任务账户",
    system: "系统",
  };
  return map[role] ?? role;
}

function formatTurnPhase(phase: string): string {
  const map: Record<string, string> = {
    proposal: "开盘",
    negotiation: "协商",
    verification: "核验",
    settlement: "结算",
  };
  return map[phase] ?? phase;
}

function formatPhaseShort(phase: string): string {
  const map: Record<string, string> = {
    proposal: "开",
    negotiation: "协",
    verification: "核",
    settlement: "结",
  };
  return map[phase] ?? phase;
}

function formatShortOffer(stake: number | null, odds: number | null): string {
  const s = stake === null ? "-" : Number(stake).toFixed(1);
  const o = odds === null ? "-" : Number(odds).toFixed(2);
  return `${s}@${o}`;
}

function formatRemainingTime(deadlineAt: string | null, status: string): string {
  if (!deadlineAt) return "-";
  if (status === "settled" || status === "cancelled") return "已结束";
  const deltaMs = new Date(deadlineAt).getTime() - Date.now();
  if (!Number.isFinite(deltaMs) || deltaMs <= 0) return "已到期";
  const totalMinutes = Math.floor(deltaMs / 60000);
  const days = Math.floor(totalMinutes / (24 * 60));
  const hours = Math.floor((totalMinutes % (24 * 60)) / 60);
  const minutes = totalMinutes % 60;
  if (days > 0) return `${days}天${hours}小时`;
  if (hours > 0) return `${hours}小时${minutes}分`;
  return `${minutes}分`;
}

function buildWalletPieData(ratioRaw: number | null | undefined) {
  const ratio = Math.max(0, Math.min(1, ratioRaw ?? 0));
  return [
    { name: "已使用", value: Number((ratio * 100).toFixed(2)) },
    { name: "剩余容量", value: Number(((1 - ratio) * 100).toFixed(2)) },
  ];
}

function detectHousePricingDelta(turns: Array<{ role: string; structured: Record<string, unknown> | null }>) {
  const houseTurns = turns.filter((turn) => turn.role === "house");
  const latest = houseTurns.at(-1)?.structured;
  const previous = houseTurns.at(-2)?.structured;
  const latestOffer = readOffer(latest);
  const previousOffer = readOffer(previous);
  return {
    stakeChanged: hasDelta(latestOffer.stake, previousOffer.stake),
    oddsChanged: hasDelta(latestOffer.odds, previousOffer.odds),
  };
}

function readOffer(payload: Record<string, unknown> | null | undefined) {
  if (!payload || typeof payload !== "object") return { stake: null as number | null, odds: null as number | null };
  const offerRaw = payload.offer;
  if (!offerRaw || typeof offerRaw !== "object") return { stake: null as number | null, odds: null as number | null };
  const offer = offerRaw as Record<string, unknown>;
  return {
    stake: toNumberOrNull(offer.stake),
    odds: toNumberOrNull(offer.odds),
  };
}

function toNumberOrNull(value: unknown): number | null {
  if (value === null || value === undefined) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function hasDelta(current: number | null, previous: number | null): boolean {
  if (current === null || previous === null) return false;
  return Math.abs(current - previous) > 0.0001;
}

async function invalidateExplore(queryClient: ReturnType<typeof useQueryClient>) {
  await queryClient.invalidateQueries({ queryKey: ["explore"] });
  await queryClient.invalidateQueries({ queryKey: ["mailbox", "wallet", "topbar"] });
}

function upsertLadderSessionList(list: LadderSession[], session: LadderSession): LadderSession[] {
  const next = list.filter((item) => item.session_id !== session.session_id);
  next.unshift(session);
  return next.sort((a, b) => b.session_id - a.session_id).slice(0, 30);
}

function parseAxiosError(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const data = error.response?.data as unknown;

    if (typeof data === "string" && data.trim()) {
      const compact = data.replace(/\s+/g, " ").trim();
      return status ? `${compact}（HTTP ${status}）` : compact;
    }

    if (data && typeof data === "object") {
      const record = data as Record<string, unknown>;
      if (typeof record.detail === "string" && record.detail.trim()) {
        return status ? `${record.detail.trim()}（HTTP ${status}）` : record.detail.trim();
      }
      if (Array.isArray(record.detail) && record.detail.length > 0) {
        const first = record.detail[0];
        if (first && typeof first === "object" && "msg" in (first as Record<string, unknown>)) {
          const msg = String((first as Record<string, unknown>).msg ?? "").trim();
          if (msg) return status ? `${msg}（HTTP ${status}）` : msg;
        }
      }
      if (typeof record.message === "string" && record.message.trim()) {
        return status ? `${record.message.trim()}（HTTP ${status}）` : record.message.trim();
      }
      if (typeof record.error === "string" && record.error.trim()) {
        return status ? `${record.error.trim()}（HTTP ${status}）` : record.error.trim();
      }
    }

    if (typeof error.message === "string" && error.message.trim()) {
      return status ? `${error.message.trim()}（HTTP ${status}）` : error.message.trim();
    }
    return status ? `${fallback}（HTTP ${status}）` : fallback;
  }
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}


