#!/usr/bin/env python3
"""Initialize or reset candidate_pool_master.csv to the v2 header."""

from pathlib import Path

V2_HEADER = (
    "candidate_id,topic,subtopic,outlet,country,title,url,publication_date,"
    "search_query_used,section_or_page,candidate_type,suspected_genre,"
    "suspected_length_band,word_count,fulltext_txt_path,keep_or_drop,"
    "manual_priority,manual_notes"
)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    csv_path = project_root / "data" / "candidates" / "candidate_pool_master.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    write_header = False

    if not csv_path.exists() or csv_path.stat().st_size == 0:
        write_header = True
    else:
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            first_line = handle.readline().rstrip("\r\n")
        if first_line != V2_HEADER:
            write_header = True

    if write_header:
        csv_path.write_text(V2_HEADER + "\n", encoding="utf-8")

    print(f"Success: candidate pool CSV initialized with v2 header at {csv_path}")


if __name__ == "__main__":
    main()
