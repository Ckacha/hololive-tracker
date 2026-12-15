import type { Prefs } from './db';
import { describeTimings, type Timings } from './timings';

export type Change =
  | { action: 'timings' }
  | { action: 'member_timings' | 'add' | 'remove'; member: string };

function dmLine(name: string, t: Timings): string {
  return describeTimings(t) === 'no DMs' ? `You won't get DMs about ${name}.` : `You'll get DMs about ${name} ${describeTimings(t)}.`;
}

export function confirmation(change: Change, prefs: Prefs, nameOf: (id: string) => string): string {
  const timingsOf = (id: string) => prefs.watches.find((w) => w.channelId === id)?.timings ?? prefs.defaults;

  switch (change.action) {
    case 'timings': {
      const onDefault = prefs.watches.filter((w) => !w.timings).map((w) => nameOf(w.channelId)).sort((a, b) => a.localeCompare(b));
      return onDefault.length === 0
        ? 'Saved. No members use these times yet; add some on the right.'
        : `Saved. ${dmLine(onDefault.join(', '), prefs.defaults)}`;
    }
    case 'member_timings':
      return `Saved. ${dmLine(nameOf(change.member), timingsOf(change.member))}`;
    case 'add':
      return `Added ${nameOf(change.member)}. ${dmLine(nameOf(change.member), timingsOf(change.member))}`;
    case 'remove':
      return `Removed ${nameOf(change.member)}. No more DMs about them.`;
  }
}
