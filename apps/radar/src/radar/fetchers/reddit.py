from __future__ import annotations

import re
from typing import Any

import httpx

from ..models import RawCandidate, Track

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "have", "what",
    "just", "built", "using", "into", "after", "about", "how", "why", "you",
    "are", "was", "not", "all", "can", "out", "new", "one", "get", "my", "our",
    "ai", "llm", "app", "tool", "code", "coding", "project", "made", "make",
}


def extract_keywords(title: str, body: str = "", limit: int = 5) -> list[str]:
    # 优先提取大写/驼峰专有名词与项目名
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-\.\+]{2,}", f"{title} {body[:300]}")
    scored: dict[str, int] = {}
    for tok in tokens:
        clean = tok.strip(".-+")
        lower = clean.lower()
        if len(clean) < 3 or lower in STOPWORDS:
            continue
        weight = 3 if any(ch.isupper() for ch in clean[1:]) or clean[0].isupper() else 1
        scored[clean] = scored.get(clean, 0) + weight
    ranked = sorted(scored.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    result = [k for k, _ in ranked[:limit]]
    return result or [title[:24].strip() or "vibe-coding"]


def parse_reddit_listing(
    payload: dict[str, Any],
    subreddit: str,
    track: Track,
    min_score: int = 50,
    min_comment_ratio: float = 0.35,
) -> list[RawCandidate]:
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("children"), list):
        raise ValueError(f"Unexpected Reddit listing schema for r/{subreddit}")

    candidates: list[RawCandidate] = []
    for child in data["children"]:
        post = child.get("data")
        if not isinstance(post, dict):
            continue
        if post.get("stickied") or post.get("over_18"):
            continue
        score = int(post.get("score") or 0)
        comments = int(post.get("num_comments") or 0)
        ratio = comments / max(score, 1)
        if score < min_score and ratio < min_comment_ratio:
            continue

        title = str(post.get("title") or "").strip()
        if not title:
            continue
        permalink = str(post.get("permalink") or "")
        source_url = f"https://www.reddit.com{permalink}" if permalink.startswith("/") else str(post.get("url") or "")
        body_text = str(post.get("selftext") or "").strip()
        ext_url = str(post.get("url_overridden_by_dest") or "").strip() or None
        has_media = bool(post.get("is_video") or post.get("post_hint") in {"image", "hosted:video", "rich:video"} or "```" in body_text)

        candidates.append(
            RawCandidate(
                id=f"reddit_{post.get('id', '')}",
                title=title,
                source="reddit",
                source_url=source_url,
                subreddit_or_author=f"r/{subreddit}",
                track=track,
                body_text=body_text[:1200],
                score=score,
                comments=comments,
                has_media_or_code=has_media,
                external_url=ext_url if ext_url and "reddit.com" not in ext_url else None,
                keywords=extract_keywords(title, body_text),
            )
        )
    return candidates


def fetch_reddit_candidates(
    client: httpx.Client,
    reddit_cfg: dict[str, Any],
) -> tuple[list[RawCandidate], list[str]]:
    headers = {"User-Agent": reddit_cfg["user_agent"]}
    limit = int(reddit_cfg.get("limit_per_subreddit", 15))
    min_score = int(reddit_cfg.get("min_score", 50))
    min_ratio = float(reddit_cfg.get("min_comment_ratio", 0.35))
    seen: dict[str, RawCandidate] = {}
    errors: list[str] = []

    subreddits_by_track: dict[str, list[str]] = reddit_cfg["subreddits"]
    reddit_direct_blocked = False
    for track_str, subs in subreddits_by_track.items():
        track: Track = track_str  # type: ignore[assignment]
        for sub in subs:
            sub_got_any = False
            # 1) 若尚未触发 403，优先尝试 Reddit 官方 JSON 端点
            if not reddit_direct_blocked:
                endpoint = f"https://www.reddit.com/r/{sub}/hot.json?limit={limit}"
                try:
                    resp = client.get(endpoint, headers=headers, timeout=6.0)
                    if resp.status_code == 403:
                        reddit_direct_blocked = True
                        errors.append(f"Reddit direct JSON returned 403; switching remaining subs to PullPush API")
                    else:
                        resp.raise_for_status()
                        parsed = parse_reddit_listing(
                            resp.json(),
                            subreddit=sub,
                            track=track,
                            min_score=min_score,
                            min_comment_ratio=min_ratio,
                        )
                        for item in parsed:
                            sub_got_any = True
                            if item.id not in seen or item.score > seen[item.id].score:
                                seen[item.id] = item
                except Exception as exc:
                    errors.append(f"Reddit JSON r/{sub}: {exc}")

            # 2) 若官方匿名端点返回 403，回退至 PullPush Reddit 公开索引 API
            if not sub_got_any:
                pp_url = (
                    f"https://api.pullpush.io/reddit/search/submission/"
                    f"?subreddit={sub}&size={limit}&sort=desc&sort_type=created_utc"
                )
                try:
                    r_pp = client.get(pp_url, headers=headers, timeout=5.0)
                    r_pp.raise_for_status()
                    rows = r_pp.json().get("data") or []
                    for post in rows:
                        score = int(post.get("score") or 0)
                        comments = int(post.get("num_comments") or 0)
                        ratio = comments / max(score, 1)
                        if score < min_score and ratio < min_ratio:
                            continue
                        title = str(post.get("title") or "").strip()
                        if not title:
                            continue
                        permalink = str(post.get("permalink") or "")
                        url = f"https://www.reddit.com{permalink}" if permalink.startswith("/") else str(post.get("url") or "")
                        body = str(post.get("selftext") or "").strip()
                        cand = RawCandidate(
                            id=f"reddit_{post.get('id', '')}",
                            title=title,
                            source="reddit",
                            source_url=url,
                            subreddit_or_author=f"r/{sub}",
                            track=track,
                            body_text=body[:1200],
                            score=score,
                            comments=comments,
                            has_media_or_code=("```" in body or "github.com" in body.lower() or bool(post.get("is_video"))),
                            keywords=extract_keywords(title, body),
                        )
                        seen[cand.id] = cand
                except Exception as exc:
                    errors.append(f"Reddit PullPush r/{sub}: {exc}")

    return list(seen.values()), errors
