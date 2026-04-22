# data-quality

Post-processing tools for scraped hadith text files. Run these after scraping
to verify and repair output.

---

## Workflow

```
scraper.py → output/daifah.txt
                  ↓
         check_sequence.py     ← find gaps
                  ↓
         find_in_other.py      ← check if missing entries exist elsewhere
                  ↓
         repair_blocks.py      ← fix misplaced blocks in a single file
                  ↓
         sync_missing.py       ← merge missing entries from source into target
```

---

## check_sequence.py

Reads a scraped file and checks whether hadith numbers are sequential.
Prints gaps and duplicates.

```bash
python check_sequence.py output/daifah.txt
```

Redirect output to a log file to use with `find_in_other.py`:
```bash
python check_sequence.py output/daifah.txt > gaps.txt
```

---

## find_in_other.py

Takes the gap log from `check_sequence.py` and checks whether the missing
numbers appear in a second file (e.g. a backup or alternative scrape).

```bash
python find_in_other.py \
    --gap-log gaps.txt \
    --search-file output/daifah_backup.txt
```

---

## repair_blocks.py

Repairs a single file where hadith blocks got scrambled during scraping —
text that belongs to block N ended up before or after the wrong number.
Writes a cleaned version to `--output`.

```bash
python repair_blocks.py \
    --input output/daifah_raw.txt \
    --output output/daifah_repaired.txt
```

---

## sync_missing.py

Fills gaps in a target file by pulling the missing blocks from a source file.
Useful when you have two partial scrapes and want to merge them.

```bash
python sync_missing.py \
    --source output/sahihah_fixed.txt \
    --target output/sahihah_main.txt \
    --output output/sahihah_komplett.txt
```

Prints which numbers were inserted and which are still missing in both files.
