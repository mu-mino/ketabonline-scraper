#!/usr/bin/env python3
"""Check that hadith numbers in a scraped text file are sequential."""
import argparse
import re


def check_hadith_sequence(file_path: str) -> None:
    expected_nr = None
    missing_count = 0
    total_found = 0

    print(f"--- Prüfung: {file_path} ---")

    with open(file_path, "r", encoding="utf-8") as f:
        for line_nr, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            match = re.match(r"\b(\d+)\s*", line)
            if not match:
                continue

            current_nr = int(match.group(1))
            total_found += 1

            if expected_nr is None:
                expected_nr = current_nr
                print(f"▶ Start bei Nr. {current_nr}")

            if current_nr != expected_nr:
                if current_nr < expected_nr:
                    print(f"🔄 DOPPELUNG! Zeile {line_nr}: erwartet {expected_nr}, gefunden {current_nr}")
                else:
                    print(f"⚠ LÜCKE! Zeile {line_nr}: erwartet {expected_nr}, gefunden {current_nr}")
                    missing_count += current_nr - expected_nr
                expected_nr = current_nr + 1
            else:
                expected_nr += 1

    print("-" * 40)
    print(f"Gefunden: {total_found}")
    if missing_count == 0:
        print("✓ Sequenz vollständig.")
    else:
        print(f"✗ Ca. {missing_count} Nummern fehlen.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", help="Scraped text file to check")
    args = p.parse_args()
    check_hadith_sequence(args.file)
