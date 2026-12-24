export const TIMINGS = [
  { key: 'announce', label: 'When it\'s posted on YouTube', short: 'when posted' },
  { key: '120', label: '2 hours before', short: '2h before' },
  { key: '60', label: '1 hour before', short: '1h before' },
  { key: '30', label: '30 minutes before', short: '30m before' },
  { key: 'live', label: 'When it goes live', short: 'when live' },
] as const;

export const CUSTOM_UNITS = { hours: 60, days: 1440 } as const;
export const CUSTOM_MAX_MINUTES = 7 * 1440;

export interface CustomTime {
  amount: number;
  unit: keyof typeof CUSTOM_UNITS;
}

export interface Timings {
  onAnnounce: boolean;
  onLive: boolean;
  remindMinutes: number[];
}

const PRESET_MINUTES = new Set<number>(TIMINGS.map((t) => Number(t.key)).filter(Number.isFinite));

export function isOn(t: Timings, key: string): boolean {
  if (key === 'announce') return t.onAnnounce;
  if (key === 'live') return t.onLive;
  return t.remindMinutes.includes(Number(key));
}

export function customTimes(t: Timings): CustomTime[] {
  return t.remindMinutes
    .filter((m) => !PRESET_MINUTES.has(m))
    .map((m) => (m % 1440 === 0 ? { amount: m / 1440, unit: 'days' } : { amount: m / 60, unit: 'hours' }));
}

export function parseTimings(form: FormData): Timings {
  const picked = new Set(form.getAll('timing').map(String));
  const minutes = [...picked].filter((k) => PRESET_MINUTES.has(Number(k))).map(Number);
  const units = form.getAll('custom_unit').map(String);

  form.getAll('custom_amount').forEach((value, i) => {
    const amount = Number(value);
    const unit = units[i];
    if (!Number.isInteger(amount) || amount <= 0 || !Object.hasOwn(CUSTOM_UNITS, unit)) return;
    const custom = amount * CUSTOM_UNITS[unit as CustomTime['unit']];
    if (custom <= CUSTOM_MAX_MINUTES) minutes.push(custom);
  });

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

export function timingLabels(t: Timings): string[] {
  return [
    ...(t.onAnnounce ? ['when posted'] : []),
    ...t.remindMinutes.map(shortMinutes),
    ...(t.onLive ? ['when live'] : []),
  ];
}
