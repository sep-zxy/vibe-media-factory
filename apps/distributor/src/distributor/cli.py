from __future__ import annotations

import json
from pathlib import Path

import typer

from .analytics import (
    EpisodeMetricInput,
    aggregate_horse_race,
    connect_db,
    render_horse_race_markdown,
    upsert_metric,
)
from .publisher import (
    build_biliup_config,
    build_creator_draft_plan,
    execute_biliup_upload,
    load_episode_meta,
)

app = typer.Typer(help="Vibe Media Factory 本地防风控分发与三轨赛马数据分析 CLI")
analytics_app = typer.Typer(help="SQLite 三轨赛马数据分析命令")
app.add_typer(analytics_app, name="analytics")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _default_db() -> Path:
    return _repo_root() / "apps" / "distributor" / "analytics.db"


@app.command("publish")
def publish_episode(
    episode: str = typer.Option("ep01-no-need-learn-git", "--episode", "-e"),
    dry_run: bool = typer.Option(True, "--dry-run/--execute", help="默认 dry-run 生成投递配置与草稿计划"),
    auto_publish: bool = typer.Option(False, "--auto-publish", help="仅满15期后可开启直发，默认存草稿"),
) -> None:
    ep_dir = _repo_root() / "episodes" / episode
    meta = load_episode_meta(ep_dir)

    out_dir = _repo_root() / ".agent-tmp" / "publish" / episode
    bili_yaml = build_biliup_config(ep_dir, meta, out_dir / "biliup.yaml")
    bili_msg = execute_biliup_upload(bili_yaml, dry_run=dry_run)

    dy_plan = build_creator_draft_plan(ep_dir, meta, "douyin", auto_publish=auto_publish)
    xhs_plan = build_creator_draft_plan(ep_dir, meta, "xiaohongshu", auto_publish=auto_publish)

    (out_dir / "douyin_draft_plan.json").write_text(json.dumps(dy_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "xhs_draft_plan.json").write_text(json.dumps(xhs_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    typer.echo(bili_msg)
    typer.echo(f"Douyin draft plan -> {out_dir / 'douyin_draft_plan.json'} (mode={dy_plan['mode']})")
    typer.echo(f"XHS draft plan    -> {out_dir / 'xhs_draft_plan.json'} (cards={len(xhs_plan['media_files'])})")


@analytics_app.command("record")
def record_metric(
    episode_id: str = typer.Option(..., "--episode"),
    track: str = typer.Option(..., "--track"),
    platform: str = typer.Option(..., "--platform"),
    window: str = typer.Option("72h", "--window"),
    views: int = typer.Option(..., "--views"),
    retention_5s: float = typer.Option(0.0, "--retention-5s"),
    completion: float = typer.Option(0.0, "--completion"),
    likes: int = typer.Option(0, "--likes"),
    favorites: int = typer.Option(0, "--favorites"),
    comments: int = typer.Option(0, "--comments"),
    net_followers: int = typer.Option(0, "--followers"),
    db: Path | None = typer.Option(None, "--db"),
) -> None:
    conn = connect_db(db or _default_db())
    try:
        upsert_metric(
            conn,
            EpisodeMetricInput(
                episode_id=episode_id,
                track=track,
                platform=platform,
                snapshot_window=window,
                views=views,
                retention_5s_pct=retention_5s,
                completion_rate_pct=completion,
                likes=likes,
                favorites=favorites,
                comments=comments,
                net_followers=net_followers,
                high_intent_asks=[],
            ),
        )
    finally:
        conn.close()
    typer.echo(f"OK: recorded {episode_id} ({platform}/{window})")


@analytics_app.command("report")
def report_horse_race(
    window: str = typer.Option("72h", "--window"),
    db: Path | None = typer.Option(None, "--db"),
    out: Path | None = typer.Option(None, "--out"),
) -> None:
    conn = connect_db(db or _default_db())
    try:
        rows = aggregate_horse_race(conn, window=window)
    finally:
        conn.close()
    md = render_horse_race_markdown(rows, window=window)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        typer.echo(f"OK: report written to {out}")
    else:
        typer.echo(md)


if __name__ == "__main__":
    app()
