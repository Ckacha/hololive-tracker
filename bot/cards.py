import re
import sqlite3

from dataclasses import dataclass
from datetime import datetime
from bot.config import ORG
from bot.holodex import KARAOKE_WORDS, channel_name, contains_any, is_unarchived, parse_time, video_type

MEMBERS_ONLY_WORDS = ["members only", "member only", "membership", "メン限", "メンバー限定", "メンバーシップ限定"]
UNLISTED_GROUPS = ("HOLOSTARS", "Official", "Misc", "mekPark")
GENERIC_NAME_WORDS = {"ホロライブ", "チャンネル", "ちゃんねる", "公式"}
JAPANESE_RUN = re.compile(r"[぀-ヿ㐀-鿿々ー]{2,}")

TOPICS = {
    "karaoke": lambda v: is_singing(v),
    "unarchived_karaoke": lambda v: is_singing(v) and is_unarchived(v),
    "collab": lambda v: bool(v.get("mentions")),
    "music": lambda v: v.get("topic_id") in ("Original_Song", "Music_Cover"),
    "members_only": lambda v: v.get("topic_id") == "membersonly" or contains_any(v.get("title", ""), MEMBERS_ONLY_WORDS),
    "3d": lambda v: v.get("topic_id") == "3D_Stream",
}


def is_singing(video: dict) -> bool:
    return video.get("topic_id") == "singing" or contains_any(video.get("title", ""), KARAOKE_WORDS)


def split_list(text: str | None) -> list[str]:
    return [part.strip() for part in (text or "").split(",") if part.strip()]


@dataclass(frozen=True)
class Card:
    user_id: str
    name: str
    everyone: bool
    members: frozenset[str]
    sources: frozenset[str]
    types: frozenset[str]
    topics: frozenset[str]
    include_words: list[str]
    exclude_words: list[str]
    announce: bool
    live: bool
    minutes: list[int]
    send_to: frozenset[str]
    updated_at: datetime

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Card":
        return cls(
            user_id=row["user_id"],
            name=row["name"],
            everyone=row["everyone"] == 1,
            members=frozenset(split_list(row["members"])),
            sources=frozenset(split_list(row["sources"])),
            types=frozenset(split_list(row["types"])),
            topics=frozenset(split_list(row["topics"])),
            include_words=split_list(row["include_words"]),
            exclude_words=split_list(row["exclude_words"]),
            announce=row["on_announce"] == 1,
            live=row["on_live"] == 1,
            minutes=[int(m) for m in split_list(row["remind_minutes"])],
            send_to=frozenset(split_list(row["send_to"])),
            updated_at=parse_time(row["updated_at"]),
        )

    def follows(self, channel: dict) -> bool:
        if not self.everyone:
            return channel.get("id") in self.members
        group = channel.get("suborg") or ""
        return channel.get("org") == ORG and not any(g in group for g in UNLISTED_GROUPS)


def named_in_title(channel: dict, title: str) -> bool:
    english = channel.get("english_name") or ""
    words = [w for w in re.findall(r"[^\W_]+", english) if len(w) >= 3]
    if any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", title, re.IGNORECASE) for w in [english, *words] if w):
        return True
    japanese = [w for w in JAPANESE_RUN.findall(channel.get("name") or "") if w not in GENERIC_NAME_WORDS]
    return any(w in title for w in japanese)


def passes_filters(card: Card, video: dict) -> bool:
    title = video.get("title", "")
    return (
        video_type(video) in card.types
        and (not card.topics or any(TOPICS[t](video) for t in card.topics if t in TOPICS))
        and (not card.include_words or contains_any(title, card.include_words))
        and not contains_any(title, card.exclude_words)
    )


def match(card: Card, video: dict) -> list[str] | None:
    if not passes_filters(card, video):
        return None
    host = video.get("channel", {})
    if "self" in card.sources and card.follows(host):
        return []
    guests = [m for m in video.get("mentions") or [] if m.get("id") != host.get("id") and card.follows(m)]
    if "mention" not in card.sources:
        guests = [m for m in guests if "title" in card.sources and named_in_title(m, video.get("title", ""))]
    return [channel_name({"channel": m}) for m in guests] or None