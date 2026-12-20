from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import KeepSegment, WordToken

CORRECTION_MARKERS = ("不对", "重来", "重念", "说错了", "重说", "再来一遍", "打错了")


def _norm_zh(text: str) -> str:
    return re.sub(r"[\s，。！？、；：“”‘’\"',.!?;:\-\(\)（）]", "", text)


def split_into_utterances(
    words: list[WordToken],
    pause_threshold_sec: float = 0.45,
) -> list[list[WordToken]]:
    if not words:
        return []
    utterances: list[list[WordToken]] = [[words[0]]]
    for tok in words[1:]:
        prev = utterances[-1][-1]
        if tok.start - prev.end >= pause_threshold_sec:
            utterances.append([tok])
        else:
            utterances[-1].append(tok)
    return utterances


def detect_ng_takes(
    words: list[WordToken],
    pause_threshold_sec: float = 0.45,
    max_gap_for_repeat_sec: float = 8.0,
) -> tuple[list[KeepSegment], list[dict[str, object]]]:
    """
    检测口误自纠与卡壳重读废片（NG Take），仅保留最后一次完整流畅的发音区间。
    返回: (保留的音频区间列表, 被切除的 NG 记录列表)
    """
    utterances = split_into_utterances(words, pause_threshold_sec=pause_threshold_sec)
    if not utterances:
        raise ValueError("No speech words detected; cannot perform NG take removal.")

    kept_flags = [True] * len(utterances)
    dropped_log: list[dict[str, object]] = []

    # 规则 1：显式自纠锚点（如“……不对，……”）
    for i, utt in enumerate(utterances):
        text = "".join(w.w for w in utt)
        norm = _norm_zh(text)
        for marker in CORRECTION_MARKERS:
            if marker in norm:
                # 定位 marker 在 token 序列中的位置
                acc = ""
                marker_end_idx = -1
                for idx, tok in enumerate(utt):
                    acc += _norm_zh(tok.w)
                    if marker in acc:
                        marker_end_idx = idx
                        break
                if marker_end_idx >= 0:
                    if marker_end_idx < len(utt) - 1:
                        # 锚点之后同句有重说内容：裁掉锚点及之前部分
                        dropped_text = "".join(w.w for w in utt[: marker_end_idx + 1])
                        dropped_log.append({
                            "rule": "correction_marker_inline",
                            "marker": marker,
                            "dropped_text": dropped_text,
                            "start": utt[0].start,
                            "end": utt[marker_end_idx].end,
                        })
                        utterances[i] = utt[marker_end_idx + 1 :]
                    else:
                        # 整句都是废片 + 锚点（如“而是我们驱动不对”），丢弃整句
                        kept_flags[i] = False
                        dropped_log.append({
                            "rule": "correction_marker_utterance",
                            "marker": marker,
                            "dropped_text": text,
                            "start": utt[0].start,
                            "end": utt[-1].end,
                        })
                break

    # 规则 2：相邻语音段开头高度重复（卡壳重念同一句）
    active_indices = [i for i, k in enumerate(kept_flags) if k]
    for pos in range(len(active_indices) - 1):
        i = active_indices[pos]
        j = active_indices[pos + 1]
        u1 = utterances[i]
        u2 = utterances[j]
        if u2[0].start - u1[-1].end > max_gap_for_repeat_sec:
            continue
        t1 = _norm_zh("".join(w.w for w in u1))
        t2 = _norm_zh("".join(w.w for w in u2))
        if len(t1) < 3 or len(t2) < 3:
            continue
        prefix_len = min(len(t1), len(t2), 6)
        prefix_ratio = SequenceMatcher(None, t1[:prefix_len], t2[:prefix_len]).ratio()
        full_ratio = SequenceMatcher(None, t1, t2[: len(t1) + 2]).ratio()
        # 前缀高度重合且后句更长或更完整 -> 前句为卡壳 NG Take
        if (prefix_ratio >= 0.66 or full_ratio >= 0.72) and len(t2) >= len(t1):
            kept_flags[i] = False
            dropped_log.append({
                "rule": "repeated_prefix_ng",
                "prefix_ratio": round(prefix_ratio, 3),
                "dropped_text": "".join(w.w for w in u1),
                "kept_text": "".join(w.w for w in u2),
                "start": u1[0].start,
                "end": u1[-1].end,
            })

    segments: list[KeepSegment] = []
    for i, keep in enumerate(kept_flags):
        if not keep:
            continue
        utt = utterances[i]
        seg_start = max(0.0, utt[0].start - 0.04)
        seg_end = utt[-1].end + 0.05
        segments.append(KeepSegment(start=seg_start, end=seg_end, reason="kept_utterance"))

    return segments, dropped_log


def apply_vad_silence_compression(
    segments: list[KeepSegment],
    max_pause_sec: float = 0.65,
    compressed_pause_sec: float = 0.22,
) -> list[KeepSegment]:
    """
    将相邻保留段之间 > 650ms 的停顿压缩为 220ms 紧凑口播节奏。
    若相邻停顿 <= 650ms，保留原间隔（合并或按原间距留白）。
    """
    if not segments:
        return []
    result: list[KeepSegment] = []
    for idx, seg in enumerate(segments):
        cur = KeepSegment(start=seg.start, end=seg.end, pad_after_sec=0.0, reason=seg.reason)
        if idx < len(segments) - 1:
            nxt = segments[idx + 1]
            gap = nxt.start - seg.end
            if gap > max_pause_sec:
                cur.pad_after_sec = compressed_pause_sec
            elif gap > 0.02:
                cur.pad_after_sec = round(gap, 4)
        result.append(cur)
    return result
