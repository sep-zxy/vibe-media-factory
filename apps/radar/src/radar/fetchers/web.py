from __future__ import annotations

import hashlib
import shutil
import subprocess
from typing import Any

import feedparser
import httpx
from bs4 import BeautifulSoup

from ..models import RawCandidate, Track
from .reddit import extract_keywords


def fetch_tvly_summary(url: str) -> str | None:
    """复用本机全局 CLI tvly 拉取外链摘要；不可用或无 key 时返回 None 而不吞异常。"""
    tvly_bin = shutil.which("tvly")
    if not tvly_bin:
        return None
    proc = subprocess.run(
        [tvly_bin, "extract", url],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=25,
        check=False,
    )
    if proc.returncode != 0:
        return None
    text = proc.stdout.strip()
    return text[:600] if text else None


def parse_aihot_html(html: str, base_url: str = "https://aihot.news/") -> list[RawCandidate]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawCandidate] = []
    seen_titles: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        title = " ".join(anchor.get_text(" ", strip=True).split())
        href = str(anchor["href"]).strip()
        if len(title) < 12 or title.lower() in seen_titles:
            continue
        if not (href.startswith("http://") or href.startswith("https://")):
            continue
        if any(
            skip in href.lower()
            for skip in (
                "twitter.com/intent",
                "mailto:",
                "javascript:",
                "aihot.news/#",
                "beian.",
                "miit.gov.cn",
                "mps.gov.cn",
            )
        ):
            continue
        if any(bad in title for bad in ("ICP备", "公网安备", "隐私政策", "用户协议")):
            continue
        seen_titles.add(title.lower())
        item_id = "aihot_" + hashlib.sha1(f"{title}|{href}".encode("utf-8")).hexdigest()[:10]
        items.append(
            RawCandidate(
                id=item_id,
                title=title,
                source="aihot",
                source_url=href,
                subreddit_or_author="aihot.news",
                track="B",
                body_text=title,
                score=80,
                comments=15,
                has_media_or_code=True,
                external_url=href,
                keywords=extract_keywords(title),
            )
        )
        if len(items) >= 20:
            break
    return items


def parse_rss_entries(
    feed_text: str,
    source: str,
    author_label: str,
    track: Track,
) -> list[RawCandidate]:
    parsed = feedparser.parse(feed_text)
    items: list[RawCandidate] = []
    for entry in parsed.entries[:20]:
        title = str(entry.get("title") or "").strip()
        link = str(entry.get("link") or "").strip()
        summary = BeautifulSoup(str(entry.get("summary") or ""), "html.parser").get_text(" ", strip=True)
        if not title or not link:
            continue
        item_id = f"{source}_" + hashlib.sha1(f"{title}|{link}".encode("utf-8")).hexdigest()[:10]
        has_code = any(k in (title + summary).lower() for k in ("github.com", "demo", "video", "code", "cli"))
        items.append(
            RawCandidate(
                id=item_id,
                title=title,
                source=source,  # type: ignore[arg-type]
                source_url=link,
                subreddit_or_author=author_label,
                track=track,
                body_text=summary[:800],
                score=70,
                comments=20,
                bookmarks=15 if source == "x" else 0,
                has_media_or_code=has_code,
                external_url=link,
                keywords=extract_keywords(title, summary),
            )
        )
    return items


