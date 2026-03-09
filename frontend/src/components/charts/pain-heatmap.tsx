import type { TrendRow } from "@/types/api";

interface PainHeatmapProps {
  rows: TrendRow[];
}

function toIntensity(value: number | null) {
  if (value === null) return "bg-muted";
  if (value <= 2) return "bg-emerald-200 dark:bg-emerald-900";
  if (value <= 5) return "bg-amber-200 dark:bg-amber-900";
  if (value <= 7) return "bg-orange-300 dark:bg-orange-800";
  return "bg-rose-400 dark:bg-rose-700";
}

export function PainHeatmap({ rows }: PainHeatmapProps) {
  const data = rows.slice(-90);
  return (
    <div className="grid gap-1" style={{ gridTemplateColumns: "repeat(15, minmax(0, 1fr))" }}>
      {data.map((row) => (
        <div
          key={row.date}
          className={`h-5 rounded ${toIntensity(row.pain_score)}`}
          title={`${row.date}: 疼痛 ${row.pain_score ?? "暂无"}`}
        />
      ))}
    </div>
  );
}
