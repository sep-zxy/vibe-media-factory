from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class WordToken:
    w: str
    start: float  # seconds
    end: float    # seconds


@dataclass(slots=True)
class KeepSegment:
    start: float  # seconds
    end: float    # seconds
    pad_after_sec: float = 0.0
    reason: str = "speech"