def fetch_aihot_candidates(
    client: httpx.Client,
    aihot_cfg: dict[str, Any],
) -> tuple[list[RawCandidate], list[str]]:
    """直接调用卡兹克 AIHOT 开放 API (/api/v1/items)，获取中文标题、摘要、评分与精选理由。"""
    if not aihot_cfg.get("enabled", True):
        return [], []
    errors: list[str] = []
    api_url = str(aihot_cfg.get("api_url") or "https://aihot.news/api/v1/items?window=7d&limit=25")
    try:
        resp = client.get(api_url, headers={"User-Agent": "vibe-media-factory/1.0"}, timeout=12.0)
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("items") or []
        items: list[RawCandidate] = []
        for row in rows:
            title = str(row.get("title") or "").strip()
            links = row.get("links") or {}
            link = str(links.get("original") or links.get("aihot") or "").strip()
            if not title or not link:
                continue
            summary = str(row.get("summary") or "").strip()
            reason = str(row.get("reason") or "").strip()
            body = f"{summary} {reason}".strip()
            src_name = str((row.get("source") or {}).get("name") or "AIHOT精选")
            score = int(row.get("score") or 70)
            cat = str(row.get("category") or "").lower()
            lower_all = (title + " " + body).lower()
            track: Track = (
                "A"
                if any(k in lower_all for k in ("融资", "商业", "营收", "变现", "saas", "独立开发", "定价", "mrr"))
                else (
                    "C"
                    if any(k in lower_all for k in ("coding", "agent", "cursor", "claude", "cli", "开源", "git", "编程", "skill"))
                    else "B"
                )
            )
            items.append(
                RawCandidate(
                    id=f"aihot_{row.get('id', hashlib.sha1(title.encode('utf-8')).hexdigest()[:10])}",
                    title=title,
                    source="aihot",
                    source_url=link,
                    subreddit_or_author=f"AIHOT/{src_name}",
                    track=track,
                    body_text=body[:1000],
                    score=score,
                    comments=max(20, int(score * 0.45)),
                    has_media_or_code=("github.com" in link.lower() or cat in {"opensource", "tool", "dev"}),
                    external_url=link,
                    keywords=extract_keywords(str(row.get("originalTitle") or title), body),
                )
            )
        return items, errors
    except Exception as exc:
        errors.append(f"AIHOT OpenAPI failed ({api_url}): {exc}")
        return [], errors


