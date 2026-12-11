"""News collection — keyless Google News RSS (primary), NewsAPI (optional).

No API key is required by default. When NEWS_API_KEY is set, NewsAPI is used
as an additional source. AI interpretation is stored separately from verified
facts; the collector itself only records facts (title, date, source, URL).
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests
import xml.etree.ElementTree as ET

from config.settings import NEWS_RSS_FEEDS, REQUEST_TIMEOUT

logger = logging.getLogger(__name__)

# Simple keyword sentiment lexicon for a transparent, rule-based impact label.
# This is a heuristic, not an AI judgement; the label is always stored with
# its reasoning so a reader can see why it was assigned.
POSITIVE_WORDS = [
    "surge", "record", "beat", "growth", "rally", "jump", "soar", "profit",
    "upgrade", "strong", "gain", "rise", "rises", "rose", "bullish", "호실적",
    "상승", "급등", "최고", "성장", "흑자", "호조",
]
NEGATIVE_WORDS = [
    "fall", "falls", "fell", "drop", "drops", "plunge", "crash", "loss",
    "downgrade", "weak", "decline", "slump", "risk", "concern", "fear",
    "하락", "급락", "적자", "우려", "리스크", "부진", "악화",
]


def classify_impact(title: str, summary: str = "") -> tuple[str, str]:
    """Rule-based impact label with explicit reasoning (heuristic)."""
    text = f"{title} {summary}".lower()
    pos = sum(1 for w in POSITIVE_WORDS if w.lower() in text)
    neg = sum(1 for w in NEGATIVE_WORDS if w.lower() in text)
    if pos > neg:
        return "positive", f"긍정 키워드 {pos}개 vs 부정 키워드 {neg}개 (규칙 기반 휴리스틱)"
    if neg > pos:
        return "negative", f"부정 키워드 {neg}개 vs 긍정 키워드 {pos}개 (규칙 기반 휴리스틱)"
    return "neutral", f"긍정/부정 키워드 균형 ({pos}개/{neg}개, 규칙 기반 휴리스틱)"


def _parse_rss(xml_text: str, feed_name: str) -> list[dict]:
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.warning("RSS parse failed for %s: %s", feed_name, exc)
        return items
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = re.sub(r"<[^>]+>", "", item.findtext("description") or "").strip()
        source = ""
        src_el = item.find("source")
        if src_el is not None and src_el.text:
            source = src_el.text.strip()
        published = None
        if pub:
            try:
                published = parsedate_to_datetime(pub).astimezone(timezone.utc).isoformat()
            except (TypeError, ValueError):
                published = None
        if not title:
            continue
        impact, reason = classify_impact(title, desc)
        items.append({
            "title": title,
            "published_at": published,
            "source": source or feed_name,
            "feed": feed_name,
            "url": link,
            "summary": desc[:500],
            "impact": impact,
            "impact_reason": reason,
            "collected_at": datetime.now(timezone.utc).isoformat(),
        })
    return items


def fetch_rss_news(max_per_feed: int = 10) -> dict:
    """Fetch all configured RSS feeds. Failures per feed are recorded."""
    collected_at = datetime.now(timezone.utc).isoformat()
    all_items: list[dict] = []
    failures: list[dict] = []
    seen_urls: set[str] = set()
    for feed_name, url in NEWS_RSS_FEEDS:
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT,
                                headers={"User-Agent": "ai-stock-agent/1.0"})
            resp.raise_for_status()
            for it in _parse_rss(resp.text, feed_name)[:max_per_feed]:
                if it["url"] and it["url"] in seen_urls:
                    continue
                seen_urls.add(it["url"])
                all_items.append(it)
        except Exception as exc:  # noqa: BLE001
            logger.warning("News feed %s failed: %s", feed_name, exc)
            failures.append({"feed": feed_name, "error": str(exc)[:200]})
    all_items.sort(key=lambda x: x["published_at"] or "", reverse=True)
    return {
        "success": len(all_items) > 0,
        "source": "Google News RSS",
        "collected_at": collected_at,
        "count": len(all_items),
        "items": all_items,
        "failures": failures,
    }


def fetch_newsapi_news(query: str = "stock market", page_size: int = 10) -> dict:
    """Optional NewsAPI source. Returns not-configured when no key is set."""
    collected_at = datetime.now(timezone.utc).isoformat()
    key = os.environ.get("NEWS_API_KEY")
    if not key:
        return {"success": False, "source": "NewsAPI", "collected_at": collected_at,
                "count": 0, "items": [], "error": "NEWS_API_KEY not set"}
    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={"q": query, "pageSize": page_size, "sortBy": "publishedAt",
                    "language": "en", "apiKey": key},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        items = []
        for a in data.get("articles", []):
            impact, reason = classify_impact(a.get("title", ""), a.get("description", ""))
            items.append({
                "title": a.get("title", ""),
                "published_at": a.get("publishedAt"),
                "source": (a.get("source") or {}).get("name", "NewsAPI"),
                "feed": "NewsAPI",
                "url": a.get("url", ""),
                "summary": (a.get("description") or "")[:500],
                "impact": impact,
                "impact_reason": reason,
                "collected_at": collected_at,
            })
        return {"success": True, "source": "NewsAPI", "collected_at": collected_at,
                "count": len(items), "items": items, "failures": []}
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "source": "NewsAPI", "collected_at": collected_at,
                "count": 0, "items": [], "error": str(exc)[:300]}
