import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchCycleDetail, fetchCycles } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";

type MetricPoint = {
  label: string;
  value: number | null;
};

export function CyclesPage() {
  const [selectedCycleId, setSelectedCycleId] = useState<number | null>(null);

  const cyclesQuery = useQuery({
    queryKey: ["cycles", "list"],
    queryFn: fetchCycles,
    refetchInterval: 30000,
    refetchOnWindowFocus: true,
  });

  const detailQuery = useQuery({
    queryKey: ["cycles", "detail", selectedCycleId],
    queryFn: () => fetchCycleDetail(selectedCycleId as number),
    enabled: selectedCycleId !== null,
    refetchInterval: 30000,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    if (selectedCycleId !== null) return;
    const firstCycle = (cyclesQuery.data ?? [])[0];
    if (firstCycle) setSelectedCycleId(firstCycle.id);
  }, [cyclesQuery.data, selectedCycleId]);

  useEffect(() => {
    if (selectedCycleId === null) return;
    const exists = (cyclesQuery.data ?? []).some((cycle) => cycle.id === selectedCycleId);
    if (!exists) {
      const firstCycle = (cyclesQuery.data ?? [])[0];
      setSelectedCycleId(firstCycle ? firstCycle.id : null);
    }
  }, [cyclesQuery.data, selectedCycleId]);

  const sortedCycles = useMemo(
    () => [...(cyclesQuery.data ?? [])].sort((a, b) => a.period_start_date.localeCompare(b.period_start_date)),
    [cyclesQuery.data],
  );

  const periodLengthSeries = useMemo<MetricPoint[]>(
    () => sortedCycles.map((item) => ({ label: item.period_start_date.slice(5), value: item.period_length })),
    [sortedCycles],
  );
  const cycleLengthSeries = useMemo<MetricPoint[]>(
    () => sortedCycles.map((item) => ({ label: item.period_start_date.slice(5), value: item.cycle_length })),
    [sortedCycles],
  );
  const maxPainSeries = useMemo<MetricPoint[]>(
    () => sortedCycles.map((item) => ({ label: item.period_start_date.slice(5), value: item.max_pain_score })),
    [sortedCycles],
  );
  const painDaysSeries = useMemo<MetricPoint[]>(
    () => sortedCycles.map((item) => ({ label: item.period_start_date.slice(5), value: item.total_pain_days })),
    [sortedCycles],
  );

  const painDistribution = useMemo(
    () =>
      (detailQuery.data?.pain_distribution ?? [])
        .slice()
        .sort((a, b) => a.cycle_day - b.cycle_day)
        .map((item) => ({
          label: `D${item.cycle_day}`,
          value: item.avg_pain ?? 0,
        })),
    [detailQuery.data?.pain_distribution],
  );

  const isRefreshing = cyclesQuery.isFetching || detailQuery.isFetching;

  return (
    <div className="grid grid-cols-[340px_1fr] gap-5">
      <Card className="h-[780px] overflow-auto">
        <div className="flex items-center justify-between gap-2">
          <CardTitle>周期列表</CardTitle>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={async () => {
              await cyclesQuery.refetch();
              if (selectedCycleId !== null) {
                await detailQuery.refetch();
              }
            }}
          >
            {isRefreshing ? "刷新中..." : "刷新"}
          </Button>
        </div>
        <CardDescription className="mt-1">周期由系统根据每日日志自动计算，此页面为只读展示（每 30 秒自动刷新）。</CardDescription>

        <div className="mt-4 space-y-2">
          {(cyclesQuery.data ?? []).map((cycle) => (
            <Button
              key={cycle.id}
              variant={selectedCycleId === cycle.id ? "default" : "outline"}
              className="h-auto w-full justify-start py-3 text-left"
              onClick={() => setSelectedCycleId(cycle.id)}
            >
              <div>
                <p className="font-semibold">周期 #{cycle.id}</p>
                <p className="text-xs opacity-80">
                  {cycle.period_start_date} → {cycle.period_end_date ?? "进行中"}
                </p>
              </div>
            </Button>
          ))}
        </div>
      </Card>

      <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} className="space-y-4 min-w-0">
        <Card>
          <CardTitle>每个周期简单统计</CardTitle>
          <CardDescription className="mt-1">和分析中心同款图表风格展示</CardDescription>
          <div className="mt-4 grid grid-cols-2 gap-4">
            <MetricChart title="经期长度（天）" data={periodLengthSeries} color="#e76f51" yDomain={[0, 12]} />
            <MetricChart
              title="周期长度（天）"
              data={cycleLengthSeries}
              color="#2a9d8f"
              yDomain={[20, 45]}
              emptyText="至少需要 2 个周期才能计算"
            />
            <MetricChart title="最高疼痛分" data={maxPainSeries} color="#457b9d" yDomain={[0, 10]} />
            <MetricChart title="疼痛天数" data={painDaysSeries} color="#f4a261" yDomain={[0, 12]} />
          </div>
        </Card>

        <Card className="h-[460px] min-w-0">
          {detailQuery.data ? (
            <>
              <CardTitle>周期 #{detailQuery.data.cycle.id} 疼痛分布</CardTitle>
              <CardDescription className="mt-1">
                {detailQuery.data.cycle.period_start_date} → {detailQuery.data.cycle.period_end_date ?? "进行中"}，按 cycle day 的平均疼痛评分
              </CardDescription>

              <div className="mt-4 h-[340px] min-w-0">
                {painDistribution.length > 0 ? (
                  painDistribution.length > 10 ? (
                    <div className="overflow-x-auto">
                      <BarChart width={Math.max(720, painDistribution.length * 58)} height={320} data={painDistribution} barCategoryGap="45%">
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="label" />
                        <YAxis domain={[0, 10]} />
                        <Tooltip />
                        <Bar dataKey="value" name="疼痛评分" fill="#2fa68e" minPointSize={3} radius={[3, 3, 0, 0]} barSize={18} />
                      </BarChart>
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={painDistribution} barCategoryGap="45%">
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="label" />
                        <YAxis domain={[0, 10]} />
                        <Tooltip />
                        <Bar dataKey="value" name="疼痛评分" fill="#2fa68e" minPointSize={3} radius={[3, 3, 0, 0]} barSize={18} />
                      </BarChart>
                    </ResponsiveContainer>
                  )
                ) : (
                  <EmptyHint />
                )}
              </div>
            </>
          ) : (
            <>
              <CardTitle>周期详情</CardTitle>
              <CardDescription className="mt-2">从左侧选择一个周期查看。</CardDescription>
            </>
          )}
        </Card>
      </motion.div>
    </div>
  );
}

