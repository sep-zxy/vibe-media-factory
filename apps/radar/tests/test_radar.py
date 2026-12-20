from __future__ import annotations

from datetime import datetime, timezone

import pytest

from radar.china_gap import classify_china_gap
from radar.cli import deduplicate_candidates, validate_brief_schema
from radar.fetchers.reddit import parse_reddit_listing
from radar.fetchers.web import parse_aihot_html
from radar.scorer import heuristic_score

SAMPLE_REDDIT_JSON = {
    "kind": "Listing",
    "data": {
        "children": [
            {
                "kind": "t3",
                "data": {
                    "id": "abc123",
                    "title": "Stop using raw git commands with Cursor - built a $4k MRR safety wrapper",
                    "permalink": "/r/cursor/comments/abc123/stop_using_raw_git/",
                    "selftext": "My agent ruined 10 commits overnight. Here is the CLI workflow demo.",
                    "score": 142,
                    "num_comments": 68,
                    "stickied": False,
                    "over_18": False,
                    "is_video": True,
                },
            },
            {
                "kind": "t3",
                "data": {
                    "id": "low001",
                    "title": "Tiny question about font size",
                    "permalink": "/r/cursor/comments/low001/tiny/",
                    "selftext": "",
                    "score": 12,
                    "num_comments": 2,
                    "stickied": False,
                    "over_18": False,
                },
            },
            {
                "kind": "t3",
                "data": {
                    "id": "hotdebate",
                    "title": "Unpopular opinion: Claude Code agents break legacy repos",
                    "permalink": "/r/cursor/comments/hotdebate/unpopular/",
                    "selftext": "High controversy discussion",
                    "score": 30,
                    "num_comments": 25,
                    "stickied": False,
                    "over_18": False,
                },
            },
        ]
    },
}

SAMPLE_AIHOT_HTML = """
<html><body>
  <main>
    <article><a href="https://github.com/heygen-com/hyperframes">HyperFrames: Code-driven HTML5 + GSAP video rendering engine</a></article>
    <article><a href="https://example.com/short">short</a></article>
  </main>
</body></html>
"""


def test_parse_reddit_listing_thresholds() -> None:
    items = parse_reddit_listing(SAMPLE_REDDIT_JSON, subreddit="cursor", track="B")
    ids = {it.id for it in items}
    assert "reddit_abc123" in ids
    assert "reddit_hotdebate" in ids  # score < 50 但 comment_ratio = 25/30 = 0.83 >= 0.35
    assert "reddit_low001" not in ids


def test_parse_aihot_html_extracts_valid_links() -> None:
    items = parse_aihot_html(SAMPLE_AIHOT_HTML)
    assert len(items) == 1
    assert "HyperFrames" in items[0].title
    assert items[0].source == "aihot"


def test_china_gap_classification_and_scoring_schema() -> None:
    gap_cfg = {
        "gold_max_hits": 2,
        "silver_max_hits": 10,
        "gold_multiplier": 1.3,
        "silver_multiplier": 1.0,
        "red_ocean_multiplier": 0.65,
    }
    gold = classify_china_gap(1, 0, gap_cfg)
    assert gold.window == "WINDOW_GOLD" and gold.multiplier == 1.3
    silver = classify_china_gap(4, 3, gap_cfg)
    assert silver.window == "WINDOW_SILVER" and silver.multiplier == 1.0
    red = classify_china_gap(12, 2, gap_cfg)
    assert red.window == "RED_OCEAN" and red.multiplier == 0.65

    items = deduplicate_candidates(parse_reddit_listing(SAMPLE_REDDIT_JSON, "cursor", "B"))
    cand = items[0]
    weights = {"controversy": 0.3, "pain_or_money": 0.3, "visual_demo": 0.2, "china_gap": 0.2}
    sc, hooks, rationale = heuristic_score(cand, gold, weights)

    brief = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_hours": 24,
        "total_candidates": len(items),
        "top_topics": [
            {
                "id": cand.id,
                "title": cand.title,
                "source": cand.source,
                "source_url": cand.source_url,
                "subreddit_or_author": cand.subreddit_or_author,
                "track": cand.track,
                "summary": cand.body_text or cand.title,
                "keywords": cand.keywords,
                "engagement": {
                    "score": cand.score,
                    "comments": cand.comments,
                    "comment_ratio": cand.comment_ratio,
                },
                "china_gap": {
                    "window": gold.window,
                    "bilibili_count_7d": gold.bilibili_count_7d,
                    "xhs_count_7d": gold.xhs_count_7d,
                    "multiplier": gold.multiplier,
                },
                "scores": {
                    "controversy": sc.controversy,
                    "pain_or_money": sc.pain_or_money,
                    "visual_demo": sc.visual_demo,
                    "china_gap": sc.china_gap,
                    "weighted_total": sc.weighted_total,
                },
                "hook_titles": hooks,
                "rationale": rationale,
            }
        ],
    }
    validate_brief_schema(brief)


def test_parse_reddit_invalid_payload_raises() -> None:
    with pytest.raises(ValueError):
        parse_reddit_listing({"unexpected": True}, subreddit="cursor", track="B")
