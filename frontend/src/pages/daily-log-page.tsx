import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { AlertTriangle, CalendarDays, CheckCircle2, CircleDot, Flag } from "lucide-react";
import {
  fetchDailyByDate,
  fetchDailyRange,
  fetchPhaseClock,
  upsertDaily,
} from "@/lib/api";
import { daysAgo, toISODate } from "@/lib/date";
import type { DailyRecord } from "@/types/api";
import { PhaseClockPanel } from "@/components/phase/phase-clock-panel";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const dailySchema = z.object({
  pain_score: z.number().min(0).max(10).optional(),
  symptoms: z.string().max(255).optional(),
  medication: z.string().max(255).optional(),
  mood_score: z.number().min(1).max(5).optional(),
  stress_score: z.number().min(1).max(5).optional(),
  energy_score: z.number().min(1).max(5).optional(),
  sleep_hours: z.number().min(0).max(24).optional(),
  sleep_quality: z.number().min(1).max(5).optional(),
  exercise_minutes: z.number().min(0).max(600).optional(),
  exercise_intensity: z.number().min(1).max(5).optional(),
  caffeine: z.number().min(0).max(1000).optional(),
  high_fat: z.boolean().optional(),
  high_sugar: z.boolean().optional(),
  diet_items: z.string().max(500).optional(),
  alcohol: z.number().min(0).max(50).optional(),
  nsaid_mg: z.number().min(0).max(4000).optional(),
  bloating: z.number().min(0).max(3).optional(),
  lower_back_pain: z.number().min(0).max(3).optional(),
  bowel_change: z.number().min(-1).max(1).optional(),
  notes: z.string().max(1000).optional(),
});

type DailyFormValues = z.infer<typeof dailySchema>;

function toFormValues(record: DailyRecord | null): DailyFormValues {
  if (!record) {
    return {
      mood_score: 3,
      stress_score: 3,
      energy_score: 3,
      sleep_quality: 3,
      exercise_intensity: 3,
      bloating: 0,
      lower_back_pain: 0,
      bowel_change: 0,
      pain_score: 0,
      sleep_hours: 7,
      exercise_minutes: 30,
      caffeine: 1,
      alcohol: 0,
    };
  }

  return {
    pain_score: record.pain_score ?? 0,
    symptoms: record.symptoms ?? "",
    medication: record.medication ?? "",
    mood_score: record.mood_score ?? 3,
    stress_score: record.stress_score ?? 3,
    energy_score: record.energy_score ?? 3,
    sleep_hours: record.sleep_hours ?? 7,
    sleep_quality: record.sleep_quality ?? 3,
    exercise_minutes: record.exercise_minutes ?? 30,
    exercise_intensity: record.exercise_intensity ?? 3,
    caffeine: record.caffeine ?? 1,
    high_fat: record.high_fat ?? false,
    high_sugar: record.high_sugar ?? false,
    diet_items: record.diet_items ?? "",
    alcohol: record.alcohol ?? 0,
    nsaid_mg: record.nsaid_mg ?? 0,
    bloating: record.bloating ?? 0,
    lower_back_pain: record.lower_back_pain ?? 0,
    bowel_change: record.bowel_change ?? 0,
    notes: record.notes ?? "",
  };
}

