#!/usr/bin/env python3
"""Collect Reuters article candidates via sitemap discovery and Wayback Machine.

Reuters (reuters.com) is behind Cloudflare bot protection, so direct HTTP
requests to article pages return 401.  However, Reuters' Arc Publishing
sitemaps are accessible and provide article URLs with section paths and dates.

Discovery mechanisms (in priority order):
  1. Reuters sitemaps (primary): paginated XML sitemaps listing article URLs
     - Main sitemap: 100 URLs per page, filtered by section path
     - News sitemap: 50 URLs per page, includes article titles for keyword matching
  2. Wayback CDX API (secondary): archived URL discovery by prefix
  3. DuckDuckGo search (tertiary fallback): site:reuters.com queries

Article fetch uses Wayback Machine snapshots (direct reuters.com requests
are blocked by Cloudflare).
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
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
# Reuters-specific constants
# ---------------------------------------------------------------------------
OUTLET = "Reuters"
OUTLET_CODE = "REU"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
REQUEST_TIMEOUT = 15
WAYBACK_TIMEOUT = 30
MIN_WORD_COUNT = 700
MAX_WORD_COUNT = 1600
MIN_TRUSTED_CHARS = 2500

REUTERS_BASE_URL = "https://www.reuters.com"
WAYBACK_AVAIL_URL = "https://archive.org/wayback/available"
DDG_LITE_URL = "https://lite.duckduckgo.com/lite/"
WAYBACK_AVAIL_TIMEOUT = 15  # seconds — availability API should be fast

# Reuters Arc Publishing sitemaps (accessible despite Cloudflare)
SITEMAP_URL = "https://www.reuters.com/arc/outboundfeeds/sitemap/?outputType=xml"
NEWS_SITEMAP_URL = "https://www.reuters.com/arc/outboundfeeds/news-sitemap/?outputType=xml"
SITEMAP_DELAY = 1.5  # Polite delay between sitemap page fetches

# Delay between HTTP requests to be polite
FETCH_DELAY = 1.5
SEARCH_PAGE_DELAY = 3.0
WAYBACK_DELAY = 2.0

# ---------------------------------------------------------------------------
# Reuters section paths per topic
# ---------------------------------------------------------------------------
REUTERS_TOPIC_SECTIONS: Dict[str, List[str]] = {
    "Politics": ["/world/", "/world/us/", "/world/europe/", "/world/uk/"],
    "Health": ["/business/healthcare-pharmaceuticals/"],
    "Environmental Issues": ["/sustainability/", "/business/environment/"],
    "Economy, Business and Finance": ["/business/", "/markets/", "/business/finance/"],
    "Crime, Law and Justice": ["/legal/"],
    "Disasters and Accidents": [],
    "Science and Technology": ["/technology/", "/technology/science/"],
    "Social Issues": [],
    "Unrest, Conflicts and War": ["/world/", "/world/middle-east/", "/world/africa/"],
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
    re.compile(r"\bfact check\b", re.I),
    re.compile(r"\bquiz\b", re.I),
    re.compile(r"\bbreakingviews\b", re.I),
    re.compile(r"things to know", re.I),
    re.compile(r"what to watch", re.I),
    re.compile(r"\bcolumn\b", re.I),
]

URL_SKIP_SEGMENTS: Sequence[str] = (
    "/video/", "/videos/", "/live-updates/", "/gallery/",
    "/photo-gallery/", "/podcast/", "/oddities/",
    "/breakingviews/", "/sponsored/", "/graphics/",
    "/investigates/",
)

# Reuters boilerplate patterns for cleaning extracted text.
REUTERS_BOILERPLATE_PATTERNS: Sequence[re.Pattern[str]] = [
    re.compile(r"^Reporting by\b", re.I),
    re.compile(r"^Editing by\b", re.I),
    re.compile(r"^Writing by\b", re.I),
    re.compile(r"^Compiled by\b", re.I),
    re.compile(r"^Additional reporting by\b", re.I),
    re.compile(r"Our Standards:\s*The Thomson Reuters", re.I),
    re.compile(r"^Sign up here", re.I),
    re.compile(r"opens new tab\s*$", re.I),
    re.compile(r"^Register for free", re.I),
    re.compile(r"Thomson Reuters Trust Principles", re.I),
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
    filtered_by_wayback: int = 0
    txt_files_saved: int = 0


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def project_paths() -> Tuple[Path, Path, Path]:
    root = Path(__file__).resolve().parents[2]
    csv_path = root / "data" / "candidates" / "candidate_pool_master.csv"
    txt_dir = root / "data" / "fulltexts" / "reuters"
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
    """Allocate the next available candidate ID for this Reuters topic."""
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
def fetch_with_retry(url: str, max_retries: int = 1, backoff: float = 2.0,
                     timeout: int = REQUEST_TIMEOUT) -> str:
    """Fetch a URL with retry on transient errors."""
    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(url, timeout=(5, timeout),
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


def fetch_via_wayback(article_url: str) -> Optional[str]:
    """Fetch a Reuters article via Wayback Machine snapshot.

    Returns the page HTML if a snapshot is available, None otherwise.
    Uses tight timeouts so a single URL never blocks for more than ~50s.
    """
    # Step 1: availability check (should be fast)
    try:
        avail_url = f"{WAYBACK_AVAIL_URL}?url={urllib.parse.quote(article_url, safe='')}"
        resp = requests.get(avail_url, timeout=WAYBACK_AVAIL_TIMEOUT,
                            headers={"User-Agent": USER_AGENT})
        if resp.status_code != 200:
            return None
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        return None
    except Exception:
        return None

    try:
        data = resp.json()
    except Exception:
        return None

    snap = data.get("archived_snapshots", {}).get("closest", {})
    if not snap or not snap.get("available"):
        return None

    snap_url = snap["url"]
    # Use HTTPS for the snapshot
    if snap_url.startswith("http://"):
        snap_url = "https://" + snap_url[7:]

    # Step 2: fetch the actual snapshot (capped at WAYBACK_TIMEOUT)
    try:
        page_resp = requests.get(snap_url, timeout=WAYBACK_TIMEOUT,
                                 headers={"User-Agent": USER_AGENT})
        if page_resp.status_code == 200 and len(page_resp.text) > 5000:
            return page_resp.text
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        return None
    except Exception:
        return None

    return None


def fetch_article(url: str) -> Optional[str]:
    """Fetch a Reuters article, trying direct first then Wayback.

    Direct fetch will typically fail (Cloudflare 401) but is attempted
    in case Reuters access changes.
    """
    # Try direct fetch first
    try:
        page = fetch_with_retry(url, max_retries=0, timeout=REQUEST_TIMEOUT)
        if len(page) > 10000:  # Real articles are much larger than 401 pages
            return page
    except Exception:
        pass

    # Fall back to Wayback Machine
    return fetch_via_wayback(url)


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
    # Try og:title (both attribute orders)
    for pat in [r'property="og:title"\s+content="([^"]+)"',
                r'content="([^"]+)"\s+property="og:title"']:
        m = re.search(pat, page_html, re.I)
        if m:
            return html.unescape(m.group(1)).strip()
    # Fallback to <title>
    m = re.search(r"<title[^>]*>(.*?)</title>", page_html, re.I | re.DOTALL)
    if m:
        title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
        for suffix in (" | Reuters", " - Reuters"):
            if title.endswith(suffix):
                title = title[:-len(suffix)].strip()
        return title
    return ""


def extract_pubdate_from_html(page_html: str) -> str:
    """Extract publication date from HTML meta tags or JSON-LD."""
    # Try meta tags (both attribute orders)
    for attr, val in [
        ("property", "article:published_time"),
        ("property", "og:published_time"),
        ("name", "pubdate"),
        ("name", "publishdate"),
    ]:
        for pat in [rf'{attr}="{val}"\s+content="([^"]+)"',
                    rf'content="([^"]+)"\s+{attr}="{val}"']:
            m = re.search(pat, page_html, re.I)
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


def _extract_reuters_paragraphs_testid(page_html: str) -> str:
    """Extract article paragraphs using Reuters' data-testid='paragraph-N' divs.

    Reuters renders article paragraphs as <div data-testid="paragraph-0">,
    <div data-testid="paragraph-1">, etc.
    """
    paras: List[str] = []
    for m in re.finditer(
        r'data-testid="paragraph-\d+"[^>]*>(.*?)</div>', page_html, re.DOTALL
    ):
        inner = m.group(1)
        text = re.sub(r"<[^>]+>", "", inner)
        text = html.unescape(text).strip()
        text = re.sub(r"\s+", " ", text)
        if len(text) >= 20:
            paras.append(text)
    return "\n\n".join(paras)


def _extract_reuters_paragraphs_article_body(page_html: str) -> str:
    """Fallback: extract <p> tags from article-body region."""
    body_m = re.search(r'class="[^"]*article-body[^"]*content[^"]*"[^>]*>', page_html, re.I)
    if not body_m:
        # Try broader match
        body_m = re.search(r'class="[^"]*article-body[^"]*"[^>]*>', page_html, re.I)
    if not body_m:
        return ""

    region = page_html[body_m.end():body_m.end() + 200000]

    # Stop at known boundaries
    for marker in ("tags-line", "article-body__row", "trust-badge",
                    "related-coverage", "Author-bio"):
        idx = region.find(marker)
        if idx > 0:
            region = region[:idx]
            break

    paras: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", region, re.DOTALL):
        text = re.sub(r"<[^>]+>", "", m.group(1))
        text = html.unescape(text).strip()
        text = re.sub(r"\s+", " ", text)
        if len(text) >= 35:
            paras.append(text)

    return "\n\n".join(paras)


def _extract_jsonld_article_body(page_html: str) -> str:
    """Extract articleBody from JSON-LD structured data."""
    for m in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        page_html, re.DOTALL | re.I,
    ):
        try:
            data = json.loads(m.group(1))
            if isinstance(data, dict):
                body = data.get("articleBody")
                if isinstance(body, str) and len(body) > 200:
                    return body.strip()
            elif isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        body = item.get("articleBody")
                        if isinstance(body, str) and len(body) > 200:
                            return body.strip()
        except Exception:
            pass
    return ""


def clean_reuters_boilerplate(text: str) -> str:
    """Remove Reuters boilerplate from extracted text."""
    parts = re.split(r"\n\n+", text) if "\n\n" in text else text.splitlines()

    cleaned: List[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if any(pat.search(part) for pat in REUTERS_BOILERPLATE_PATTERNS):
            continue
        cleaned.append(part)

    return "\n\n".join(cleaned).strip()


def extract_article_text(page_html: str) -> str:
    """Extract article body text using a tiered strategy.

    Tier 1: data-testid paragraph divs (cleanest for Reuters).
    Tier 2: JSON-LD articleBody.
    Tier 3: article-body region <p> tags.
    Tier 4: Broad <p> tag fallback.
    """
    _CLEAN_MIN = 200

    # Tier 1: data-testid paragraphs
    testid = _extract_reuters_paragraphs_testid(page_html)
    if len(testid) >= _CLEAN_MIN:
        return clean_reuters_boilerplate(testid)

    # Tier 2: JSON-LD
    jsonld = _extract_jsonld_article_body(page_html)
    if len(jsonld) >= _CLEAN_MIN:
        return clean_reuters_boilerplate(jsonld)

    # Tier 3: article-body region
    body = _extract_reuters_paragraphs_article_body(page_html)
    if len(body) >= _CLEAN_MIN:
        return clean_reuters_boilerplate(body)

    # Tier 4: Broad fallback — extract all <p> tags
    paragraphs: List[str] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", page_html, re.DOTALL):
        text = re.sub(r"<[^>]+>", "", m.group(1))
        text = html.unescape(text).strip()
        text = re.sub(r"\s+", " ", text)
        if len(text) >= 35:
            paragraphs.append(text)

    broad = "\n\n".join(paragraphs)
    if len(broad) < MIN_TRUSTED_CHARS:
        return ""
    return clean_reuters_boilerplate(broad)


# ---------------------------------------------------------------------------
# URL discovery
# ---------------------------------------------------------------------------
_REUTERS_ARTICLE_URL_RE = re.compile(
    r'(https?://(?:www\.)?reuters\.com/(?:world|business|markets|technology|'
    r'legal|sustainability)/[^\s"<>]+)',
    re.I,
)


def discover_urls_from_ddg(query: str, max_urls: int = 30) -> List[str]:
    """Discover Reuters article URLs via DuckDuckGo Lite search.

    Searches for site:reuters.com {query} and extracts Reuters article URLs
    from the results.  Retries on 202 (rate-limit) responses.
    """
    full_query = f"site:reuters.com {query}"
    resp = None
    for attempt in range(3):
        try:
            resp = requests.post(
                DDG_LITE_URL,
                data={"q": full_query},
                timeout=REQUEST_TIMEOUT,
                headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code == 200:
                break
            if resp.status_code == 202:
                time.sleep(5 * (attempt + 1))
                continue
            print(f"  [DDG ERROR] Status {resp.status_code}")
            return []
        except Exception as exc:
            print(f"  [DDG ERROR] {exc}")
            return []
    if resp is None or resp.status_code != 200:
        print(f"  [DDG ERROR] Rate-limited after retries")
        return []

    urls: List[str] = []
    seen: Set[str] = set()
    for m in _REUTERS_ARTICLE_URL_RE.finditer(resp.text):
        url = m.group(1).split("?")[0].rstrip("/")
        # Filter out section index pages (too short path)
        parts = url.replace("https://", "").replace("http://", "").split("/")
        if len(parts) < 4:
            continue
        if url not in seen:
            seen.add(url)
            urls.append(url)
            if len(urls) >= max_urls:
                break

    return urls


WAYBACK_CDX_URL = "https://web.archive.org/cdx/search/cdx"


def discover_urls_from_cdx(
    url_pattern: str, max_urls: int = 40, from_date: str = "20240101"
) -> List[str]:
    """Discover Reuters article URLs via the Wayback Machine CDX API.

    The CDX API returns URLs that have been archived, which means every
    returned URL is guaranteed to have at least one Wayback snapshot.

    Args:
        url_pattern: Wayback CDX URL pattern, e.g. "www.reuters.com/world/us/*"
        max_urls: Maximum number of unique URLs to return.
        from_date: Only return archives from this date onward (YYYYMMDD).
    """
    try:
        params = {
            "url": url_pattern,
            "output": "json",
            "fl": "original,timestamp",
            "filter": "statuscode:200",
            "limit": str(max_urls * 2),  # over-request since we dedup
            "collapse": "urlkey",
            "from": from_date,
        }
        resp = requests.get(
            WAYBACK_CDX_URL, params=params, timeout=90,
            headers={"User-Agent": USER_AGENT},
        )
        if resp.status_code != 200:
            print(f"  [CDX ERROR] Status {resp.status_code}")
            return []
    except Exception as exc:
        print(f"  [CDX ERROR] {exc}")
        return []

    try:
        data = resp.json()
    except Exception:
        return []

    if len(data) <= 1:
        return []

    urls: List[str] = []
    seen: Set[str] = set()
    for row in data[1:]:  # skip header row
        url = row[0].split("?")[0].rstrip("/")
        # Ensure HTTPS
        if url.startswith("http://"):
            url = "https://" + url[7:]
        # Filter out section index pages
        parts = url.replace("https://", "").replace("http://", "").split("/")
        if len(parts) < 4:
            continue
        # Skip non-article paths
        if any(seg in url.lower() for seg in URL_SKIP_SEGMENTS):
            continue
        if url not in seen:
            seen.add(url)
            urls.append(url)
            if len(urls) >= max_urls:
                break

    return urls


# ---------------------------------------------------------------------------
# Sitemap-based URL discovery (primary for v2)
# ---------------------------------------------------------------------------
_SITEMAP_NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
_NEWS_NS = {
    "s": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "n": "http://www.google.com/schemas/sitemap-news/0.9",
}


def _fetch_sitemap_page(url: str) -> Optional[ET.Element]:
    """Fetch and parse a single sitemap XML page.

    Uses curl instead of requests because Python's SSL stack has
    compatibility issues with Reuters' Cloudflare TLS configuration,
    while curl handles it fine.
    """
    try:
        result = subprocess.run(
            ["curl", "-s", "-A", USER_AGENT, "--max-time", "30", url],
            capture_output=True, text=True, timeout=35,
        )
        if result.returncode != 0 or not result.stdout:
            return None
        return ET.fromstring(result.stdout.encode("utf-8"))
    except Exception as exc:
        print(f"  [SITEMAP ERROR] {exc}")
        return None


def discover_urls_from_sitemap(
    section_prefixes: List[str],
    max_urls: int = 60,
    max_pages: int = 30,
    start_page: int = 0,
) -> List[str]:
    """Discover Reuters article URLs from the main sitemap, filtered by section.

    Fetches paginated sitemap pages (100 URLs each, most recent first) and
    keeps URLs whose path starts with one of the given section prefixes.

    Args:
        section_prefixes: URL path prefixes to match, e.g. ["/world/us/", "/world/europe/"].
        max_urls: Stop after finding this many matching URLs.
        max_pages: Maximum sitemap pages to fetch (each page = 100 URLs).
        start_page: Start from this page offset (0 = most recent). Use higher
            values to skip very recent articles that may not be in Wayback yet.
    """
    urls: List[str] = []
    seen: Set[str] = set()

    for page_idx in range(start_page, start_page + max_pages):
        page_url = SITEMAP_URL if page_idx == 0 else f"{SITEMAP_URL}&from={page_idx * 100}"

        root = _fetch_sitemap_page(page_url)
        if root is None:
            break

        url_elements = root.findall(".//s:url", _SITEMAP_NS)
        if not url_elements:
            break

        for u_el in url_elements:
            loc_el = u_el.find("s:loc", _SITEMAP_NS)
            if loc_el is None:
                continue
            loc = loc_el.text.strip()

            # Extract path from URL
            path = loc.replace("https://www.reuters.com", "").replace("http://www.reuters.com", "")

            # Check if path matches any section prefix
            if not any(path.startswith(prefix) for prefix in section_prefixes):
                continue

            # Skip non-article URLs (section index pages have too few path segments)
            parts = path.strip("/").split("/")
            if len(parts) < 3:
                continue

            # Skip excluded formats
            if any(seg in path.lower() for seg in URL_SKIP_SEGMENTS):
                continue

            # Skip non-English articles (e.g. /es/, /fr/, /ja/)
            if re.match(r"^/[a-z]{2}/", path):
                continue

            clean_url = loc.split("?")[0].rstrip("/")
            if clean_url not in seen:
                seen.add(clean_url)
                urls.append(clean_url)
                if len(urls) >= max_urls:
                    return urls

        time.sleep(SITEMAP_DELAY)

    return urls


def discover_urls_from_news_sitemap(
    section_prefixes: Optional[List[str]] = None,
    title_keywords: Optional[List[str]] = None,
    max_urls: int = 40,
    max_pages: int = 40,
    start_page: int = 0,
) -> List[str]:
    """Discover Reuters article URLs from the news sitemap with title matching.

    The news sitemap includes article titles, allowing keyword-based filtering
    for topics without dedicated Reuters sections (e.g. Disasters, Social Issues).

    Args:
        section_prefixes: Optional URL path prefixes to match.
        title_keywords: Keywords to match in article titles (case-insensitive).
            A URL is included if its title contains ANY of the keywords.
        max_urls: Stop after finding this many matching URLs.
        max_pages: Maximum news sitemap pages to fetch (each page = 50 URLs).
        start_page: Start from this page offset (0 = most recent).
    """
    if not section_prefixes and not title_keywords:
        return []

    # Pre-compile title keyword patterns
    kw_patterns: List[re.Pattern[str]] = []
    if title_keywords:
        kw_patterns = [re.compile(re.escape(kw), re.I) for kw in title_keywords]

    urls: List[str] = []
    seen: Set[str] = set()

    for page_idx in range(start_page, start_page + max_pages):
        page_url = NEWS_SITEMAP_URL if page_idx == 0 else f"{NEWS_SITEMAP_URL}&from={page_idx * 100}"

        root = _fetch_sitemap_page(page_url)
        if root is None:
            break

        url_elements = root.findall(".//s:url", _NEWS_NS)
        if not url_elements:
            break

        for u_el in url_elements:
            loc_el = u_el.find("s:loc", _NEWS_NS)
            if loc_el is None:
                continue
            loc = loc_el.text.strip()

            path = loc.replace("https://www.reuters.com", "").replace("http://www.reuters.com", "")

            # Skip non-English articles
            if re.match(r"^/[a-z]{2}/", path):
                continue

            # Skip excluded formats
            if any(seg in path.lower() for seg in URL_SKIP_SEGMENTS):
                continue

            # Check section prefix match
            section_match = False
            if section_prefixes:
                section_match = any(path.startswith(prefix) for prefix in section_prefixes)

            # Check title keyword match
            title_match = False
            if kw_patterns:
                title_el = u_el.find(".//n:title", _NEWS_NS)
                if title_el is not None and title_el.text:
                    title_text = title_el.text
                    title_match = any(p.search(title_text) for p in kw_patterns)

            if not section_match and not title_match:
                continue

            # Skip section index pages
            parts = path.strip("/").split("/")
            if len(parts) < 3:
                continue

            clean_url = loc.split("?")[0].rstrip("/")
            if clean_url not in seen:
                seen.add(clean_url)
                urls.append(clean_url)
                if len(urls) >= max_urls:
                    return urls

        time.sleep(SITEMAP_DELAY)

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

    for url_idx, url in enumerate(urls, 1):
        # Per-URL progress so the user sees the run is alive
        url_slug = url.split("/")[-2] if url.endswith("/") else url.split("/")[-1]
        url_slug = url_slug[:45]
        sys.stdout.write(f"  [{url_idx}/{len(urls)}] {url_slug}...")
        sys.stdout.flush()

        if url in existing_urls:
            summary.duplicates_skipped += 1
            print(" dup")
            continue

        if looks_excluded_format("", url):
            summary.filtered_by_genre += 1
            print(" skip-url")
            continue

        page_html = fetch_article(url)
        if page_html is None:
            summary.filtered_by_wayback += 1
            print(" no-snapshot")
            continue
        summary.articles_fetched += 1

        title = extract_title_from_html(page_html)
        if looks_excluded_format(title, url):
            summary.filtered_by_genre += 1
            print(" skip-genre")
            continue

        text = extract_article_text(page_html).strip()
        if len(text) < MIN_TRUSTED_CHARS:
            summary.filtered_by_genre += 1
            print(" too-short-text")
            continue

        wc = count_words(text)
        if wc < MIN_WORD_COUNT or wc > MAX_WORD_COUNT:
            summary.filtered_by_length += 1
            print(f" {wc}w-out-of-range")
            continue

        pub_str = extract_pubdate_from_html(page_html)
        if date_cutoff and pub_str:
            pub_dt = parse_any_datetime(pub_str)
            if pub_dt and pub_dt < date_cutoff:
                summary.filtered_by_length += 1
                print(" too-old")
                continue

        # Determine country from URL path
        country = _infer_country(url)

        candidate_id, next_n = allocate_candidate_id(
            topic_abbr, next_n, used_ids, txt_dir,
        )
        txt_rel = Path("data") / "fulltexts" / "reuters" / f"{candidate_id}.txt"
        txt_abs = root / txt_rel

        row = {
            "candidate_id": candidate_id,
            "topic": topic,
            "subtopic": subtopic,
            "outlet": OUTLET,
            "country": country,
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
            print(f" MATCH {wc}w")
            print(f"    [WOULD ADD] {candidate_id} :: {wc}w :: {pub_info} :: "
                  f"{title[:60]}")
        else:
            if txt_abs.exists():
                summary.filtered_by_genre += 1
                print(" file-exists")
                continue
            txt_abs.write_text(text + "\n", encoding="utf-8")
            summary.txt_files_saved += 1
            rows_to_append.append(row)
            print(f" ADDED {wc}w {candidate_id}")

        existing_urls.add(url)
        summary.candidates_added += 1

        if max_candidates > 0 and summary.candidates_added >= max_candidates:
            break

        time.sleep(WAYBACK_DELAY)

    if not dry_run and rows_to_append:
        with csv_path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            for row in rows_to_append:
                writer.writerow(row)

    return summary, next_n


def _infer_country(url: str) -> str:
    """Infer country from Reuters URL path segments."""
    path = url.lower()
    if "/world/us/" in path or "/us-" in path:
        return "US"
    if "/world/uk/" in path or "/uk-" in path:
        return "UK"
    if "/world/europe/" in path:
        return "Europe"
    if "/world/middle-east/" in path:
        return "Middle East"
    if "/world/africa/" in path:
        return "Africa"
    if "/world/asia-pacific/" in path:
        return "Asia-Pacific"
    if "/world/americas/" in path:
        return "Americas"
    return "International"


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
        description="Reuters single-topic candidate collector."
    )
    parser.add_argument("--collect", action="store_true",
                        help="Run collection (without this flag, shows help)")
    parser.add_argument("--topic", help="Benchmark topic name")
    parser.add_argument("--subtopic", help="Subtopic label")
    parser.add_argument("--search-query", help="DuckDuckGo search query")
    parser.add_argument("--url", help="Direct Reuters article URL to process")
    parser.add_argument("--max-items", type=positive_int, default=20,
                        help="Max URLs to process (default: 20)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be added without writing files")
    parser.add_argument("--list-sections", action="store_true",
                        help="Show Reuters section mappings and exit")

    args = parser.parse_args()

    if args.list_sections:
        return args

    if not args.collect:
        parser.error("Use --collect to run collection, or --list-sections to inspect section mappings.")

    if args.collect:
        if not args.topic:
            parser.error("--topic is required with --collect")
        if args.topic not in TOPIC_ABBR:
            parser.error(f"Unsupported --topic: {args.topic}")
        if not args.subtopic:
            args.subtopic = TOPIC_SUBTOPICS.get(args.topic, args.topic)
        if not (args.search_query or args.url):
            parser.error("At least one of --search-query or --url is required")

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
        source_label = "reuters_direct_url"
    elif args.search_query:
        print(f"Searching DuckDuckGo: site:reuters.com {args.search_query}")
        discovered = discover_urls_from_ddg(args.search_query, max_urls=args.max_items)
        source_label = f"ddg_search:{args.search_query}"
        print(f"  Found {len(discovered)} Reuters URLs")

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

    print(f"\n--- Reuters Collection Summary ---")
    print(f"Source: {summary.source_label}")
    print(f"URLs seen: {summary.urls_seen}")
    print(f"Articles fetched (via Wayback): {summary.articles_fetched}")
    print(f"Not in Wayback: {summary.filtered_by_wayback}")
    print(f"Candidates added: {summary.candidates_added}")
    print(f"Duplicates skipped: {summary.duplicates_skipped}")
    print(f"Filtered by genre/format: {summary.filtered_by_genre}")
    print(f"Filtered by length: {summary.filtered_by_length}")
    print(f"Txt files saved: {summary.txt_files_saved}")

    return 0


def main() -> int:
    args = parse_args()

    if args.list_sections:
        print("Reuters section page mappings:")
        for topic, sections in REUTERS_TOPIC_SECTIONS.items():
            if sections:
                print(f"\n- {topic}")
                for s in sections:
                    print(f"  - reuters.com{s}")
            else:
                print(f"\n- {topic}: (no dedicated section — use search)")
        return 0

    if args.collect:
        return run_collect(args)

    return 0


if __name__ == "__main__":
    sys.exit(main())
