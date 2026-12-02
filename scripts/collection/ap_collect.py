#!/usr/bin/env python3
"""Collect AP News article candidates via hub pages, search, or direct URLs.

This script discovers AP candidate articles, fetches article pages, extracts
text, applies format/length filters, writes full-text files, and appends
valid rows into the shared candidate pool CSV.

AP discovery mechanisms:
  - Hub/topic pages: apnews.com/hub/{slug}
  - Search pages: apnews.com/search?q={query}
  - Direct article URLs: apnews.com/article/{slug}
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import requests

# ---------------------------------------------------------------------------
# Shared project constants (imported from bbc_collect to stay in sync)
# ---------------------------------------------------------------------------
from bbc_collect import (
    CSV_COLUMNS,
    TOPIC_ABBR,
    count_words,
    ensure_candidate_csv,
)

# ---------------------------------------------------------------------------
# AP-specific constants
# ---------------------------------------------------------------------------
OUTLET = "AP"
OUTLET_CODE = "AP"
USER_AGENT = "EmotionalNarrationAPCollector/1.0"
REQUEST_TIMEOUT = 25
MIN_WORD_COUNT = 700
MAX_WORD_COUNT = 1600
MIN_TRUSTED_CHARS = 2500

AP_BASE_URL = "https://apnews.com"
AP_SEARCH_URL = "https://apnews.com/search"

# Delay between HTTP requests to be polite
FETCH_DELAY = 1.0
SEARCH_PAGE_DELAY = 2.0

# ---------------------------------------------------------------------------
# AP hub page slug mapping per topic
# ---------------------------------------------------------------------------
AP_TOPIC_HUBS: Dict[str, List[str]] = {
    "Politics": ["politics", "us-politics"],
    "Health": ["health"],
    "Environmental Issues": ["climate-and-environment"],
    "Economy, Business and Finance": ["business", "financial-markets"],
    "Crime, Law and Justice": [],
    "Disasters and Accidents": [],
    "Science and Technology": ["science", "technology"],
    "Social Issues": [],
    "Unrest, Conflicts and War": ["wars-and-conflicts"],
}

# Default subtopics per topic (matching existing CSV conventions).
TOPIC_SUBTOPICS: Dict[str, str] = {
    "Politics": "government elections and political institutions",
    "Health": "outbreaks, health-system pressure, public-health decisions, and health-policy responses",
    "Environmental Issues": "pollution, contamination, emissions regulation, environmental governance, and ecological risk",
    "Economy, Business and Finance": "macroeconomic policy, business distress, industrial strategy, labour-market shocks, and public-finance decisions",
    "Crime, Law and Justice": "criminal investigations, prosecutions, court decisions, sentencing, policing controversies, and justice-system failures",
    "Disasters and Accidents": "natural disasters, industrial accidents, transport disasters, and emergency-response failures",
    "Science and Technology": "AI governance, scientific breakthroughs, technology regulation, platform power, and research controversies",
    "Social Issues": "housing stress, migration pressure, welfare strain, inequality, and institutional impacts on communities",
    "Unrest, Conflicts and War": "armed conflict, civil unrest, protest movements, military operations, and ceasefire negotiations",
}


# ---------------------------------------------------------------------------
# Genre/format skip patterns
# ---------------------------------------------------------------------------
GENRE_SKIP_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"\blive\b", re.I),
    re.compile(r"live[-\s]?update", re.I),
    re.compile(r"\bopinion\b", re.I),
    re.compile(r"\bcommentary\b", re.I),
    re.compile(r"\banalysis\b", re.I),
    re.compile(r"\bexplainer\b", re.I),
    re.compile(r"\bvideo\b", re.I),
    re.compile(r"\baudio\b", re.I),
    re.compile(r"\bpodcast\b", re.I),
    re.compile(r"\bnewsletter\b", re.I),
    re.compile(r"\bphoto gallery\b", re.I),
    re.compile(r"\bap photos\b", re.I),
    re.compile(r"\bfact check\b", re.I),
    re.compile(r"\bquiz\b", re.I),
    re.compile(r"things to know", re.I),
    re.compile(r"what to watch", re.I),
]

URL_SKIP_SEGMENTS: Sequence[str] = (
    "/video/", "/videos/", "/live-updates/", "/gallery/",
    "/photo-gallery/", "/podcast/", "/oddities/",
)

# AP boilerplate patterns for cleaning extracted text.
AP_BOILERPLATE_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"^associated press", re.I),
    re.compile(r"copyright \d{4}", re.I),
    re.compile(r"all rights reserved", re.I),
    re.compile(r"^ap\s", re.I),
    re.compile(r"\bfollow ap\b", re.I),
    re.compile(r"\bdownload the ap news app\b", re.I),
    re.compile(r"\bsign up for\b.*\bnewsletter\b", re.I),
]


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------
@dataclass
class Summary:
    source_label: str
    urls_seen: int = 0
    articles_fetched: int = 0
    candidates_added: int = 0
    duplicates_skipped: int = 0
    filtered_by_genre: int = 0
    filtered_by_length: int = 0
    txt_files_saved: int = 0


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def project_paths() -> Tuple[Path, Path, Path]:
    root = Path(__file__).resolve().parents[2]
    csv_path = root / "data" / "candidates" / "candidate_pool_master.csv"
    txt_dir = root / "data" / "fulltexts" / "ap"
    return root, csv_path, txt_dir


def load_existing_state(csv_path: Path, topic_abbr: str) -> Tuple[Set[str], Set[str], int]:
    """Load existing URLs, candidate IDs, and max topic sequence number."""
    existing_urls: Set[str] = set()
    existing_ids: Set[str] = set()
    max_topic_n = 0
    pattern = re.compile(rf"^{re.escape(topic_abbr)}_{re.escape(OUTLET_CODE)}_(\d+)$")

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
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


def allocate_candidate_id(
    topic_abbr: str,
    next_n: int,
    used_ids: Set[str],
    txt_dir: Path,
) -> Tuple[str, int]:
    """Allocate the next available candidate ID for this AP topic."""
    n = next_n
    while True:
        candidate_id = f"{topic_abbr}_{OUTLET_CODE}_{n:03d}"
        txt_path = txt_dir / f"{candidate_id}.txt"
        if candidate_id not in used_ids and not txt_path.exists():
            used_ids.add(candidate_id)
            return candidate_id, n + 1
        n += 1


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------
def fetch_with_retry(url: str, max_retries: int = 2, backoff: float = 3.0) -> str:
    """Fetch a URL with retry on transient errors."""
    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT,
                                headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            return resp.text
        except (requests.exceptions.SSLError,
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout) as exc:
            if attempt < max_retries:
                time.sleep(backoff * (attempt + 1))
                continue
            raise


# ---------------------------------------------------------------------------
# Format/genre filtering
# ---------------------------------------------------------------------------
def looks_excluded_format(title: str, url: str) -> bool:
    """Check if title or URL suggests excluded content format."""
    url_lower = url.lower()
    if any(seg in url_lower for seg in URL_SKIP_SEGMENTS):
        return True

    combined = f"{title} {url}".lower()
    for pat in GENRE_SKIP_PATTERNS:
        if pat.search(combined):
            return True

    return False


# ---------------------------------------------------------------------------
# Article text extraction
# ---------------------------------------------------------------------------
def extract_title_from_html(page_html: str) -> str:
    """Extract title from HTML page."""
    # Try og:title first
    m = re.search(r'property="og:title"\s+content="([^"]+)"', page_html, re.I)
    if m:
        return html.unescape(m.group(1)).strip()
    # Fallback to <title>
    m = re.search(r"<title[^>]*>(.*?)</title>", page_html, re.I | re.DOTALL)
    if m:
        title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
        # Strip common AP suffixes
        for suffix in (" | AP News", " - The Associated Press", " | AP"):
            if title.endswith(suffix):
                title = title[:-len(suffix)].strip()
        return title
    return ""


def extract_pubdate_from_html(page_html: str) -> str:
    """Extract publication date from HTML meta tags."""
    for attr, val in [
        ("property", "article:published_time"),
        ("property", "og:published_time"),
        ("name", "pubdate"),
        ("name", "publishdate"),
    ]:
        m = re.search(
            rf'{attr}="{val}"\s+content="([^"]+)"', page_html, re.I
        )
        if m:
            return m.group(1).strip()
    # Try datePublished in JSON-LD
    m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', page_html)
    if m:
        return m.group(1).strip()
    return ""


def parse_any_datetime(raw: str) -> Optional[datetime]:
    """Parse a datetime string in various formats."""
    if not raw:
        return None
    text = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _extract_jsonld_article_body(page_html: str) -> str:
    """Extract articleBody from JSON-LD structured data."""
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        page_html, re.DOTALL | re.I,
    ):
        try:
            data = json.loads(m.group(1))
            body = _find_article_body(data)
            if body:
                return body.strip()
        except Exception:
            pass
    return ""


def _find_article_body(data: object) -> str:
    """Recursively search JSON-LD for articleBody."""
    if isinstance(data, dict):
        body = data.get("articleBody")
        if isinstance(body, str) and body:
            return body
        graph = data.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found = _find_article_body(item)
                if found:
                    return found
    elif isinstance(data, list):
        for item in data:
            found = _find_article_body(item)
            if found:
                return found
    return ""


def _extract_ap_article_paragraphs(page_html: str) -> str:
    """Extract article paragraphs from AP article pages using regex.

    AP articles use <div class="RichTextStoryBody RichTextBody"> or
    <div class="Page-storyBody ..."> to hold article text in <p> tags.
    Because these containers have nested <div>s, we locate the opening
    tag and scan forward for <p> paragraphs rather than relying on a
    single regex to capture the closing tag.
    """
    # Find the start of the article body region.
    body_start = -1

    # Strategy 1: <article> tag
    article_m = re.search(r"<article\b[^>]*>", page_html, re.I)
    if article_m:
        body_start = article_m.end()
        body_end_m = page_html.find("</article>", body_start)
        if body_end_m != -1:
            body_html = page_html[body_start:body_end_m]
        else:
            body_html = page_html[body_start:]
    else:
        body_html = ""

    # Strategy 2: AP-specific class containers
    if not body_html:
        for cls in ("RichTextStoryBody", "Page-storyBody"):
            m = re.search(
                rf'class="[^"]*{re.escape(cls)}[^"]*"[^>]*>',
                page_html, re.I,
            )
            if m:
                body_start = m.end()
                # Take a generous slice from the start of this container
                body_html = page_html[body_start:body_start + 200000]
                break

    if not body_html:
        return ""

    # Stop at common end-of-article markers
    for marker in ("Related stories", "Related coverage",
                    "Author-bio", "___", "---"):
        idx = body_html.find(marker)
        if idx != -1:
            body_html = body_html[:idx]

    # Extract paragraphs
    paragraphs: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", body_html, re.DOTALL):
        inner = m.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) >= 35:
            paragraphs.append(text)

    return "\n\n".join(paragraphs)


def clean_ap_boilerplate(text: str) -> str:
    """Remove AP boilerplate from extracted text."""
    if "\n\n" in text:
        parts = re.split(r"\n\n+", text)
    elif "\n" in text:
        parts = text.splitlines()
    else:
        parts = [text] if text else []

    cleaned: List[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        skip = False
        for pat in AP_BOILERPLATE_PATTERNS:
            if pat.search(part):
                skip = True
                break
        if skip:
            continue
        cleaned.append(part)

    return "\n\n".join(cleaned).strip()


def extract_article_text(page_html: str) -> str:
    """Extract article body text using a tiered strategy.

    Tier 1: JSON-LD articleBody (cleanest).
    Tier 2: AP-specific paragraph extraction from article containers.
    Tier 3: Broad regex fallback.
    """
    _CLEAN_MIN = 200

    # Tier 1: JSON-LD
    jsonld = _extract_jsonld_article_body(page_html)
    if len(jsonld) >= _CLEAN_MIN:
        return clean_ap_boilerplate(jsonld)

    # Tier 2: AP-specific selectors
    ap_text = _extract_ap_article_paragraphs(page_html)
    if len(ap_text) >= _CLEAN_MIN:
        return clean_ap_boilerplate(ap_text)

    # Tier 3: Broad fallback — extract all <p> tags from page
    paragraphs: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", page_html, re.DOTALL):
        inner = m.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = html.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) >= 35:
            paragraphs.append(text)

    broad = "\n\n".join(paragraphs)
    if len(broad) < MIN_TRUSTED_CHARS:
        return ""
    return clean_ap_boilerplate(broad)


# ---------------------------------------------------------------------------
# URL discovery
# ---------------------------------------------------------------------------
_AP_ARTICLE_URL_RE = re.compile(
    r'href="(https?://apnews\.com/article/[^"?#]+)', re.I
)


def discover_urls_from_hub(hub_slug: str, max_urls: int = 30) -> List[str]:
    """Discover article URLs from an AP hub/topic page."""
    url = f"{AP_BASE_URL}/hub/{hub_slug}"
    try:
        page_html = fetch_with_retry(url)
    except Exception as exc:
        print(f"  [HUB ERROR] {url}: {exc}")
        return []

    urls: List[str] = []
    seen: Set[str] = set()
    for m in _AP_ARTICLE_URL_RE.finditer(page_html):
        article_url = m.group(1).split("?")[0]
        if article_url not in seen:
            seen.add(article_url)
            urls.append(article_url)
            if len(urls) >= max_urls:
                break

    return urls


def discover_urls_from_search(
    query: str, max_pages: int = 3
) -> List[str]:
    """Discover article URLs from AP search results."""
    urls: List[str] = []
    seen: Set[str] = set()

    for page in range(1, max_pages + 1):
        params = {"q": query, "p": str(page)}
        search_url = f"{AP_SEARCH_URL}?{urllib.parse.urlencode(params)}"
        try:
            page_html = fetch_with_retry(search_url)
        except Exception as exc:
            print(f"  [SEARCH ERROR] page {page}: {exc}")
            break

        found = 0
        for m in _AP_ARTICLE_URL_RE.finditer(page_html):
            article_url = m.group(1).split("?")[0]
            if article_url not in seen:
                seen.add(article_url)
                urls.append(article_url)
                found += 1

        if found == 0:
            break
        time.sleep(SEARCH_PAGE_DELAY)

    return urls


# ---------------------------------------------------------------------------
# Core collection logic
# ---------------------------------------------------------------------------
def process_urls(
    topic: str,
    subtopic: str,
    urls: List[str],
    root: Path,
    csv_path: Path,
    txt_dir: Path,
    existing_urls: Set[str],
    used_ids: Set[str],
    next_n: int,
    dry_run: bool,
    source_label: str = "",
    date_cutoff: Optional[datetime] = None,
    max_candidates: int = 0,
) -> Tuple[Summary, int]:
    """Process a list of article URLs through the full extraction pipeline.

    Args:
        max_candidates: Stop after adding this many candidates (0 = unlimited).

    Returns (summary, updated_next_n).
    """
    summary = Summary(source_label=source_label)
    summary.urls_seen = len(urls)
    topic_abbr = TOPIC_ABBR[topic]
    rows_to_append: List[Dict[str, str]] = []

    for url in urls:
        if url in existing_urls:
            summary.duplicates_skipped += 1
            continue

        if looks_excluded_format("", url):
            summary.filtered_by_genre += 1
            continue

        try:
            page_html = fetch_with_retry(url)
            summary.articles_fetched += 1
        except Exception:
            summary.filtered_by_genre += 1
            continue

        title = extract_title_from_html(page_html)
        if looks_excluded_format(title, url):
            summary.filtered_by_genre += 1
            continue

        text = extract_article_text(page_html).strip()
        if len(text) < MIN_TRUSTED_CHARS:
            summary.filtered_by_genre += 1
            continue

        wc = count_words(text)
        if wc < MIN_WORD_COUNT or wc > MAX_WORD_COUNT:
            summary.filtered_by_length += 1
            continue

        pub_str = extract_pubdate_from_html(page_html)
        if date_cutoff and pub_str:
            pub_dt = parse_any_datetime(pub_str)
            if pub_dt and pub_dt < date_cutoff:
                summary.filtered_by_length += 1
                continue

        candidate_id, next_n = allocate_candidate_id(
            topic_abbr, next_n, used_ids, txt_dir,
        )
        txt_rel = Path("data") / "fulltexts" / "ap" / f"{candidate_id}.txt"
        txt_abs = root / txt_rel

        row = {
            "candidate_id": candidate_id,
            "topic": topic,
            "subtopic": subtopic,
            "outlet": OUTLET,
            "country": "US",
            "title": title,
            "url": url,
            "publication_date": pub_str,
            "search_query_used": source_label,
            "section_or_page": source_label,
            "candidate_type": "primary_candidate",
            "suspected_genre": "hard_news",
            "suspected_length_band": "target",
            "word_count": str(wc),
            "fulltext_txt_path": txt_rel.as_posix(),
            "keep_or_drop": "maybe",
            "manual_priority": "",
            "manual_notes": "",
        }

        if dry_run:
            pub_info = pub_str[:10] if pub_str else "no date"
            print(f"  [WOULD ADD] {candidate_id} :: {wc}w :: {pub_info} :: "
                  f"{title[:60]}")
        else:
            if txt_abs.exists():
                summary.filtered_by_genre += 1
                continue
            txt_abs.write_text(text + "\n", encoding="utf-8")
            summary.txt_files_saved += 1
            rows_to_append.append(row)

        existing_urls.add(url)
        summary.candidates_added += 1

        if max_candidates > 0 and summary.candidates_added >= max_candidates:
            break

        time.sleep(FETCH_DELAY)

    if not dry_run and rows_to_append:
        with csv_path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            for row in rows_to_append:
                writer.writerow(row)

    return summary, next_n


# ---------------------------------------------------------------------------
# CLI interface
# ---------------------------------------------------------------------------
def positive_int(raw: str) -> int:
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AP single-topic candidate collector."
    )
    parser.add_argument("--collect", action="store_true",
                        help="Run collection (without this flag, shows help)")
    parser.add_argument("--topic", help="Benchmark topic name")
    parser.add_argument("--subtopic", help="Subtopic label")
    parser.add_argument("--hub", help="AP hub slug (e.g., 'politics')")
    parser.add_argument("--search-query", help="AP search query string")
    parser.add_argument("--url", help="Direct AP article URL to process")
    parser.add_argument("--max-items", type=positive_int, default=20,
                        help="Max URLs to process (default: 20)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be added without writing files")
    parser.add_argument("--list-hubs", action="store_true",
                        help="Show AP hub mappings and exit")

    args = parser.parse_args()

    if args.list_hubs:
        return args

    if not args.collect:
        parser.error("Use --collect to run collection, or --list-hubs to inspect hub mappings.")

    if args.collect:
        if not args.topic:
            parser.error("--topic is required with --collect")
        if args.topic not in TOPIC_ABBR:
            parser.error(f"Unsupported --topic: {args.topic}")
        if not args.subtopic:
            args.subtopic = TOPIC_SUBTOPICS.get(args.topic, args.topic)
        if not (args.hub or args.search_query or args.url):
            parser.error("At least one of --hub, --search-query, or --url is required")

    return args


def run_collect(args: argparse.Namespace) -> int:
    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    topic_abbr = TOPIC_ABBR[args.topic]
    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)
    next_n = max_topic_n + 1

    if not args.dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    # Discover URLs
    discovered: List[str] = []
    source_label = ""

    if args.url:
        discovered = [args.url]
        source_label = f"ap_direct_url"
    elif args.hub:
        print(f"Discovering from hub: {args.hub}")
        discovered = discover_urls_from_hub(args.hub, max_urls=args.max_items)
        source_label = f"ap_hub:{args.hub}"
        print(f"  Found {len(discovered)} article URLs")
    elif args.search_query:
        print(f"Searching: {args.search_query!r}")
        discovered = discover_urls_from_search(args.search_query, max_pages=3)
        source_label = f"ap_search:{args.search_query}"
        print(f"  Found {len(discovered)} article URLs")

    if not discovered:
        print("No URLs discovered.")
        return 0

    summary, _ = process_urls(
        topic=args.topic,
        subtopic=args.subtopic,
        urls=discovered[:args.max_items],
        root=root,
        csv_path=csv_path,
        txt_dir=txt_dir,
        existing_urls=existing_urls,
        used_ids=used_ids,
        next_n=next_n,
        dry_run=args.dry_run,
        source_label=source_label,
    )

    print("\n--- AP Collection Summary ---")
    print(f"Source: {summary.source_label}")
    print(f"URLs seen: {summary.urls_seen}")
    print(f"Articles fetched: {summary.articles_fetched}")
    print(f"Candidates added: {summary.candidates_added}")
    print(f"Duplicates skipped: {summary.duplicates_skipped}")
    print(f"Filtered by genre/format: {summary.filtered_by_genre}")
    print(f"Filtered by length: {summary.filtered_by_length}")
    print(f"Txt files saved: {summary.txt_files_saved}")

    return 0


def main() -> int:
    args = parse_args()

    if args.list_hubs:
        print("AP hub page mappings:")
        for topic, hubs in AP_TOPIC_HUBS.items():
            if hubs:
                print(f"\n- {topic}")
                for hub in hubs:
                    print(f"  - apnews.com/hub/{hub}")
            else:
                print(f"\n- {topic}: (no hub page — use search)")
        return 0

    if args.collect:
        return run_collect(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
