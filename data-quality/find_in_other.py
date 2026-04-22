#!/usr/bin/env python3
"""Check whether missing hadith numbers from a gap log exist in a second file."""
import argparse
import re


def find_in_other(gap_log_path: str, search_file_path: str) -> None:
    missing: set = set()

    with open(gap_log_path, "r", encoding="utf-8") as f:
        for line in f:
            m = re.search(r"erwartet (\d+), gefunden (\d+)", line, re.IGNORECASE)
            if m:
                start = int(m.group(1))
                end = int(m.group(2))
                for nr in range(start, end):
                    missing.add(nr)

    print(f"Suche nach {len(missing)} fehlenden Nummern...")

    found: set = set()
    with open(search_file_path, "r", encoding="utf-8") as f:
        content = f.read()
        for nr in missing:
            if re.search(rf"^\s*{nr}\s*-", content, re.MULTILINE):
                found.add(nr)

    still_missing = missing - found
    print("-" * 30)
    if found:
        print(f"✓ Gefunden in '{search_file_path}': {sorted(found)}")
    if still_missing:
        print(f"✗ Immer noch fehlend: {sorted(still_missing)}")
    else:
        print("✓ Alle Lücken in der anderen Datei gefunden.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gap-log", required=True, help="Output from check_sequence.py (contains LÜCKE lines)")
    p.add_argument("--search-file", required=True, help="Second file to search in")
    args = p.parse_args()
    find_in_other(args.gap_log, args.search_file)
