from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any
from urllib.parse import quote

import httpx

from .models import ChinaGapResult, GapWindow


def classify_china_gap(
    bilibili_count: int,
    xhs_count: int,
    cfg: dict[str, Any],
) -> ChinaGapResult:
    total = bilibili_count + xhs_count
    gold_max = int(cfg.get("gold_max_hits", 2))
    silver_max = int(cfg.get("silver_max_hits", 10))
    if total <= gold_max:
        window: GapWindow = "WINDOW_GOLD"
        mult = float(cfg.get("gold_multiplier", 1.3))
    elif total <= silver_max:
        window = "WINDOW_SILVER"
        mult = float(cfg.get("silver_multiplier", 1.0))
    else:
        window = "RED_OCEAN"
        mult = float(cfg.get("red_ocean_multiplier", 0.65))
    return ChinaGapResult(
        window=window,
        bilibili_count_7d=bilibili_count,
        xhs_count_7d=xhs_count,
        multiplier=mult,
    )


def query_bilibili_recent_count(client: httpx.Client, keyword: str) -> int:
    url = (
        "https://api.bilibili.com/x/web-interface/search/type"
        f"?search_type=video&keyword={quote(keyword)}&order=pubdate&page=1"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://search.bilibili.com/",
    }
    resp = client.get(url, headers=headers, timeout=4.5)
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != 0:
        raise RuntimeError(f"Bilibili search API returned code={payload.get('code')}: {payload.get('message')}")
    data = payload.get("data") or {}
    return int(data.get("numResults") or 0)


def query_xhs_recent_count_via_tvly(keyword: str) -> int:
    tvly_bin = shutil.which("tvly")
    if not tvly_bin:
        return 0
    proc = subprocess.run(
        [tvly_bin, "search", f"site:xiaohongshu.com {keyword}", "--max-results", "10"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        return 0
    # 统计包含 xiaohongshu.com 的结果行
    hits = re.findall(r"https?://[^\s]*xiaohongshu\.com[^\s]*", proc.stdout)
    return len(set(hits))


def check_china_gap(
    client: httpx.Client,
    keyword: str,
    cfg: dict[str, Any],
    *,
    dry_run: bool = False,
) -> tuple[ChinaGapResult, list[str]]:
    errors: list[str] = []
    bili_count = 0
    xhs_count = 0

    try:
        bili_count = query_bilibili_recent_count(client, keyword)
    except Exception as exc:
        errors.append(f"Bilibili gap query ({keyword}): {exc}")

    if not dry_run:
        try:
            xhs_count = query_xhs_recent_count_via_tvly(keyword)
        except Exception as exc:
            errors.append(f"XHS tvly gap query ({keyword}): {exc}")

    return classify_china_gap(bili_count, xhs_count, cfg), errors
