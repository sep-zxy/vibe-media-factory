from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Track = Literal["A", "B", "C"]
SourceKind = Literal["aihot", "reddit", "x", "github", "producthunt", "lobsters", "hn"]
GapWindow = Literal["WINDOW_GOLD", "WINDOW_SILVER", "RED_OCEAN"]


@dataclass(slots=True)
class RawCandidate:
    id: str
    title: str
    source: SourceKind
    source_url: str
    subreddit_or_author: str
    track: Track
    body_text: str
    score: int
    comments: int
    bookmarks: int = 0
    has_media_or_code: bool = False
    external_url: str | None = None
    keywords: list[str] = field(default_factory=list)

    @property
    def comment_ratio(self) -> float:
        return round(self.comments / max(self.score, 1), 4)


@dataclass(slots=True)
class ChinaGapResult:
    window: GapWindow
    bilibili_count_7d: int
    xhs_count_7d: int
    multiplier: float


@dataclass(slots=True)
class FourDimScore:
    controversy: float
    pain_or_money: float
    visual_demo: float
    china_gap: float
    weighted_total: float
