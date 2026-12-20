from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml


def load_episode_meta(episode_dir: Path) -> dict[str, Any]:
    meta_path = episode_dir / "dist" / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Episode dist/meta.json not found: {meta_path}")
    return json.loads(meta_path.read_text(encoding="utf-8-sig"))


def build_biliup_config(episode_dir: Path, meta: dict[str, Any], out_yaml: Path) -> Path:
    video_path = (episode_dir / "dist" / meta["artifacts"]["bilibili_mp4"]).resolve()
    if not video_path.exists():
        raise FileNotFoundError(f"Bilibili MP4 not found: {video_path}")

    bili = meta["publish_copy"]["bilibili"]
    cfg = {
        "line": "auto",
        "limit": 3,
        "streamers": {
            meta["episode_id"]: {
                "file": str(video_path),
                "title": bili["title"][:80],
                "tid": 188,  # 科技 -> 计算机技术
                "copyright": 1,
                "tag": ",".join(bili.get("tags", [])[:10]),
                "desc": bili.get("desc", meta["title"]),
                "dtime": 0,
            }
        },
    }
    out_yaml.parent.mkdir(parents=True, exist_ok=True)
    out_yaml.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out_yaml


def build_creator_draft_plan(
    episode_dir: Path,
    meta: dict[str, Any],
    platform: str,
    *,
    auto_publish: bool = False,
    published_episodes_count: int = 0,
) -> dict[str, Any]:
    if platform not in {"douyin", "xiaohongshu"}:
        raise ValueError(f"Unsupported draft platform: {platform}")
    if auto_publish and published_episodes_count < 15:
        raise ValueError(
            f"Safety guard: --auto-publish requires >= 15 published episodes (current={published_episodes_count}). "
            "Defaulting to draft mode is mandatory for new accounts."
        )

    profile_dir = os.environ.get(
        "CREATOR_BROWSER_PROFILE_DIR",
        str(Path.home() / ".agent-hub" / "browser-profiles" / "creator"),
    )
    copy = meta["publish_copy"][platform]
    if platform == "douyin":
        media_files = [str((episode_dir / "dist" / meta["artifacts"]["douyin_mp4"]).resolve())]
        studio_url = "https://creator.douyin.com/creator-micro/content/upload"
    else:
        media_files = [
            str((episode_dir / "dist" / rel).resolve())
            for rel in meta["artifacts"].get("xhs_cards", [])
        ]
        studio_url = "https://creator.xiaohongshu.com/publish/publish?from=tab_switch&target=image"

    missing = [f for f in media_files if not Path(f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing media assets for {platform}: {missing}")

    return {
        "platform": platform,
        "studio_url": studio_url,
        "browser_profile_dir": profile_dir,
        "mode": "auto_publish" if auto_publish else "save_draft_only",
        "media_files": media_files,
        "title": copy["title"],
        "tags": copy.get("tags", []),
        "comment_hook": copy.get("comment_hook", ""),
        "browser_act_available": bool(shutil.which("browser-act")),
    }


def execute_biliup_upload(config_yaml: Path, *, dry_run: bool = True) -> str:
    biliup_bin = shutil.which("biliup")
    if dry_run:
        return f"[DRY-RUN] Ready to run: biliup upload --config {config_yaml}"
    if not biliup_bin:
        raise FileNotFoundError("biliup CLI not found on PATH; install biliup-rs first.")
    proc = subprocess.run([biliup_bin, "upload", "--config", str(config_yaml)], check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"biliup upload failed with exit code {proc.returncode}")
    return f"Uploaded via biliup using {config_yaml}"
