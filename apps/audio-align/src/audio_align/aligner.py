from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import jsonschema

from .models import WordToken


def _schema_path() -> Path:
    return Path(__file__).resolve().parents[4] / "schemas" / "alignment.schema.json"


def _norm_chars(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", text).lower()


def split_script_to_subtitle_chunks(script: str, max_chars: int = 16) -> list[str]:
    parts = [p.strip() for p in re.split(r"[，。！？；\n]+", script) if p.strip()]
    chunks: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            chunks.append(part)
        else:
            for i in range(0, len(part), max_chars):
                chunks.append(part[i : i + max_chars])
    return chunks or [script.strip()]


def _find_keyword_start(
    words: list[WordToken],
    keyword: str,
    beat_start: float,
    beat_end: float,
) -> float:
    norm_kw = _norm_chars(keyword)
    if not norm_kw:
        return round(beat_start, 4)

    beat_words = [w for w in words if w.end >= beat_start - 0.15 and w.start <= beat_end + 0.15]
    if not beat_words:
        return round(beat_start, 4)

    # 滑窗拼接匹配词级触发点
    concat = ""
    char_to_word_idx: list[int] = []
    for idx, tok in enumerate(beat_words):
        nt = _norm_chars(tok.w)
        for _ in nt:
            char_to_word_idx.append(idx)
        concat += nt

    pos = concat.find(norm_kw)
    if pos >= 0 and pos < len(char_to_word_idx):
        return round(beat_words[char_to_word_idx[pos]].start, 4)

    # 尝试匹配关键词的前2个字符
    if len(norm_kw) >= 2:
        pos2 = concat.find(norm_kw[:2])
        if pos2 >= 0 and pos2 < len(char_to_word_idx):
            return round(beat_words[char_to_word_idx[pos2]].start, 4)

    # 按比例回退到 beat 内合理位置（显式保证在 [beat_start, beat_end] 内）
    return round(beat_start + (beat_end - beat_start) * 0.35, 4)


def build_alignment_payload(
    *,
    episode_id: str,
    audio_file_rel: str,
    duration_sec: float,
    total_frames: int,
    rms_60fps: list[float],
    words: list[WordToken],
    storyboard: dict[str, Any],
    fps: int = 60,
) -> dict[str, Any]:
    if not words:
        raise ValueError("Cannot build alignment from empty words list.")
    if abs(total_frames / float(fps) - duration_sec) >= 0.03:
        raise ValueError(
            f"Frame count drift exceeds 30ms: total_frames={total_frames}, duration_sec={duration_sec}"
        )

    sb_beats: list[dict[str, Any]] = storyboard["beats"]
    char_counts = [max(1, len(_norm_chars(b["spoken_script"]))) for b in sb_beats]
    total_script_chars = sum(char_counts)

    # 将 clean words 依脚本字数比例 + 真实词边界单调切分到每个 beat
    word_cum_chars: list[int] = []
    acc = 0
    for w in words:
        acc += max(1, len(_norm_chars(w.w)))
        word_cum_chars.append(acc)
    total_word_chars = max(1, acc)

    aligned_beats: list[dict[str, Any]] = []
    beat_time_map: dict[str, tuple[float, float]] = {}
    cur_word_idx = 0
    script_acc = 0

    for b_idx, sb in enumerate(sb_beats):
        script_acc += char_counts[b_idx]
        target_ratio = script_acc / float(total_script_chars)

        if b_idx == len(sb_beats) - 1:
            end_word_idx = len(words) - 1
        else:
            target_w_chars = target_ratio * total_word_chars
            end_word_idx = cur_word_idx
            while end_word_idx < len(words) - 1 and word_cum_chars[end_word_idx] < target_w_chars:
                end_word_idx += 1
            # 留给后续 beat 至少 1 个词
            max_allowed = len(words) - (len(sb_beats) - b_idx)
            end_word_idx = max(cur_word_idx, min(end_word_idx, max_allowed))

        b_start = 0.0 if b_idx == 0 else round(words[cur_word_idx].start, 4)
        b_end = round(duration_sec, 4) if b_idx == len(sb_beats) - 1 else round(words[end_word_idx].end, 4)
        if b_end <= b_start:
            b_end = round(min(duration_sec, b_start + 0.1), 4)

        beat_time_map[sb["beat_id"]] = (b_start, b_end)

        # 生成该 beat 的字幕行时间戳
        chunks = split_script_to_subtitle_chunks(sb["spoken_script"])
        chunk_weights = [max(1, len(_norm_chars(c))) for c in chunks]
        cw_total = sum(chunk_weights)
        sub_lines: list[dict[str, Any]] = []
        t_cursor = b_start
        for c_idx, chunk in enumerate(chunks):
            if c_idx == len(chunks) - 1:
                t_next = b_end
            else:
                t_next = round(t_cursor + (b_end - b_start) * (chunk_weights[c_idx] / float(cw_total)), 4)
            sub_lines.append({
                "text": chunk,
                "start": round(t_cursor, 4),
                "end": round(max(t_next, t_cursor + 0.05), 4),
            })
            t_cursor = t_next

        # 生成 cue_points
        cue_points: dict[str, float] = {}
        for cue_name, kw in (sb.get("cue_keywords") or {}).items():
            cue_points[cue_name] = _find_keyword_start(words, kw, b_start, b_end)

        xhs_peak = round(b_start + (b_end - b_start) * 0.68, 4)
        aligned_beats.append({
            "beat_id": sb["beat_id"],
            "track": sb["track"],
            "start": b_start,
            "end": b_end,
            "emotion": sb["emotion"],
            "xhs_peak_snapshot_sec": xhs_peak,
            "subtitle_lines": sub_lines,
            "cue_points": cue_points,
        })
        cur_word_idx = min(end_word_idx + 1, len(words) - 1)

    # 抖音裁剪区间
    dy_beats = storyboard.get("douyin_clip_beats") or [sb_beats[0]["beat_id"]]
    dy_starts = [beat_time_map[bid][0] for bid in dy_beats if bid in beat_time_map]
    dy_ends = [beat_time_map[bid][1] for bid in dy_beats if bid in beat_time_map]
    dy_range = [
        round(min(dy_starts) if dy_starts else 0.0, 4),
        round(max(dy_ends) if dy_ends else duration_sec, 4),
    ]

    payload = {
        "episode_id": episode_id,
        "audio_file": audio_file_rel,
        "duration_sec": round(duration_sec, 4),
        "fps": fps,
        "total_frames": total_frames,
        "douyin_clip_range_sec": dy_range,
        "words": [{"w": w.w, "start": round(w.start, 4), "end": round(w.end, 4)} for w in words],
        "beats": aligned_beats,
        "rms_60fps": rms_60fps,
    }
    validate_alignment_schema(payload)
    return payload


def validate_alignment_schema(payload: dict[str, Any]) -> None:
    schema = json.loads(_schema_path().read_text(encoding="utf-8"))
    jsonschema.validate(instance=payload, schema=schema)
