#!/usr/bin/env python3
"""AP batch topic collector.

Runs a predefined strategy for a single AP topic, writing directly into
the existing main project pipeline:

  - data/candidates/candidate_pool_master.csv
  - data/fulltexts/ap/
  - logs/topic_query_runs.md

No separate staging pool or parallel candidate database is created.

Usage examples:

  # Dry-run for Politics (inspect only, no files written):
  python3 scripts/collection/run_ap_topic_batch.py --topic "Politics"

  # Formal collect:
  python3 scripts/collection/run_ap_topic_batch.py --topic "Health" --collect

  # Search-based retrospective discovery (weak topics):
  python3 scripts/collection/run_ap_topic_batch.py --topic "Social Issues" --search --collect

  # Custom target:
  python3 scripts/collection/run_ap_topic_batch.py --topic "Politics" --collect --target 12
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

from ap_collect import (
    AP_TOPIC_HUBS,
    OUTLET,
    OUTLET_CODE,
    TOPIC_SUBTOPICS,
    Summary,
    allocate_candidate_id,
    discover_urls_from_hub,
    discover_urls_from_search,
    ensure_candidate_csv,
    extract_article_text,
    extract_pubdate_from_html,
    extract_title_from_html,
    fetch_with_retry,
    load_existing_state,
    looks_excluded_format,
    parse_any_datetime,
    process_urls,
    project_paths,
    FETCH_DELAY,
    MIN_TRUSTED_CHARS,
    MIN_WORD_COUNT,
    MAX_WORD_COUNT,
)


# ---------------------------------------------------------------------------
# Topic strategies: hub slugs + search queries per topic
# ---------------------------------------------------------------------------

@dataclass
class HubPass:
    """A hub page discovery pass."""
    slug: str
    max_urls: int = 30
    label: str = ""


@dataclass
class SearchPass:
    """A search query discovery pass."""
    query: str
    max_pages: int = 3
    label: str = ""


@dataclass
class TopicStrategy:
    """Complete discovery strategy for one AP topic."""
    hubs: List[HubPass] = field(default_factory=list)
    searches: List[SearchPass] = field(default_factory=list)
    strength: str = "medium"  # strong, medium, weak


TOPIC_STRATEGIES: Dict[str, TopicStrategy] = {
    "Politics": TopicStrategy(
        hubs=[
            HubPass("politics", 30, "politics hub"),
            HubPass("us-politics", 20, "us-politics hub"),
        ],
        searches=[],
        strength="strong",
    ),
    "Health": TopicStrategy(
        hubs=[HubPass("health", 30, "health hub")],
        searches=[
            SearchPass("disease outbreak public health", label="outbreak"),
            SearchPass("hospital shortage health crisis", label="hospital"),
        ],
        strength="medium",
    ),
    "Environmental Issues": TopicStrategy(
        hubs=[HubPass("climate-and-environment", 30, "climate hub")],
        searches=[
            SearchPass("pollution contamination environment", label="pollution"),
            SearchPass("emissions regulation climate", label="emissions"),
            SearchPass("environmental disaster cleanup", label="disaster"),
            SearchPass("deforestation habitat loss", label="deforestation"),
        ],
        strength="weak",
    ),
    "Economy, Business and Finance": TopicStrategy(
        hubs=[
            HubPass("business", 30, "business hub"),
            HubPass("financial-markets", 20, "financial-markets hub"),
        ],
        searches=[],
        strength="strong",
    ),
    "Crime, Law and Justice": TopicStrategy(
        hubs=[],
        searches=[
            SearchPass("murder trial verdict sentencing", label="trial"),
            SearchPass("federal charges indictment", label="charges"),
            SearchPass("police investigation arrested", label="investigation"),
            SearchPass("court ruling justice reform", label="court"),
        ],
        strength="medium",
    ),
    "Disasters and Accidents": TopicStrategy(
        hubs=[],
        searches=[
            SearchPass("earthquake damage casualties", label="earthquake"),
            SearchPass("flood rescue evacuation", label="flood"),
            SearchPass("wildfire destroyed evacuation", label="wildfire"),
            SearchPass("explosion killed factory accident", label="explosion"),
            SearchPass("plane crash aviation", label="plane crash"),
            SearchPass("hurricane tornado destruction", label="hurricane"),
            SearchPass("building collapse rescue", label="collapse"),
        ],
        strength="medium",
    ),
    "Science and Technology": TopicStrategy(
        hubs=[
            HubPass("science", 20, "science hub"),
            HubPass("technology", 20, "technology hub"),
        ],
        searches=[
            SearchPass("AI regulation artificial intelligence", label="AI"),
            SearchPass("space launch mission", label="space"),
            SearchPass("cybersecurity breach data", label="cybersecurity"),
            SearchPass("scientific discovery research", label="discovery"),
        ],
        strength="weak",
    ),
    "Social Issues": TopicStrategy(
        hubs=[],
        searches=[
            SearchPass("homelessness crisis housing", label="homelessness"),
            SearchPass("poverty inequality deprivation", label="poverty"),
            SearchPass("immigration asylum seekers", label="immigration"),
            SearchPass("food insecurity hunger", label="food insecurity"),
            SearchPass("domestic violence abuse", label="domestic violence"),
            SearchPass("disability rights discrimination", label="disability"),
            SearchPass("cost of living hardship", label="cost of living"),
        ],
        strength="weak",
    ),
    "Unrest, Conflicts and War": TopicStrategy(
        hubs=[HubPass("wars-and-conflicts", 30, "wars hub")],
        searches=[
            SearchPass("ceasefire negotiations peace talks", label="ceasefire"),
            SearchPass("military offensive airstrike", label="military"),
            SearchPass("protest crackdown violence", label="protest"),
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

DEFAULT_TARGET = 15
HARD_CAP = 20


# ---------------------------------------------------------------------------
# Pool counting
# ---------------------------------------------------------------------------

def count_existing_topic_candidates(csv_path: Path, topic_abbr: str) -> int:
    """Count how many AP candidates already exist in the pool for this topic."""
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
# Feed (hub) mode
# ---------------------------------------------------------------------------

def run_feed_mode(args: argparse.Namespace) -> int:
    """Run hub-page + search-query based collection."""
    topic = args.topic
    subtopic = args.subtopic or TOPIC_SUBTOPICS.get(topic, topic)
    dry_run = not args.collect
    target = args.target
    topic_abbr = TOPIC_ABBR[topic]

    strategy = TOPIC_STRATEGIES[topic]

    root, csv_path, txt_dir = project_paths()
    ensure_candidate_csv(csv_path)

    pool_before = count_existing_topic_candidates(csv_path, topic_abbr)

    print(f"=== AP Batch {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Subtopic: {subtopic}")
    print(f"Target: ~{target} candidates in pool")
    print(f"Pool count (actual): {pool_before}")
    print(f"Topic strength: {strategy.strength}")
    print(f"Hub passes: {len(strategy.hubs)}")
    print(f"Search passes: {len(strategy.searches)}")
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

    # Hub passes
    for hp in strategy.hubs:
        pool_count = pool_before + total_added
        if pool_count >= target:
            break

        remaining = hard_cap - pool_count
        if remaining <= 0:
            break

        print(f"--- Hub: {hp.label or hp.slug} (max: {hp.max_urls}) ---")
        urls = discover_urls_from_hub(hp.slug, hp.max_urls)
        print(f"  Discovered {len(urls)} URLs")

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"ap_hub:{hp.slug}",
            max_candidates=remaining,
        )

        pass_summaries.append((hp.label or hp.slug, summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

    # Search passes
    for sp in strategy.searches:
        pool_count = pool_before + total_added
        if pool_count >= target:
            break

        remaining = hard_cap - pool_count
        if remaining <= 0:
            break

        print(f"--- Search: {sp.label or sp.query[:40]} ---")
        urls = discover_urls_from_search(sp.query, sp.max_pages)
        print(f"  Discovered {len(urls)} URLs")

        summary, next_n = process_urls(
            topic=topic, subtopic=subtopic, urls=urls,
            root=root, csv_path=csv_path, txt_dir=txt_dir,
            existing_urls=existing_urls, used_ids=used_ids,
            next_n=next_n, dry_run=dry_run,
            source_label=f"ap_search:{sp.query}",
            max_candidates=remaining,
        )

        pass_summaries.append((sp.label or sp.query[:30], summary))
        total_added += summary.candidates_added
        _print_summary(summary, dry_run)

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

    print(f"=== AP Search {'Dry-Run' if dry_run else 'Collect'}: {topic} ===")
    print(f"Mode: Search-based retrospective discovery")
    print(f"Target: ~{target} candidates in pool")
    print(f"Pool count (actual): {pool_before}")
    print(f"Date tiers: {', '.join(t[1] for t in DATE_TIERS)}")
    if dry_run:
        print(f"DRY-RUN (no files will be written)")
    print()

    if pool_before >= target:
        print(f"Pool already has {pool_before} candidates. Nothing to do.")
        return 0

    # Phase 1: Discover all URLs (from hubs + searches)
    print("--- Phase 1: URL Discovery ---")
    all_urls: List[str] = []
    seen: Set[str] = set()

    for hp in strategy.hubs:
        print(f"  Hub: {hp.label or hp.slug}")
        urls = discover_urls_from_hub(hp.slug, hp.max_urls)
        for u in urls:
            if u not in seen:
                seen.add(u)
                all_urls.append(u)
        print(f"    {len(urls)} found, {len(all_urls)} unique total")

    for sp in strategy.searches:
        print(f"  Search: {sp.label or sp.query[:40]}")
        urls = discover_urls_from_search(sp.query, sp.max_pages)
        new = 0
        for u in urls:
            if u not in seen:
                seen.add(u)
                all_urls.append(u)
                new += 1
        print(f"    {len(urls)} found, {new} new, {len(all_urls)} unique total")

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

    # Fetch and cache articles that pass non-date filters
    @dataclass
    class CachedArticle:
        url: str
        title: str
        text: str
        word_count: int
        pub_date_str: str
        pub_dt: Optional[datetime]

    articles: List[CachedArticle] = []
    stats = {
        "fetch_errors": 0, "genre_filtered": 0,
        "length_filtered": 0, "articles_fetched": 0,
    }

    for i, url in enumerate(new_urls):
        try:
            page_html = fetch_with_retry(url)
            stats["articles_fetched"] += 1
        except Exception:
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

        pub_str = extract_pubdate_from_html(page_html)
        pub_dt = parse_any_datetime(pub_str) if pub_str else None

        articles.append(CachedArticle(
            url=url, title=title, text=text,
            word_count=wc, pub_date_str=pub_str, pub_dt=pub_dt,
        ))

        if (i + 1) % 10 == 0:
            print(f"    Progress: {i+1}/{len(new_urls)}, {len(articles)} valid")

        time.sleep(FETCH_DELAY)

    print(f"\n  Fetch complete:")
    print(f"    Articles fetched:         {stats['articles_fetched']}")
    print(f"    Passed non-date filters:  {len(articles)}")
    print(f"    Filtered by genre/format: {stats['genre_filtered']}")
    print(f"    Filtered by length:       {stats['length_filtered']}")
    print(f"    Fetch errors:             {stats['fetch_errors']}")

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

    if not dry_run:
        txt_dir.mkdir(parents=True, exist_ok=True)

    hard_cap = HARD_CAP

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
            txt_rel = Path("data") / "fulltexts" / "ap" / f"{candidate_id}.txt"
            txt_abs = root / txt_rel

            row = {
                "candidate_id": candidate_id,
                "topic": topic,
                "subtopic": subtopic,
                "outlet": OUTLET,
                "country": "US",
                "title": art.title,
                "url": art.url,
                "publication_date": art.pub_date_str,
                "search_query_used": f"ap_search_{tier_label}",
                "section_or_page": "ap_search",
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
    print(f"  Articles fetched: {s.articles_fetched}")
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
        "### Outlet", "AP", "",
        "### Topic", topic, "",
        "### Subtopic", subtopic, "",
        "### Collection method",
        f"AP hub/search (batch {mode_label})", "",
    ]

    for i, (label, s) in enumerate(pass_summaries, 1):
        lines.append(f"### Pass {i} ({label})")
        lines.append(f"Result:")
        lines.append(f"\t•\tURLs seen: {s.urls_seen}")
        lines.append(f"\t•\tArticles fetched: {s.articles_fetched}")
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
        "### Outlet", "AP", "",
        "### Topic", topic, "",
        "### Subtopic", subtopic, "",
        "### Collection method",
        f"AP search retrospective ({mode_label})", "",
        "### Discovery stats",
        f"\t•\tArticles fetched: {stats.get('articles_fetched', 0)}",
        f"\t•\tFiltered by genre/format: {stats.get('genre_filtered', 0)}",
        f"\t•\tFiltered by length: {stats.get('length_filtered', 0)}",
        f"\t•\tFetch errors: {stats.get('fetch_errors', 0)}",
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
        description="AP batch topic collector."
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
