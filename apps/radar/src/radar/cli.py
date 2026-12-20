from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import typer

from .china_gap import check_china_gap
from .config import load_sources_config
from .fetchers.reddit import fetch_reddit_candidates
from .fetchers.web import (
    fetch_aihot_candidates,
    fetch_extra_info_gap_sources,
    fetch_x_list_candidates,
)
from .models import RawCandidate
from .scorer import heuristic_score, try_llm_rerank

app = typer.Typer(help="Vibe Media Factory 热点信息差雷达 CLI")


@app.callback()
def _root() -> None:
    """热点信息差雷达命令组."""


def _schema_path() -> Path:
    return Path(__file__).resolve().parents[4] / "schemas" / "topic_brief.schema.json"


def deduplicate_candidates(candidates: list[RawCandidate]) -> list[RawCandidate]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    result: list[RawCandidate] = []
    for cand in sorted(candidates, key=lambda c: (c.score + c.comments * 2 + c.bookmarks * 2), reverse=True):
        norm_title = " ".join(cand.title.lower().split())
        if cand.source_url in seen_urls or norm_title in seen_titles:
            continue
        seen_urls.add(cand.source_url)
        seen_titles.add(norm_title)
        result.append(cand)
    return result


def render_markdown_brief(brief: dict[str, Any], warnings: list[str]) -> str:
    lines = [
        f"# Vibe Coding 每日信息差热点简报 ({brief['generated_at']})",
        "",
        f"- 扫描窗口：近 {brief['window_hours']} 小时",
        f"- 去重候选总数：{brief['total_candidates']} 条",
        f"- 输出 Top {len(brief['top_topics'])} 选题",
        "",
    ]
    for idx, topic in enumerate(brief["top_topics"], start=1):
        sc = topic["scores"]
        gap = topic["china_gap"]
        eng = topic["engagement"]
        lines.extend([
            f"## {idx}. [{topic['track']} 赛道 | {gap['window']} | {sc['weighted_total']:.2f}分] {topic['title']}",
            "",
            f"- **来源**：`{topic['source']}` · `{topic['subreddit_or_author']}` · {topic['source_url']}",
            f"- **热度**：赞 `{eng['score']}` / 评论 `{eng['comments']}`（争议比 `{eng['comment_ratio']:.2f}`）",
            f"- **国内时差查重**：B站 7日 `{gap['bilibili_count_7d']}` 条 · 小红书 7日 `{gap['xhs_count_7d']}` 条（乘数 `×{gap['multiplier']}`）",
            f"- **四维评分**：争议 `{sc['controversy']}` | 痛点/搞钱 `{sc['pain_or_money']}` | 可演示度 `{sc['visual_demo']}` | 国内空白 `{sc['china_gap']}`",
            f"- **3 秒暴论标题建议**：",
        ])
        for h in topic["hook_titles"]:
            lines.append(f"  - {h}")
        lines.append(f"- **主编评语**：{topic['rationale']}")
        lines.append("")

    if warnings:
        lines.append("## 采集过程告警（非致命）")
        lines.append("")
        for w in warnings[:15]:
            lines.append(f"- {w}")
        lines.append("")
    return "\n".join(lines)


def validate_brief_schema(brief: dict[str, Any]) -> None:
    schema = json.loads(_schema_path().read_text(encoding="utf-8"))
    jsonschema.validate(instance=brief, schema=schema)


@app.command("run")
def run_radar(
    out: Path = typer.Option(Path("../../.agent-tmp/daily_brief.md"), "--out", help="Markdown 输出路径"),
    json_out: Path | None = typer.Option(None, "--json-out", help="JSON 输出路径（默认同目录 .json）"),
    config: Path | None = typer.Option(None, "--config", help="sources.yaml 路径"),
    dry_run: bool = typer.Option(False, "--dry-run", help="跳过外部 LLM/Webhook 写操作，真实拉取公开源并产出报告"),
) -> None:
    cfg = load_sources_config(config)
    warnings: list[str] = []

    with httpx.Client(follow_redirects=True) as client:
        reddit_items, r_errs = fetch_reddit_candidates(client, cfg["reddit"])
        warnings.extend(r_errs)

        aihot_items, a_errs = fetch_aihot_candidates(client, cfg["aihot"])
        warnings.extend(a_errs)

        extra_items, e_errs = fetch_extra_info_gap_sources(client, cfg.get("extra_sources") or {})
        warnings.extend(e_errs)

        x_items, x_errs = fetch_x_list_candidates(client, cfg["x_builder_lists"])
        warnings.extend(x_errs)

        merged = deduplicate_candidates(aihot_items + extra_items + reddit_items + x_items)
        if not merged:
            typer.echo("ERROR: Zero candidates collected from all sources:", err=True)
            for w in warnings:
                typer.echo(f"  - {w}", err=True)
            raise typer.Exit(code=1)

        top_n = int(cfg["scoring"].get("top_n_for_llm", 25))
        output_top_k = int(cfg["scoring"].get("output_top_k", 5))
        weights = cfg["scoring"]["weights"]

        scored_topics: list[dict[str, Any]] = []
        for cand in merged[:top_n]:
            primary_kw = cand.keywords[0] if cand.keywords else cand.title[:20]
            gap, g_errs = check_china_gap(client, primary_kw, cfg["china_gap"], dry_run=dry_run)
            warnings.extend(g_errs)

            score, hooks, rationale = heuristic_score(cand, gap, weights)
            engagement: dict[str, Any] = {
                "score": cand.score,
                "comments": cand.comments,
                "comment_ratio": cand.comment_ratio,
            }
            if cand.bookmarks > 0:
                engagement["bookmarks"] = cand.bookmarks

            scored_topics.append({
                "id": cand.id,
                "title": cand.title,
                "source": cand.source,
                "source_url": cand.source_url,
                "subreddit_or_author": cand.subreddit_or_author,
                "track": cand.track,
                "summary": (cand.body_text[:280] or cand.title).strip(),
                "keywords": cand.keywords[:5],
                "engagement": engagement,
                "china_gap": {
                    "window": gap.window,
                    "bilibili_count_7d": gap.bilibili_count_7d,
                    "xhs_count_7d": gap.xhs_count_7d,
                    "multiplier": gap.multiplier,
                },
                "scores": {
                    "controversy": score.controversy,
                    "pain_or_money": score.pain_or_money,
                    "visual_demo": score.visual_demo,
                    "china_gap": score.china_gap,
                    "weighted_total": score.weighted_total,
                },
                "hook_titles": hooks,
                "rationale": rationale,
            })

        scored_topics.sort(key=lambda t: t["scores"]["weighted_total"], reverse=True)
        top_topics = scored_topics[:output_top_k]

        if not dry_run:
            try_llm_rerank(client, top_topics)

    brief = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_hours": 24,
        "total_candidates": len(merged),
        "top_topics": top_topics,
    }
    validate_brief_schema(brief)

    out_path = out.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_markdown_brief(brief, warnings), encoding="utf-8")

    j_path = (json_out or out_path.with_suffix(".json")).resolve()
    j_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")

    typer.echo(f"OK: {len(top_topics)}/{len(merged)} topics written to {out_path} & {j_path}")


if __name__ == "__main__":
    app()
