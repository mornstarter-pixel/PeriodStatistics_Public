import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchLatestCycle, fetchTrends } from "@/lib/api";
import { daysAgo, toISODate } from "@/lib/date";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { PainHeatmap } from "@/components/charts/pain-heatmap";

export function DashboardPage() {
  const trendsQuery = useQuery({
    queryKey: ["trends", "dashboard", daysAgo(89), toISODate(new Date())],
    queryFn: () => fetchTrends(daysAgo(89), toISODate(new Date())),
  });

  const latestCycleQuery = useQuery({
    queryKey: ["cycles", "latest"],
    queryFn: fetchLatestCycle,
  });

  const rows = trendsQuery.data?.rows ?? [];
  const pain30 = rows.slice(-30).map((row) => ({ date: row.date.slice(5), pain: row.pain_score ?? 0 }));
  const sleepPain30 = rows
    .slice(-30)
    .map((row) => ({ date: row.date.slice(5), pain: row.pain_score, sleep: row.sleep_hours }))
    .filter((row) => row.pain !== null || row.sleep !== null);
  const stressScatter = rows
    .filter((row) => row.stress_score !== null && row.pain_score !== null)
    .map((row) => ({ stress: row.stress_score as number, pain: row.pain_score as number }));

  const status = trendsQuery.data?.status;
  const metrics = trendsQuery.data?.metrics;
  const phaseText = useMemo(() => {
    if (!status) return "未知";
    if (status.is_period) return "经期";
    if (status.is_premenstrual) return "经前期";
    return "卵泡期/黄体期";
  }, [status]);

  return (
    <div className="space-y-5">
      <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}>
        <Card className="grid grid-cols-4 gap-5">
          <div>
            <CardDescription>当前周期天数</CardDescription>
            <CardTitle className="mt-2 text-3xl">{status?.cycle_day ?? "-"}</CardTitle>
          </div>
          <div>
            <CardDescription>当前阶段</CardDescription>
            <CardTitle className="mt-2 text-2xl">{phaseText}</CardTitle>
          </div>
          <div>
            <CardDescription>距下次月经（天）</CardDescription>
            <CardTitle className="mt-2 text-2xl">
              {status?.days_until_next_period === null || status?.days_until_next_period === undefined
                ? "待预测"
                : status.days_until_next_period}
            </CardTitle>
          </div>
          <div className="space-y-2">
            <p className="text-sm text-mutedForeground">
              开始/结束经期按钮已迁移到“每日记录”模块，并与例假时钟联动。
            </p>
            <p className="text-xs text-mutedForeground">
              最近周期开始日：{latestCycleQuery.data?.period_start_date ?? "暂无"}
            </p>
          </div>
        </Card>
      </motion.div>

      <div className="grid grid-cols-2 gap-5">
        <Card className="h-[320px]">
          <CardTitle>近 30 天疼痛评分</CardTitle>
          <div className="mt-4 h-[245px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={pain30}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" />
                <YAxis domain={[0, 10]} />
                <Tooltip />
                <Line type="monotone" dataKey="pain" name="疼痛评分" stroke="#2fa68e" strokeWidth={2.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="h-[320px]">
          <CardTitle>近 90 天疼痛热力图</CardTitle>
          <CardDescription className="mt-1">颜色越深表示疼痛越高</CardDescription>
          <div className="mt-5">
            <PainHeatmap rows={rows} />
          </div>
        </Card>

        <Card className="h-[320px]">
          <CardTitle>睡眠与疼痛对照</CardTitle>
          <div className="mt-4 h-[245px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sleepPain30}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" />
                <YAxis yAxisId="left" domain={[0, 10]} />
                <YAxis yAxisId="right" orientation="right" domain={[0, 12]} />
                <Tooltip />
                <Legend />
                <Line yAxisId="left" type="monotone" dataKey="pain" stroke="#f97316" name="疼痛" dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="sleep" stroke="#0ea5e9" name="睡眠小时" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="h-[320px]">
          <CardTitle>压力与疼痛散点图</CardTitle>
          <div className="mt-4 h-[245px]">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart>
                <CartesianGrid />
                <XAxis type="number" dataKey="stress" name="压力" domain={[1, 5]} />
                <YAxis type="number" dataKey="pain" name="疼痛" domain={[0, 10]} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                <Scatter data={stressScatter} fill="#2fa68e" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-5 gap-4">
        <Card>
          <CardDescription>最近 7 天平均心情</CardDescription>
          <CardTitle className="mt-2">{metrics?.avg_mood_7d ?? "-"}</CardTitle>
        </Card>
        <Card>
          <CardDescription>最近 7 天平均压力</CardDescription>
          <CardTitle className="mt-2">{metrics?.avg_stress_7d ?? "-"}</CardTitle>
        </Card>
        <Card>
          <CardDescription>最近 7 天总运动分钟</CardDescription>
          <CardTitle className="mt-2">{metrics?.total_exercise_7d ?? 0}</CardTitle>
        </Card>
        <Card>
          <CardDescription>最近 7 天平均睡眠</CardDescription>
          <CardTitle className="mt-2">{metrics?.avg_sleep_7d ?? "-"}</CardTitle>
        </Card>
        <Card>
          <CardDescription>连续打卡天数</CardDescription>
          <CardTitle className="mt-2">{metrics?.streak_days ?? 0}</CardTitle>
        </Card>
      </div>
    </div>
  );
}
