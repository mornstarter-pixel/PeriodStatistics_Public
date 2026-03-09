function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

const DATE_ONLY_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const NAIVE_DATETIME_RE =
  /^(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,6})?)?$/;
const TZ_SUFFIX_RE = /(Z|[+-]\d{2}:?\d{2})$/i;

function parseNaiveAsUtc(value: string): Date | null {
  const match = value.match(NAIVE_DATETIME_RE);
  if (!match) return null;
  const [, y, m, d, hh, mm, ss] = match;
  return new Date(
    Date.UTC(
      Number(y),
      Number(m) - 1,
      Number(d),
      Number(hh),
      Number(mm),
      Number(ss ?? "0"),
      0,
    ),
  );
}

function parseDateLike(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }

  const raw = String(value).trim();
  if (!raw) return null;

  // yyyy-mm-dd is treated as a local calendar date (no timezone conversion).
  const dateOnly = raw.match(DATE_ONLY_RE);
  if (dateOnly) {
    const [, y, m, d] = dateOnly;
    const date = new Date(Number(y), Number(m) - 1, Number(d), 0, 0, 0, 0);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  // Backend datetime is UTC; if timezone suffix is missing, parse as UTC explicitly.
  if (!TZ_SUFFIX_RE.test(raw)) {
    const parsedNaiveUtc = parseNaiveAsUtc(raw);
    if (parsedNaiveUtc) return parsedNaiveUtc;
  }

  // Normalize +0800 => +08:00 for broader browser compatibility.
  const normalized = raw.replace(/([+-]\d{2})(\d{2})$/, "$1:$2");
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return null;
  return date;
}

export function formatLocalDateTime(value: string | Date | null | undefined, fallback = "-"): string {
  const date = parseDateLike(value);
  if (!date) return fallback;
  const y = date.getFullYear();
  const m = pad2(date.getMonth() + 1);
  const d = pad2(date.getDate());
  const hh = pad2(date.getHours());
  const mm = pad2(date.getMinutes());
  return `${y}-${m}-${d} ${hh}:${mm}`;
}

export function formatLocalDate(value: string | Date | null | undefined, fallback = "-"): string {
  const date = parseDateLike(value);
  if (!date) return fallback;
  const y = date.getFullYear();
  const m = pad2(date.getMonth() + 1);
  const d = pad2(date.getDate());
  return `${y}-${m}-${d}`;
}

export function formatLocalBucketLabel(
  value: string | Date | null | undefined,
  period: "all" | "1d" | "4h" | "1h" | "10m",
  fallback = "-",
): string {
  const date = parseDateLike(value);
  if (!date) return fallback;
  const m = pad2(date.getMonth() + 1);
  const d = pad2(date.getDate());
  if (period === "all" || period === "1d") {
    return `${m}-${d}`;
  }
  const hh = pad2(date.getHours());
  const mm = pad2(date.getMinutes());
  return `${m}-${d} ${hh}:${mm}`;
}
