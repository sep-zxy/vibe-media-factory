from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from distributor.analytics import (
    EpisodeMetricInput,
    aggregate_horse_race,
    connect_db,
    render_horse_race_markdown,
    upsert_metric,
)
from distributor.publisher import build_biliup_config, build_creator_draft_plan


def test_sqlite_migration_and_horse_race_aggregation(tmp_path: Path) -> None:
    db_path = tmp_path / "analytics.db"
    conn = connect_db(db_path)
    try:
        samples = [
            EpisodeMetricInput("ep01", "C", "bilibili", "72h", 42000, 62.5, 48.0, 1200, 1920, 180, 520, ["求工作流", "求提示词"]),
            EpisodeMetricInput("ep02", "A", "douyin", "72h", 35000, 54.0, 39.0, 900, 720, 110, 290, ["求源码"]),
            EpisodeMetricInput("ep03", "B", "xiaohongshu", "72h", 28000, 49.0, 44.0, 800, 1200, 95, 310, ["求配置", "怎么装", "求教程"]),
        ]
        for s in samples:
            upsert_metric(conn, s)

        # 验证 VIRTUAL GENERATED COLUMN fav_like_ratio = 1920 / 1200 = 1.6
        row = conn.execute(
            "SELECT fav_like_ratio FROM episode_metrics WHERE episode_id='ep01'"
        ).fetchone()
        assert row is not None
        assert abs(row["fav_like_ratio"] - 1.6) < 1e-6

        # 验证非法 track 触发 CHECK 约束
        with pytest.raises(sqlite3.IntegrityError):
            upsert_metric(
                conn,
                EpisodeMetricInput("ep99", "Z", "bilibili", "72h", 10, 0.0, 0.0, 0, 0, 0, 0, []),
            )

        agg = aggregate_horse_race(conn, window="72h")
        assert len(agg) == 3
        by_track = {r["track"]: r for r in agg}
        assert by_track["C"]["is_longtail_gem"] is True
        assert by_track["A"]["is_longtail_gem"] is False

        md = render_horse_race_markdown(agg, window="72h")
        assert "赛道 C" in md
        assert "建议下周配比" in md
    finally:
        conn.close()


def test_publisher_draft_guard_and_biliup_yaml(tmp_path: Path) -> None:
    ep_dir = tmp_path / "ep01"
    dist = ep_dir / "dist"
    cards = dist / "xhs_cards"
    cards.mkdir(parents=True)
    (dist / "bilibili_16x9.mp4").write_bytes(b"fake-mp4")
    (dist / "douyin_9x16.mp4").write_bytes(b"fake-mp4")
    (cards / "card_01.png").write_bytes(b"fake-png")

    meta = {
        "episode_id": "ep01",
        "title": "AI 时代不用学 Git",
        "track": "C",
        "artifacts": {
            "bilibili_mp4": "bilibili_16x9.mp4",
            "douyin_mp4": "douyin_9x16.mp4",
            "xhs_cards": ["xhs_cards/card_01.png"],
        },
        "publish_copy": {
            "bilibili": {"title": "B站标题", "tags": ["Git", "AI"], "desc": "简介"},
            "douyin": {"title": "抖音标题", "tags": ["AI编程"], "comment_hook": "评论钩子"},
            "xiaohongshu": {"title": "小红书标题", "tags": ["VibeCoding"], "comment_hook": "扣存档"},
        },
    }
    (dist / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    bili_yaml = build_biliup_config(ep_dir, meta, tmp_path / "biliup.yaml")
    assert bili_yaml.exists()
    assert "B站标题" in bili_yaml.read_text(encoding="utf-8")

    # 新号未满15期开启 auto_publish 必须拒绝
    with pytest.raises(ValueError, match="Safety guard"):
        build_creator_draft_plan(ep_dir, meta, "douyin", auto_publish=True, published_episodes_count=3)

    plan = build_creator_draft_plan(ep_dir, meta, "xiaohongshu", auto_publish=False)
    assert plan["mode"] == "save_draft_only"
    assert len(plan["media_files"]) == 1
