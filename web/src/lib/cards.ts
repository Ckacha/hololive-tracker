import { parseTimings, timingLabels, type Timings } from './timings';

export const SOURCES = [
  { key: 'self', label: 'Self channel', phrase: 'their own channel', hint: 'streams on their own channel' },
  { key: 'title', label: 'Named in title', phrase: 'titles that name them', hint: "someone else's stream with their name in the title" },
  { key: 'mention', label: 'Channel mention', phrase: 'any stream that mentions them', hint: "any stream that mentions them, even if they aren't on it" },
] as const;

export const TYPES = [
  { key: 'livestream', label: 'Livestream', phrase: 'livestreams', hint: 'live and upcoming streams' },
  { key: 'premiere', label: 'Premiere', phrase: 'premieres', hint: 'scheduled songs and covers' },
  { key: 'video', label: 'Video', phrase: 'videos', hint: 'normal uploads' },
  { key: 'short', label: 'Short', phrase: 'shorts', hint: 'YouTube Shorts' },
] as const;

export const TOPICS = [
  { key: 'karaoke', label: 'Karaoke', phrase: 'karaoke' },
  { key: 'unarchived_karaoke', label: 'Unarchived karaoke', phrase: 'unarchived karaoke' },
  { key: 'collab', label: 'Collab', phrase: 'collabs' },
  { key: 'music', label: 'Original song / cover', phrase: 'songs and covers' },
  { key: 'members_only', label: 'Members-only', phrase: 'members-only' },
  { key: '3d', label: '3D', phrase: '3D' },
] as const;

export const SEND_TO = [
  { key: 'slack', label: 'Slack DM', phrase: 'Slack DM' },
  { key: 'push', label: 'Browser notification', phrase: 'browser notification' },
  { key: 'email', label: 'Email', phrase: 'email' },
  { key: 'calendar', label: 'Google Calendar', phrase: 'Google Calendar' },
] as const;

type Option = { key: string; label: string; phrase: string };

export interface CardInput {
  name: string;
  everyone: boolean;
  members: string[];
  sources: string[];
  types: string[];
  topics: string[];
  includeWords: string[];
  excludeWords: string[];
  timings: Timings;
  sendTo: string[];
}

export interface Card extends CardInput {
  id: number;
  paused: boolean;
}

export const NEW_CARD: CardInput = {
  name: '',
  everyone: false,
  members: [],
  sources: ['self'],
  types: ['livestream'],
  topics: [],
  includeWords: [],
  excludeWords: [],
  timings: { onAnnounce: false, onLive: true, remindMinutes: [] },
  sendTo: ['slack'],
};

const NAME_MAX = 80;
const WORDS_MAX = 20;

const andList = new Intl.ListFormat('en', { type: 'conjunction' });
const orList = new Intl.ListFormat('en', { type: 'disjunction' });
const phrasesOf = (options: readonly Option[], keys: string[]) =>
  options.filter((o) => keys.includes(o.key)).map((o) => o.phrase);

export const hasTimed = (c: CardInput) => c.types.some((t) => t === 'livestream' || t === 'premiere');
export const hasUploads = (c: CardInput) => c.types.some((t) => t === 'video' || t === 'short');
const hasTimings = (t: Timings) => t.onAnnounce || t.onLive || t.remindMinutes.length > 0;

function parseWords(value: FormDataEntryValue | null): string[] {
  const words = String(value ?? '').split(/[,、，\n]/).map((w) => w.trim().slice(0, NAME_MAX)).filter(Boolean);
  return [...new Set(words)].slice(0, WORDS_MAX);
}

export function parseCard(form: FormData, knownMembers: Set<string>): CardInput {
  const picked = (name: string, options: readonly Option[]) => {
    const values = form.getAll(name).map(String);
    return options.map((o) => o.key).filter((k) => values.includes(k));
  };
  return {
    name: String(form.get('name') ?? '').trim().slice(0, NAME_MAX),
    everyone: form.get('who') === 'everyone',
    members: [...new Set(form.getAll('member').map(String))].filter((id) => knownMembers.has(id)),
    sources: picked('source', SOURCES),
    types: picked('type', TYPES),
    topics: picked('topic', TOPICS),
    includeWords: parseWords(form.get('include_words')),
    excludeWords: parseWords(form.get('exclude_words')),
    timings: parseTimings(form),
    sendTo: picked('send_to', SEND_TO),
  };
}

export function cardErrors(c: CardInput): string[] {
  const errors: string[] = [];
  if (!c.everyone && c.members.length === 0) errors.push('Pick at least one member, or choose Everyone.');
  if (c.sources.length === 0) errors.push('Pick where to look: self channel, named in title or channel mention.');
  if (c.types.length === 0) errors.push('Pick at least one type, like livestream or video.');
  if (hasTimed(c) && !hasTimings(c.timings)) errors.push('Pick at least one time for livestreams and premieres.');
  if (c.sendTo.length === 0) errors.push('Pick how to send it, like Slack DM or browser notification.');
  if (!hasTimed(c) && hasUploads(c) && c.sendTo.length === 1 && c.sendTo[0] === 'calendar') {
    errors.push('Google Calendar only works for livestreams and premieres. Pick another way to send videos and shorts.');
  }
  return errors;
}

export function cardTitle(c: CardInput, nameOf: (id: string) => string): string {
  if (c.name) return c.name;
  if (c.everyone) return 'Everyone';
  const names = c.members.slice(0, 2).map(nameOf).join(', ');
  return c.members.length > 2 ? `${names} +${c.members.length - 2}` : names;
}

export const PARTS = ['what', 'who', 'where', 'when', 'how', 'only'] as const;
export type Part = (typeof PARTS)[number];

export const PART_PROMPTS: Record<Part, string> = {
  what: 'pick a type',
  who: 'pick members',
  where: 'pick where to look',
  when: 'pick a time',
  how: 'pick how to send it',
  only: '+ add a filter',
};

const NAMES_SHOWN = 3;

function whenPhrase(c: CardInput): string {
  if (!hasTimed(c)) return hasUploads(c) ? 'as soon as it\'s posted' : '';
  const times = andList.format(timingLabels(c.timings));
  return times && hasUploads(c) ? `${times} (uploads right away)` : times;
}

export function cardPhrases(c: CardInput, nameOf: (id: string) => string): Record<Part, string> {
  const names = c.members.slice(0, NAMES_SHOWN).map(nameOf);
  if (c.members.length > NAMES_SHOWN) names.push(`${c.members.length - NAMES_SHOWN} more`);
  const quoted = (words: string[]) => orList.format(words.map((w) => `“${w}”`));
  const filters = [
    orList.format(phrasesOf(TOPICS, c.topics)),
    c.includeWords.length ? `with ${quoted(c.includeWords)} in the title` : '',
    c.excludeWords.length ? `without ${quoted(c.excludeWords)} in the title` : '',
  ].filter(Boolean).join(', ');
  return {
    what: andList.format(phrasesOf(TYPES, c.types)),
    who: c.everyone ? 'everyone' : andList.format(names),
    where: andList.format(phrasesOf(SOURCES, c.sources)),
    when: whenPhrase(c),
    how: andList.format(phrasesOf(SEND_TO, c.sendTo)),
    only: filters && `Only ${filters}`,
  };
}