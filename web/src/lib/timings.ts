export const TIMINGS = [
  { key: 'announce', label: 'When it\'s posted on YouTube', short: 'when posted' },
  { key: '120', label: '2 hours before', short: '2h before' },
  { key: '60', label: '1 hour before', short: '1h before' },
  { key: '30', label: '30 minutes before', short: '30m before' },
  { key: 'live', label: 'When it goes live', short: 'when live' },
] as const;

export const CUSTOM_UNITS = { hours: 60, days: 1440 } as const;
export const CUSTOM_MAX_MINUTES = 7 * 1440;

export interface Timings {
  onAnnounce: boolean;
  onLive: boolean;
  remindMinutes: number[];
}

export const NO_TIMINGS: Timings = { onAnnounce: false, onLive: false, remindMinutes: [] };

const PRESET_MINUTES = new Set<number>(TIMINGS.map((t) => Number(t.key)).filter(Number.isFinite));

export function isOn(t: Timings, key: string): boolean {
  if (key === 'announce') return t.onAnnounce;
  if (key === 'live') return t.onLive;
  return t.remindMinutes.includes(Number(key));
}

export function customOf(t: Timings): { amount: number | ''; unit: keyof typeof CUSTOM_UNITS } {
  const minutes = t.remindMinutes.find((m) => !PRESET_MINUTES.has(m));
  if (!minutes) return { amount: '', unit: 'hours' };
  return minutes % 1440 === 0 ? { amount: minutes / 1440, unit: 'days' } : { amount: minutes / 60, unit: 'hours' };
}

export function parseTimings(form: FormData): Timings {
  const picked = new Set(form.getAll('timing').map(String));
  const minutes = [...picked].filter((k) => PRESET_MINUTES.has(Number(k))).map(Number);
  const amount = Number(form.get('custom_amount'));
  const unit = String(form.get('custom_unit')) as keyof typeof CUSTOM_UNITS;

  if (Number.isInteger(amount) && amount > 0 && unit in CUSTOM_UNITS) {
    const custom = amount * CUSTOM_UNITS[unit];
    if (custom <= CUSTOM_MAX_MINUTES) minutes.push(custom);
  }

  return {
    onAnnounce: picked.has('announce'),
    onLive: picked.has('live'),
    remindMinutes: [...new Set(minutes)].sort((a, b) => b - a),
  };
}

function shortMinutes(m: number): string {
  if (m % 1440 === 0) return `${m / 1440}d before`;
  if (m % 60 === 0) return `${m / 60}h before`;
  return `${m}m before`;
}

export function describeTimings(t: Timings): string {
  const parts = [
    ...(t.onAnnounce ? ['when posted'] : []),
    ...t.remindMinutes.map(shortMinutes),
    ...(t.onLive ? ['when live'] : []),
  ];
  return parts.length ? parts.join(', ') : 'no DMs';
}
