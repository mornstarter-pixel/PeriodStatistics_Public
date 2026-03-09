import { useMemo, useState } from "react";
import axios from "axios";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { fetchPhaseClock, initializePhaseData } from "@/lib/api";
import { toISODate } from "@/lib/date";
import type { PhaseInitRange } from "@/types/api";

interface PhaseClockPanelProps {
  userId?: number;
  title?: string;
  selectedDate?: string;
  onStartPeriod?: () => void;
  onEndPeriod?: () => void;
  compact?: boolean;
  showInitializer?: boolean;
  className?: string;
  displayOverride?: {
    phaseName?: string;
    cycleDay?: number | null;
    forcePointerTop?: boolean;
    notice?: string | null;
  };
}

interface DateRange {
  start_date: string;
  end_date: string;
}

export function PhaseClockPanel({
  userId,
  title = "例假时钟",
  selectedDate,
  onStartPeriod,
  onEndPeriod,
  compact = false,
  showInitializer = true,
  className,
  displayOverride,
}: PhaseClockPanelProps) {
  const queryClient = useQueryClient();
  const [isInitOpen, setIsInitOpen] = useState(false);
  const [draftStart, setDraftStart] = useState<string | null>(null);
  const [ranges, setRanges] = useState<DateRange[]>([]);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const clockQuery = useQuery({
    queryKey: ["phase-clock", userId ?? "self", selectedDate ?? "today"],
    queryFn: () => fetchPhaseClock(userId, selectedDate),
  });

  const initMutation = useMutation({
    mutationFn: () => initializePhaseData(ranges, userId, true),
    onSuccess: async () => {
      setFeedback({ type: "success", text: "初始化完成，例假时钟已重算。" });
      setIsInitOpen(false);
      setDraftStart(null);
      await queryClient.invalidateQueries({ queryKey: ["phase-clock"] });
      await queryClient.invalidateQueries({ queryKey: ["cycles"] });
      await queryClient.invalidateQueries({ queryKey: ["daily"] });
      await queryClient.invalidateQueries({ queryKey: ["trends"] });
    },
    onError: (error: unknown) => {
      let message = "初始化失败，请重试。";
      if (axios.isAxiosError(error)) {
        message = error.response?.data?.detail ?? message;
      }
      setFeedback({ type: "error", text: message });
    },
  });

  const clock = clockQuery.data;
  const segments = clock?.segments ?? [];
  const cycleLength = clock?.predicted_cycle_length ?? 28;

  const displayPhaseName = displayOverride?.phaseName ?? clock?.phase_name ?? "数据不足";
  const displayCycleDay = displayOverride?.cycleDay ?? clock?.cycle_day ?? null;
  const cycleDayForPointer = displayCycleDay ?? 1;

  const ringLabels = useMemo(() => {
    if (segments.length === 0) return [];
    let cursor = 0;
    return segments.map((segment) => {
      const mid = (cursor + segment.length / 2) / cycleLength;
      const start = cursor / cycleLength;
      cursor += segment.length;
      return {
        name: segment.name,
        start_date: segment.start_date,
        midPos: polarPoint(50, 50, compact ? 43 : 45, mid * 360),
        startPos: polarPoint(50, 50, compact ? 32 : 35, start * 360),
      };
    });
  }, [segments, cycleLength, compact]);

  const pointerAngle = displayOverride?.forcePointerTop
    ? 0
    : ((cycleDayForPointer - 1) / cycleLength) * 360;
  const pointerLength = compact ? 78 : 112;
  const showActions = Boolean(onStartPeriod || onEndPeriod);

  return (
    <Card className={className}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <CardTitle>{title}</CardTitle>
          <CardDescription>
            月经期固定在 12 点方向，指针显示当前推进位置
          </CardDescription>
        </div>
        <div className="text-right text-sm text-mutedForeground">
          <p>{selectedDate ?? clock?.today}</p>
          <p>{displayPhaseName}</p>
        </div>
      </div>

      <div className={compact ? "mt-3 grid grid-cols-[250px_minmax(0,1fr)] gap-3" : "mt-4"}>
        <div className={compact ? "w-[250px]" : "mx-auto w-[360px]"}>
          <div className="relative aspect-square">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={segments}
                  dataKey="length"
                  nameKey="name"
                  innerRadius={compact ? 65 : 95}
                  outerRadius={compact ? 94 : 135}
                  startAngle={90}
                  endAngle={-270}
                  paddingAngle={2}
                  stroke="none"
                >
                  {segments.map((segment) => (
                    <Cell
                      key={segment.name}
                      fill={segment.color}
                      fillOpacity={segment.name === displayPhaseName ? 0.95 : 0.35}
                    />
                  ))}
                </Pie>
                <Tooltip formatter={(value, name) => [`${value} 天`, name]} />
              </PieChart>
            </ResponsiveContainer>

            <div
              className="pointer-events-none absolute left-1/2 top-1/2"
              style={{ transform: `translate(-50%, -50%) rotate(${pointerAngle}deg)` }}
            >
              <div
                className="w-[2px] rounded-full bg-slate-700"
                style={{ height: `${pointerLength}px`, transform: "translateY(-100%)" }}
              />
            </div>
            <div className="pointer-events-none absolute left-1/2 top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-slate-700" />

            {ringLabels.map((label) => (
              <div key={`${label.name}-name`}>
                <span
                  className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded bg-card/80 px-1 text-[11px] font-medium text-foreground"
                  style={{ left: `${label.midPos.x}%`, top: `${label.midPos.y}%` }}
                >
                  {label.name}
                </span>
                {label.start_date ? (
                  <span
                    className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-[11px] text-mutedForeground"
                    style={{ left: `${label.startPos.x}%`, top: `${label.startPos.y}%` }}
                  >
                    {formatMonthDay(label.start_date)}
                  </span>
                ) : null}
              </div>
            ))}
          </div>
        </div>

        {compact ? (
          <div className="min-w-0 space-y-2">
            <MetricItem label="当前阶段" value={displayPhaseName} />
            <MetricItem label="周期第几天" value={displayCycleDay === null ? "-" : `${displayCycleDay}`} />
            <MetricItem label="预测周期长度" value={`${clock?.predicted_cycle_length ?? 28} 天`} />
            <MetricItem
              label="下次月经倒计时"
              value={
                clock?.days_until_next_period === null || clock?.days_until_next_period === undefined
                  ? "待预测"
                  : `${clock.days_until_next_period} 天`
              }
            />
            {showActions ? (
              <div className="pt-2">
                <div className="grid grid-cols-2 gap-2">
                  {onStartPeriod ? (
                    <Button size="sm" type="button" onClick={onStartPeriod}>
                      开始经期
                    </Button>
                  ) : null}
                  {onEndPeriod ? (
                    <Button size="sm" type="button" variant="outline" onClick={onEndPeriod}>
                      结束经期
                    </Button>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        ) : (
          <div className="mt-3 grid grid-cols-4 gap-3">
            <MetricCard label="当前阶段" value={displayPhaseName} />
            <MetricCard label="周期第几天" value={displayCycleDay === null ? "-" : `${displayCycleDay}`} />
            <MetricCard label="预测周期长度" value={`${clock?.predicted_cycle_length ?? 28} 天`} />
            <MetricCard
              label="下次月经倒计时"
              value={
                clock?.days_until_next_period === null || clock?.days_until_next_period === undefined
                  ? "待预测"
                  : `${clock.days_until_next_period} 天`
              }
            />
          </div>
        )}
      </div>

      {clock?.pre_period_alert ? (
        <p className="mt-3 rounded-xl bg-amber-100/90 px-3 py-2 text-sm text-amber-900 dark:bg-amber-500/20 dark:text-amber-200">
          {clock.pre_period_message}
        </p>
      ) : null}
      {displayOverride?.notice ? (
        <p className="mt-3 rounded-xl bg-amber-100/90 px-3 py-2 text-sm text-amber-900 dark:bg-amber-500/20 dark:text-amber-200">
          {displayOverride.notice}
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-mutedForeground">
        <p>
          训练样本：初始化 {clock?.training_stats.init_period_days ?? 0} 天 / 日志 {clock?.training_stats.log_period_days ?? 0} 天
        </p>
        {showInitializer ? (
          <Button type="button" variant="outline" size="sm" className="whitespace-nowrap" onClick={() => setIsInitOpen(true)}>
            初始化历史经期
          </Button>
        ) : null}
      </div>

      {feedback ? (
        <p className={`mt-2 text-sm ${feedback.type === "success" ? "text-emerald-600" : "text-rose-600"}`}>
          {feedback.text}
        </p>
      ) : null}

      {isInitOpen ? (
        <InitDialog
          ranges={ranges}
          draftStart={draftStart}
          onPickDate={(targetIso) => {
            setFeedback(null);
            if (!draftStart) {
              const targetRangeIndex = ranges.findIndex((range) => inRange(targetIso, range));
              if (targetRangeIndex >= 0) {
                const range = ranges[targetRangeIndex];
                setRanges(ranges.filter((_, idx) => idx !== targetRangeIndex));
                setDraftStart(range.start_date);
              } else {
                setDraftStart(targetIso);
              }
              return;
            }

            if (targetIso <= draftStart) {
              setDraftStart(null);
              return;
            }

            const next = mergeRanges([...ranges, { start_date: draftStart, end_date: targetIso }]);
            setRanges(next);
            setDraftStart(null);
          }}
          onClear={() => {
            setRanges([]);
            setDraftStart(null);
          }}
          onClose={() => {
            setIsInitOpen(false);
            setDraftStart(null);
          }}
          onSubmit={() => initMutation.mutate()}
          pending={initMutation.isPending}
        />
      ) : null}
    </Card>
  );
}

function InitDialog({
  ranges,
  draftStart,
  onPickDate,
  onClear,
  onClose,
  onSubmit,
  pending,
}: {
  ranges: DateRange[];
  draftStart: string | null;
  onPickDate: (date: string) => void;
  onClear: () => void;
  onClose: () => void;
  onSubmit: () => void;
  pending: boolean;
}) {
  const months = useMemo(() => buildLastMonths(6), []);

  return (
    <div className="fixed inset-0 z-[120] overflow-y-auto bg-slate-900/35 p-6">
      <Card className="mx-auto mt-14 max-h-[90vh] w-[1100px] overflow-auto">
        <div className="flex items-start justify-between">
          <div>
            <CardTitle>初始化历史经期</CardTitle>
            <CardDescription>
              先点击开始日期，再点击更晚的结束日期。若第二次点击早于或等于开始日期，则取消本次选择。
            </CardDescription>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>

        <div className="mt-3 rounded-xl border border-border bg-muted/20 p-3 text-sm text-mutedForeground">
          <p>操作规则：点击已选区间会进入修改，点击未选日期会新增区间。</p>
          <p>
            当前草稿起点：{draftStart ?? "未选择"}；已选区间：{ranges.length} 段
          </p>
        </div>

        <div className="mt-4 grid grid-cols-3 gap-3">
          {months.map((monthStart) => (
            <MonthCalendar
              key={monthStart}
              monthStart={monthStart}
              ranges={ranges}
              draftStart={draftStart}
              onPickDate={onPickDate}
            />
          ))}
        </div>

        <div className="mt-4 rounded-xl border border-border p-3">
          <p className="mb-2 text-sm font-medium">已选区间</p>
          <div className="flex flex-wrap gap-2 text-xs">
            {ranges.length === 0 ? (
              <span className="text-mutedForeground">暂无</span>
            ) : (
              ranges.map((range) => (
                <span key={`${range.start_date}-${range.end_date}`} className="rounded-full bg-muted px-2 py-1">
                  {range.start_date} ~ {range.end_date}
                </span>
              ))
            )}
          </div>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClear}>
            清空
          </Button>
          <Button type="button" onClick={onSubmit} disabled={pending || ranges.length === 0}>
            {pending ? "初始化中..." : "确认初始化"}
          </Button>
        </div>
      </Card>
    </div>
  );
}

function MonthCalendar({
  monthStart,
  ranges,
  draftStart,
  onPickDate,
}: {
  monthStart: string;
  ranges: DateRange[];
  draftStart: string | null;
  onPickDate: (date: string) => void;
}) {
  const first = parseLocalDate(monthStart);
  const year = first.getFullYear();
  const month = first.getMonth();
  const title = `${year}年${month + 1}月`;

  const firstWeekday = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const todayIso = toISODate(new Date());

  const cells: Array<{ iso: string; day: number } | null> = [];
  for (let i = 0; i < firstWeekday; i += 1) cells.push(null);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const iso = toISODate(new Date(year, month, day));
    cells.push({ iso, day });
  }

  return (
    <div className="rounded-xl border border-border p-2">
      <p className="mb-2 text-sm font-semibold">{title}</p>
      <div className="grid grid-cols-7 gap-1 text-center text-[11px] text-mutedForeground">
        {WEEKDAYS.map((week) => (
          <span key={week}>{week}</span>
        ))}
      </div>
      <div className="mt-1 grid grid-cols-7 gap-1">
        {cells.map((cell, idx) => {
          if (!cell) return <div key={`blank-${idx}`} className="h-8" />;
          const isSelected = ranges.some((range) => inRange(cell.iso, range));
          const isDraft = draftStart === cell.iso;
          const disabled = cell.iso > todayIso;
          return (
            <button
              key={cell.iso}
              type="button"
              disabled={disabled}
              className={
                isDraft
                  ? "h-8 rounded text-xs bg-amber-200 text-amber-900"
                  : isSelected
                    ? "h-8 rounded text-xs bg-primary text-primary-foreground"
                    : "h-8 rounded text-xs bg-muted text-foreground disabled:opacity-45"
              }
              onClick={() => onPickDate(cell.iso)}
            >
              {cell.day}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function MetricCard({ label, value }: { label: string; value: string }) {
  return (
    <Card className="p-3">
      <CardDescription>{label}</CardDescription>
      <CardTitle className="mt-1 text-xl">{value}</CardTitle>
    </Card>
  );
}

function MetricItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-border p-2">
      <p className="break-words text-xs leading-tight text-mutedForeground">{label}</p>
      <p className="break-words text-sm font-semibold leading-tight">{value}</p>
    </div>
  );
}

const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];

function buildLastMonths(count: number): string[] {
  const months: string[] = [];
  const now = new Date();
  for (let idx = count - 1; idx >= 0; idx -= 1) {
    months.push(toISODate(new Date(now.getFullYear(), now.getMonth() - idx, 1)));
  }
  return months;
}

function inRange(dateIso: string, range: DateRange): boolean {
  return range.start_date <= dateIso && dateIso <= range.end_date;
}

function mergeRanges(ranges: PhaseInitRange[]): DateRange[] {
  if (ranges.length === 0) return [];
  const sorted = ranges
    .map((range) => ({
      start_date: range.start_date <= range.end_date ? range.start_date : range.end_date,
      end_date: range.start_date <= range.end_date ? range.end_date : range.start_date,
    }))
    .sort((a, b) => a.start_date.localeCompare(b.start_date));

  const merged: DateRange[] = [sorted[0]];
  for (let idx = 1; idx < sorted.length; idx += 1) {
    const current = sorted[idx];
    const last = merged[merged.length - 1];
    const nextDay = addDays(last.end_date, 1);
    if (current.start_date <= nextDay) {
      if (current.end_date > last.end_date) {
        last.end_date = current.end_date;
      }
    } else {
      merged.push({ ...current });
    }
  }

  return merged;
}

function parseLocalDate(iso: string): Date {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function addDays(iso: string, delta: number): string {
  const date = parseLocalDate(iso);
  date.setDate(date.getDate() + delta);
  return toISODate(date);
}

function polarPoint(cx: number, cy: number, radius: number, angleFromTopClockwise: number) {
  const rad = (angleFromTopClockwise * Math.PI) / 180;
  return {
    x: cx + radius * Math.sin(rad),
    y: cy - radius * Math.cos(rad),
  };
}

function formatMonthDay(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  return `${parts[1]}-${parts[2]}`;
}
