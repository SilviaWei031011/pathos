#!/usr/bin/env python3
"""Guardian candidate collector v2 for Emotional Narration."""

import argparse
import csv
import html
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Optional, Set, Tuple

import requests

GUARDIAN_SEARCH_ENDPOINT = "https://content.guardianapis.com/search"
REQUEST_TIMEOUT_SECONDS = 30
MIN_WORD_COUNT = 700
MAX_WORD_COUNT = 1600

CSV_COLUMNS = [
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

TOPIC_ABBR = {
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

GENRE_FILTER_PATTERNS = [
    re.compile(r"\bopinion\b", re.IGNORECASE),
    re.compile(r"\beditorial\b", re.IGNORECASE),
    re.compile(r"\bcomment\b", re.IGNORECASE),
    re.compile(r"\bletters\b", re.IGNORECASE),
    re.compile(r"\blive blog\b", re.IGNORECASE),
    re.compile(r"\blive updates\b", re.IGNORECASE),
    re.compile(r"\bas it happened\b", re.IGNORECASE),
    re.compile(r"\blive\b", re.IGNORECASE),
    re.compile(r"\breview\b", re.IGNORECASE),
    re.compile(r"\bgallery\b", re.IGNORECASE),
    re.compile(r"\bvideo\b", re.IGNORECASE),
    re.compile(r"\baudio\b", re.IGNORECASE),
    re.compile(r"\bnewsletter\b", re.IGNORECASE),
]


def parse_positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def parse_date(raw: str) -> str:
    try:
        parsed = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be in YYYY-MM-DD format") from exc
    return parsed.isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Collect filtered candidate articles from The Guardian Content API, "
            "append metadata to data/candidates/candidate_pool_master.csv, and save "
            "full text to data/fulltexts/the_guardian/<candidate_id>.txt"
        )
    )
    parser.add_argument(
        "--topic",
        required=True,
        choices=list(TOPIC_ABBR.keys()),
        help="Benchmark topic label (must match supported topic names)",
    )
    parser.add_argument("--subtopic", required=True, help="Subtopic label")
    parser.add_argument("--query", required=True, help="Guardian search query text")
    parser.add_argument(
        "--page-size",
        type=parse_positive_int,
        default=10,
        help="Results per page (default: 10)",
    )
    parser.add_argument(
        "--pages",
        type=parse_positive_int,
        default=1,
        help="Number of pages to request (default: 1)",
    )
    parser.add_argument(
        "--from-date",
        type=parse_date,
        default="2025-03-09",
        help="Start date in YYYY-MM-DD (default: 2025-03-09)",
    )
    parser.add_argument(
        "--to-date",
        type=parse_date,
        default=date.today().isoformat(),
        help="End date in YYYY-MM-DD (default: today)",
    )

    args = parser.parse_args()

    if args.from_date > args.to_date:
        parser.error("--from-date cannot be later than --to-date")

    return args


def init_or_validate_csv(csv_path: Path) -> None:
    expected_header = ",".join(CSV_COLUMNS)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    if (not csv_path.exists()) or csv_path.stat().st_size == 0:
        csv_path.write_text(expected_header + "\n", encoding="utf-8")
        return

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        first_line = handle.readline().rstrip("\r\n")

    if first_line != expected_header:
        raise RuntimeError(
            "candidate_pool_master.csv header mismatch. Expected the v2 header with "
            "word_count and fulltext_txt_path columns."
        )


def load_existing_state(csv_path: Path, topic_abbr: str) -> Tuple[Set[str], int]:
    existing_urls: Set[str] = set()
    max_topic_n = 0
    id_pattern = re.compile(rf"^{re.escape(topic_abbr)}_GUA_(\d+)$")

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != CSV_COLUMNS:
            raise RuntimeError("Malformed CSV header in candidate_pool_master.csv")

        for row in reader:
            url = (row.get("url") or "").strip()
            if url:
                existing_urls.add(url)

            candidate_id = (row.get("candidate_id") or "").strip()
            match = id_pattern.match(candidate_id)
            if match:
                max_topic_n = max(max_topic_n, int(match.group(1)))

    return existing_urls, max_topic_n


def fetch_guardian_page(
    api_key: str,
    query: str,
    page_size: int,
    page: int,
    from_date: str,
    to_date: str,
) -> dict:
    params = {
        "api-key": api_key,
        "q": query,
        "page-size": page_size,
        "page": page,
        "from-date": from_date,
        "to-date": to_date,
        "order-by": "newest",
        "show-fields": "bodyText,body,wordcount",
    }

    try:
        response = requests.get(
            GUARDIAN_SEARCH_ENDPOINT,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"HTTP error during Guardian API request: {exc}") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Malformed API response: not valid JSON") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Malformed API response: root JSON is not an object")

    response_obj = payload.get("response")
    if not isinstance(response_obj, dict):
        raise RuntimeError("Malformed API response: missing 'response' object")

    if response_obj.get("status") != "ok":
        raise RuntimeError(
            "Guardian API returned non-ok status: "
            f"{response_obj.get('status')}"
        )

    results = response_obj.get("results")
    if not isinstance(results, list):
        raise RuntimeError("Malformed API response: 'results' missing or not a list")

    return response_obj


def should_filter_genre(title: str, section: str) -> bool:
    combined = f"{title} {section}".strip()
    return any(pattern.search(combined) for pattern in GENRE_FILTER_PATTERNS)