function MetricChart({
  title,
  data,
  color,
  yDomain,
  emptyText,
}: {
  title: string;
  data: MetricPoint[];
  color: string;
  yDomain: [number, number];
  emptyText?: string;
}) {
  const normalized = data.map((item) => ({
    label: item.label,
    value: normalizeNumber(item.value),
  }));
  const hasData = normalized.some((item) => item.value !== null);
  const shouldScroll = normalized.length > 6;

  return (
    <div className="rounded-xl border border-border p-3">
      <p className="text-sm text-mutedForeground">{title}</p>
      <div className="mt-2 h-[150px] min-w-0">
        {hasData ? (
          shouldScroll ? (
            <div className="overflow-x-auto">
              <BarChart width={Math.max(420, normalized.length * 80)} height={150} data={normalized} barCategoryGap="45%">
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" />
                <YAxis domain={yDomain} />
                <Tooltip />
                <Bar dataKey="value" fill={color} minPointSize={3} radius={[3, 3, 0, 0]} barSize={16} />
              </BarChart>
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={normalized} barCategoryGap="45%">
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" />
                <YAxis domain={yDomain} />
                <Tooltip />
                <Bar dataKey="value" fill={color} minPointSize={3} radius={[3, 3, 0, 0]} barSize={16} />
              </BarChart>
            </ResponsiveContainer>
          )
        ) : (
          <EmptyHint text={emptyText} />
        )}
      </div>
    </div>
  );
}

function normalizeNumber(value: number | null): number | null {
  if (value === null) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function EmptyHint({ text = "暂无数据" }: { text?: string }) {
  return (
    <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-border text-sm text-mutedForeground">
      {text}
    </div>
  );
}
