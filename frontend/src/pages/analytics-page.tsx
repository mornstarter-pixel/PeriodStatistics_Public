import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Download } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { askAssistant, clearAssistantHistory, exportCsv, fetchAssistantHistory, fetchAssistantSuggestions } from "@/lib/api";
import type { AssistantChartSpec, AssistantContentMode, AssistantMessage, AssistantTone } from "@/types/api";
import { daysAgo, toISODate } from "@/lib/date";
import { formatLocalDateTime } from "@/lib/datetime";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export function AnalyticsPage() {
  const queryClient = useQueryClient();
  const [fromDate, setFromDate] = useState(daysAgo(179));
  const [toDate, setToDate] = useState(toISODate(new Date()));
  const [tone, setTone] = useState<AssistantTone>("neutral");
  const [contentMode, setContentMode] = useState<AssistantContentMode>("balanced");
  const [suggestionNonce, setSuggestionNonce] = useState(0);
  const [question, setQuestion] = useState("");
  const [pendingUserQuestion, setPendingUserQuestion] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const historyQuery = useQuery({
    queryKey: ["analytics", "assistant", "history"],
    queryFn: () => fetchAssistantHistory(80),
  });

  const suggestionsQuery = useQuery({
    queryKey: ["analytics", "assistant", "suggestions", fromDate, toDate, contentMode, suggestionNonce],
    queryFn: () => fetchAssistantSuggestions(fromDate, toDate, contentMode, suggestionNonce),
  });

  const askMutation = useMutation({
    mutationFn: (text: string) => askAssistant(text, fromDate, toDate, tone, contentMode),
    onMutate: (text) => {
      setFeedback(null);
      setPendingUserQuestion(text);
      setQuestion("");
    },
    onSuccess: (data) => {
      // Clear optimistic pending message immediately to avoid duplicate flash
      // when server history already contains the just-sent question.
      setPendingUserQuestion(null);
      setFeedback({ type: "success", text: `已生成分析结果（上下文 ${data.used_context_messages} 条）` });
      void queryClient.invalidateQueries({ queryKey: ["analytics", "assistant", "history"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics", "assistant", "suggestions"] });
    },
    onError: (error: unknown) => {
      setPendingUserQuestion(null);
      setFeedback({ type: "error", text: parseAxiosError(error, "分析请求失败") });
    },
  });

  const clearMutation = useMutation({
    mutationFn: clearAssistantHistory,
    onSuccess: async (data) => {
      setFeedback({ type: "success", text: `已清空上下文（删除 ${data.deleted} 条）` });
      await queryClient.invalidateQueries({ queryKey: ["analytics", "assistant", "history"] });
    },
    onError: (error: unknown) => {
      setFeedback({ type: "error", text: parseAxiosError(error, "清空上下文失败") });
    },
  });

  const exportMutation = useMutation({
    mutationFn: exportCsv,
    onSuccess: (csvText) => {
      const blob = new Blob([`\uFEFF${csvText}`], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `period_statistics_${toISODate(new Date())}.csv`;
      link.click();
      URL.revokeObjectURL(url);
      setFeedback({ type: "success", text: "数据已开始导出下载。" });
    },
    onError: (error: unknown) => {
      setFeedback({ type: "error", text: parseAxiosError(error, "导出失败，请稍后重试") });
    },
  });

  const messages = historyQuery.data?.messages ?? [];
  const renderedMessages = useMemo(() => {
    if (!pendingUserQuestion) return messages;
    const pending: AssistantMessage = {
      id: -1,
      role: "user",
      content: pendingUserQuestion,
      chart_specs: [],
      suggested_questions: [],
      created_at: new Date().toISOString(),
    };
    return [...messages, pending];
  }, [messages, pendingUserQuestion]);
  const latestAssistant = useMemo(() => {
    for (let idx = messages.length - 1; idx >= 0; idx -= 1) {
      if (messages[idx].role === "assistant") return messages[idx];
    }
    return null;
  }, [messages]);

  const allSuggestions = useMemo(() => {
    const candidates = suggestionsQuery.data?.suggestions ?? [];
    const dedup = new Set<string>();
    const list: string[] = [];
    for (const item of candidates) {
      const normalized = item.trim();
      if (!normalized || dedup.has(normalized) || !containsChinese(normalized)) continue;
      dedup.add(normalized);
      list.push(normalized);
      if (list.length >= 6) break;
    }
    return list;
  }, [suggestionsQuery.data?.suggestions]);

  const chartSpecs = useMemo<AssistantChartSpec[]>(() => {
    if (latestAssistant?.chart_specs?.length) return latestAssistant.chart_specs;
    return [];
  }, [latestAssistant]);

  const handleSend = () => {
    const text = question.trim();
    if (!text || askMutation.isPending) return;
    askMutation.mutate(text);
  };

  return (
    <div className="mx-auto w-full max-w-[1680px] space-y-5">
      <Card className="grid items-end gap-3 md:grid-cols-[1fr_1fr_auto]">
        <div>
          <CardDescription>分析起始日期</CardDescription>
          <Input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        </div>
        <div>
          <CardDescription>分析结束日期</CardDescription>
          <Input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        </div>
        <Button variant="outline" className="h-10" onClick={() => exportMutation.mutate()} disabled={exportMutation.isPending}>
          <Download size={16} />
          {exportMutation.isPending ? "导出中..." : "导出 CSV"}
        </Button>
      </Card>

      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]"
      >
        <Card className="flex min-w-0 h-[740px] flex-col overflow-hidden">
          <CardTitle>自然语言分析助手</CardTitle>
          <CardDescription>直接提问即可，系统会结合历史日志和上下文回答。</CardDescription>

          <div className="mt-3 rounded-xl border border-border/70 bg-muted/10 p-2">
            {allSuggestions.length === 0 ? (
              <p className="text-sm text-mutedForeground">暂无建议问题，可先输入一个问题开始。</p>
            ) : (
              <div className="grid grid-cols-3 gap-2">
                {allSuggestions.map((item) => (
                  <button
                    key={item}
                    type="button"
                    title={item}
                    className="min-w-0 truncate whitespace-nowrap rounded-full border border-border/70 bg-card px-3 py-1.5 text-left text-sm transition hover:border-primary hover:bg-primary/10"
                    onClick={() => setQuestion(item)}
                  >
                    {item}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="mt-3 flex-1 space-y-3 overflow-y-auto rounded-xl border border-border/70 bg-muted/15 p-3">
            {renderedMessages.length === 0 ? (
              <p className="text-sm text-mutedForeground">暂无对话。你可以问：“我的数据里最值得优先优化的因素是什么？”</p>
            ) : (
              renderedMessages.map((item, index) => <MessageBubble key={`${item.id}-${index}`} message={item} />)
            )}
            {askMutation.isPending ? <TypingBubble /> : null}
          </div>

          <div className="mt-3 border-t border-border pt-3">
            <div className="mb-2 grid grid-cols-2 gap-3">
              <ModeSelector
                title="语气"
                value={tone}
                options={[
                  { value: "gentle", label: "温和" },
                  { value: "neutral", label: "中性" },
                  { value: "serious", label: "严肃" },
                ]}
                onChange={(value) => setTone(value as AssistantTone)}
              />
              <ModeSelector
                title="内容"
                value={contentMode}
                options={[
                  { value: "popular_science", label: "科普为主" },
                  { value: "balanced", label: "平衡模式" },
                  { value: "data_focused", label: "数据为主" },
                ]}
                onChange={(value) => setContentMode(value as AssistantContentMode)}
              />
            </div>

            <Textarea
              rows={4}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="输入问题，例如：我的数据里有哪些稳定规律？"
            />

            <div className="mt-2 flex flex-col gap-2 xl:flex-row xl:items-center xl:justify-between">
              <p className="text-xs text-mutedForeground">已启用上下文管理：会结合你的历史对话连续分析。</p>
              <div className="flex flex-wrap items-center justify-end gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setSuggestionNonce((prev) => prev + 1)}
                  disabled={suggestionsQuery.isFetching}
                >
                  {suggestionsQuery.isFetching ? "刷新中..." : "刷新建议"}
                </Button>
                <Button size="sm" variant="outline" onClick={() => clearMutation.mutate()} disabled={clearMutation.isPending}>
                  {clearMutation.isPending ? "清空中..." : "清空上下文"}
                </Button>
                <Button onClick={handleSend} disabled={askMutation.isPending || !question.trim()}>
                  {askMutation.isPending ? "分析中..." : "发送提问"}
                </Button>
              </div>
            </div>

            {feedback ? (
              <p className={`mt-2 text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>{feedback.text}</p>
            ) : null}
          </div>
        </Card>

        <Card className="min-w-0 h-[740px] overflow-auto">
          <CardTitle>LLM 图表输出</CardTitle>
          <CardDescription>以下图表由 LLM 结构化数据渲染；若返回结构不可用会自动兜底。</CardDescription>
          <div className="mt-4 space-y-4">
            {chartSpecs.length === 0 ? (
              <p className="text-sm text-mutedForeground">当前回答未返回图表。可尝试问“请画图说明主要变量关系”。</p>
            ) : (
              chartSpecs.map((spec) => <LLMChartCard key={spec.chart_id} spec={spec} />)
            )}
          </div>
        </Card>
      </motion.div>
    </div>
  );
}

function ModeSelector({
  title,
  value,
  options,
  onChange,
}: {
  title: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <p className="mb-1 text-xs text-mutedForeground">{title}</p>
      <div className="flex gap-2">
        {options.map((item) => (
          <button
            key={item.value}
            type="button"
            className={`rounded-lg border px-2 py-1 text-xs ${
              value === item.value ? "border-primary bg-primary/10 text-primary" : "border-border/70 bg-card text-foreground"
            }`}
            onClick={() => onChange(item.value)}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}

function MessageBubble({ message }: { message: AssistantMessage }) {
  const mine = message.role === "user";
  return (
    <div className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[88%] rounded-2xl border px-3 py-2 ${
          mine ? "border-primary/40 bg-primary/10 text-foreground" : "border-border bg-card text-foreground"
        }`}
      >
        <p className="whitespace-pre-wrap text-sm leading-relaxed">{message.content}</p>
        <p className="mt-1 text-xs text-mutedForeground">{formatLocalDateTime(message.created_at)}</p>
      </div>
    </div>
  );
}

function TypingBubble() {
  const [dots, setDots] = useState(".");
  useEffect(() => {
    const timer = window.setInterval(() => {
      setDots((prev) => (prev.length >= 3 ? "." : `${prev}.`));
    }, 420);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div className="flex justify-start">
      <div className="max-w-[88%] rounded-2xl border border-border bg-card px-3 py-2 text-sm text-mutedForeground">
        正在分析{dots}
      </div>
    </div>
  );
}

function LLMChartCard({ spec }: { spec: AssistantChartSpec }) {
  const normalized = useMemo(() => normalizeChartSpecForRender(spec), [spec]);
  const usableData = normalized.data;
  const pieData = useMemo(
    () =>
      usableData
        .map((row) => ({
          name: String(row[normalized.x_key] ?? ""),
          value: toNumber(row[normalized.y_key]),
        }))
        .filter((row) => row.name && row.value !== null) as { name: string; value: number }[],
    [usableData, normalized.x_key, normalized.y_key],
  );
  const numericScatterData = useMemo(
    () =>
      usableData
        .map((row) => ({
          x: toNumber(row[normalized.x_key]),
          y: toNumber(row[normalized.y_key]),
        }))
        .filter((row) => row.x !== null && row.y !== null) as { x: number; y: number }[],
    [usableData, normalized.x_key, normalized.y_key],
  );

  const hasData =
    normalized.chart_type === "scatter"
      ? numericScatterData.length >= 2
      : normalized.chart_type === "pie"
        ? pieData.length >= 2
        : usableData.length >= 2;
  const pieColors = ["#2fa68e", "#f97316", "#0ea5e9", "#f43f5e", "#8b5cf6", "#f59e0b", "#14b8a6", "#64748b"];

  return (
    <div className="rounded-xl border border-border/70 p-3">
      <p className="text-sm font-semibold">{normalized.title}</p>
      {normalized.description ? <p className="text-xs text-mutedForeground">{normalized.description}</p> : null}
      <div className="mt-3 h-[250px]">
        {!hasData ? (
          <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-border/60 text-sm text-mutedForeground">
            图表数据不足，未渲染
          </div>
        ) : null}

        {hasData && normalized.chart_type === "line" ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={usableData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey={normalized.x_key} name={normalized.x_label ?? normalized.x_key} />
              <YAxis name={normalized.y_label ?? normalized.y_key} />
              <Tooltip />
              <Line type="monotone" dataKey={normalized.y_key} stroke="#2fa68e" strokeWidth={2.2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : null}

        {hasData && normalized.chart_type === "bar" ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={usableData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey={normalized.x_key} name={normalized.x_label ?? normalized.x_key} />
              <YAxis name={normalized.y_label ?? normalized.y_key} />
              <Tooltip />
              <Bar dataKey={normalized.y_key} fill="#f97316" />
            </BarChart>
          </ResponsiveContainer>
        ) : null}

        {hasData && normalized.chart_type === "scatter" ? (
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart>
              <CartesianGrid />
              <XAxis type="number" dataKey="x" name={normalized.x_label ?? normalized.x_key} />
              <YAxis type="number" dataKey="y" name={normalized.y_label ?? normalized.y_key} />
              <Tooltip />
              <Scatter data={numericScatterData} fill="#2fa68e" />
            </ScatterChart>
          </ResponsiveContainer>
        ) : null}

        {hasData && normalized.chart_type === "pie" ? (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Tooltip />
              <Pie
                data={pieData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                outerRadius={86}
                label
              >
                {pieData.map((entry, idx) => (
                  <Cell key={`${entry.name}-${idx}`} fill={pieColors[idx % pieColors.length]} />
                ))}
              </Pie>
            </PieChart>
          </ResponsiveContainer>
        ) : null}
      </div>
    </div>
  );
}

function normalizeChartSpecForRender(spec: AssistantChartSpec): AssistantChartSpec {
  const data = Array.isArray(spec.data) ? spec.data : [];
  const first = data.find((row) => row && typeof row === "object");
  let xKey = spec.x_key || "x";
  let yKey = spec.y_key || "y";
  if (first && typeof first === "object") {
    const record = first as Record<string, unknown>;
    if (!(xKey in record) && "x" in record) xKey = "x";
    if (!(yKey in record) && "y" in record) yKey = "y";
    if (!(xKey in record) || !(yKey in record)) {
      const keys = Object.keys(record);
      if (keys.length >= 2) {
        xKey = keys[0];
        yKey = keys[1];
      }
    }
  }
  const chartType = ["line", "bar", "scatter", "pie"].includes(spec.chart_type) ? spec.chart_type : "line";
  return { ...spec, x_key: xKey, y_key: yKey, chart_type: chartType, data };
}

function toNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function containsChinese(text: string): boolean {
  return /[\u4e00-\u9fff]/.test(text);
}

function parseAxiosError(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) return error.response?.data?.detail ?? fallback;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}