export function DailyLogPage() {
  const queryClient = useQueryClient();
  const todayIso = toISODate(new Date());
  const [selectedDate, setSelectedDate] = useState(todayIso);
  const [saveFeedback, setSaveFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [periodModeOverride, setPeriodModeOverride] = useState<boolean | null>(null);
  const [lastSavedDate, setLastSavedDate] = useState<string | null>(null);

  const dailyQuery = useQuery({
    queryKey: ["daily", selectedDate],
    queryFn: () => fetchDailyByDate(selectedDate),
  });

  const clockQuery = useQuery({
    queryKey: ["phase-clock", "daily-module", selectedDate],
    queryFn: () => fetchPhaseClock(undefined, selectedDate),
  });

  const keywordFromDate = shiftIsoDate(selectedDate, -240);
  const importFromDate = shiftIsoDate(selectedDate, -3650);
  const historyQuery = useQuery({
    queryKey: ["daily", "history", "keywords", selectedDate],
    queryFn: () => fetchDailyRange(keywordFromDate, selectedDate),
  });
  const previousLogQuery = useQuery({
    queryKey: ["daily", "history", "all-for-import", selectedDate],
    queryFn: () => fetchDailyRange(importFromDate, selectedDate),
  });

  const previousRecordsBeforeDate = useMemo(() => {
    const rows = previousLogQuery.data ?? [];
    return rows
      .filter((row) => row.date < selectedDate)
      .sort((a, b) => b.date.localeCompare(a.date));
  }, [previousLogQuery.data, selectedDate]);

  const form = useForm<DailyFormValues>({
    resolver: zodResolver(dailySchema),
    defaultValues: {},
  });

  const saveMutation = useMutation({
    mutationFn: (payload: DailyFormValues & { period_observed: boolean }) => upsertDaily(selectedDate, payload),
    onSuccess: async (savedRow) => {
      queryClient.setQueryData(["daily", selectedDate], savedRow);
      setPeriodModeOverride(savedRow.period_observed ?? null);
      setLastSavedDate(savedRow.date.toString());
      setSaveFeedback({
        type: "success",
        text: `保存成功：${savedRow.date} 已写入为${savedRow.period_observed ? "经期中" : "非经期"}。`,
      });
      await queryClient.invalidateQueries({ queryKey: ["daily"] });
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
      await queryClient.invalidateQueries({ queryKey: ["trends"] });
      await queryClient.invalidateQueries({ queryKey: ["cycles"] });
    },
    onError: (error: unknown) => {
      setSaveFeedback({ type: "error", text: parseAxiosError(error, "保存失败，请稍后重试。") });
    },
  });

  useEffect(() => {
    setPeriodModeOverride(null);
    setSaveFeedback(null);
  }, [selectedDate]);

  useEffect(() => {
    setPeriodModeOverride(null);

    form.reset(toFormValues(dailyQuery.data ?? null));
  }, [dailyQuery.data, form, selectedDate]);

  useEffect(() => {
    if (dailyQuery.data) setLastSavedDate(selectedDate);
  }, [dailyQuery.data, selectedDate]);

  useEffect(() => {
    if (!saveFeedback || saveFeedback.type !== "success") return;
    const timer = window.setTimeout(() => setSaveFeedback(null), 3200);
    return () => window.clearTimeout(timer);
  }, [saveFeedback]);

  const predictedIsPeriodByClock = isClockPredictingPeriod(clockQuery.data);
  const inferredByGapRule = inferPeriodByGapRule(
    selectedDate,
    historyQuery.data ?? [],
    predictedIsPeriodByClock,
  );
  const inferredIsPeriod =
    dailyQuery.data?.period_observed ??
    inferredByGapRule ??
    false;
  const isPeriodMode = periodModeOverride ?? Boolean(inferredIsPeriod);
  const previousRecord = useMemo(() => {
    return (
      previousRecordsBeforeDate.find((row) => row.period_observed === isPeriodMode) ?? null
    );
  }, [isPeriodMode, previousRecordsBeforeDate]);
  const shouldShowUpcomingOverride = Boolean(predictedIsPeriodByClock && !isPeriodMode);
  const clockDisplayOverride = shouldShowUpcomingOverride
    ? {
        phaseName: "\u5373\u5c06\u6708\u7ecf\u671f",
        cycleDay: null,
        forcePointerTop: true,
        notice:
          "\u9884\u6d4b\u4eca\u65e5\u53ef\u80fd\u8fdb\u5165\u7ecf\u671f\uff0c\u8bf7\u7559\u610f\u4f11\u606f\u3002\u82e5\u5df2\u5f00\u59cb\uff0c\u8bf7\u70b9\u51fb\u201c\u5f00\u59cb\u7ecf\u671f\u201d\u5e76\u4fdd\u5b58\u3002",
      }
    : undefined;
  const hasSavedRecord = Boolean(dailyQuery.data) || lastSavedDate === selectedDate;
  const canStartPeriod = !isPeriodMode;
  const canEndPeriod = isPeriodMode;
  const saveButtonText = saveMutation.isPending
    ? "保存中..."
    : hasSavedRecord
      ? "已保存（点击覆写）"
      : "保存当天记录";

  const containerClass = isPeriodMode
    ? "bg-gradient-to-br from-rose-50 via-orange-50 to-amber-50 dark:from-rose-950/40 dark:to-orange-900/30"
    : "bg-gradient-to-br from-cyan-50 via-teal-50 to-sky-50 dark:from-cyan-950/30 dark:to-sky-900/30";

  const symptomsInput = form.watch("symptoms") ?? "";
  const dietItemsInput = form.watch("diet_items") ?? "";

  const symptomRecommendations = useMemo(
    () => buildRecommendations(historyQuery.data ?? [], "symptoms", symptomsInput),
    [historyQuery.data, symptomsInput],
  );
  const dietRecommendations = useMemo(
    () => buildRecommendations(historyQuery.data ?? [], "diet_items", dietItemsInput),
    [historyQuery.data, dietItemsInput],
  );

  return (
    <div className={`space-y-5 rounded-2xl p-4 ${containerClass}`}>
      <Card className="border-0 bg-card/95">
        <div className="space-y-2">
          <CardTitle>每日记录（主模块）</CardTitle>
          <CardDescription>
            {isPeriodMode ? "当前为经期模式：已显示疼痛与症状模块" : "当前为非经期模式：已隐藏疼痛与症状模块"}
          </CardDescription>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-full border border-border bg-muted px-3 py-1">
            记录日期：{selectedDate}
          </span>
          <span
            className={`rounded-full px-3 py-1 ${
              isPeriodMode
                ? "bg-rose-100 text-rose-700 dark:bg-rose-950/50 dark:text-rose-200"
                : "bg-cyan-100 text-cyan-800 dark:bg-cyan-950/50 dark:text-cyan-200"
            }`}
          >
            {isPeriodMode ? "经期中" : "经期外"}
          </span>
          <span
            className={`rounded-full px-3 py-1 ${
              hasSavedRecord
                ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-200"
                : "bg-slate-100 text-slate-700 dark:bg-slate-900/50 dark:text-slate-300"
            }`}
          >
            {hasSavedRecord ? "该日期已保存" : "该日期尚未保存"}
          </span>
        </div>
      </Card>

      <div className="grid grid-cols-[3fr_2fr] items-start gap-5">
        <PhaseClockPanel
          compact
          title="例假时钟（已联动每日记录）"
          selectedDate={selectedDate}
          displayOverride={clockDisplayOverride}
        />

        <Card className="border-2 border-sky-200 bg-card/95 dark:border-sky-700">
          <CardTitle className="text-xl">操作面板</CardTitle>
          <CardDescription>日期、保存、经期开始/结束操作</CardDescription>

          <div className="mt-4 space-y-3">
            <div>
              <Label className="mb-1 inline-flex items-center gap-2">
                <CalendarDays className="h-4 w-4" />
                日期
              </Label>
              <Input type="date" value={selectedDate} onChange={(e) => setSelectedDate(e.target.value)} />
            </div>

            <div className="flex justify-end">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={previousLogQuery.isLoading || !previousRecord}
                onClick={() => {
                  if (!previousRecord) {
                    setSaveFeedback({
                      type: "error",
                      text: isPeriodMode
                        ? "未找到更早的经期日志，无法导入。"
                        : "未找到更早的非经期日志，无法导入。",
                    });
                    return;
                  }
                  form.reset(toFormValues(previousRecord));
                  setSaveFeedback({
                    type: "success",
                    text: `已导入 ${previousRecord.date} 的${isPeriodMode ? "经期" : "非经期"}日志内容，请检查后再点击保存。`,
                  });
                }}
              >
                从上次日志导入
              </Button>
            </div>

            <Button
              type="submit"
              form="daily-log-form"
              disabled={saveMutation.isPending}
              className={`h-12 w-full text-base font-bold ${
                hasSavedRecord ? "bg-emerald-600 text-white hover:bg-emerald-600/90" : ""
              }`}
            >
              {saveButtonText}
            </Button>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <Button
                  type="button"
                  size="lg"
                  variant={canStartPeriod ? "default" : "outline"}
                  className={`h-12 w-full text-base ${
                    canStartPeriod ? "" : "border-slate-300 bg-slate-100 text-slate-500 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-400"
                  }`}
                  disabled={!canStartPeriod}
                  onClick={() => {
                    setPeriodModeOverride(true);
                    setSaveFeedback({ type: "success", text: "已设为经期中，点击“保存”后更新时钟。" });
                  }}
                >
                  <Flag className="mr-1 h-4 w-4" />
                  开始经期
                </Button>
              </div>
              <div>
                <Button
                  type="button"
                  size="lg"
                  variant={canEndPeriod ? "default" : "outline"}
                  className={`h-12 w-full text-base ${
                    canEndPeriod
                      ? "bg-primary text-primaryForeground"
                      : "border-slate-300 bg-slate-100 text-slate-500 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-400"
                  }`}
                  disabled={!canEndPeriod}
                  onClick={() => {
                    setPeriodModeOverride(false);
                    setSaveFeedback({ type: "success", text: "已设为非经期，点击“保存”后更新时钟。" });
                  }}
                >
                  <CircleDot className="mr-1 h-4 w-4" />
                  结束经期
                </Button>
              </div>
            </div>

            <p className="rounded-xl border border-border bg-muted/30 px-3 py-2 text-xs text-mutedForeground">
              “开始/结束经期”仅设置当天状态；真正写入并更新时钟需要点击“保存”。
            </p>
          </div>

          {saveFeedback ? (
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              className={`mt-4 rounded-xl border px-3 py-2 text-sm ${
                saveFeedback.type === "success"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-700 dark:bg-emerald-950/30 dark:text-emerald-200"
                  : "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-700 dark:bg-rose-950/30 dark:text-rose-200"
              }`}
            >
              <p className="flex items-start gap-2">
                {saveFeedback.type === "success" ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                ) : (
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                )}
                <span>{saveFeedback.text}</span>
              </p>
            </motion.div>
          ) : null}
        </Card>
      </div>

      <form
        id="daily-log-form"
        onSubmit={form.handleSubmit(
          (values) => {
            setSaveFeedback(null);
            saveMutation.mutate({
              ...values,
              period_observed: isPeriodMode,
            });
          },
          (errors) => {
            const first = Object.keys(errors)[0];
            setSaveFeedback({
              type: "error",
              text: first ? `保存失败：字段 ${first} 不符合输入范围。` : "保存失败：请检查输入。",
            });
          },
        )}
        className="space-y-5"
      >
        {isPeriodMode ? (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
            <Card className="space-y-4 border-rose-200 dark:border-rose-700">
              <CardTitle>疼痛与症状（仅经期显示）</CardTitle>
              <SliderField
                label="疼痛评分"
                min={0}
                max={10}
                step={1}
                value={form.watch("pain_score") ?? 0}
                onChange={(v) => form.setValue("pain_score", v)}
                hint={painHint(form.watch("pain_score") ?? 0)}
              />
              <SliderField
                label="腹胀"
                min={0}
                max={3}
                step={1}
                value={form.watch("bloating") ?? 0}
                onChange={(v) => form.setValue("bloating", v)}
                hint={simpleLevelHint(form.watch("bloating") ?? 0)}
              />
              <SliderField
                label="腰痛"
                min={0}
                max={3}
                step={1}
                value={form.watch("lower_back_pain") ?? 0}
                onChange={(v) => form.setValue("lower_back_pain", v)}
                hint={simpleLevelHint(form.watch("lower_back_pain") ?? 0)}
              />
              <SliderField
                label="排便变化"
                min={-1}
                max={1}
                step={1}
                value={form.watch("bowel_change") ?? 0}
                onChange={(v) => form.setValue("bowel_change", v)}
                hint={bowelHint(form.watch("bowel_change") ?? 0)}
              />
              <div>
                <Label>症状标签（逗号分割）</Label>
                <Input
                  value={form.watch("symptoms") ?? ""}
                  onChange={(e) => form.setValue("symptoms", e.target.value)}
                  placeholder="例如：腹痛, 头痛, 恶心"
                />
                <RecommendationBar
                  title="推荐症状关键词"
                  items={symptomRecommendations}
                  onPick={(item) => appendCommaItem(form.watch("symptoms") ?? "", item, (v) => form.setValue("symptoms", v))}
                />
              </div>
              <div>
                <Label>用药记录</Label>
                <Input
                  value={form.watch("medication") ?? ""}
                  onChange={(e) => form.setValue("medication", e.target.value)}
                  placeholder="例如：布洛芬 200mg"
                />
              </div>
              <SliderField
                label="NSAID 用量（mg）"
                min={0}
                max={2000}
                step={50}
                value={form.watch("nsaid_mg") ?? 0}
                onChange={(v) => form.setValue("nsaid_mg", v)}
                hint={`${form.watch("nsaid_mg") ?? 0} mg`}
              />
            </Card>
          </motion.div>
        ) : null}

        <div className="grid grid-cols-2 gap-5">
          <Card className="space-y-4">
            <CardTitle>情绪与压力</CardTitle>
            <SliderField
              label="心情评分"
              min={1}
              max={5}
              step={1}
              value={form.watch("mood_score") ?? 3}
              onChange={(v) => form.setValue("mood_score", v)}
              hint={moodHint(form.watch("mood_score") ?? 3)}
            />
            <SliderField
              label="压力评分"
              min={1}
              max={5}
              step={1}
              value={form.watch("stress_score") ?? 3}
              onChange={(v) => form.setValue("stress_score", v)}
              hint={stressHint(form.watch("stress_score") ?? 3)}
            />
            <SliderField
              label="精力评分"
              min={1}
              max={5}
              step={1}
              value={form.watch("energy_score") ?? 3}
              onChange={(v) => form.setValue("energy_score", v)}
              hint={energyHint(form.watch("energy_score") ?? 3)}
            />

            <CardTitle className="pt-2">睡眠</CardTitle>
            <SliderField
              label="睡眠时长（小时）"
              min={0}
              max={12}
              step={0.5}
              value={form.watch("sleep_hours") ?? 7}
              onChange={(v) => form.setValue("sleep_hours", v)}
              hint={`${form.watch("sleep_hours") ?? 7} 小时`}
            />
            <SliderField
              label="睡眠质量"
              min={1}
              max={5}
              step={1}
              value={form.watch("sleep_quality") ?? 3}
              onChange={(v) => form.setValue("sleep_quality", v)}
              hint={sleepQualityHint(form.watch("sleep_quality") ?? 3)}
            />
          </Card>

          <Card className="space-y-4">
            <CardTitle>运动与饮食触发因素</CardTitle>
            <SliderField
              label="运动分钟"
              min={0}
              max={240}
              step={5}
              value={form.watch("exercise_minutes") ?? 30}
              onChange={(v) => form.setValue("exercise_minutes", v)}
              hint={`${form.watch("exercise_minutes") ?? 30} 分钟`}
            />
            <SliderField
              label="运动强度"
              min={1}
              max={5}
              step={1}
              value={form.watch("exercise_intensity") ?? 3}
              onChange={(v) => form.setValue("exercise_intensity", v)}
              hint={exerciseHint(form.watch("exercise_intensity") ?? 3)}
            />
            <SliderField
              label="咖啡因（等效浓缩杯）"
              min={0}
              max={12}
              step={1}
              value={form.watch("caffeine") ?? 1}
              onChange={(v) => form.setValue("caffeine", v)}
              hint={`${form.watch("caffeine") ?? 1} 杯`}
            />
            <SliderField
              label="酒精（等效啤酒杯）"
              min={0}
              max={10}
              step={1}
              value={form.watch("alcohol") ?? 0}
              onChange={(v) => form.setValue("alcohol", v)}
              hint={`${form.watch("alcohol") ?? 0} 杯`}
            />

            <div>
              <Label>饮食食材（逗号分割）</Label>
              <Input
                value={form.watch("diet_items") ?? ""}
                onChange={(e) => form.setValue("diet_items", e.target.value)}
                placeholder="例如：辣椒, 牛奶, 巧克力"
              />
              <RecommendationBar
                title="推荐食材关键词（按频率 + 近期加权）"
                items={dietRecommendations}
                onPick={(item) =>
                  appendCommaItem(form.watch("diet_items") ?? "", item, (v) => form.setValue("diet_items", v))
                }
              />
            </div>

            <div className="flex gap-4">
              <label className="inline-flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={Boolean(form.watch("high_fat"))}
                  onChange={(e) => form.setValue("high_fat", e.target.checked)}
                />
                高脂饮食
              </label>
              <label className="inline-flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={Boolean(form.watch("high_sugar"))}
                  onChange={(e) => form.setValue("high_sugar", e.target.checked)}
                />
                高糖饮食
              </label>
            </div>

            <div>
              <Label>备注</Label>
              <Textarea value={form.watch("notes") ?? ""} onChange={(e) => form.setValue("notes", e.target.value)} />
            </div>
          </Card>
        </div>
      </form>
    </div>
  );
}

