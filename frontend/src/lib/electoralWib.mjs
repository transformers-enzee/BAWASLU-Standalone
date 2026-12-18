// Intelligence display and reporting use Western Indonesia Time (UTC+07:00).
// Saved source instants and provider/budget accounting remain unchanged.
const WIB_OFFSET_MS = 7 * 60 * 60 * 1000;
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;
export function electoralWibTimestamp(value) {
  if (typeof value !== 'string' || !value.trim()) return null;
  const text = value.trim();
  if (DATE_ONLY.test(text)) return text; // No time was supplied.
  const iso = text.replace(' ', 'T');
  const instant = Date.parse(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso) ? iso : iso+'Z');
  if (!Number.isFinite(instant)) return null;
  return new Date(instant + WIB_OFFSET_MS).toISOString().slice(0,16).replace('T',' ')+' WIB';
}
export function electoralWibBounds(period, from, to, now = new Date()) {
  if (period === 'all') return {};
  if (period === 'custom') return from && to && from <= to ? {date_from:from,date_to:to} : null;
  const days = {'7d':7,'14d':14,'30d':30,'90d':90}[period];
  if (!days) return null;
  const end = new Date(now.getTime()+WIB_OFFSET_MS);
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate()-days+1);
  return {date_from:start.toISOString().slice(0,10),date_to:end.toISOString().slice(0,10)};
}
