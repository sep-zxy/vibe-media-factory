from __future__ import annotations

import json
import math
import os
from typing import Any

import httpx

from .models import ChinaGapResult, FourDimScore, RawCandidate

CONTROVERSY_HINTS = (
    "stop", "don't", "never", "dead", "wrong", "myth", "failed", "ruined",
    "broke", "trash", "overrated", "unpopular", "truth", "scam", "vs",
)
MONEY_PAIN_HINTS = (
    "$", "mrr", "arr", "revenue", "paid", "saas", "clients", "profit",
    "hours", "bug", "crash", "cost", "token", "bill", "free", "solo",
)
VISUAL_DEMO_HINTS = (
    "demo", "video", "cli", "terminal", "workflow", "agent", "cursor",
    "claude", "github", "ui", "mcp", "git", "benchmark", "speed",
)


def heuristic_score(
    candidate: RawCandidate,
    gap: ChinaGapResult,
    weights: dict[str, float],
) -> tuple[FourDimScore, list[str], str]:
    text = f"{candidate.title} {candidate.body_text}".lower()

    # 1. 反直觉争议度
    c_hits = sum(1 for k in CONTROVERSY_HINTS if k in text)
    controversy = min(10.0, round(3.5 + min(candidate.comment_ratio * 6.0, 4.0) + c_hits * 1.1, 2))

    # 2. 泛受众痛点/搞钱关联度
    m_hits = sum(1 for k in MONEY_PAIN_HINTS if k in text)
    track_bonus = 1.5 if candidate.track == "A" else 0.8
    pain_or_money = min(10.0, round(3.5 + track_bonus + m_hits * 1.1 + min(math.log10(candidate.score + 10), 2.5), 2))

    # 3. 实录视觉可演示度
    v_hits = sum(1 for k in VISUAL_DEMO_HINTS if k in text)
    media_bonus = 2.0 if candidate.has_media_or_code else 0.0
    visual_demo = min(10.0, round(3.5 + media_bonus + v_hits * 1.0, 2))

    # 4. 国内空白度
    gap_base = {"WINDOW_GOLD": 9.2, "WINDOW_SILVER": 6.5, "RED_OCEAN": 2.5}[gap.window]

    raw_weighted = (
        weights["controversy"] * controversy
        + weights["pain_or_money"] * pain_or_money
        + weights["visual_demo"] * visual_demo
        + weights["china_gap"] * gap_base
    )
    weighted_total = round(min(15.0, raw_weighted * gap.multiplier), 2)

    score = FourDimScore(
        controversy=controversy,
        pain_or_money=pain_or_money,
        visual_demo=visual_demo,
        china_gap=gap_base,
        weighted_total=weighted_total,
    )

    kw = candidate.keywords[0] if candidate.keywords else "AI 工具"
    hook_titles = [
        f"别再傻傻手动折腾了！海外爆火的 {kw} 实战真相",
        f"国内还没人讲透：{candidate.title[:36]}（附完整实测）",
    ]
    rationale = (
        f"来源 {candidate.subreddit_or_author}（赞 {candidate.score} / 评 {candidate.comments}，"
        f"争议比 {candidate.comment_ratio:.2f}），国内窗口判定 {gap.window}（×{gap.multiplier}）。"
    )
    return score, hook_titles, rationale


def try_llm_rerank(
    client: httpx.Client,
    items: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """当环境变量提供 LLM_API_KEY + LLM_BASE_URL 时，对候选进行结构化暴论标题与评语增强。"""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini").strip()
    if not api_key or not base_url:
        return None

    compact = [
        {
            "id": it["id"],
            "title": it["title"],
            "track": it["track"],
            "china_window": it["china_gap"]["window"],
            "score": it["scores"]["weighted_total"],
        }
        for it in items
    ]
    prompt = (
        "你是中文 Vibe Coding 自媒体主编。请为以下海外技术/搞钱热点生成 JSON 数组，"
        "每项包含 id, hook_titles (2条3秒暴论中文标题), rationale (一句中文推荐理由)。\n"
        + json.dumps(compact, ensure_ascii=False)
    )
    resp = client.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "temperature": 0.4,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    by_id = {row["id"]: row for row in parsed.get("items", parsed if isinstance(parsed, list) else [])}
    for it in items:
        if it["id"] in by_id:
            row = by_id[it["id"]]
            if isinstance(row.get("hook_titles"), list) and row["hook_titles"]:
                it["hook_titles"] = [str(t) for t in row["hook_titles"][:3]]
            if isinstance(row.get("rationale"), str) and row["rationale"].strip():
                it["rationale"] = row["rationale"].strip()
    return items