function SliderField({
  label,
  min,
  max,
  step,
  value,
  hint,
  onChange,
}: {
  label: string;
  min: number;
  max: number;
  step: number;
  value: number;
  hint: string;
  onChange: (value: number) => void;
}) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between">
        <Label className="m-0">{label}</Label>
        <span className="text-xs text-mutedForeground">{hint}</span>
      </div>
      <Input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
      <p className="mt-1 text-xs text-mutedForeground">当前值：{value}</p>
    </div>
  );
}

function RecommendationBar({
  title,
  items,
  onPick,
}: {
  title: string;
  items: string[];
  onPick: (item: string) => void;
}) {
  return (
    <div className="mt-2">
      <p className="mb-1 text-xs text-mutedForeground">{title}</p>
      <div className="flex flex-wrap gap-2">
        {items.length === 0 ? (
          <span className="text-xs text-mutedForeground">暂无可推荐词</span>
        ) : (
          items.map((item) => (
            <button
              key={item}
              type="button"
              className="rounded-full border border-border px-2 py-1 text-xs"
              onClick={() => onPick(item)}
            >
              {item}
            </button>
          ))
        )}
      </div>
    </div>
  );
}

function appendCommaItem(current: string, item: string, setter: (next: string) => void) {
  const tokens = current
    .split(/[,，]/)
    .map((token) => token.trim())
    .filter(Boolean);
  if (!tokens.includes(item)) tokens.push(item);
  setter(tokens.join(", "));
}