def html_to_text(raw_html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_text(raw_text: str) -> str:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def count_words(text: str) -> int:
    if not text:
        return 0
    return len(re.findall(r"\S+", text))


def parse_wordcount(raw_value: object) -> Optional[int]:
    if raw_value is None:
        return None
    if isinstance(raw_value, int):
        return raw_value if raw_value >= 0 else None
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if stripped.isdigit():
            return int(stripped)
    return None


def length_band(word_count: Optional[int], has_text: bool) -> str:
    if word_count is None:
        return "unclear" if not has_text else "unclear"
    if word_count < MIN_WORD_COUNT:
        return "short"
    if word_count > MAX_WORD_COUNT:
        return "long"
    return "target"


def main() -> int:
    args = parse_args()

    api_key = os.environ.get("GUARDIAN_API_KEY", "").strip()
    if not api_key:
        print("Error: missing GUARDIAN_API_KEY environment variable.", file=sys.stderr)
        return 1

    project_root = Path(__file__).resolve().parents[2]
    csv_path = project_root / "data" / "candidates" / "candidate_pool_master.csv"
    fulltext_root = project_root / "data" / "fulltexts" / "the_guardian"

    try:
        init_or_validate_csv(csv_path)
        fulltext_root.mkdir(parents=True, exist_ok=True)
    except (OSError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    topic_abbr = TOPIC_ABBR[args.topic]

    try:
        existing_urls, max_topic_n = load_existing_state(csv_path, topic_abbr)
    except (OSError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    api_results_seen = 0
    new_candidates_added = 0
    duplicates_skipped = 0
    filtered_by_genre = 0
    filtered_by_length = 0
    text_files_saved = 0
    next_topic_n = max_topic_n

    try:
        with csv_path.open("a", encoding="utf-8", newline="") as csv_handle:
            writer = csv.DictWriter(csv_handle, fieldnames=CSV_COLUMNS)

            for page in range(1, args.pages + 1):
                response_obj = fetch_guardian_page(
                    api_key=api_key,
                    query=args.query,
                    page_size=args.page_size,
                    page=page,
                    from_date=args.from_date,
                    to_date=args.to_date,
                )

                results = response_obj["results"]
                api_results_seen += len(results)

                for item in results:
                    if not isinstance(item, dict):
                        raise RuntimeError("Malformed API response: result item is not an object")

                    title = item.get("webTitle")
                    url = item.get("webUrl")
                    publication_date = item.get("webPublicationDate")
                    section = item.get("sectionName")
                    fields = item.get("fields")

                    if not isinstance(title, str) or not isinstance(url, str) or not isinstance(publication_date, str):
                        raise RuntimeError(
                            "Malformed API response: missing string fields "
                            "webTitle/webUrl/webPublicationDate"
                        )

                    section_name = section if isinstance(section, str) else ""

                    if url in existing_urls:
                        duplicates_skipped += 1
                        continue

                    if should_filter_genre(title=title, section=section_name):
                        filtered_by_genre += 1
                        continue

                    fields_dict = fields if isinstance(fields, dict) else {}

                    body_text_raw = fields_dict.get("bodyText")
                    body_html_raw = fields_dict.get("body")

                    extracted_text = ""
                    if isinstance(body_text_raw, str) and body_text_raw.strip():
                        extracted_text = normalize_text(body_text_raw)
                    elif isinstance(body_html_raw, str) and body_html_raw.strip():
                        extracted_text = normalize_text(html_to_text(body_html_raw))

                    has_text = bool(extracted_text)

                    api_word_count = parse_wordcount(fields_dict.get("wordcount"))
                    estimated_word_count = count_words(extracted_text) if has_text else None

                    if api_word_count is not None:
                        selected_word_count = api_word_count
                        if api_word_count < MIN_WORD_COUNT or api_word_count > MAX_WORD_COUNT:
                            filtered_by_length += 1
                            continue
                        if not has_text:
                            filtered_by_length += 1
                            continue
                    else:
                        if estimated_word_count is None:
                            filtered_by_length += 1
                            continue
                        selected_word_count = estimated_word_count
                        if selected_word_count < MIN_WORD_COUNT or selected_word_count > MAX_WORD_COUNT:
                            filtered_by_length += 1
                            continue

                    next_topic_n += 1
                    candidate_id = f"{topic_abbr}_GUA_{next_topic_n:03d}"

                    text_path_relative = Path("data") / "fulltexts" / "the_guardian" / f"{candidate_id}.txt"
                    text_path_absolute = project_root / text_path_relative
                    text_path_absolute.write_text(extracted_text + "\n", encoding="utf-8")
                    text_files_saved += 1

                    row = {
                        "candidate_id": candidate_id,
                        "topic": args.topic,
                        "subtopic": args.subtopic,
                        "outlet": "The Guardian",
                        "country": "UK",
                        "title": title,
                        "url": url,
                        "publication_date": publication_date,
                        "search_query_used": args.query,
                        "section_or_page": section_name,
                        "candidate_type": "primary_candidate",
                        "suspected_genre": "hard_news",
                        "suspected_length_band": length_band(selected_word_count, has_text),
                        "word_count": str(selected_word_count),
                        "fulltext_txt_path": text_path_relative.as_posix(),
                        "keep_or_drop": "maybe",
                        "manual_priority": "",
                        "manual_notes": "",
                    }

                    writer.writerow(row)
                    existing_urls.add(url)
                    new_candidates_added += 1

                total_pages = response_obj.get("pages")
                if isinstance(total_pages, int) and page >= total_pages:
                    break

    except (OSError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"API results seen: {api_results_seen}")
    print(f"New candidates added: {new_candidates_added}")
    print(f"Duplicates skipped: {duplicates_skipped}")
    print(f"Filtered by genre: {filtered_by_genre}")
    print(f"Filtered by length: {filtered_by_length}")
    print(f"Text files saved: {text_files_saved}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
