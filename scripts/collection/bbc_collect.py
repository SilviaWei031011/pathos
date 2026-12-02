#!/usr/bin/env python3
"""Collect BBC article candidates from RSS/Atom feeds.

This script discovers BBC candidate articles from feed entries, fetches article pages,
extracts text, applies format/length filters, writes full-text files, and appends
valid rows into the shared candidate pool CSV.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import requests

try:
    from bs4 import BeautifulSoup  # type: ignore
except Exception:  # pragma: no cover
    BeautifulSoup = None  # type: ignore


CSV_COLUMNS: List[str] = [
    "candidate_id",
    "topic",
    "subtopic",
    "outlet",
    "country",
    "title",
    "url",
    "publication_date",
    "search_query_used",
    "section_or_page",
    "candidate_type",
    "suspected_genre",
    "suspected_length_band",
    "word_count",
    "fulltext_txt_path",
    "keep_or_drop",
    "manual_priority",
    "manual_notes",
]

TOPIC_ABBR: Dict[str, str] = {
    "Politics": "POL",
    "Economy, Business and Finance": "EBF",
    "Crime, Law and Justice": "CLJ",
    "Disasters and Accidents": "DAA",
    "Environmental Issues": "ENV",
    "Science and Technology": "SAT",
    "Social Issues": "SOC",
    "Health": "HEA",
    "Unrest, Conflicts and War": "UCW",
}

# Built-in mapping used by --list-feeds and as guidance for --feed-url selection.
BBC_TOPIC_FEEDS: Dict[str, List[str]] = {
    "Politics": [
        "https://feeds.bbci.co.uk/news/politics/rss.xml",
        "https://feeds.bbci.co.uk/news/uk/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Economy, Business and Finance": [
        "https://feeds.bbci.co.uk/news/business/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Crime, Law and Justice": [
        "https://feeds.bbci.co.uk/news/uk/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Disasters and Accidents": [
        "https://feeds.bbci.co.uk/news/world/rss.xml",
        "https://feeds.bbci.co.uk/news/uk/rss.xml",
    ],
    "Environmental Issues": [
        "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Science and Technology": [
        "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
    ],
    "Social Issues": [
        "https://feeds.bbci.co.uk/news/uk/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Health": [
        "https://feeds.bbci.co.uk/news/health/rss.xml",
        "https://feeds.bbci.co.uk/news/world/rss.xml",
    ],
    "Unrest, Conflicts and War": [
        "https://feeds.bbci.co.uk/news/world/rss.xml",
        "https://feeds.bbci.co.uk/news/rss.xml",
    ],
}

GENRE_SKIP_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"\blive\b", re.IGNORECASE),
    re.compile(r"live[-\s]?blog", re.IGNORECASE),
    re.compile(r"newsletter", re.IGNORECASE),
    re.compile(r"\bopinion\b", re.IGNORECASE),
    re.compile(r"\bcommentary\b", re.IGNORECASE),
    re.compile(r"\banalysis\b", re.IGNORECASE),
    re.compile(r"\bexplainer\b", re.IGNORECASE),
    re.compile(r"\bvideo\b", re.IGNORECASE),
    re.compile(r"\baudio\b", re.IGNORECASE),
    re.compile(r"\bpodcast\b", re.IGNORECASE),
    re.compile(r"as[-\s]?it[-\s]?happened", re.IGNORECASE),
    re.compile(r"\bminute[-\s]?by[-\s]?minute\b", re.IGNORECASE),
    re.compile(r"\blatest updates?\b", re.IGNORECASE),
]

TITLE_FORMAT_SKIP_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"\bvideo\b", re.IGNORECASE),
    re.compile(r"\blive\b", re.IGNORECASE),
    re.compile(r"\blive updates?\b", re.IGNORECASE),
    re.compile(r"\baudio\b", re.IGNORECASE),
    re.compile(r"\bwatch live\b", re.IGNORECASE),
]

URL_FORMAT_SKIP_SEGMENTS: Sequence[str] = ("/videos/", "/live/", "/av/")

# BBC-specific article body selectors (tried in order).
BBC_ARTICLE_SELECTORS: Sequence[Dict[str, str]] = [
    {"data-component": "text-block"},
    {"data-testid": "article-body"},
]

# Patterns that identify BBC site chrome / boilerplate paragraphs.
# Applied as a final cleaning pass after any extraction method.
BBC_BOILERPLATE_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"^skip to content", re.IGNORECASE),
    re.compile(r"^british broadcasting corporation", re.IGNORECASE),
    re.compile(r"^home\s+news\s+sport\b", re.IGNORECASE),
    re.compile(r"follow bbc on:", re.IGNORECASE),
    re.compile(r"\bterms of use\b", re.IGNORECASE),
    re.compile(r"\bprivacy policy\b", re.IGNORECASE),
    re.compile(r"copyright \d{4} bbc", re.IGNORECASE),
    re.compile(r"the bbc is not responsible for the content of external sites", re.IGNORECASE),
    re.compile(r"read about our approach to external linking", re.IGNORECASE),
    re.compile(r"the bbc is in multiple languages", re.IGNORECASE),
    re.compile(r"^bbc in other languages\b", re.IGNORECASE),
    re.compile(r"read the bbc in your own language", re.IGNORECASE),
    re.compile(r"\bcontact the bbc\b", re.IGNORECASE),
    re.compile(r"\baccessibility help\b", re.IGNORECASE),
    re.compile(r"\badvertise with us\b", re.IGNORECASE),
    re.compile(r"do not share or sell my info", re.IGNORECASE),
    re.compile(r"\bset preferred source\b", re.IGNORECASE),
    re.compile(r"\bcontent index\b", re.IGNORECASE),
    re.compile(r"\bsubscription terms\b", re.IGNORECASE),
    re.compile(r"\babout the bbc\b", re.IGNORECASE),
    re.compile(r"\bbbc shop\b", re.IGNORECASE),
    re.compile(r"\bbritbox\b", re.IGNORECASE),
    re.compile(r"\bbbc maestro\b", re.IGNORECASE),
    re.compile(r"\bbbc\.com help\b", re.IGNORECASE),
]

REQUEST_TIMEOUT = 25
USER_AGENT = "EmotionalNarrationBBCCollector/1.0"
MIN_WORD_COUNT = 700
MAX_WORD_COUNT = 1600
MIN_TRUSTED_CHARS = 2500


@dataclass
class FeedItem:
    title: str
    link: str
    pub_raw: str
    pub_dt: Optional[datetime]


@dataclass
class Summary:
    feed_url_used: str
    feed_items_seen: int = 0
    articles_fetched: int = 0
    candidates_added: int = 0
    duplicates_skipped: int = 0
    filtered_by_genre: int = 0
    filtered_by_length: int = 0
    txt_files_saved: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "BBC stage-1 candidate collector (feed-driven). "
            "Use --list-feeds to inspect built-in topic feed mappings or "
            "--collect with --topic --subtopic --feed-url to collect candidates."
        )
    )
    parser.add_argument("--list-feeds", action="store_true", help="List built-in topic feed mapping and exit")
    parser.add_argument("--collect", action="store_true", help="Run feed collection")
    parser.add_argument("--topic", help="Benchmark topic name")
    parser.add_argument("--subtopic", help="Subtopic label")
    parser.add_argument("--feed-url", help="BBC RSS/Atom feed URL")
    parser.add_argument("--max-items", type=positive_int, default=15, help="Max feed entries to evaluate (default: 15)")
    parser.add_argument("--days-back", type=positive_int, default=365, help="Only process entries within this many days when feed date exists (default: 365)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be added without writing CSV/txt files")

    args = parser.parse_args()

    if not args.list_feeds and not args.collect:
        parser.error("You must provide --list-feeds or --collect")

    if args.collect:
        if not args.topic:
            parser.error("--topic is required with --collect")
        if not args.subtopic:
            parser.error("--subtopic is required with --collect")
        if not args.feed_url:
            parser.error("--feed-url is required with --collect")
        if args.topic not in TOPIC_ABBR:
            parser.error(f"Unsupported --topic: {args.topic}")

    return args


def positive_int(raw: str) -> int:
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def print_feed_mapping() -> None:
    print("BBC built-in topic feed mapping:")
    for topic, feeds in BBC_TOPIC_FEEDS.items():
        print(f"\n- {topic}")
        for feed in feeds:
            print(f"  - {feed}")


def project_paths() -> Tuple[Path, Path, Path]:
    root = Path(__file__).resolve().parents[2]
    csv_path = root / "data" / "candidates" / "candidate_pool_master.csv"
    txt_dir = root / "data" / "fulltexts" / "bbc"
    return root, csv_path, txt_dir


def ensure_candidate_csv(csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    expected_header = ",".join(CSV_COLUMNS)
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        csv_path.write_text(expected_header + "\n", encoding="utf-8")
        return
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        first = handle.readline().rstrip("\r\n")
    if first != expected_header:
        raise RuntimeError("candidate_pool_master.csv header does not match expected project schema")


def load_existing_state(csv_path: Path, topic_abbr: str) -> Tuple[Set[str], Set[str], int]:
    existing_urls: Set[str] = set()
    existing_ids: Set[str] = set()
    max_topic_n = 0
    pattern = re.compile(rf"^{re.escape(topic_abbr)}_BBC_(\d+)$")

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != CSV_COLUMNS:
            raise RuntimeError("candidate_pool_master.csv header mismatch")
        for row in reader:
            url = (row.get("url") or "").strip()
            if url:
                existing_urls.add(url)
            cid = (row.get("candidate_id") or "").strip()
            if cid:
                existing_ids.add(cid)
            match = pattern.match(cid)
            if match:
                max_topic_n = max(max_topic_n, int(match.group(1)))

    return existing_urls, existing_ids, max_topic_n


def parse_feed(feed_url: str) -> List[FeedItem]:
    response = requests.get(feed_url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as exc:
        raise RuntimeError(f"Unable to parse feed XML: {exc}") from exc

    items = root.findall(".//item")
    if not items:
        items = root.findall(".//{*}entry")

    parsed: List[FeedItem] = []
    for item in items:
        title = child_text(item, {"title"})
        link = extract_link(item)
        pub_raw = child_text(item, {"pubDate", "published", "updated", "date"})
        if not link:
            continue
        parsed.append(FeedItem(title=(title or "").strip(), link=link.strip(), pub_raw=pub_raw.strip(), pub_dt=parse_any_datetime(pub_raw)))

    return parsed


def child_text(elem: ET.Element, names: Set[str]) -> str:
    for child in list(elem):
        local = child.tag.split("}")[-1].lower()
        if local in {n.lower() for n in names}:
            text = (child.text or "").strip()
            if text:
                return text
    return ""


def extract_link(elem: ET.Element) -> str:
    for child in list(elem):
        local = child.tag.split("}")[-1].lower()
        if local != "link":
            continue
        href = (child.attrib.get("href") or "").strip()
        if href:
            return href
        text = (child.text or "").strip()
        if text:
            return text
    return ""


def parse_any_datetime(raw: str) -> Optional[datetime]:
    if not raw:
        return None
    text = raw.strip()

    try:
        dt = parsedate_to_datetime(text)
        if dt is not None:
            return normalize_datetime(dt)
    except Exception:
        pass

    iso = text.replace("Z", "+00:00")
    try:
        return normalize_datetime(datetime.fromisoformat(iso))
    except Exception:
        return None


def normalize_datetime(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def looks_excluded_format(title: str, url: str) -> bool:
    url_lower = url.lower()
    if any(segment in url_lower for segment in URL_FORMAT_SKIP_SEGMENTS):
        return True

    if any(pattern.search(title or "") for pattern in TITLE_FORMAT_SKIP_PATTERNS):
        return True

    combined = f"{title} {url}".lower()
    for pattern in GENRE_SKIP_PATTERNS:
        if pattern.search(combined):
            return True
    if "/sounds/" in combined:
        return True
    return False


def fetch_article_html(url: str) -> str:
    response = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    content_type = (response.headers.get("Content-Type") or "").lower()
    if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
        raise RuntimeError(f"Non-HTML content type: {content_type}")
    return response.text


def extract_title_from_html(page_html: str) -> str:
    if BeautifulSoup is not None:
        soup = BeautifulSoup(page_html, "html.parser")
        if soup.title and soup.title.get_text(strip=True):
            return soup.title.get_text(strip=True)
    match = re.search(r"<title[^>]*>(.*?)</title>", page_html, flags=re.IGNORECASE | re.DOTALL)
    if match:
        title = re.sub(r"\s+", " ", html.unescape(match.group(1))).strip()
        return title
    return ""


def extract_pubdate_from_html(page_html: str) -> str:
    if BeautifulSoup is not None:
        soup = BeautifulSoup(page_html, "html.parser")
        meta_keys = [
            ("property", "article:published_time"),
            ("property", "og:published_time"),
            ("name", "pubdate"),
            ("name", "publishdate"),
            ("itemprop", "datePublished"),
        ]
        for key, val in meta_keys:
            tag = soup.find("meta", attrs={key: val})
            if tag and tag.get("content"):
                return str(tag.get("content")).strip()
    return ""


def extract_article_text(page_html: str) -> str:
    """Extract article body text using a tiered strategy.

    Tier 1: JSON-LD articleBody (cleanest — structured metadata).
    Tier 2: BBC-specific data-component selectors (targets article divs only).
    Tier 3: Broad article/main/<p> extraction (existing fallback).
    All results pass through clean_bbc_boilerplate() to strip site chrome.

    Tiers 1 and 2 return already-clean text, so they use a low acceptance
    threshold (200 chars = a few sentences).  Tier 3 returns noisy whole-page
    text, so it uses MIN_TRUSTED_CHARS to confirm content was found.
    """
    _CLEAN_SOURCE_MIN_CHARS = 200

    # Tier 1: JSON-LD articleBody
    jsonld_text = extract_jsonld_articleBody(page_html)
    if len(jsonld_text) >= _CLEAN_SOURCE_MIN_CHARS:
        return clean_bbc_boilerplate(jsonld_text)

    # Tier 2: BBC-specific structural selectors (works with or without bs4)
    bbc_text = _extract_bbc_specific_text(page_html)
    if len(bbc_text) >= _CLEAN_SOURCE_MIN_CHARS:
        return clean_bbc_boilerplate(bbc_text)

    # Tier 2.5: Old-format BBC article <p> extraction (regex-based).
    # Targets pages that have <article> but no data-component selectors.
    old_text = _extract_old_bbc_article_paragraphs(page_html)
    if len(old_text) >= _CLEAN_SOURCE_MIN_CHARS:
        return clean_bbc_boilerplate(old_text)

    # Tier 3: Broad extraction fallback
    if BeautifulSoup is not None:
        broad_text = extract_with_bs4(page_html)
    else:
        broad_text = extract_with_regex_fallback(page_html)
    if len(broad_text) < MIN_TRUSTED_CHARS:
        return ""
    return clean_bbc_boilerplate(broad_text)


def extract_with_bs4(page_html: str) -> str:
    soup = BeautifulSoup(page_html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form", "svg"]):
        tag.decompose()

    paragraphs: List[str] = []

    article = soup.find("article")
    if article is not None:
        paragraphs.extend(collect_paragraphs(article.find_all("p")))

    if len(paragraphs) < 8:
        main = soup.find("main")
        if main is not None:
            paragraphs.extend(collect_paragraphs(main.find_all("p")))

    if len(paragraphs) < 8:
        paragraphs.extend(collect_paragraphs(soup.find_all("p")))

    cleaned = clean_paragraphs(paragraphs)
    return "\n\n".join(cleaned).strip()


def collect_paragraphs(tags: Iterable[object]) -> List[str]:
    out: List[str] = []
    for tag in tags:
        text = ""
        if hasattr(tag, "get_text"):
            text = str(tag.get_text(" ", strip=True))
        elif isinstance(tag, str):
            text = tag
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            out.append(text)
    return out


def clean_paragraphs(paragraphs: Sequence[str]) -> List[str]:
    boilerplate = [
        "follow bbc",
        "subscribe",
        "sign up",
        "copyright",
        "all rights reserved",
    ]
    cleaned: List[str] = []
    seen: Set[str] = set()
    for p in paragraphs:
        p_norm = p.strip()
        if len(p_norm) < 35:
            continue
        lower = p_norm.lower()
        if any(b in lower for b in boilerplate):
            continue
        if p_norm in seen:
            continue
        seen.add(p_norm)
        cleaned.append(p_norm)
    return cleaned


def extract_with_regex_fallback(page_html: str) -> str:
    text = re.sub(r"<script\b[^<]*(?:(?!</script>)<[^<]*)*</script>", " ", page_html, flags=re.IGNORECASE)
    text = re.sub(r"<style\b[^<]*(?:(?!</style>)<[^<]*)*</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()

    # Keep fallback strict to reduce noise from non-article content.
    return text


def _jsonld_find_articleBody(data: object) -> str:
    """Recursively search a JSON-LD object/list for an articleBody string."""
    if isinstance(data, dict):
        body = data.get("articleBody")
        if isinstance(body, str) and body:
            return body
        graph = data.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found = _jsonld_find_articleBody(item)
                if found:
                    return found
    elif isinstance(data, list):
        for item in data:
            found = _jsonld_find_articleBody(item)
            if found:
                return found
    return ""


def extract_jsonld_articleBody(page_html: str) -> str:
    """Extract articleBody from JSON-LD structured data embedded in the page."""
    if BeautifulSoup is not None:
        soup = BeautifulSoup(page_html, "html.parser")
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                body = _jsonld_find_articleBody(data)
                if body:
                    return body.strip()
            except Exception:
                pass
    else:
        for m in re.finditer(
            r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
            page_html,
            re.DOTALL | re.IGNORECASE,
        ):
            try:
                data = json.loads(m.group(1))
                body = _jsonld_find_articleBody(data)
                if body:
                    return body.strip()
            except Exception:
                pass
    return ""


def _extract_old_bbc_article_paragraphs(page_html: str) -> str:
    """Extract paragraphs from old-format BBC article pages (no data-component).

    Old BBC pages (pre-2024 URL format: /news/uk-12345678) have an <article>
    tag containing <p> elements but no data-component="text-block" attributes.
    This function extracts <p> content from within the first <article> region,
    stopping at common end-of-article markers.
    """
    # Find <article> region
    article_start = re.search(r"<article\b", page_html, re.I)
    if not article_start:
        return ""
    article_end = page_html.find("</article>", article_start.start())
    if article_end == -1:
        article_end = len(page_html)
    else:
        article_end += len("</article>")

    article_html = page_html[article_start.start():article_end]

    # Stop at "Related" sections within article
    for marker in ("Related internet links", "Related stories",
                    "Related topics", "More on this story"):
        idx = article_html.find(marker)
        if idx != -1:
            article_html = article_html[:idx]

    # Extract <p> tags
    paragraphs: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", article_html, re.DOTALL):
        inner = m.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) >= 35:
            paragraphs.append(text)

    return "\n\n".join(paragraphs)


def _extract_bbc_paragraphs_regex(page_html: str) -> str:
    """Extract BBC article paragraphs using pure regex (no BeautifulSoup required).

    Uses data-component="text-block" positions as boundaries to isolate the
    article body, then extracts <p> tag text from within that region.
    Stops at data-component="links-block" (Related section) or tag-list-block.
    """
    first_tb_pos = page_html.find('data-component="text-block"')
    if first_tb_pos == -1:
        return ""

    # Walk back to the opening < of the div containing this attribute.
    open_tag_pos = page_html.rfind("<", 0, first_tb_pos)
    if open_tag_pos == -1:
        open_tag_pos = first_tb_pos

    # Find end boundary: links-block (Related) or tag-list-block.
    end_candidates: List[int] = []
    for marker in ('data-component="links-block"', 'data-component="tag-list-block"'):
        pos = page_html.find(marker, open_tag_pos)
        if pos != -1:
            end_candidates.append(pos)
    end_pos = min(end_candidates) if end_candidates else len(page_html)

    article_html = page_html[open_tag_pos:end_pos]

    paragraphs: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", article_html, re.DOTALL):
        inner = m.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) >= 35:
            paragraphs.append(text)

    return "\n\n".join(paragraphs)


def _extract_bbc_specific_text(page_html: str) -> str:
    """Extract article paragraphs using BBC-specific structural selectors.

    When BeautifulSoup is available, uses attribute selectors on a parsed DOM.
    When not available, falls back to _extract_bbc_paragraphs_regex.
    """
    if BeautifulSoup is None:
        return _extract_bbc_paragraphs_regex(page_html)

    soup = BeautifulSoup(page_html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form", "svg"]):
        tag.decompose()
    for selector_attrs in BBC_ARTICLE_SELECTORS:
        blocks = soup.find_all(attrs=selector_attrs)
        if not blocks:
            continue
        paragraphs: List[str] = []
        for block in blocks:
            for p in block.find_all("p"):
                text = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
                if len(text) >= 35:
                    paragraphs.append(text)
        if len(paragraphs) >= 5:
            return "\n\n".join(paragraphs)
    return _extract_bbc_paragraphs_regex(page_html)


def _is_language_list_paragraph(text: str) -> bool:
    """Detect BBC language-list boilerplate (dense mix of language names and non-ASCII)."""
    if len(text) < 30:
        return False
    non_ascii = sum(1 for c in text if ord(c) > 127)
    if non_ascii / len(text) > 0.25:
        if re.search(
            r"\b(Amharic|Bangla|Burmese|Hausa|Hindi|Igbo|Kinyarwanda|Kirundi|Kyrgyz|"
            r"Marathi|Nepali|Pashto|Pidgin|Punjabi|Sinhala|Somali|Swahili|Tamil|Telugu|"
            r"Tigrinya|Yoruba)\b",
            text,
            re.IGNORECASE,
        ):
            return True
    return False


def clean_bbc_boilerplate(text: str) -> str:
    """Remove BBC site chrome and boilerplate from extracted text.

    Splits on paragraph boundaries (\n\n) if present.  Falls back to \n
    splitting.  For single-line text (no newlines at all), attempts to
    truncate at the first 'Related' or footer anchor rather than applying
    paragraph-level pattern filters, which would incorrectly discard the
    entire text if a boilerplate phrase appears anywhere in the line.

    Always stops collecting at "Related", "More from the BBC", or
    "Follow BBC on:" section markers.
    """
    if "\n\n" in text:
        parts = re.split(r"\n\n+", text)
    elif "\n" in text:
        parts = text.splitlines()
    else:
        # Single flat line: truncate at the first boilerplate anchor.
        # The article body comes before "Related" / footer markers.
        cut = len(text)
        for anchor in (r" Related ", r" More from the BBC ", r" Follow BBC on:"):
            idx = text.find(anchor)
            if idx != -1:
                cut = min(cut, idx)
        text = text[:cut].strip()
        # Re-split on double whitespace runs as a crude paragraph separator.
        parts = [text] if text else []

    cleaned: List[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue

        # Stop triggers: section headers marking end of article body.
        if re.match(r"^(Related|More from the BBC)\b", part, re.IGNORECASE):
            break
        if re.match(r"^Follow BBC on:", part, re.IGNORECASE):
            break

        skip = False
        for pattern in BBC_BOILERPLATE_PATTERNS:
            if pattern.search(part):
                skip = True
                break
        if skip:
            continue

        if _is_language_list_paragraph(part):
            continue

        cleaned.append(part)

    return "\n\n".join(cleaned).strip()


def count_words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def allocate_candidate_id(
    topic_abbr: str,
    next_n: int,
    used_ids: Set[str],
    txt_dir: Path,
) -> Tuple[str, int]:
    n = next_n
    while True:
        candidate_id = f"{topic_abbr}_BBC_{n:03d}"
        txt_path = txt_dir / f"{candidate_id}.txt"
        if candidate_id not in used_ids and not txt_path.exists():
            used_ids.add(candidate_id)
            return candidate_id, n + 1
        n += 1


def run_collect(args: argparse.Namespace) -> int:
    root, csv_path, txt_dir = project_paths()
    summary = Summary(feed_url_used=args.feed_url)

    ensure_candidate_csv(csv_path)

    topic_abbr = TOPIC_ABBR[args.topic]
    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)
    next_n = max_topic_n + 1

    if not args.dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    try:
        items = parse_feed(args.feed_url)
    except requests.RequestException as exc:
        print(f"Error: feed request failed: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    summary.feed_items_seen = len(items)

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days_back)
    selected_items: List[FeedItem] = []
    for item in items:
        if len(selected_items) >= args.max_items:
            break
        if item.pub_dt is not None and item.pub_dt < cutoff:
            continue
        selected_items.append(item)

    rows_to_append: List[Dict[str, str]] = []

    for item in selected_items:
        title = item.title.strip()
        url = item.link.strip()
        publication_date = item.pub_raw.strip()

        if not url:
            continue

        if url in existing_urls:
            summary.duplicates_skipped += 1
            if args.dry_run:
                print(f"[SKIP duplicate] {url}")
            continue

        if looks_excluded_format(title, url):
            summary.filtered_by_genre += 1
            if args.dry_run:
                print(f"[SKIP genre/format] {url}")
            continue

        try:
            page_html = fetch_article_html(url)
            summary.articles_fetched += 1
        except (requests.RequestException, RuntimeError) as exc:
            summary.filtered_by_genre += 1
            if args.dry_run:
                print(f"[SKIP fetch/format] {url} :: {exc}")
            continue

        html_title = extract_title_from_html(page_html)
        final_title = title or html_title

        if looks_excluded_format(final_title, url):
            summary.filtered_by_genre += 1
            if args.dry_run:
                print(f"[SKIP genre/format post-fetch] {url}")
            continue

        extracted_text = extract_article_text(page_html)
        extracted_text = extracted_text.strip()

        if len(extracted_text) < MIN_TRUSTED_CHARS:
            summary.filtered_by_genre += 1
            if args.dry_run:
                print(f"[SKIP weak extraction] {url}")
            continue

        word_count = count_words(extracted_text)
        if word_count < MIN_WORD_COUNT or word_count > MAX_WORD_COUNT:
            summary.filtered_by_length += 1
            if args.dry_run:
                print(f"[SKIP length {word_count}] {url}")
            continue

        if not publication_date:
            publication_date = extract_pubdate_from_html(page_html)

        candidate_id, next_n = allocate_candidate_id(topic_abbr, next_n, used_ids, txt_dir)
        txt_rel = Path("data") / "fulltexts" / "bbc" / f"{candidate_id}.txt"
        txt_abs = root / txt_rel

        row = {
            "candidate_id": candidate_id,
            "topic": args.topic,
            "subtopic": args.subtopic,
            "outlet": "BBC",
            "country": "UK",
            "title": final_title,
            "url": url,
            "publication_date": publication_date,
            "search_query_used": "bbc_feed_collect",
            "section_or_page": args.feed_url,
            "candidate_type": "primary_candidate",
            "suspected_genre": "hard_news",
            "suspected_length_band": "target",
            "word_count": str(word_count),
            "fulltext_txt_path": txt_rel.as_posix(),
            "keep_or_drop": "maybe",
            "manual_priority": "",
            "manual_notes": "",
        }

        if args.dry_run:
            print(f"[WOULD ADD] {candidate_id} :: {url} :: {word_count} words")
        else:
            if txt_abs.exists():
                # Safety check: never overwrite existing text files.
                summary.filtered_by_genre += 1
                print(f"[SKIP existing txt path] {txt_abs}")
                continue
            txt_abs.write_text(extracted_text + "\n", encoding="utf-8")
            summary.txt_files_saved += 1
            rows_to_append.append(row)

        existing_urls.add(url)
        summary.candidates_added += 1

    if not args.dry_run and rows_to_append:
        with csv_path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            for row in rows_to_append:
                writer.writerow(row)

    print("--- BBC Collection Summary ---")
    print(f"Feed URL used: {summary.feed_url_used}")
    print(f"Feed items seen: {summary.feed_items_seen}")
    print(f"Articles fetched: {summary.articles_fetched}")
    print(f"Candidates added: {summary.candidates_added}")
    print(f"Duplicates skipped: {summary.duplicates_skipped}")
    print(f"Filtered by genre/format: {summary.filtered_by_genre}")
    print(f"Filtered by length: {summary.filtered_by_length}")
    print(f"Txt files saved: {summary.txt_files_saved}")

    return 0


def main() -> int:
    args = parse_args()

    if args.list_feeds:
        print_feed_mapping()
        if not args.collect:
            return 0

    if args.collect:
        return run_collect(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