function buildRecommendations(rows: DailyRecord[], field: "symptoms" | "diet_items", currentInput: string) {
  const now = new Date();
  const existing = new Set(
    currentInput
      .split(/[,，]/)
      .map((token) => token.trim())
      .filter(Boolean),
  );
  const scores = new Map<string, number>();

  for (const row of rows) {
    const raw = typeof row[field] === "string" ? (row[field] as string) : "";
    if (!raw) continue;
    const daysAgoValue = Math.max(0, (now.getTime() - new Date(row.date).getTime()) / (1000 * 60 * 60 * 24));
    const recencyWeight = Math.exp(-daysAgoValue / 45);
    const words = raw
      .split(/[,，]/)
      .map((word) => word.trim())
      .filter(Boolean);

    for (const word of words) {
      if (existing.has(word)) continue;
      const prev = scores.get(word) ?? 0;
      scores.set(word, prev + 1 + recencyWeight);
    }
  }

  return Array.from(scores.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, 10)
    .map(([word]) => word);
}

function parseAxiosError(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.detail ?? fallback;
  }
  return fallback;
}

function painHint(value: number) {
  if (value <= 2) return "轻微，可耐受";
  if (value <= 5) return "中度，建议关注";
  if (value <= 7) return "较重，影响日常";
  return "严重，建议及时处理";
}

