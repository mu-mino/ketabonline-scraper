#!/usr/bin/env python3
"""Fill gaps in a target hadith file using blocks from a source file.

Scans the target file for gaps in hadith numbering and inserts the
corresponding blocks from the source file wherever they are found.
"""
import argparse
import re


def sync_missing_hadiths(source_file: str, target_file: str, output_file: str) -> None:
    source_data: dict = {}

    print(f"Lese Quelldatei: {source_file}")
    with open(source_file, "r", encoding="utf-8") as f:
        content = f.read()
        for m in re.finditer(r"(?:^|\n)(\d+)\s*-(.*?)(?=\n\d+\s*-|$)", content, re.DOTALL):
            nr = int(m.group(1))
            source_data[nr] = m.group(2).strip()

    print(f"Lese Zieldatei: {target_file}")
    with open(target_file, "r", encoding="utf-8") as f:
        target_lines = [line.strip() for line in f if line.strip()]

    final_output = []
    last_valid_nr = 0

    print("Integriere fehlende Zeilen...")
    for i, current_line in enumerate(target_lines):
        final_output.append(current_line)

        m_curr = re.search(r"^(\d+)\s*-", current_line)
        if not m_curr:
            continue

        curr_nr = int(m_curr.group(1))
        if curr_nr <= last_valid_nr:
            continue

        last_valid_nr = curr_nr

        next_nr = None
        for j in range(i + 1, len(target_lines)):
            m_next = re.search(r"^(\d+)\s*-", target_lines[j])
            if m_next:
                potential = int(m_next.group(1))
                if potential > curr_nr:
                    next_nr = potential
                    break

        if next_nr and next_nr > curr_nr + 1:
            for missing_nr in range(curr_nr + 1, next_nr):
                if missing_nr in source_data:
                    print(f"  + Füge {missing_nr} nach {curr_nr} ein.")
                    final_output.append(f"{missing_nr}- {source_data[missing_nr]}")
                    last_valid_nr = missing_nr
                else:
                    print(f"  ⚠ {missing_nr} fehlt auch in Quelldatei.")

    with open(output_file, "w", encoding="utf-8") as f:
        for line in final_output:
            f.write(line + "\n")

    print(f"✓ Gespeichert: {output_file}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, help="Source file (contains the missing blocks)")
    p.add_argument("--target", required=True, help="Target file (has gaps to fill)")
    p.add_argument("--output", required=True, help="Output file")
    args = p.parse_args()
    sync_missing_hadiths(args.source, args.target, args.output)
