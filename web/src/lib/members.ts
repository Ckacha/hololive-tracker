import { HOLODEX_API_KEY, ORG } from './env';

export interface Member {
  id: string;
  name: string;
  channelName: string;
  photo?: string;
}

export interface MemberGroup {
  name: string;
  members: Member[];
}

const CACHE_MS = 6 * 60 * 60 * 1000;
let cache: { at: number; groups: MemberGroup[] } | undefined;

interface HolodexChannel {
  id: string;
  name: string;
  english_name?: string | null;
  group?: string | null;
  photo?: string | null;
  inactive?: boolean;
}

async function fetchChannels(): Promise<HolodexChannel[]> {
  const all: HolodexChannel[] = [];
  for (let offset = 0; offset < 1000; offset += 50) {
    const params = new URLSearchParams({ org: ORG, type: 'vtuber', limit: '50', offset: String(offset) });
    const res = await fetch(`https://holodex.net/api/v2/channels?${params}`, {
      headers: { 'X-APIKEY': HOLODEX_API_KEY, 'User-Agent': 'hololive-tracker' },
    });
    if (!res.ok) throw new Error(`Holodex channels: HTTP ${res.status}`);
    const page = (await res.json()) as HolodexChannel[];
    all.push(...page);
    if (page.length < 50) break;
  }
  return all;
}

const NON_TALENT_GROUPS = new Set(['Official', 'Misc', 'mekPark']);

function isListed(group: string | null | undefined): group is string {
  return !!group && !NON_TALENT_GROUPS.has(group) && !group.startsWith('HOLOSTARS');
}

export async function getMemberGroups(): Promise<MemberGroup[]> {
  if (cache && Date.now() - cache.at < CACHE_MS) return cache.groups;

  const byGroup = new Map<string, Member[]>();
  for (const c of await fetchChannels()) {
    if (c.inactive) continue; 
    if (!isListed(c.group)) continue;
    const list = byGroup.get(c.group) ?? [];
    list.push({
      id: c.id,
      name: c.english_name || c.name,
      channelName: c.name,
      photo: c.photo?.replace(/=s\d+-/, '=s88-') ?? undefined,
    });
    byGroup.set(c.group, list);
  }

  const groups = [...byGroup.entries()]
    .map(([name, members]) => ({ name, members: members.sort((a, b) => a.name.localeCompare(b.name)) }))
    .sort((a, b) => a.name.localeCompare(b.name));

  cache = { at: Date.now(), groups };
  return groups;
}

/** Channel ID to name. Empty if Holodex is down, so pages can still load. */
export async function memberNames(): Promise<Map<string, string>> {
  const groups = await getMemberGroups().catch((e) => {
    console.error(e);
    return [] as MemberGroup[];
  });
  return new Map(groups.flatMap((g) => g.members.map((m) => [m.id, m.name] as const)));
}
