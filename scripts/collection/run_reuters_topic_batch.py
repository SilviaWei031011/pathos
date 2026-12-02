#!/usr/bin/env python3
"""Reuters batch topic collector (v2 — sitemap-first discovery).

Runs a predefined strategy for a single Reuters topic, writing directly into
the existing main project pipeline:

  - data/candidates/candidate_pool_master.csv
  - data/fulltexts/reuters/
  - logs/topic_query_runs.md

No separate staging pool or parallel candidate database is created.

Discovery priority:
  1. Reuters sitemaps (primary) — section-path and title-keyword filtering
  2. Wayback CDX API (secondary) — archived URL prefix matching
  3. DuckDuckGo search (tertiary fallback) — site:reuters.com queries

Article text is fetched via Wayback Machine snapshots, because reuters.com
article pages are behind Cloudflare bot protection.

Usage examples:

  # Dry-run for Politics (inspect only, no files written):
  python3 scripts/collection/run_reuters_topic_batch.py --topic "Politics"

  # Formal collect:
  python3 scripts/collection/run_reuters_topic_batch.py --topic "Health" --collect

  # Search-based retrospective discovery (weak topics):
  python3 scripts/collection/run_reuters_topic_batch.py --topic "Social Issues" --search --collect

  # Custom target:
  python3 scripts/collection/run_reuters_topic_batch.py --topic "Politics" --collect --target 8
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from bbc_collect import CSV_COLUMNS, TOPIC_ABBR, count_words

from reuters_collect import (
    OUTLET,
    OUTLET_CODE,
    TOPIC_SUBTOPICS,
    Summary,
    allocate_candidate_id,
    discover_urls_from_cdx,
    discover_urls_from_ddg,
    discover_urls_from_news_sitemap,
    discover_urls_from_sitemap,
    ensure_candidate_csv,
    extract_article_text,
    extract_pubdate_from_html,
    extract_title_from_html,
    fetch_article,
    load_existing_state,
    looks_excluded_format,
    parse_any_datetime,
    process_urls,
    project_paths,
    FETCH_DELAY,
    SITEMAP_DELAY,
    WAYBACK_DELAY,
    MIN_TRUSTED_CHARS,
    MIN_WORD_COUNT,
    MAX_WORD_COUNT,
    _infer_country,
)


# ---------------------------------------------------------------------------
# Topic strategies: search queries per topic
# ---------------------------------------------------------------------------

@dataclass
class SitemapPass:
    """A Reuters sitemap discovery pass (section-path filtering)."""
    section_prefixes: List[str]
    max_urls: int = 60
    max_pages: int = 30
    start_page: int = 20  # Skip recent pages (unlikely in Wayback yet)
    label: str = ""


@dataclass
class NewsSitemapPass:
    """A Reuters news sitemap discovery pass (title-keyword matching)."""
    section_prefixes: Optional[List[str]] = None
    title_keywords: Optional[List[str]] = None
    max_urls: int = 40
    max_pages: int = 40
    start_page: int = 10  # Skip recent pages (unlikely in Wayback yet)
    label: str = ""


@dataclass
class SearchPass:
    """A DuckDuckGo search query discovery pass."""
    query: str
    max_urls: int = 20
    label: str = ""


@dataclass
class CdxPass:
    """A Wayback CDX API discovery pass (URL pattern match)."""
    url_pattern: str
    max_urls: int = 40
    from_date: str = "20240101"
    label: str = ""


@dataclass
class TopicStrategy:
    """Complete discovery strategy for one Reuters topic."""
    sitemap_passes: List[SitemapPass] = field(default_factory=list)
    news_sitemap_passes: List[NewsSitemapPass] = field(default_factory=list)
    cdx_passes: List[CdxPass] = field(default_factory=list)
    searches: List[SearchPass] = field(default_factory=list)
    strength: str = "medium"  # strong, medium, weak


TOPIC_STRATEGIES: Dict[str, TopicStrategy] = {
    "Politics": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/world/us/", "/world/europe/", "/world/uk/",
                 "/world/india/", "/world/china/", "/world/americas/"],
                max_urls=80, max_pages=40, label="world-politics-sections",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/world/us/", "/world/europe/", "/world/uk/"],
                title_keywords=["election", "government", "parliament", "congress",
                                "legislation", "vote", "minister", "president",
                                "political", "executive order"],
                max_urls=50, max_pages=40, label="politics-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/world/us/*", 200, "20200101", label="world/us"),
            CdxPass("www.reuters.com/world/europe/*", 200, "20200101", label="world/europe"),
            CdxPass("www.reuters.com/world/uk/*", 200, "20200101", label="world/uk"),
        ],
        searches=[
            SearchPass("politics government election", label="politics"),
            SearchPass("legislation vote congress parliament", label="legislation"),
        ],
        strength="strong",
    ),
    "Health": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/business/healthcare-pharmaceuticals/"],
                max_urls=80, max_pages=40, label="healthcare-section",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/business/healthcare-pharmaceuticals/"],
                title_keywords=["disease", "outbreak", "hospital", "vaccine",
                                "pandemic", "health", "meningitis", "virus",
                                "drug approval", "WHO", "epidemic", "patient"],
                max_urls=50, max_pages=40, label="health-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/business/healthcare-pharmaceuticals/*", 200, "20200101", label="healthcare"),
        ],
        searches=[
            SearchPass("disease outbreak public health crisis", label="outbreak"),
            SearchPass("hospital shortage drug approval vaccine", label="hospital"),
        ],
        strength="medium",
    ),
    "Environmental Issues": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/sustainability/climate-energy/", "/sustainability/land-use-biodiversity/",
                 "/sustainability/"],
                max_urls=80, max_pages=40, label="sustainability-sections",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                title_keywords=["pollution", "emissions", "climate", "deforestation",
                                "oil spill", "contamination", "environmental",
                                "wildfire", "carbon", "renewable", "fossil fuel",
                                "water contamination", "air quality"],
                max_urls=50, max_pages=50, label="environment-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/sustainability/*", 200, "20200101", label="sustainability"),
            CdxPass("www.reuters.com/business/environment/*", 200, "20200101", label="business/environment"),
        ],
        searches=[
            SearchPass("pollution contamination environment disaster", label="pollution"),
            SearchPass("emissions regulation climate policy", label="emissions"),
        ],
        strength="weak",
    ),
    "Economy, Business and Finance": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/business/finance/", "/business/energy/", "/business/retail-consumer/",
                 "/business/autos-transportation/", "/business/media-telecom/",
                 "/business/aerospace-defense/", "/markets/"],
                max_urls=80, max_pages=30, label="business-sections",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/business/", "/markets/"],
                title_keywords=["earnings", "trade", "tariff", "economic",
                                "GDP", "inflation", "central bank", "rate",
                                "recession", "merger", "acquisition", "IPO"],
                max_urls=50, max_pages=30, label="ebf-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/business/finance/*", 200, "20200101", label="business/finance"),
            CdxPass("www.reuters.com/business/energy/*", 200, "20200101", label="business/energy"),
            CdxPass("www.reuters.com/markets/*", 200, "20200101", label="markets"),
        ],
        searches=[
            SearchPass("economic policy trade deal tariff", label="economic"),
        ],
        strength="strong",
    ),
    "Crime, Law and Justice": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/legal/", "/legal/government/", "/legal/litigation/"],
                max_urls=80, max_pages=40, label="legal-sections",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/legal/"],
                title_keywords=["murder", "trial", "verdict", "sentenced",
                                "charged", "indicted", "prosecution", "arrest",
                                "guilty", "prison", "fraud", "criminal",
                                "court ruling", "police"],
                max_urls=50, max_pages=40, label="crime-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/legal/*", 200, "20200101", label="legal"),
            CdxPass("www.reuters.com/legal/government/*", 200, "20200101", label="legal/government"),
            CdxPass("www.reuters.com/legal/litigation/*", 200, "20200101", label="legal/litigation"),
        ],
        searches=[
            SearchPass("murder trial verdict sentencing criminal", label="trial"),
            SearchPass("federal charges indictment prosecution", label="charges"),
        ],
        strength="medium",
    ),
    "Disasters and Accidents": TopicStrategy(
        sitemap_passes=[],  # No dedicated section
        news_sitemap_passes=[
            NewsSitemapPass(
                title_keywords=["earthquake", "flood", "wildfire", "hurricane",
                                "tornado", "tsunami", "explosion", "crash",
                                "collapse", "landslide", "avalanche", "storm",
                                "rescue", "evacuation", "disaster", "killed",
                                "derailment", "sinking", "fire destroys"],
                max_urls=60, max_pages=60, label="disaster-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/world/americas/*", 200, "20200101", label="world/americas"),
            CdxPass("www.reuters.com/world/asia-pacific/*", 200, "20200101", label="world/asia-pacific"),
        ],
        searches=[
            SearchPass("earthquake damage casualties rescue reuters", label="earthquake"),
            SearchPass("flood evacuation disaster rescue reuters", label="flood"),
            SearchPass("wildfire destroyed fire evacuation reuters", label="wildfire"),
            SearchPass("plane crash explosion killed reuters", label="crash"),
        ],
        strength="medium",
    ),
    "Science and Technology": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/technology/", "/technology/science/"],
                max_urls=80, max_pages=40, label="technology-sections",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/technology/"],
                title_keywords=["AI", "artificial intelligence", "space launch",
                                "cybersecurity", "data breach", "hack",
                                "scientific", "discovery", "NASA", "satellite",
                                "quantum", "antitrust", "tech regulation"],
                max_urls=50, max_pages=40, label="science-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/technology/*", 200, "20200101", label="technology"),
            CdxPass("www.reuters.com/technology/science/*", 200, "20200101", label="technology/science"),
        ],
        searches=[
            SearchPass("AI regulation artificial intelligence reuters", label="AI"),
            SearchPass("space launch scientific discovery reuters", label="space"),
        ],
        strength="weak",
    ),
    "Social Issues": TopicStrategy(
        sitemap_passes=[],  # No dedicated section
        news_sitemap_passes=[
            NewsSitemapPass(
                title_keywords=["homelessness", "homeless", "poverty", "inequality",
                                "housing crisis", "eviction", "immigration",
                                "asylum", "refugee", "migrant", "disability",
                                "food insecurity", "hunger", "domestic violence",
                                "welfare", "discrimination", "racial"],
                max_urls=60, max_pages=60, label="social-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/world/us/*", 200, "20200101", label="world/us-social"),
            CdxPass("www.reuters.com/world/americas/*", 200, "20200101", label="world/americas-social"),
        ],
        searches=[
            SearchPass("homelessness crisis housing shortage reuters", label="homelessness"),
            SearchPass("immigration asylum seekers refugees reuters", label="immigration"),
            SearchPass("poverty inequality deprivation reuters", label="poverty"),
        ],
        strength="weak",
    ),
    "Unrest, Conflicts and War": TopicStrategy(
        sitemap_passes=[
            SitemapPass(
                ["/world/middle-east/", "/world/africa/", "/world/asia-pacific/"],
                max_urls=80, max_pages=30, label="conflict-regions",
            ),
        ],
        news_sitemap_passes=[
            NewsSitemapPass(
                section_prefixes=["/world/middle-east/", "/world/africa/"],
                title_keywords=["ceasefire", "airstrike", "military", "offensive",
                                "protest", "crackdown", "conflict", "war",
                                "troops", "casualties", "bombardment", "unrest",
                                "militia", "rebel"],
                max_urls=50, max_pages=30, label="ucw-titles",
            ),
        ],
        cdx_passes=[
            CdxPass("www.reuters.com/world/middle-east/*", 200, "20200101", label="middle-east"),
            CdxPass("www.reuters.com/world/africa/*", 200, "20200101", label="africa"),
            CdxPass("www.reuters.com/world/asia-pacific/*", 200, "20200101", label="asia-pacific"),
        ],
        searches=[
            SearchPass("ceasefire military offensive airstrike reuters", label="ceasefire"),
        ],
        strength="strong",
    ),
}

# Date tiers for retrospective search-based discovery.
DATE_TIERS: List[Tuple[int, str]] = [
    (365, "1-year"),
    (730, "2-year"),
    (1095, "3-year"),
]

DEFAULT_TARGET = 10
HARD_CAP = 15


# ---------------------------------------------------------------------------
# Pool counting
# ---------------------------------------------------------------------------

def count_existing_topic_candidates(csv_path: Path, topic_abbr: str) -> int:
    """Count how many Reuters candidates already exist in the pool for this topic."""
    pattern = re.compile(rf"^{re.escape(topic_abbr)}_{re.escape(OUTLET_CODE)}_\d+$")
    count = 0
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = (row.get("candidate_id") or "").strip()
            if pattern.match(cid):
                count += 1
    return count


# ---------------------------------------------------------------------------
# Feed (search-query) mode
# ---------------------------------------------------------------------------

def run_feed_mode(args: argparse.Namespace) -> int:
    """Run DuckDuckGo search-based collection."""
    topic = args.topic
    subtopic = args.subtopic or TOPIC_SUBTOPICS.get(topic, topic)
    dry_run = not args.collect
    target = args.target
    topic_abbr = TOPIC_ABBR[topic]

    strategy = TOPIC_STRATEGIES[topic]

    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    pool_before = count_existing_topic_candidates(csv_path, topic_abbr)

    print(f"=== Reuters Batch {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Subtopic: {subtopic}")
    print(f"Target: ~{target} candidates in pool")
    print(f"Hard cap: {HARD_CAP}")
    print(f"Pool count (actual): {pool_before}")
    print(f"Topic strength: {strategy.strength}")
    print(f"Sitemap passes: {len(strategy.sitemap_passes)}")
    print(f"News sitemap passes: {len(strategy.news_sitemap_passes)}")
    print(f"CDX passes: {len(strategy.cdx_passes)}")
    print(f"DDG search passes: {len(strategy.searches)}")
    print(f"Discovery: Sitemap → News-Sitemap → CDX → DDG")
    print(f"Fetch method: Wayback Machine snapshots")
    if dry_run:
        print(f"Mode: DRY-RUN (no files will be written)")
    print()

    if pool_before >= target:
        print(f"Pool already has {pool_before} candidates. Nothing to do.")
        return 0

    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)
    next_n = max_topic_n + 1

    if not dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    total_added = 0
    pass_summaries: List[Tuple[str, Summary]] = []
    hard_cap = HARD_CAP

    def _at_target() -> bool:
        return pool_before + total_added >= target

    def _remaining() -> int:
        return max(0, hard_cap - (pool_before + total_added))

    # Phase 1: Sitemap passes (primary — Reuters-native, most reliable)
    for sp in strategy.sitemap_passes:
        if _at_target() or _remaining() <= 0:
            break

        print(f"--- Sitemap: {sp.label} (pages {sp.start_page}–{sp.start_page + sp.max_pages - 1}) ---")
        urls = discover_urls_from_sitemap(sp.section_prefixes, sp.max_urls, sp.max_pages, sp.start_page)
        print(f"  Discovered {len(urls)} URLs")

        if not urls:
            print(f"  No URLs found.")
            continue

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"sitemap:{sp.label}",
            max_candidates=_remaining(),
        )

        pass_summaries.append((f"sitemap:{sp.label}", summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

    # Phase 2: News sitemap passes (title-keyword matching)
    for nsp in strategy.news_sitemap_passes:
        if _at_target() or _remaining() <= 0:
            break

        print(f"--- News Sitemap: {nsp.label} (pages {nsp.start_page}–{nsp.start_page + nsp.max_pages - 1}) ---")
        urls = discover_urls_from_news_sitemap(
            nsp.section_prefixes, nsp.title_keywords, nsp.max_urls, nsp.max_pages, nsp.start_page,
        )
        print(f"  Discovered {len(urls)} URLs")

        if not urls:
            print(f"  No URLs found.")
            continue

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"news_sitemap:{nsp.label}",
            max_candidates=_remaining(),
        )

        pass_summaries.append((f"news_sitemap:{nsp.label}", summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

    # Phase 3: CDX passes (Wayback archived URL discovery)
    for cp in strategy.cdx_passes:
        if _at_target() or _remaining() <= 0:
            break

        print(f"--- CDX: {cp.label or cp.url_pattern[:40]} ---")
        urls = discover_urls_from_cdx(cp.url_pattern, cp.max_urls, cp.from_date)
        print(f"  Discovered {len(urls)} URLs")

        if not urls:
            print(f"  No URLs found for this pattern.")
            continue

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"cdx:{cp.url_pattern}",
            max_candidates=_remaining(),
        )

        pass_summaries.append((f"cdx:{cp.label or cp.url_pattern[:20]}", summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

        time.sleep(3)  # Polite delay between CDX queries

    # Phase 4: DDG search passes (fallback — only if earlier phases fell short)
    for ddg_sp in strategy.searches:
        if _at_target() or _remaining() <= 0:
            break

        print(f"--- DDG Search: {ddg_sp.label or ddg_sp.query[:40]} ---")
        urls = discover_urls_from_ddg(ddg_sp.query, ddg_sp.max_urls)
        print(f"  Discovered {len(urls)} URLs")

        if not urls:
            print(f"  No URLs found for this query.")
            continue

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"ddg_search:{ddg_sp.query}",
            max_candidates=_remaining(),
        )

        pass_summaries.append((ddg_sp.label or ddg_sp.query[:30], summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

        # Longer delay between DDG search rounds to avoid rate limiting
        time.sleep(8)

    # Final reporting
    pool_after = pool_before + total_added
    print(f"\n{'=' * 55}")
    print(f"BATCH COMPLETE: {topic}")
    if dry_run:
        print(f"  Pool before (actual):              {pool_before}")
        print(f"  Would add this batch:              {total_added}")
        print(f"  Estimated pool after formal collect: {pool_after}")
    else:
        actual_after = count_existing_topic_candidates(csv_path, topic_abbr)
        print(f"  Pool before: {pool_before}")
        print(f"  Pool after:  {actual_after}")
        print(f"  Added:       {total_added}")
        pool_after = actual_after

    if pool_after < target:
        print(f"  NOTE: Strategy exhausted. {pool_after} < target ~{target}.")
        print(f"        Try --search mode for retrospective discovery.")
    else:
        print(f"  Target of ~{target} reached.")
    print()

    # Append log
    if pass_summaries:
        append_batch_log(
            root, topic, subtopic, pass_summaries, dry_run,
            pool_before, pool_after, total_added,
        )
        print(f"Log appended to: logs/topic_query_runs.md")

    return 0


# ---------------------------------------------------------------------------
# Search mode (retrospective discovery with date tiers)
# ---------------------------------------------------------------------------

def run_search_mode(args: argparse.Namespace) -> int:
    """Run search-based retrospective discovery with date-tiered expansion."""
    topic = args.topic
    subtopic = args.subtopic or TOPIC_SUBTOPICS.get(topic, topic)
    dry_run = not args.collect
    target = args.target
    topic_abbr = TOPIC_ABBR[topic]

    strategy = TOPIC_STRATEGIES[topic]

    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    pool_before = count_existing_topic_candidates(csv_path, topic_abbr)

    print(f"=== Reuters Search {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Mode: Search-based retrospective discovery")
    print(f"Target: ~{target} candidates in pool")
    print(f"Hard cap: {HARD_CAP}")
    print(f"Pool count (actual): {pool_before}")
    print(f"Date tiers: {', '.join(t[1] for t in DATE_TIERS)}")
    print(f"Fetch method: CDX + Wayback Machine snapshots (DDG fallback)")
    if dry_run:
        print(f"DRY-RUN (no files will be written)")
    print()

    if pool_before >= target:
        print(f"Pool already has {pool_before} candidates. Nothing to do.")
        return 0

    # Phase 1: Discover all URLs (Sitemap → News Sitemap → CDX → DDG)
    print("--- Phase 1: URL Discovery ---")
    all_urls: List[str] = []
    seen: Set[str] = set()

    def _add_urls(urls: List[str], label: str) -> None:
        new = 0
        for u in urls:
            if u not in seen:
                seen.add(u)
                all_urls.append(u)
                new += 1
        print(f"    {len(urls)} found, {new} new, {len(all_urls)} unique total")

    for sp in strategy.sitemap_passes:
        print(f"  Sitemap: {sp.label}")
        urls = discover_urls_from_sitemap(sp.section_prefixes, sp.max_urls, sp.max_pages, sp.start_page)
        _add_urls(urls, sp.label)

    for nsp in strategy.news_sitemap_passes:
        print(f"  News Sitemap: {nsp.label}")
        urls = discover_urls_from_news_sitemap(
            nsp.section_prefixes, nsp.title_keywords, nsp.max_urls, nsp.max_pages, nsp.start_page,
        )
        _add_urls(urls, nsp.label)

    for cp in strategy.cdx_passes:
        print(f"  CDX: {cp.label or cp.url_pattern[:40]}")
        urls = discover_urls_from_cdx(cp.url_pattern, cp.max_urls, cp.from_date)
        _add_urls(urls, cp.label)
        time.sleep(3)

    for ddg_sp in strategy.searches:
        print(f"  DDG: {ddg_sp.label or ddg_sp.query[:40]}")
        urls = discover_urls_from_ddg(ddg_sp.query, ddg_sp.max_urls)
        _add_urls(urls, ddg_sp.label)
        time.sleep(8)

    print(f"\n  Total unique URLs discovered: {len(all_urls)}")

    if not all_urls:
        print("\nNo article URLs discovered. Strategy exhausted.")
        return 0

    # Phase 2: Fetch, extract, and pre-filter (no date gating yet)
    print("\n--- Phase 2: Fetch and Filter ---")
    existing_urls, used_ids, max_topic_n = load_existing_state(csv_path, topic_abbr)

    # Remove already-known URLs
    new_urls = [u for u in all_urls if u not in existing_urls]
    skipped = len(all_urls) - len(new_urls)
    print(f"  After dedup: {len(new_urls)} to fetch (skipped {skipped})")

    @dataclass
    class CachedArticle:
        url: str
        title: str
        text: str
        word_count: int
        pub_date_str: str
        pub_dt: Optional[datetime]
        country: str

    articles: List[CachedArticle] = []
    stats = {
        "fetch_errors": 0, "genre_filtered": 0,
        "length_filtered": 0, "articles_fetched": 0,
        "wayback_miss": 0,
    }

    for i, url in enumerate(new_urls):
        page_html = fetch_article(url)
        if page_html is None:
            stats["wayback_miss"] += 1
            continue
        stats["articles_fetched"] += 1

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

        pub_str = extract_pubdate_from_html(page_html)
        pub_dt = parse_any_datetime(pub_str) if pub_str else None
        country = _infer_country(url)

        articles.append(CachedArticle(
            url=url, title=title, text=text,
            word_count=wc, pub_date_str=pub_str, pub_dt=pub_dt,
            country=country,
        ))

        if (i + 1) % 5 == 0:
            print(f"    Progress: {i+1}/{len(new_urls)}, {len(articles)} valid")

        time.sleep(WAYBACK_DELAY)

    print(f"\n  Fetch complete:")
    print(f"    Articles fetched:         {stats['articles_fetched']}")
    print(f"    Not in Wayback:           {stats['wayback_miss']}")
    print(f"    Passed non-date filters:  {len(articles)}")
    print(f"    Filtered by genre/format: {stats['genre_filtered']}")
    print(f"    Filtered by length:       {stats['length_filtered']}")

    if not articles:
        print("\n  No valid articles found. Strategy exhausted.")
        return 0

    # Phase 3: Date-tiered acceptance
    print(f"\n--- Phase 3: Date-Tiered Acceptance ---")

    now = datetime.now(timezone.utc)
    next_n = max_topic_n + 1
    total_added = 0
    tier_details: List[Tuple[str, int, int]] = []
    tier_used: Optional[str] = None
    accepted_urls: Set[str] = set()
    rows_to_append: List[Dict[str, str]] = []
    added_ids: List[str] = []
    hard_cap = HARD_CAP

    if not dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    for days, tier_label in DATE_TIERS:
        pool_count = pool_before + total_added
        if pool_count >= target:
            break

        cutoff = now - timedelta(days=days)
        tier_eligible = [
            a for a in articles
            if a.url not in accepted_urls
            and (a.pub_dt is None or a.pub_dt >= cutoff)
        ]

        print(f"\n  Tier: {tier_label} (cutoff: {cutoff.strftime('%Y-%m-%d')})")
        print(f"    Eligible: {len(tier_eligible)}")

        tier_added = 0
        for art in tier_eligible:
            if pool_before + total_added >= hard_cap:
                break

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
                "country": art.country,
                "title": art.title,
                "url": art.url,
                "publication_date": art.pub_date_str,
                "search_query_used": f"reuters_search_{tier_label}",
                "section_or_page": "reuters_search",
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

    # Write CSV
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
    else:
        print(f"  Target of ~{target} reached.")

    if added_ids:
        print(f"\n  Candidate IDs: {', '.join(added_ids)}")

    print()

    # Append log
    append_search_log(
        root, topic, subtopic, dry_run, pool_before, pool_after,
        total_added, stats, tier_details, tier_used,
    )
    print(f"Log appended to: logs/topic_query_runs.md")

    return 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _print_summary(s: Summary, dry_run: bool) -> None:
    print(f"  URLs seen: {s.urls_seen}")
    print(f"  Articles fetched (via Wayback): {s.articles_fetched}")
    print(f"  Not in Wayback: {s.filtered_by_wayback}")
    if dry_run:
        print(f"  Would add: {s.candidates_added}")
    else:
        print(f"  Candidates added: {s.candidates_added}")
    print(f"  Duplicates skipped: {s.duplicates_skipped}")
    print(f"  Filtered by genre/format: {s.filtered_by_genre}")
    print(f"  Filtered by length: {s.filtered_by_length}")
    print(f"  Txt files saved: {s.txt_files_saved}")
    print()


def append_batch_log(
    root: Path, topic: str, subtopic: str,
    pass_summaries: List[Tuple[str, Summary]],
    dry_run: bool, pool_before: int, pool_after: int, total_added: int,
) -> None:
    """Append a batch collection log entry."""
    log_path = root / "logs" / "topic_query_runs.md"
    today = datetime.now().strftime("%Y-%m-%d")
    mode_label = "dry-run" if dry_run else "formal collect"

    lines: List[str] = [
        "", "---", "",
        f"## {today}", "",
        "### Outlet", "Reuters", "",
        "### Topic", topic, "",
        "### Subtopic", subtopic, "",
        "### Collection method",
        f"Reuters sitemap+Wayback v2 (batch {mode_label})", "",
    ]

    for i, (label, s) in enumerate(pass_summaries, 1):
        lines.append(f"### Pass {i} ({label})")
        lines.append(f"Result:")
        lines.append(f"\t•\tURLs seen: {s.urls_seen}")
        lines.append(f"\t•\tArticles fetched (Wayback): {s.articles_fetched}")
        lines.append(f"\t•\tNot in Wayback: {s.filtered_by_wayback}")
        if dry_run:
            lines.append(f"\t•\tCandidates that would be added: {s.candidates_added}")
        else:
            lines.append(f"\t•\tCandidates added: {s.candidates_added}")
        lines.append(f"\t•\tDuplicates skipped: {s.duplicates_skipped}")
        lines.append(f"\t•\tFiltered by genre/format: {s.filtered_by_genre}")
        lines.append(f"\t•\tFiltered by length: {s.filtered_by_length}")
        lines.append(f"\t•\tTxt files saved: {s.txt_files_saved}")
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


def append_search_log(
    root: Path, topic: str, subtopic: str,
    dry_run: bool, pool_before: int, pool_after: int,
    total_added: int, stats: Dict[str, Any],
    tier_details: List[Tuple[str, int, int]],
    tier_used: Optional[str],
) -> None:
    """Append a search-based collection log entry."""
    log_path = root / "logs" / "topic_query_runs.md"
    today = datetime.now().strftime("%Y-%m-%d")
    mode_label = "dry-run" if dry_run else "formal collect"

    lines: List[str] = [
        "", "---", "",
        f"## {today}", "",
        "### Outlet", "Reuters", "",
        "### Topic", topic, "",
        "### Subtopic", subtopic, "",
        "### Collection method",
        f"Reuters sitemap+Wayback v2 retrospective ({mode_label})", "",
        "### Discovery stats",
        f"\t•\tArticles fetched (Wayback): {stats.get('articles_fetched', 0)}",
        f"\t•\tNot in Wayback: {stats.get('wayback_miss', 0)}",
        f"\t•\tFiltered by genre/format: {stats.get('genre_filtered', 0)}",
        f"\t•\tFiltered by length: {stats.get('length_filtered', 0)}",
        "",
    ]

    if tier_details:
        lines.append("### Date-tier acceptance")
        for tl, ta, te in tier_details:
            verb = "would add" if dry_run else "added"
            lines.append(f"\t•\t{tl}: {verb} {ta} (from {te} eligible)")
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


# ---------------------------------------------------------------------------
# Arg parsing and main
# ---------------------------------------------------------------------------

def parse_batch_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reuters batch topic collector."
    )
    parser.add_argument("--topic", required=True, help="Benchmark topic name")
    parser.add_argument("--subtopic", help="Override default subtopic label")
    parser.add_argument("--collect", action="store_true",
                        help="Write CSV rows and txt files (without this, dry-run)")
    parser.add_argument("--search", action="store_true",
                        help="Use search-based retrospective discovery with "
                             "date-tiered expansion")
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET,
                        help=f"Target candidate count (default: {DEFAULT_TARGET})")
    args = parser.parse_args()

    if args.topic not in TOPIC_ABBR:
        parser.error(f"Unsupported --topic: {args.topic!r}. "
                     f"Must be one of: {', '.join(sorted(TOPIC_ABBR))}")
    if args.topic not in TOPIC_STRATEGIES:
        parser.error(f"No strategy defined for: {args.topic!r}")

    return args


def main() -> int:
    args = parse_batch_args()

    if args.search:
        return run_search_mode(args)
    else:
        return run_feed_mode(args)


if __name__ == "__main__":
    sys.exit(main())
