export function toISODate(d: Date) {
  const year = d.getFullYear();
  const month = `${d.getMonth() + 1}`.padStart(2, "0");
  const day = `${d.getDate()}`.padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function daysAgo(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return toISODate(d);
}
