from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .models import WordToken


class FunASREngine:
    """
    封装 FunASR paraformer-zh + fsmn-vad + ct-punc 单一模型管线，
    提取带毫秒级时间戳的字/词流。
    """

    def __init__(self, device: str = "cpu") -> None:
        from funasr import AutoModel

        self.model = AutoModel(
            model="paraformer-zh",
            vad_model="fsmn-vad",
            punc_model="ct-punc",
            device=device,
            disable_update=True,
        )

    def transcribe_words(self, wav_path: Path) -> list[WordToken]:
        if not wav_path.exists():
            raise FileNotFoundError(f"Audio file not found: {wav_path}")

        res: list[dict[str, Any]] = self.model.generate(
            input=str(wav_path),
            batch_size_s=120,
            return_raw_text=True,
            timestamp=True,
        )
        if not res:
            raise RuntimeError(f"FunASR returned empty result for {wav_path}")

        item = res[0]
        timestamps: list[list[int]] = item.get("timestamp") or []
        raw_text = str(item.get("raw_text") or item.get("text") or "").strip()

        # FunASR paraformer-zh 的 timestamp 一一对应 raw_text 里的非空白 token（中文单字 / 英文单词）
        tokens = _tokenize_funasr_text(raw_text)
        if not timestamps:
            raise RuntimeError(
                f"FunASR did not return word timestamps for {wav_path}; keys={list(item.keys())}"
            )

        words: list[WordToken] = []
        n = min(len(tokens), len(timestamps))
        for idx in range(n):
            ts = timestamps[idx]
            start_s = round(float(ts[0]) / 1000.0, 4)
            end_s = round(max(float(ts[1]) / 1000.0, start_s + 0.02), 4)
            words.append(WordToken(w=tokens[idx], start=start_s, end=end_s))

        if not words:
            raise RuntimeError(f"Failed to align FunASR tokens ({len(tokens)}) with timestamps ({len(timestamps)})")
        return words


def _tokenize_funasr_text(text: str) -> list[str]:
    """
    将 FunASR raw_text 切分为与 timestamp 数组一一对应的 token 列表：
    每个汉字为 1 个 token，连续英文字母/数字为 1 个 token，忽略标点与空白。
    """
    cleaned = re.sub(r"[，。！？、；：“”‘’\"',.!?;:\-\(\)（）\[\]【】]", " ", text)
    return re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+", cleaned)