def fetch_extra_info_gap_sources(
    client: httpx.Client,
    extra_cfg: dict[str, Any],
) -> tuple[list[RawCandidate], list[str]]:
    """拉取多平台海外信息差源：GitHub 热门 AI 仓库、Product Hunt、Lobste.rs、Hacker News。"""
    from datetime import datetime, timedelta, timezone

    results: list[RawCandidate] = []
    errors: list[str] = []
    ua = {"User-Agent": "vibe-media-factory/1.0"}

    # 1. GitHub 近 7 日活跃高 Star AI 仓库
    gh_cfg = extra_cfg.get("github_trending_ai") or {}
    if gh_cfg.get("enabled", True):
        since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
        q = f"({gh_cfg.get('query', 'ai agent')}) pushed:>{since}"
        limit = int(gh_cfg.get("limit", 10))
        try:
            r = client.get(
                "https://api.github.com/search/repositories",
                params={"q": q, "sort": "stars", "order": "desc", "per_page": limit},
                headers=ua,
                timeout=10.0,
            )
            r.raise_for_status()
            for repo in (r.json().get("items") or [])[:limit]:
                full_name = str(repo.get("full_name") or "")
                desc = str(repo.get("description") or "").strip()
                url = str(repo.get("html_url") or "")
                stars = int(repo.get("stargazers_count") or 0)
                forks = int(repo.get("forks_count") or 0)
                if not full_name or not url:
                    continue
                results.append(
                    RawCandidate(
                        id=f"gh_{repo.get('id')}",
                        title=f"[GitHub {stars}★] {full_name}: {desc[:90]}",
                        source="github",
                        source_url=url,
                        subreddit_or_author=f"github/{full_name.split('/')[0]}",
                        track="C",
                        body_text=desc[:800],
                        score=min(stars, 5000),
                        comments=max(20, forks // 4),
                        has_media_or_code=True,
                        external_url=url,
                        keywords=extract_keywords(full_name.replace("/", " "), desc),
                    )
                )
        except Exception as exc:
            errors.append(f"GitHub trending AI failed: {exc}")

    # 2. Product Hunt 独立产品上新
    ph_cfg = extra_cfg.get("producthunt") or {}
    if ph_cfg.get("enabled", True):
        try:
            r = client.get(str(ph_cfg.get("feed_url", "https://www.producthunt.com/feed")), headers=ua, timeout=10.0)
            r.raise_for_status()
            ph_items = parse_rss_entries(r.text, source="producthunt", author_label="ProductHunt", track="A")
            results.extend(ph_items[: int(ph_cfg.get("limit", 12))])
        except Exception as exc:
            errors.append(f"Product Hunt feed failed: {exc}")

    # 3. Lobste.rs 工程师硬核热议
    lb_cfg = extra_cfg.get("lobsters") or {}
    if lb_cfg.get("enabled", True):
        try:
            r = client.get(str(lb_cfg.get("url", "https://lobste.rs/hottest.json")), headers=ua, timeout=10.0)
            r.raise_for_status()
            for row in (r.json() or [])[: int(lb_cfg.get("limit", 12))]:
                title = str(row.get("title") or "").strip()
                url = str(row.get("url") or row.get("comments_url") or "").strip()
                if not title or not url:
                    continue
                score = int(row.get("score") or 20)
                comments = int(row.get("comment_count") or 5)
                results.append(
                    RawCandidate(
                        id=f"lobsters_{row.get('short_id')}",
                        title=title,
                        source="lobsters",
                        source_url=url,
                        subreddit_or_author="lobste.rs",
                        track="C",
                        body_text=str(row.get("description_plain") or title)[:800],
                        score=score,
                        comments=comments,
                        has_media_or_code=("github.com" in url.lower()),
                        external_url=url,
                        keywords=extract_keywords(title),
                    )
                )
        except Exception as exc:
            errors.append(f"Lobste.rs failed: {exc}")

    # 4. Hacker News AI/SaaS 高分贴
    hn_cfg = extra_cfg.get("hackernews") or {}
    if hn_cfg.get("enabled", True):
        try:
            r = client.get(str(hn_cfg.get("api_url")), headers=ua, timeout=10.0)
            r.raise_for_status()
            for h in (r.json().get("hits") or [])[:15]:
                title = str(h.get("title") or "").strip()
                link = str(h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}").strip()
                if not title:
                    continue
                lower_t = title.lower()
                track: Track = "A" if any(k in lower_t for k in ("saas", "$", "mrr", "startup", "revenue")) else "B"
                results.append(
                    RawCandidate(
                        id=f"hn_{h.get('objectID')}",
                        title=title,
                        source="hn",
                        source_url=link,
                        subreddit_or_author=f"hn/{h.get('author') or 'user'}",
                        track=track,
                        body_text=str(h.get("story_text") or title)[:800],
                        score=int(h.get("points") or 50),
                        comments=int(h.get("num_comments") or 10),
                        has_media_or_code=("github.com" in link.lower() or "show hn" in lower_t),
                        external_url=link,
                        keywords=extract_keywords(title),
                    )
                )
        except Exception as exc:
            errors.append(f"Hacker News Algolia failed: {exc}")

    return results, errors


def fetch_x_list_candidates(
    client: httpx.Client,
    x_cfg: dict[str, Any],
) -> tuple[list[RawCandidate], list[str]]:
    if not x_cfg.get("enabled", False):
        return [], []
    base = str(x_cfg.get("rsshub_base_url") or "").strip().rstrip("/")
    if not base:
        return [], ["X Builder List skipped: RSSHUB_BASE_URL not configured"]
    results: list[RawCandidate] = []
    errors: list[str] = []
    for lst in x_cfg.get("lists", []):
        feed_url = f"{base}{lst['rss_path']}"
        try:
            resp = client.get(feed_url, timeout=15.0, follow_redirects=True)
            resp.raise_for_status()
            results.extend(
                parse_rss_entries(
                    resp.text,
                    source="x",
                    author_label=lst["name"],
                    track=lst.get("track", "A"),
                )
            )
        except Exception as exc:
            errors.append(f"X List {lst['name']} ({feed_url}): {exc}")
    return results, errors
