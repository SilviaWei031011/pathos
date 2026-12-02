#!/usr/bin/env python3
"""BBC batch topic collector.

Runs a predefined feed strategy for a single BBC topic, writing directly into
the existing main project pipeline:

  - data/candidates/candidate_pool_master.csv
  - data/fulltexts/bbc/
  - logs/topic_query_runs.md

No separate staging pool or parallel candidate database is created.

Usage examples:

  # Feed-based dry-run for Science and Technology:
  python3 scripts/collection/run_bbc_topic_batch.py --topic "Science and Technology"

  # Feed-based formal collect:
  python3 scripts/collection/run_bbc_topic_batch.py --topic "Health" --collect

  # Search-based retrospective discovery (dry-run):
  python3 scripts/collection/run_bbc_topic_batch.py --topic "Disasters and Accidents" --search

  # Search-based formal collect with date-tiered expansion:
  python3 scripts/collection/run_bbc_topic_batch.py --topic "Social Issues" --search --collect

  # Search-based with custom target:
  python3 scripts/collection/run_bbc_topic_batch.py --topic "Unrest, Conflicts and War" --search --collect --target 12
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import requests

# Import core collection machinery from bbc_collect.py
from bbc_collect import (
    CSV_COLUMNS,
    TOPIC_ABBR,
    Summary,
    allocate_candidate_id,
    count_words,
    ensure_candidate_csv,
    extract_article_text,
    extract_pubdate_from_html,
    extract_title_from_html,
    fetch_article_html,
    load_existing_state,
    looks_excluded_format,
    parse_any_datetime,
    parse_feed,
    project_paths,
    REQUEST_TIMEOUT,
    USER_AGENT,
    MIN_TRUSTED_CHARS,
    MIN_WORD_COUNT,
    MAX_WORD_COUNT,
)

# ---------------------------------------------------------------------------
# Topic strategies: feed URLs + per-feed max-items + role labels
# These reflect the empirically discovered best strategies per topic.
# ---------------------------------------------------------------------------

@dataclass
class FeedPass:
    """A single feed pass in a topic collection strategy.

    Attributes:
        url:       BBC RSS feed URL.
        max_items: Maximum feed entries to evaluate in this pass.
        label:     Short human-readable label for reporting.
        role:      One of 'primary', 'deeper', 'supplementary'.
                   - primary:       the main topic-aligned feed at default depth.
                   - deeper:        the same or main feed with higher max-items.
                   - supplementary: a secondary/cross-cutting feed for extra coverage.
        note:      Optional note for log/reporting context.
    """
    url: str
    max_items: int = 15
    label: str = ""
    role: str = "primary"
    note: str = ""


# Default strategies per topic.  Each topic has an ordered list of feed passes.
# The batch runner iterates them in order, stopping early if the pool target
# is reached.
TOPIC_STRATEGIES: Dict[str, List[FeedPass]] = {
    "Politics": [
        FeedPass("https://feeds.bbci.co.uk/news/politics/rss.xml", 30,
                 "politics feed", "deeper", "main politics feed with deep scan"),
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 15,
                 "UK feed", "supplementary"),
        FeedPass("https://feeds.bbci.co.uk/news/world/rss.xml", 15,
                 "world feed", "supplementary"),
    ],
    "Health": [
        FeedPass("https://feeds.bbci.co.uk/news/health/rss.xml", 30,
                 "health feed", "deeper", "main health feed with deep scan"),
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 15,
                 "UK feed", "supplementary"),
    ],
    "Environmental Issues": [
        FeedPass("https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", 30,
                 "science_and_environment feed", "deeper",
                 "primary ENV source; general news feed not useful for ENV"),
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 15,
                 "UK feed", "supplementary"),
    ],
    "Economy, Business and Finance": [
        FeedPass("https://feeds.bbci.co.uk/news/business/rss.xml", 30,
                 "business feed", "deeper", "primary EBF source"),
        FeedPass("https://feeds.bbci.co.uk/news/rss.xml", 30,
                 "general news feed", "supplementary",
                 "cross-cutting feed for EBF overflow"),
    ],
    "Crime, Law and Justice": [
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 30,
                 "UK feed", "deeper",
                 "best CLJ source; early shallow passes were too weak"),
        FeedPass("https://feeds.bbci.co.uk/news/world/rss.xml", 15,
                 "world feed", "supplementary"),
    ],
    "Disasters and Accidents": [
        FeedPass("https://feeds.bbci.co.uk/news/world/rss.xml", 30,
                 "world feed", "deeper",
                 "DAA events most frequent in world news"),
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 30,
                 "UK feed", "deeper",
                 "UK domestic incidents"),
        FeedPass("https://feeds.bbci.co.uk/news/rss.xml", 15,
                 "general news feed", "supplementary"),
    ],
    "Science and Technology": [
        FeedPass("https://feeds.bbci.co.uk/news/technology/rss.xml", 30,
                 "technology feed", "deeper",
                 "primary SAT source; small feed, deep scan needed"),
        FeedPass("https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", 15,
                 "science_and_environment feed", "supplementary",
                 "limited SAT overlap; mostly ENV content"),
    ],
    "Social Issues": [
        FeedPass("https://feeds.bbci.co.uk/news/uk/rss.xml", 30,
                 "UK feed", "deeper",
                 "SOC content typically in UK domestic news"),
        FeedPass("https://feeds.bbci.co.uk/news/world/rss.xml", 15,
                 "world feed", "supplementary"),
        FeedPass("https://feeds.bbci.co.uk/news/rss.xml", 15,
                 "general news feed", "supplementary"),
    ],
    "Unrest, Conflicts and War": [
        FeedPass("https://feeds.bbci.co.uk/news/world/rss.xml", 30,
                 "world feed", "deeper",
                 "UCW events concentrated in world news"),
        FeedPass("https://feeds.bbci.co.uk/news/rss.xml", 30,
                 "general news feed", "deeper",
                 "cross-cutting feed for major conflict stories"),
    ],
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
# Topic-relevance gating for weak/broad-feed topics
# ---------------------------------------------------------------------------

@dataclass
class TopicRelevanceFilter:
    """Lightweight topic-relevance gate applied before candidate acceptance.

    Used primarily for weak topics (DAA, SOC, UCW) that rely on broad feeds
    (world/uk/general news) where many irrelevant long articles pass genre
    and length filters.

    Matching logic:
      1. Build a probe string from: lowercased title + first ~300 words of body.
      2. If any negative pattern matches the probe → reject.
      3. If positive_required is True, at least one positive pattern must match → else reject.
      4. If positive_required is False, positive patterns are advisory only (no gating).

    Strong topics (Politics, Health, EBF, SAT, ENV) should either have no filter
    or a very permissive one to avoid harming recall from topic-aligned feeds.
    """
    positive: List[re.Pattern[str]] = field(default_factory=list)
    negative: List[re.Pattern[str]] = field(default_factory=list)
    positive_required: bool = True


def _kw(*words: str) -> re.Pattern[str]:
    """Compile a case-insensitive word-boundary pattern for one or more alternatives."""
    alt = "|".join(re.escape(w) for w in words)
    return re.compile(rf"\b(?:{alt})\b", re.IGNORECASE)


def _phrase(*phrases: str) -> re.Pattern[str]:
    """Compile a case-insensitive pattern for literal phrases (no word-boundary)."""
    alt = "|".join(re.escape(p) for p in phrases)
    return re.compile(rf"(?:{alt})", re.IGNORECASE)


# --- Disasters and Accidents ---
_DAA_FILTER = TopicRelevanceFilter(
    positive=[
        _kw("disaster", "disasters", "catastrophe", "catastrophic"),
        _kw("accident", "accidents", "crash", "crashed", "crashes"),
        _kw("flood", "floods", "flooding", "flooded"),
        _kw("earthquake", "earthquakes", "quake", "tremor"),
        _kw("storm", "storms", "hurricane", "hurricanes", "cyclone", "typhoon", "tornado"),
        _kw("fire", "fires", "blaze", "inferno", "wildfire", "wildfires"),
        _kw("explosion", "explosions", "exploded", "blast", "blasts"),
        _kw("collapse", "collapsed", "collapses"),
        _kw("derailment", "derailed", "derail"),
        _kw("shipwreck", "capsized", "capsizes", "sinking", "sank", "sunk"),
        _kw("avalanche", "landslide", "landslides", "mudslide"),
        _kw("drought", "droughts"),
        _kw("eruption", "erupted", "volcanic"),
        _kw("tsunami", "tsunamis"),
        _kw("killed", "dead", "deaths", "died", "death toll"),
        _kw("injured", "injuries", "casualties", "fatalities"),
        _kw("rescue", "rescuers", "rescued", "search and rescue"),
        _kw("evacuation", "evacuated", "evacuate"),
        _kw("wreckage", "debris"),
        _phrase("chemical leak", "chemical spill", "oil spill", "gas explosion",
                "mine disaster", "mine collapse", "building collapse",
                "plane crash", "train crash", "bus crash", "car crash",
                "bridge collapse", "dam burst", "dam collapse",
                "emergency response", "emergency services"),
    ],
    negative=[
        _kw("obesity", "overweight", "dieting"),
        _phrase("weight loss", "weight-loss", "slimming drug", "slimming drugs"),
        _kw("celebrity", "celebrities", "actress", "actor", "entertainer"),
        _kw("album", "albums", "concert", "concerts", "tour", "gig"),
        _kw("film", "films", "movie", "movies", "cinema", "box office"),
        _kw("fashion", "runway", "couture"),
        _kw("recipe", "recipes", "cooking", "cookbook"),
        _kw("lifestyle"),
        _phrase("adoption reform", "adoption system"),
        _kw("football", "cricket", "rugby", "tennis", "golf"),
        _phrase("reality TV", "reality show", "talent show"),
        _phrase("music festival"),
    ],
    positive_required=True,
)

# --- Social Issues ---
_SOC_FILTER = TopicRelevanceFilter(
    positive=[
        _kw("housing", "homelessness", "homeless", "eviction", "evictions", "tenants"),
        _kw("poverty", "deprivation", "inequality", "disadvantaged"),
        _kw("migration", "migrants", "asylum", "refugees", "refugee", "immigration"),
        _kw("welfare", "benefits", "food bank", "food banks"),
        _kw("discrimination", "racism", "racist", "sexism", "xenophobia"),
        _kw("disability", "disabilities", "disabled"),
        _phrase("cost of living", "child poverty", "social care", "mental health crisis",
                "domestic violence", "domestic abuse", "hate crime", "hate crimes",
                "human trafficking", "modern slavery", "rough sleeping",
                "community impact", "social inequality"),
        _kw("addiction", "drug abuse", "substance abuse"),
        _kw("exploitation", "exploited"),
    ],
    negative=[
        _kw("celebrity", "celebrities", "actress", "actor"),
        _kw("album", "albums", "concert", "concerts"),
        _kw("film", "films", "movie", "movies"),
        _kw("fashion", "runway"),
        _kw("recipe", "recipes", "cooking"),
        _kw("football", "cricket", "rugby", "tennis", "golf"),
        _phrase("reality TV", "reality show", "talent show"),
    ],
    positive_required=True,
)

# --- Unrest, Conflicts and War ---
_UCW_FILTER = TopicRelevanceFilter(
    positive=[
        _kw("war", "wars", "warfare"),
        _kw("conflict", "conflicts"),
        _kw("protest", "protests", "protesters", "protestors", "demonstration", "demonstrations"),
        _kw("riot", "riots", "rioting"),
        _kw("unrest", "uprising", "uprisings", "revolt", "rebellion"),
        _kw("military", "troops", "soldiers", "airstrikes", "airstrike"),
        _kw("bombing", "bombings", "bombed", "shelling", "shelled"),
        _kw("ceasefire", "truce", "armistice"),
        _kw("militia", "militias", "insurgent", "insurgents", "insurgency"),
        _kw("coup", "martial law"),
        _kw("siege", "besieged"),
        _kw("attack", "attacks", "attacked"),
        _kw("fighting", "clashes", "clashed"),
        _kw("casualties", "killed", "dead", "deaths"),
        _phrase("civil war", "armed conflict", "peace talks", "peace deal",
                "military operation", "military offensive", "ground offensive",
                "humanitarian crisis", "humanitarian corridor",
                "ethnic violence", "sectarian violence",
                "guerrilla", "paramilitary"),
    ],
    negative=[
        _kw("celebrity", "celebrities", "actress", "actor"),
        _kw("album", "albums", "concert", "concerts"),
        _kw("film", "films", "movie", "movies"),
        _kw("fashion", "runway"),
        _kw("recipe", "recipes", "cooking"),
        _kw("football", "cricket", "rugby", "tennis", "golf"),
        _phrase("reality TV", "reality show"),
        _phrase("adoption system", "adoption reform", "adoptive parent", "adoptive parents"),
    ],
    positive_required=True,
)

# Map topic names to their relevance filters.
# Topics not listed here have no relevance gating (strong topics).
TOPIC_RELEVANCE_FILTERS: Dict[str, TopicRelevanceFilter] = {
    "Disasters and Accidents": _DAA_FILTER,
    "Social Issues": _SOC_FILTER,
    "Unrest, Conflicts and War": _UCW_FILTER,
}


def _build_probe(title: str, body_text: str, probe_words: int = 300) -> str:
    """Build a lowercase probe string from title + first N words of body."""
    words = body_text.split()[:probe_words]
    return f"{title} {' '.join(words)}".lower()


def passes_topic_relevance(
    topic: str, title: str, body_text: str
) -> Tuple[bool, str]:
    """Check whether a candidate passes the topic-relevance gate.

    Returns (passed, reason). reason is empty when passed=True.
    """
    filt = TOPIC_RELEVANCE_FILTERS.get(topic)
    if filt is None:
        return True, ""

    probe = _build_probe(title, body_text)

    # Check negatives first
    for pat in filt.negative:
        if pat.search(probe):
            return False, f"negative keyword: {pat.pattern}"

    # Check positives
    if filt.positive_required:
        for pat in filt.positive:
            if pat.search(probe):
                return True, ""
        return False, "no positive keyword match"

    return True, ""


# ---------------------------------------------------------------------------
# Search-based retrospective discovery for weak BBC topics
# ---------------------------------------------------------------------------

@dataclass
class SearchQuery:
    """A BBC search query for retrospective article discovery."""
    query: str
    label: str = ""
    max_pages: int = 3


BBC_SEARCH_URL = "https://www.bbc.co.uk/search"
SEARCH_PAGE_DELAY = 2.0   # seconds between search page requests
ARTICLE_FETCH_DELAY = 1.0  # seconds between article fetches in search mode

# Regex patterns for extracting BBC article URLs from search results HTML.
_BBC_ARTICLE_URL_RE = [
    re.compile(r'href="(https?://www\.bbc\.(?:com|co\.uk)/news/articles/[^"?#]+)', re.I),
    re.compile(r'href="(https?://www\.bbc\.(?:com|co\.uk)/news/[a-z]+-[a-z0-9-]+)"', re.I),
]

TOPIC_SEARCH_QUERIES: Dict[str, List[SearchQuery]] = {
    "Disasters and Accidents": [
        SearchQuery("flood deaths rescue UK", "flood"),
        SearchQuery("earthquake disaster casualties", "earthquake"),
        SearchQuery("explosion killed factory accident", "explosion"),
        SearchQuery("building collapse rescue", "building collapse"),
        SearchQuery("wildfire fire evacuation", "wildfire"),
        SearchQuery("train crash derailment killed", "train crash"),
        SearchQuery("storm hurricane damage deaths UK", "storm"),
        SearchQuery("landslide mudslide collapse", "landslide"),
        SearchQuery("plane crash aviation disaster", "plane crash"),
        SearchQuery("chemical leak evacuation accident", "chemical leak"),
    ],
    "Social Issues": [
        SearchQuery("homelessness rough sleeping crisis UK", "homelessness"),
        SearchQuery("child poverty families UK", "child poverty"),
        SearchQuery("housing crisis eviction tenants UK", "housing crisis"),
        SearchQuery("cost of living hardship poverty UK", "cost of living"),
        SearchQuery("asylum seekers accommodation UK", "asylum"),
        SearchQuery("disability discrimination benefits UK", "disability"),
        SearchQuery("food bank demand UK", "food bank"),
        SearchQuery("domestic abuse violence UK", "domestic abuse"),
        SearchQuery("inequality deprivation communities UK", "inequality"),
        SearchQuery("social care crisis elderly UK", "social care"),
    ],
    "Unrest, Conflicts and War": [
        SearchQuery("Ukraine Russia war offensive", "Ukraine"),
        SearchQuery("Gaza Israel war bombing casualties", "Gaza"),
        SearchQuery("Sudan civil war conflict", "Sudan"),
        SearchQuery("ceasefire negotiations peace talks", "ceasefire"),
        SearchQuery("military airstrike operation", "military strike"),
        SearchQuery("protest crackdown violence", "protest"),
        SearchQuery("Iran attack conflict", "Iran"),
        SearchQuery("Hezbollah Lebanon war", "Hezbollah"),
        SearchQuery("Syria conflict bombing", "Syria"),
        SearchQuery("rebel insurgency militant attack", "insurgency"),
    ],
}

# Date tiers for retrospective discovery (days back, label).
DATE_TIERS: List[Tuple[int, str]] = [
    (365, "1-year"),
    (730, "2-year"),
    (1095, "3-year"),
]


# ---------------------------------------------------------------------------
# Search discovery functions
# ---------------------------------------------------------------------------

def _fetch_with_retry(url: str, max_retries: int = 2, backoff: float = 3.0) -> str:
    """Fetch a URL with retry on transient errors (SSL, timeout)."""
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


def fetch_bbc_search_page(query: str, page: int = 1) -> str:
    """Fetch a single BBC search results page as HTML."""
    params = {"q": query, "page": str(page)}
    url = f"{BBC_SEARCH_URL}?{urllib.parse.urlencode(params)}"
    return _fetch_with_retry(url)


def extract_urls_from_search_html(html: str) -> List[str]:
    """Extract BBC news article URLs from search results HTML."""
    urls: List[str] = []
    seen: Set[str] = set()
    for pat in _BBC_ARTICLE_URL_RE:
        for m in pat.finditer(html):
            raw = m.group(1).rstrip("/")
            clean = raw.split("?")[0]  # strip tracking params
            if clean not in seen:
                seen.add(clean)
                urls.append(clean)
    return urls


def discover_article_urls(queries: List[SearchQuery]) -> List[str]:
    """Run multiple BBC search queries and collect unique article URLs."""
    all_urls: List[str] = []
    seen: Set[str] = set()

    for sq in queries:
        print(f"  Searching: {sq.query!r} (label: {sq.label})")
        for page in range(1, sq.max_pages + 1):
            try:
                html = fetch_bbc_search_page(sq.query, page)
                urls = extract_urls_from_search_html(html)
                new_count = 0
                for u in urls:
                    if u not in seen:
                        seen.add(u)
                        all_urls.append(u)
                        new_count += 1
                print(f"    Page {page}: {len(urls)} URLs found, {new_count} new")
                if not urls:
                    break
                time.sleep(SEARCH_PAGE_DELAY)
            except Exception as exc:
                print(f"    [SEARCH ERROR] page {page}: {exc}")
                break

    print(f"  Total unique URLs discovered: {len(all_urls)}")
    return all_urls


# ---------------------------------------------------------------------------
# Cached article for date-tiered acceptance
# ---------------------------------------------------------------------------

@dataclass
class PreFilteredArticle:
    """An article that passed genre/length/relevance filters, pending date check."""
    url: str
    title: str
    text: str
    word_count: int
    pub_date_str: str
    pub_dt: Optional[datetime]


def fetch_and_prefilter(
    topic: str,
    urls: List[str],
    existing_urls: Set[str],
    dry_run: bool,
) -> Tuple[List[PreFilteredArticle], Dict[str, int]]:
    """Fetch articles, apply genre/length/relevance filters, return survivors.

    Does NOT apply date filtering — that happens per-tier later.
    Returns (articles, stats_dict).
    """
    articles: List[PreFilteredArticle] = []
    stats: Dict[str, int] = {
        "urls_total": len(urls),
        "duplicates_skipped": 0,
        "fetch_errors": 0,
        "genre_filtered": 0,
        "length_filtered": 0,
        "relevance_filtered": 0,
        "articles_fetched": 0,
    }
    relevance_reject_titles: List[str] = []

    new_urls = [u for u in urls if u not in existing_urls]
    stats["duplicates_skipped"] = len(urls) - len(new_urls)

    for i, url in enumerate(new_urls):
        try:
            page_html = _fetch_with_retry(url)
            stats["articles_fetched"] += 1
        except Exception:
            stats["fetch_errors"] += 1
            continue

        # Verify HTML content
        content_sniff = page_html[:500].lower()
        if "text/html" not in content_sniff and "<html" not in content_sniff:
            stats["fetch_errors"] += 1
            continue

        title = extract_title_from_html(page_html)
        if looks_excluded_format(title, url):
            stats["genre_filtered"] += 1
            continue

        text = extract_article_text(page_html).strip()
        if len(text) < MIN_TRUSTED_CHARS:
            stats["genre_filtered"] += 1
            continue

        wc = count_words(text)
        if wc < MIN_WORD_COUNT or wc > MAX_WORD_COUNT:
            stats["length_filtered"] += 1
            continue

        passed, reason = passes_topic_relevance(topic, title, text)
        if not passed:
            stats["relevance_filtered"] += 1
            relevance_reject_titles.append(title[:80])
            if dry_run:
                print(f"    [RELEVANCE REJECT] {title[:60]} ({reason})")
            continue

        pub_str = extract_pubdate_from_html(page_html)
        pub_dt = parse_any_datetime(pub_str) if pub_str else None

        articles.append(PreFilteredArticle(
            url=url, title=title, text=text,
            word_count=wc, pub_date_str=pub_str, pub_dt=pub_dt,
        ))

        if (i + 1) % 10 == 0:
            print(f"    Progress: {i+1}/{len(new_urls)} URLs processed, "
                  f"{len(articles)} valid so far")

        time.sleep(ARTICLE_FETCH_DELAY)

    stats["_relevance_reject_titles"] = relevance_reject_titles  # type: ignore[assignment]
    return articles, stats


# ---------------------------------------------------------------------------
# Search mode orchestration
# ---------------------------------------------------------------------------

def run_search_mode(args: argparse.Namespace) -> int:
    """Run search-based retrospective discovery for a weak BBC topic."""
    topic = args.topic
    subtopic = args.subtopic or TOPIC_SUBTOPICS.get(topic, topic)
    dry_run = not args.collect
    target = args.target
    topic_abbr = TOPIC_ABBR[topic]

    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    pool_before = count_existing_topic_candidates(csv_path, topic_abbr)

    print(f"=== BBC Search {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Mode: Search-based retrospective discovery")
    print(f"Subtopic: {subtopic}")
    print(f"Target: ~{target} candidates in pool")
    print(f"Pool count (actual): {pool_before}")
    print(f"Topic relevance gating: ACTIVE")
    print(f"Date tiers: {', '.join(t[1] for t in DATE_TIERS)}")
    if dry_run:
        print(f"DRY-RUN (no files will be written)")
    print()

    if pool_before >= target:
        print(f"Pool already has {pool_before} candidates. Nothing to do.")
        return 0

    queries = TOPIC_SEARCH_QUERIES.get(topic)
    if not queries:
        print(f"No search queries defined for topic: {topic!r}")
        return 1

    # Phase 1: Discover URLs
    print("--- Phase 1: URL Discovery ---")
    discovered_urls = discover_article_urls(queries)
    if not discovered_urls:
        print("\nNo article URLs discovered. Strategy exhausted.")
        return 0

    # Phase 2: Fetch and pre-filter (genre, length, relevance — NOT date)
    print("\n--- Phase 2: Fetch and Filter ---")
    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)

    articles, stats = fetch_and_prefilter(
        topic, discovered_urls, existing_urls, dry_run,
    )
    relevance_reject_titles = stats.get("_relevance_reject_titles", [])

    print(f"\n  Fetch complete:")
    print(f"    URLs discovered:           {stats['urls_total']}")
    print(f"    Duplicates (already in pool): {stats['duplicates_skipped']}")
    print(f"    Articles fetched:          {stats['articles_fetched']}")
    print(f"    Passed all non-date filters: {len(articles)}")
    print(f"    Filtered by genre/format:  {stats['genre_filtered']}")
    print(f"    Filtered by length:        {stats['length_filtered']}")
    print(f"    Filtered by relevance:     {stats['relevance_filtered']}")
    print(f"    Fetch errors:              {stats['fetch_errors']}")

    if not articles:
        print("\n  No valid articles found after filtering. Strategy exhausted.")
        append_search_log(
            root, topic, subtopic, dry_run, pool_before, pool_before,
            0, stats, [], None,
        )
        print(f"\nLog appended to: logs/topic_query_runs.md")
        return 0

    # Phase 3: Accept by date tier
    print(f"\n--- Phase 3: Date-Tiered Acceptance ---")

    now = datetime.now(timezone.utc)
    next_n = max_topic_n + 1
    total_added = 0
    tier_details: List[Tuple[str, int, int]] = []  # (label, added, eligible)
    tier_used: Optional[str] = None
    accepted_urls: Set[str] = set()
    rows_to_append: List[Dict[str, str]] = []
    added_ids: List[str] = []

    if not dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    for days, tier_label in DATE_TIERS:
        pool_count = pool_before + total_added
        if pool_count >= target:
            break

        cutoff = now - timedelta(days=days)
        tier_eligible: List[PreFilteredArticle] = []
        for art in articles:
            if art.url in accepted_urls:
                continue
            # Accept if no pub date (can't filter) or within this window
            if art.pub_dt is not None and art.pub_dt < cutoff:
                continue
            tier_eligible.append(art)

        print(f"\n  Tier: {tier_label} (cutoff: {cutoff.strftime('%Y-%m-%d')})")
        print(f"    Eligible articles: {len(tier_eligible)}")

        tier_added = 0
        for art in tier_eligible:
            candidate_id, next_n = allocate_candidate_id(
                topic_abbr, next_n, used_ids, txt_dir,
            )
            txt_rel = Path("data") / "fulltexts" / "bbc" / f"{candidate_id}.txt"
            txt_abs = root / txt_rel

            row = {
                "candidate_id": candidate_id,
                "topic": topic,
                "subtopic": subtopic,
                "outlet": "BBC",
                "country": "UK",
                "title": art.title,
                "url": art.url,
                "publication_date": art.pub_date_str,
                "search_query_used": f"bbc_search_{tier_label}",
                "section_or_page": "bbc_search",
                "candidate_type": "primary_candidate",
                "suspected_genre": "hard_news",
                "suspected_length_band": "target",
                "word_count": str(art.word_count),
                "fulltext_txt_path": txt_rel.as_posix(),
                "keep_or_drop": "maybe",
                "manual_priority": "",
                "manual_notes": "",
            }

            pub_info = art.pub_date_str[:10] if art.pub_date_str else "no date"
            if dry_run:
                print(f"    [WOULD ADD] {candidate_id} :: {art.word_count}w :: "
                      f"{pub_info} :: {art.title[:50]}")
            else:
                if txt_abs.exists():
                    continue
                txt_abs.write_text(art.text + "\n", encoding="utf-8")
                rows_to_append.append(row)

            accepted_urls.add(art.url)
            added_ids.append(candidate_id)
            tier_added += 1
            total_added += 1

        tier_details.append((tier_label, tier_added, len(tier_eligible)))
        tier_used = tier_label
        print(f"    Added: {tier_added}")

    # Write all CSV rows at once
    if not dry_run and rows_to_append:
        with csv_path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            for row in rows_to_append:
                writer.writerow(row)

    # Final summary
    pool_after = pool_before + total_added

    print(f"\n{'=' * 55}")
    print(f"SEARCH COMPLETE: {topic}")
    if dry_run:
        print(f"  Pool before (actual):              {pool_before}")
        print(f"  Would add this batch:              {total_added}")
        print(f"  Estimated pool after formal collect: {pool_after}")
    else:
        print(f"  Pool before: {pool_before}")
        print(f"  Pool after:  {pool_after}")
        print(f"  Added:       {total_added}")
    print(f"  Date window needed: {tier_used or 'none'}")
    for tl, ta, te in tier_details:
        print(f"    {tl}: {ta} added (from {te} eligible)")
    if pool_after < target:
        print(f"  NOTE: Strategy exhausted. {pool_after} < target ~{target}.")
        print(f"        Additional search queries or manual collection may be needed.")
    else:
        print(f"  Target of ~{target} reached.")

    if added_ids:
        print(f"\n  Candidate IDs added: {', '.join(added_ids)}")

    # Show relevance-rejected titles in dry-run
    if dry_run and relevance_reject_titles:
        print(f"\n  Relevance-rejected titles ({len(relevance_reject_titles)}):")
        for t in relevance_reject_titles:
            print(f"    - {t}")

    print()

    # Append log
    append_search_log(
        root, topic, subtopic, dry_run, pool_before, pool_after,
        total_added, stats, tier_details, tier_used,
    )
    print(f"Log appended to: logs/topic_query_runs.md")

    return 0


def append_search_log(
    root: Path,
    topic: str,
    subtopic: str,
    dry_run: bool,
    pool_before: int,
    pool_after: int,
    total_added: int,
    stats: Dict[str, Any],
    tier_details: List[Tuple[str, int, int]],
    tier_used: Optional[str],
) -> None:
    """Append a search-based collection log entry to logs/topic_query_runs.md."""
    log_path = root / "logs" / "topic_query_runs.md"
    today = datetime.now().strftime("%Y-%m-%d")
    mode_label = "dry-run" if dry_run else "formal collect"

    lines: List[str] = [
        "",
        "---",
        "",
        f"## {today}",
        "",
        "### Outlet",
        "BBC",
        "",
        "### Topic",
        topic,
        "",
        "### Subtopic",
        subtopic,
        "",
        "### Collection method",
        f"BBC search retrospective ({mode_label})",
        "",
        "### Discovery stats",
        f"\t•\tURLs discovered: {stats.get('urls_total', 0)}",
        f"\t•\tDuplicates (already in pool): {stats.get('duplicates_skipped', 0)}",
        f"\t•\tArticles fetched: {stats.get('articles_fetched', 0)}",
        f"\t•\tFiltered by genre/format: {stats.get('genre_filtered', 0)}",
        f"\t•\tFiltered by length: {stats.get('length_filtered', 0)}",
        f"\t•\tFiltered by topic relevance: {stats.get('relevance_filtered', 0)}",
        f"\t•\tFetch errors: {stats.get('fetch_errors', 0)}",
        "",
    ]

    if tier_details:
        lines.append("### Date-tier acceptance")
        for tl, ta, te in tier_details:
            if dry_run:
                lines.append(f"\t•\t{tl}: would add {ta} (from {te} eligible)")
            else:
                lines.append(f"\t•\t{tl}: added {ta} (from {te} eligible)")
        lines.append(f"\t•\tDate window needed: {tier_used or 'none'}")
        lines.append("")

    lines.append("### Batch summary")
    lines.append(f"\t•\tPool before: {pool_before} candidates")
    if dry_run:
        lines.append(f"\t•\tWould add: {total_added}")
        lines.append(f"\t•\tEstimated pool after: {pool_after}")
    else:
        lines.append(f"\t•\tPool after: {pool_after} candidates")
        lines.append(f"\t•\tNew candidates added: {total_added}")
    lines.append(f"\t•\tMode: {mode_label}")
    lines.append("")

    with log_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))


DEFAULT_TARGET = 10
DAYS_BACK = 365


def parse_batch_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="BBC batch topic collector. Runs a multi-feed or search-based "
                    "strategy for one topic."
    )
    parser.add_argument("--topic", required=True, help="Benchmark topic name")
    parser.add_argument("--subtopic", help="Override default subtopic label")
    parser.add_argument("--collect", action="store_true",
                        help="Write CSV rows and txt files (without this flag, runs as dry-run)")
    parser.add_argument("--search", action="store_true",
                        help="Use search-based retrospective discovery instead of RSS feeds. "
                             "Discovers article URLs via BBC search, then processes through "
                             "the existing extraction pipeline with date-tiered expansion.")
    parser.add_argument("--max-items", type=int,
                        help="Override max-items for all feeds in the strategy (feed mode only)")
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET,
                        help=f"Stop after this many valid BBC candidates exist in the pool "
                             f"for this topic (default: {DEFAULT_TARGET})")
    args = parser.parse_args()

    if args.topic not in TOPIC_ABBR:
        parser.error(f"Unsupported --topic: {args.topic!r}. "
                     f"Must be one of: {', '.join(sorted(TOPIC_ABBR))}")
    if args.search:
        if args.topic not in TOPIC_SEARCH_QUERIES:
            parser.error(f"No search queries defined for: {args.topic!r}. "
                         f"Available: {', '.join(sorted(TOPIC_SEARCH_QUERIES))}")
    else:
        if args.topic not in TOPIC_STRATEGIES:
            parser.error(f"No feed strategy defined for: {args.topic!r}")

    return args


def count_existing_topic_candidates(csv_path: Path, topic_abbr: str) -> int:
    """Count how many BBC candidates already exist in the pool for this topic."""
    pattern = re.compile(rf"^{re.escape(topic_abbr)}_BBC_\d+$")
    count = 0
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = (row.get("candidate_id") or "").strip()
            if pattern.match(cid):
                count += 1
    return count


@dataclass
class FeedResult:
    """Result of a single feed pass, wrapping Summary + relevance stats."""
    summary: Summary
    relevance_rejected: int = 0
    relevance_reject_titles: List[str] = field(default_factory=list)


def run_single_feed(
    topic: str,
    subtopic: str,
    feed_pass: FeedPass,
    root: Path,
    csv_path: Path,
    txt_dir: Path,
    dry_run: bool,
) -> FeedResult:
    """Run collection for a single feed. Returns a FeedResult."""
    from datetime import timedelta

    topic_abbr = TOPIC_ABBR[topic]
    summary = Summary(feed_url_used=feed_pass.url)
    result = FeedResult(summary=summary)

    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)
    next_n = max_topic_n + 1

    if not dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    try:
        items = parse_feed(feed_pass.url)
    except Exception as exc:
        print(f"  [ERROR] Feed fetch failed: {exc}", file=sys.stderr)
        return result

    summary.feed_items_seen = len(items)

    cutoff = datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)
    selected = []
    for item in items:
        if len(selected) >= feed_pass.max_items:
            break
        if item.pub_dt is not None and item.pub_dt < cutoff:
            continue
        selected.append(item)

    rows_to_append: List[Dict[str, str]] = []

    for item in selected:
        title = item.title.strip()
        url = item.link.strip()
        publication_date = item.pub_raw.strip()

        if not url:
            continue

        if url in existing_urls:
            summary.duplicates_skipped += 1
            continue

        if looks_excluded_format(title, url):
            summary.filtered_by_genre += 1
            continue

        try:
            page_html = fetch_article_html(url)
            summary.articles_fetched += 1
        except Exception:
            summary.filtered_by_genre += 1
            continue

        html_title = extract_title_from_html(page_html)
        final_title = title or html_title

        if looks_excluded_format(final_title, url):
            summary.filtered_by_genre += 1
            continue

        extracted_text = extract_article_text(page_html).strip()

        if len(extracted_text) < MIN_TRUSTED_CHARS:
            summary.filtered_by_genre += 1
            continue

        word_count = count_words(extracted_text)
        if word_count < MIN_WORD_COUNT or word_count > MAX_WORD_COUNT:
            summary.filtered_by_length += 1
            continue

        # Topic-relevance gating (mainly for weak topics on broad feeds)
        passed, reject_reason = passes_topic_relevance(topic, final_title, extracted_text)
        if not passed:
            result.relevance_rejected += 1
            result.relevance_reject_titles.append(final_title[:80])
            if dry_run:
                print(f"    [RELEVANCE REJECT] {final_title[:60]} ({reject_reason})")
            continue

        if not publication_date:
            publication_date = extract_pubdate_from_html(page_html)

        candidate_id, next_n = allocate_candidate_id(topic_abbr, next_n, used_ids, txt_dir)
        txt_rel = Path("data") / "fulltexts" / "bbc" / f"{candidate_id}.txt"
        txt_abs = root / txt_rel

        row = {
            "candidate_id": candidate_id,
            "topic": topic,
            "subtopic": subtopic,
            "outlet": "BBC",
            "country": "UK",
            "title": final_title,
            "url": url,
            "publication_date": publication_date,
            "search_query_used": "bbc_feed_collect",
            "section_or_page": feed_pass.url,
            "candidate_type": "primary_candidate",
            "suspected_genre": "hard_news",
            "suspected_length_band": "target",
            "word_count": str(word_count),
            "fulltext_txt_path": txt_rel.as_posix(),
            "keep_or_drop": "maybe",
            "manual_priority": "",
            "manual_notes": "",
        }

        if dry_run:
            print(f"    [WOULD ADD] {candidate_id} :: {word_count}w :: {final_title[:60]}")
        else:
            if txt_abs.exists():
                summary.filtered_by_genre += 1
                continue
            txt_abs.write_text(extracted_text + "\n", encoding="utf-8")
            summary.txt_files_saved += 1
            rows_to_append.append(row)

        existing_urls.add(url)
        summary.candidates_added += 1

    if not dry_run and rows_to_append:
        with csv_path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            for row in rows_to_append:
                writer.writerow(row)

    return result


def append_batch_log(
    root: Path,
    topic: str,
    subtopic: str,
    feed_results: List[Tuple[FeedPass, FeedResult]],
    dry_run: bool,
    pool_before: int,
    pool_after_or_estimated: int,
    total_added: int,
    total_relevance_rejected: int,
) -> None:
    """Append a batch collection log entry to logs/topic_query_runs.md."""
    log_path = root / "logs" / "topic_query_runs.md"
    today = datetime.now().strftime("%Y-%m-%d")
    mode_label = "dry-run" if dry_run else "formal collect"

    lines: List[str] = [
        "",
        "---",
        "",
        f"## {today}",
        "",
        "### Outlet",
        "BBC",
        "",
        "### Topic",
        topic,
        "",
        "### Subtopic",
        subtopic,
        "",
        "### Collection method",
        f"RSS feed (batch {mode_label})",
        "",
    ]

    for i, (fp, fr) in enumerate(feed_results, 1):
        s = fr.summary
        label = fp.label or fp.url.split("/")[-2]
        role_tag = f" [{fp.role}]" if fp.role else ""
        lines.append(f"### Pass {i} ({label}{role_tag})")
        lines.append("```bash")
        collect_flag = "--collect " if not dry_run else ""
        lines.append(
            f"python3 scripts/collection/bbc_collect.py \\\n"
            f"  {collect_flag}--topic \"{topic}\" \\\n"
            f"  --subtopic \"{subtopic}\" \\\n"
            f"  --feed-url \"{fp.url}\" \\\n"
            f"  --max-items {fp.max_items}"
        )
        lines.append("```")
        lines.append("")
        lines.append("Result:")
        lines.append(f"\t•\tFeed items seen: {s.feed_items_seen}")
        lines.append(f"\t•\tArticles fetched: {s.articles_fetched}")
        if dry_run:
            lines.append(f"\t•\tCandidates that would be added: {s.candidates_added}")
        else:
            lines.append(f"\t•\tCandidates added: {s.candidates_added}")
        lines.append(f"\t•\tDuplicates skipped: {s.duplicates_skipped}")
        lines.append(f"\t•\tFiltered by genre/format: {s.filtered_by_genre}")
        lines.append(f"\t•\tFiltered by length: {s.filtered_by_length}")
        if fr.relevance_rejected > 0:
            lines.append(f"\t•\tFiltered by topic relevance: {fr.relevance_rejected}")
        lines.append(f"\t•\tTxt files saved: {s.txt_files_saved}")
        lines.append("")

    lines.append("### Batch summary")
    lines.append(f"\t•\tPool before batch: {pool_before} candidates")
    if dry_run:
        lines.append(f"\t•\tWould add this batch: {total_added}")
        lines.append(f"\t•\tEstimated pool after formal collect: {pool_after_or_estimated}")
    else:
        lines.append(f"\t•\tPool after batch: {pool_after_or_estimated} candidates")
        lines.append(f"\t•\tNew candidates added: {total_added}")
    if total_relevance_rejected > 0:
        lines.append(f"\t•\tTotal rejected by topic relevance: {total_relevance_rejected}")
    lines.append(f"\t•\tMode: {mode_label}")
    lines.append("")

    log_text = "\n".join(lines)

    with log_path.open("a", encoding="utf-8") as f:
        f.write(log_text)


def main() -> int:
    args = parse_batch_args()

    if args.search:
        return run_search_mode(args)

    topic = args.topic
    subtopic = args.subtopic or TOPIC_SUBTOPICS.get(topic, topic)
    dry_run = not args.collect
    target = args.target
    topic_abbr = TOPIC_ABBR[topic]

    # Copy strategy so we don't mutate the module-level defaults
    strategy = [
        FeedPass(fp.url, args.max_items if args.max_items else fp.max_items,
                 fp.label, fp.role, fp.note)
        for fp in TOPIC_STRATEGIES[topic]
    ]

    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    pool_before = count_existing_topic_candidates(csv_path, topic_abbr)

    print(f"=== BBC Batch {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Subtopic: {subtopic}")
    print(f"Target: ~{target} candidates in pool")
    print(f"Pool count (actual): {pool_before}")
    print(f"Feed passes planned: {len(strategy)}")
    if dry_run:
        print(f"Mode: DRY-RUN (no files will be written)")
    print()

    # Show relevance filter status for this topic
    has_relevance_filter = topic in TOPIC_RELEVANCE_FILTERS
    if has_relevance_filter:
        print(f"Topic relevance gating: ACTIVE")
    else:
        print(f"Topic relevance gating: none (strong topic)")
    print()

    if pool_before >= target:
        print(f"Pool already has {pool_before} candidates (target: ~{target}). Nothing to do.")
        return 0

    feed_results: List[Tuple[FeedPass, FeedResult]] = []
    batch_would_add = 0

    for i, fp in enumerate(strategy, 1):
        # In formal-collect mode, re-check actual pool count before each pass
        if not dry_run:
            current = count_existing_topic_candidates(csv_path, topic_abbr)
            if current >= target:
                print(f"\nTarget reached ({current} candidates in pool). Stopping early.")
                break
        else:
            # In dry-run mode, check estimated total
            estimated = pool_before + batch_would_add
            if estimated >= target:
                print(f"\nEstimated target reached ({estimated} candidates). "
                      f"Skipping remaining passes.")
                break

        role_tag = f" [{fp.role}]" if fp.role else ""
        print(f"--- Pass {i}/{len(strategy)}: {fp.label or fp.url}{role_tag} "
              f"(max-items: {fp.max_items}) ---")
        if fp.note:
            print(f"  Note: {fp.note}")

        fr = run_single_feed(
            topic=topic,
            subtopic=subtopic,
            feed_pass=fp,
            root=root,
            csv_path=csv_path,
            txt_dir=txt_dir,
            dry_run=dry_run,
        )

        feed_results.append((fp, fr))
        batch_would_add += fr.summary.candidates_added
        summary = fr.summary

        print(f"  Feed items seen: {summary.feed_items_seen}")
        print(f"  Articles fetched: {summary.articles_fetched}")
        if dry_run:
            print(f"  Would add: {summary.candidates_added}")
        else:
            print(f"  Candidates added: {summary.candidates_added}")
        print(f"  Duplicates skipped: {summary.duplicates_skipped}")
        print(f"  Filtered by genre/format: {summary.filtered_by_genre}")
        print(f"  Filtered by length: {summary.filtered_by_length}")
        if fr.relevance_rejected > 0:
            print(f"  Filtered by topic relevance: {fr.relevance_rejected}")
        print(f"  Txt files saved: {summary.txt_files_saved}")
        print()

    # Final reporting
    total_added = sum(fr.summary.candidates_added for _, fr in feed_results)
    total_relevance_rejected = sum(fr.relevance_rejected for _, fr in feed_results)

    print("=" * 55)
    print(f"BATCH COMPLETE: {topic}")

    if dry_run:
        estimated_after = pool_before + total_added
        print(f"  Pool before (actual):              {pool_before}")
        print(f"  Would add this batch:              {total_added}")
        print(f"  Estimated pool after formal collect: {estimated_after}")
        if total_relevance_rejected > 0:
            print(f"  Rejected by topic relevance:       {total_relevance_rejected}")
        if estimated_after < target:
            print(f"  NOTE: Strategy exhausted. Estimated {estimated_after} < target ~{target}.")
            if total_relevance_rejected > total_added:
                print(f"        Topic relevance gating blocked {total_relevance_rejected} items.")
                print(f"        This topic may need more targeted feeds or manual collection.")
            else:
                print(f"        Additional feeds or manual collection may be needed.")
        else:
            print(f"  Target of ~{target} would be reached.")
    else:
        pool_after = count_existing_topic_candidates(csv_path, topic_abbr)
        print(f"  Pool before: {pool_before}")
        print(f"  Pool after:  {pool_after}")
        print(f"  Added this batch: {total_added}")
        if total_relevance_rejected > 0:
            print(f"  Rejected by topic relevance: {total_relevance_rejected}")
        if pool_after < target:
            print(f"  NOTE: Strategy exhausted. Only {pool_after} candidates in pool "
                  f"(target: ~{target}).")
            if total_relevance_rejected > total_added:
                print(f"        Topic relevance gating blocked {total_relevance_rejected} items.")
                print(f"        This topic may need more targeted feeds or manual collection.")
            else:
                print(f"        Additional feeds or manual collection may be needed.")
        else:
            print(f"  Target of ~{target} reached.")

    # Show rejected titles in dry-run mode for inspection
    if dry_run and total_relevance_rejected > 0:
        all_rejected = []
        for _, fr in feed_results:
            all_rejected.extend(fr.relevance_reject_titles)
        print(f"\n  Rejected titles ({len(all_rejected)}):")
        for t in all_rejected:
            print(f"    - {t}")

    print()

    # Append log entry
    if feed_results:
        if dry_run:
            log_pool_after = pool_before + total_added
        else:
            log_pool_after = count_existing_topic_candidates(csv_path, topic_abbr)

        append_batch_log(
            root, topic, subtopic, feed_results, dry_run,
            pool_before, log_pool_after, total_added, total_relevance_rejected,
        )
        print(f"Log appended to: logs/topic_query_runs.md")

    return 0


if __name__ == "__main__":
    sys.exit(main())