function simpleLevelHint(value: number) {
  const map: Record<number, string> = { 0: "无", 1: "轻", 2: "中", 3: "重" };
  return map[value] ?? "-";
}

function bowelHint(value: number) {
  if (value < 0) return "偏便秘";
  if (value > 0) return "偏腹泻";
  return "正常";
}

function moodHint(value: number) {
  const map: Record<number, string> = { 1: "低落", 2: "一般偏低", 3: "平稳", 4: "良好", 5: "非常好" };
  return map[value] ?? "-";
}

function stressHint(value: number) {
  const map: Record<number, string> = { 1: "很低", 2: "较低", 3: "中等", 4: "较高", 5: "很高" };
  return map[value] ?? "-";
}

function energyHint(value: number) {
  const map: Record<number, string> = { 1: "枯竭", 2: "较低", 3: "一般", 4: "充足", 5: "非常充沛" };
  return map[value] ?? "-";
}

function sleepQualityHint(value: number) {
  const map: Record<number, string> = { 1: "很差", 2: "较差", 3: "一般", 4: "较好", 5: "很好" };
  return map[value] ?? "-";
}

function exerciseHint(value: number) {
  const map: Record<number, string> = { 1: "很轻", 2: "轻", 3: "中等", 4: "偏高", 5: "高强度" };
  return map[value] ?? "-";
}

function isClockPredictingPeriod(
  clock: { phase_name: string } | undefined,
): boolean {
  return clock?.phase_name === "月经期";
}

function inferPeriodByGapRule(
  targetDate: string,
  rows: DailyRecord[],
  predictedIsPeriod: boolean | undefined,
): boolean | null {
  const observedRows = rows
    .filter((row) => row.date < targetDate && row.period_observed !== null)
    .sort((a, b) => b.date.localeCompare(a.date));

  if (observedRows.length === 0) {
    return false;
  }

  const latest = observedRows[0];
  const gapDays = diffDays(targetDate, latest.date) - 1;

  if (gapDays <= 0) {
    return Boolean(latest.period_observed);
  }
  if (gapDays <= 2) {
    return predictedIsPeriod ?? false;
  }
  return false;
}

function diffDays(laterIso: string, earlierIso: string): number {
  const later = parseLocalDate(laterIso).getTime();
  const earlier = parseLocalDate(earlierIso).getTime();
  return Math.round((later - earlier) / (1000 * 60 * 60 * 24));
}

function parseLocalDate(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function shiftIsoDate(iso: string, deltaDays: number): string {
  const d = parseLocalDate(iso);
  d.setDate(d.getDate() + deltaDays);
  return toISODate(d);
}




