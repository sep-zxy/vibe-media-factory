from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DDL_SQL = """
CREATE TABLE IF NOT EXISTS episode_metrics (
    episode_id TEXT NOT NULL,
    track TEXT NOT NULL CHECK (track IN ('A', 'B', 'C')),
    platform TEXT NOT NULL CHECK (platform IN ('bilibili', 'douyin', 'xiaohongshu')),
    snapshot_window TEXT NOT NULL CHECK (snapshot_window IN ('24h', '72h', '7d')),
    views INTEGER NOT NULL,
    retention_5s_pct REAL,
    completion_rate_pct REAL,
    likes INTEGER NOT NULL,
    favorites INTEGER NOT NULL,
    fav_like_ratio REAL GENERATED ALWAYS AS (CAST(favorites AS REAL) / MAX(likes, 1)) VIRTUAL,
    comments INTEGER NOT NULL,
    net_followers INTEGER NOT NULL,
    high_intent_asks_json TEXT,
    collected_at TEXT NOT NULL,
    PRIMARY KEY (episode_id, platform, snapshot_window)
);
"""


@dataclass(slots=True)
class EpisodeMetricInput:
    episode_id: str
    track: str
    platform: str
    snapshot_window: str
    views: int
    retention_5s_pct: float | None
    completion_rate_pct: float | None
    likes: int
    favorites: int
    comments: int
    net_followers: int
    high_intent_asks: list[str]
    collected_at: str | None = None


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(DDL_SQL)
    conn.commit()
    return conn


def upsert_metric(conn: sqlite3.Connection, metric: EpisodeMetricInput) -> None:
    collected_at = metric.collected_at or datetime.now(timezone.utc).isoformat()
    asks_json = json.dumps(metric.high_intent_asks, ensure_ascii=False)
    conn.execute(
        """
        INSERT INTO episode_metrics (
            episode_id, track, platform, snapshot_window,
            views, retention_5s_pct, completion_rate_pct,
            likes, favorites, comments, net_followers,
            high_intent_asks_json, collected_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(episode_id, platform, snapshot_window) DO UPDATE SET
            track = excluded.track,
            views = excluded.views,
            retention_5s_pct = excluded.retention_5s_pct,
            completion_rate_pct = excluded.completion_rate_pct,
            likes = excluded.likes,
            favorites = excluded.favorites,
            comments = excluded.comments,
            net_followers = excluded.net_followers,
            high_intent_asks_json = excluded.high_intent_asks_json,
            collected_at = excluded.collected_at
        """,
        (
            metric.episode_id,
            metric.track,
            metric.platform,
            metric.snapshot_window,
            metric.views,
            metric.retention_5s_pct,
            metric.completion_rate_pct,
            metric.likes,
            metric.favorites,
            metric.comments,
            metric.net_followers,
            asks_json,
            collected_at,
        ),
    )
    conn.commit()


def aggregate_horse_race(conn: sqlite3.Connection, window: str = "72h") -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            track,
            COUNT(DISTINCT episode_id) AS episodes,
            SUM(views) AS total_views,
            AVG(retention_5s_pct) AS avg_retention_5s,
            AVG(completion_rate_pct) AS avg_completion,
            AVG(fav_like_ratio) AS avg_fav_like_ratio,
            SUM(net_followers) AS total_followers,
            SUM(comments) AS total_comments
        FROM episode_metrics
        WHERE snapshot_window = ?
        GROUP BY track
        ORDER BY track ASC
        """,
        (window,),
    ).fetchall()

    # 统计高意图评论密度
    ask_rows = conn.execute(
        "SELECT track, high_intent_asks_json FROM episode_metrics WHERE snapshot_window = ?",
        (window,),
    ).fetchall()
    asks_by_track: dict[str, int] = {"A": 0, "B": 0, "C": 0}
    for ar in ask_rows:
        raw = ar["high_intent_asks_json"]
        if raw:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                asks_by_track[ar["track"]] = asks_by_track.get(ar["track"], 0) + len(parsed)

    summary: list[dict[str, Any]] = []
    for r in rows:
        total_views = max(int(r["total_views"] or 0), 1)
        total_comments = max(int(r["total_comments"] or 0), 1)
        followers_per_10k = round(float(r["total_followers"] or 0) / (total_views / 10000.0), 2)
        avg_fav_like = round(float(r["avg_fav_like_ratio"] or 0.0), 3)
        avg_comp = round(float(r["avg_completion"] or 0.0), 2)
        avg_ret = round(float(r["avg_retention_5s"] or 0.0), 2)
        intent_density = round((asks_by_track.get(r["track"], 0) / float(total_comments)) * 100.0, 2)

        # 综合赛马得分：完播率 + 赞藏比加权 + 万播涨粉 + 商业意图
        composite = round(
            avg_comp * 0.40
            + min(avg_fav_like * 25.0, 40.0) * 0.25
            + min(followers_per_10k / 2.0, 30.0) * 0.20
            + min(intent_density * 2.0, 20.0) * 0.15,
            2,
        )
        summary.append({
            "track": r["track"],
            "episodes": int(r["episodes"]),
            "total_views": int(r["total_views"] or 0),
            "avg_retention_5s_pct": avg_ret,
            "avg_completion_pct": avg_comp,
            "avg_fav_like_ratio": avg_fav_like,
            "is_longtail_gem": avg_fav_like > 1.2,
            "followers_per_10k_views": followers_per_10k,
            "high_intent_comment_density_pct": intent_density,
            "composite_score": composite,
        })

    return summary


def render_horse_race_markdown(rows: list[dict[str, Any]], window: str = "72h") -> str:
    if not rows:
        return f"# 三轨赛马数据周报 ({window})\n\n暂无统计数据，请先录入一期或多期平台快照。\n"

    total_score = sum(max(r["composite_score"], 0.1) for r in rows)
    lines = [
        f"# Vibe Media Factory · A/B/C 三轨赛马周报 ({window})",
        "",
        "| 赛道 | 期数 | 总播放 | 平均5s留存 | 平均完播率 | 赞藏比 | 万播涨粉 | 商业意图评论密度 | 综合分 | 建议下周配比 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    ranked = sorted(rows, key=lambda x: x["composite_score"], reverse=True)
    for r in ranked:
        share_pct = round((max(r["composite_score"], 0.1) / total_score) * 100)
        gem = " (长尾优质)" if r["is_longtail_gem"] else ""
        lines.append(
            f"| 赛道 {r['track']} | {r['episodes']} | {r['total_views']} | "
            f"{r['avg_retention_5s_pct']}% | {r['avg_completion_pct']}% | "
            f"{r['avg_fav_like_ratio']}{gem} | {r['followers_per_10k_views']} | "
            f"{r['high_intent_comment_density_pct']}% | {r['composite_score']} | **{share_pct}%** |"
        )
    winner = ranked[0]
    lines.extend([
        "",
        f"## 下周策略建议",
        f"- **主推赛道**：赛道 `{winner['track']}`（综合分 `{winner['composite_score']}`，万播涨粉 `{winner['followers_per_10k_views']}`）。",
        "- **长尾判断**：赞藏比 `> 1.2` 的选题具备强搜索复利，建议延伸系列合集并在评论区置顶引流钩子。",
        "",
    ])
    return "\n".join(lines)
