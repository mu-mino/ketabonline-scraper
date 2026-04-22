#!/usr/bin/env python3
"""Repair misplaced hadith blocks in a scraped text file.

Scans for hadith numbers in "N -" format and reorders/re-attaches text
that landed in the wrong block due to scraper edge cases.
"""
import argparse
import re


def repair_hadith_logic(input_file: str, output_file: str) -> None:
    with open(input_file, "r", encoding="utf-8") as f:
        lines = [line.rstrip("\n") for line in f]

    fixed_lines = []
    expected_nr = None
    i = 0

    print(f"Analysiere {len(lines)} Zeilen...")

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        match = re.search(r"\b(\d+)\s*-", line)

        if match:
            current_nr = int(match.group(1))

            if expected_nr is None:
                expected_nr = current_nr

            if current_nr == expected_nr:
                start_pos = match.start()
                pre_text = line[:start_pos].strip()
                post_text = line[start_pos:].strip()

                if pre_text:
                    if fixed_lines:
                        fixed_lines[-1] += " " + pre_text
                    else:
                        fixed_lines.append(pre_text)

                fixed_lines.append(post_text)
                expected_nr += 1
                i += 1
                continue

            else:
                search_pattern = rf"\b({expected_nr})\s*-"
                found_hidden = False

                for offset in [0, 1]:
                    if i + offset < len(lines):
                        target = lines[i + offset]
                        m_hidden = re.search(search_pattern, target)
                        if m_hidden:
                            if offset == 1:
                                fixed_lines[-1] += " " + lines[i]
                                i += 1
                            found_hidden = True
                            break

                if found_hidden:
                    continue
                else:
                    fixed_lines.append(line)
                    expected_nr = current_nr + 1
                    i += 1
        else:
            if fixed_lines:
                fixed_lines[-1] += " " + line
            else:
                fixed_lines.append(line)
            i += 1

    print("Speichere...")
    with open(output_file, "w", encoding="utf-8") as f:
        for fl in fixed_lines:
            clean_line = " ".join(fl.split())
            f.write(clean_line + "\n")

    print(f"✓ Gespeichert: {output_file}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, help="Input file to repair")
    p.add_argument("--output", required=True, help="Output file for repaired result")
    args = p.parse_args()
    repair_hadith_logic(args.input, args.output)
