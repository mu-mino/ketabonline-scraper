#!/usr/bin/env python3
"""
ketabonline.com — Universal Scraper

Modes (per book config):
  chapters  — loops over part/page pairs      (e.g. daifah: parts 7-14)
  single    — loads one URL, scrolls, extract (e.g. taraju, tafsir)
  missing   — fetches individual page list    (e.g. sahihah gap repair)

Examples:
  python scraper.py --book daifah --parts 7-14
  python scraper.py --book daifah --parts 9
  python scraper.py --book taraju
  python scraper.py --book tafsir
  python scraper.py --book sahihah_missing --missing-file missing.txt
  python scraper.py --list-books
"""

import argparse
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from gap_detection import apply_gap_detection


# =============================================================================
# CSS SELECTORS
#
# How to inspect / verify with Chrome DevTools:
#   1. Open: https://ketabonline.com/ar/books/<book_id>/read
#   2. F12 → Elements tab
#   3. Ctrl+Shift+C → click any paragraph in the book
#      → inspect class and id attributes in the Elements panel
#   4. Confirm in Console:
#      document.querySelectorAll('p.g-paragraph.g-rtl.p-ctrl').length  (should be > 0)
#
# Book content wrapper — one div per rendered page chunk
#   HTML: <div class="book-page">...</div>
CSS_BOOK_PAGE = "div.book-page"

# Paragraph element — each hadith/verse is a <p> with these classes.
# The id attribute follows the pattern: p-<book_id>-<sequence_number>
#   DevTools Console: document.querySelectorAll('p.g-paragraph.g-rtl.p-ctrl').length
#
# Most books: all three classes present (g-paragraph, g-rtl, p-ctrl)
CSS_PARAGRAPH_RTL = "p.g-paragraph.g-rtl.p-ctrl"
# Some books omit the g-rtl class (e.g. daifah/al-Da'ifah wa al-Mawdu'a)
#   DevTools: check <p class="..."> in Elements — is "g-rtl" present?
CSS_PARAGRAPH_NORTL = "p.g-paragraph.p-ctrl"

# Numbered list span — in taraju, each block's number sits in a child <span>
#   HTML: <span class="g-list">1 -</span>
#   DevTools: expand a numbered paragraph → look for <span class="g-list">
CSS_SPAN_LIST = "span.g-list"


# =============================================================================
# URL PATTERN
#
# https://ketabonline.com/ar/books/<book_id>/read?part=<part>&page=<page>
#
# book_id — the number in the URL when reading any book on ketabonline.com
#           Example: ketabonline.com/ar/books/1423/read → book_id = 1423
#
# part    — chapter / volume / juz number (starts at 1)
# page    — internal page number within that part
#
# To find part + page for a specific chapter:
#   Open the chapter in the browser → copy part= and page= from the URL bar
#
BASE_URL = "https://ketabonline.com/ar/books/{book_id}/read"


# =============================================================================
# DRIVER / TIMING SETTINGS

SCROLL_PAUSE_DEFAULT = 3.5  # seconds between scroll steps (increase on slow connections)
DRIVER_RESTART_EVERY = 50   # restart Chrome every N pages to prevent memory leaks
PAGE_LOAD_TIMEOUT    = 25   # seconds to wait for page content to appear
SINGLE_PAGE_TIMEOUT  = 15   # seconds for missing-mode (lighter pages)


# =============================================================================
# BLOCK DETECTION — number_text mode
#
# A paragraph starts a new hadith block when its text begins with a number
# followed by an optional dash and an opening bracket/quote.
#
# Pattern matches:
#   "1234 - («..."    ← number, dash, Arabic opening bracket
#   '1234 - "...'    ← number, dash, double quote
#   "1234 («..."     ← number without dash
#
# Verified against daifah output format.
BLOCK_NUMBER_RE = re.compile(r"^\s*(\d+)\s*-?\s*[(\"«]")


# =============================================================================
# TARAJU CATEGORIZATION
#
# al-Albani's "Tara'ju'at" marks revised rulings in brackets: [...تراجع...]
# The last such bracket per block contains the final verdict.
# The last keyword by position within that bracket wins.
#
# AuthENTIC keywords (صحيح / حسن ruling):
TARAJU_KEYWORDS_AUTH = [
    "صححه", "حسنه", "قواه", "الصحيحة", "صحيح", "حسنت", "صححت", "تصحيحه", "تحسينه",
]
# WEAK keywords (ضعيف / munkar ruling):
TARAJU_KEYWORDS_SCHWACH = [
    "ضعفه", "ضعفها", "الضعيفة", "منكر", "انقطاع", "بوضعه", "ضعفت", "تضعيفه",
]
# Matches the bracketed revision note: [...تراجع...]
TARAJU_BRACKET_RE = re.compile(r"\[([^\]]*تراجع[^\]]*)\]")


# =============================================================================
# BOOK CONFIGURATIONS
#
# Add new books here. Each key becomes a valid --book argument value.
#
# Required fields:
#   book_id    — numeric ID from ketabonline URL
#   mode       — "chapters" | "single" | "missing"
#   selector   — CSS_PARAGRAPH_RTL or CSS_PARAGRAPH_NORTL
#                (check DevTools whether g-rtl class is present)
#   detection  — "number_text" | "span_list" | None
#   gap_detect — True → run gap_detection on extracted blocks
#   append     — True → append to output file; False → overwrite
#   output     — filename (str) or tuple of two filenames (categorize=True)
#
# Mode-specific fields:
#   chapters   — {part_nr: first_page_nr, ...}   (mode=chapters)
#   url_params — {"part": N, "page": N}           (mode=single)
#   categorize — True → split output into _auth / _schwach files (mode=single)
#   missing_pages — list of page numbers to fetch  (mode=missing)
#                   can also be set via --missing-file CLI argument

BOOKS: Dict[str, dict] = {
    "daifah": {
        # Silsilah al-Ahadith al-Da'ifah wa al-Mawdu'a — al-Albani
        # DevTools check: paragraphs have class "g-paragraph p-ctrl" (no g-rtl)
        "book_id": 1423,
        "mode": "chapters",
        "selector": CSS_PARAGRAPH_NORTL,
        "detection": "number_text",
        "gap_detect": True,
        "append": True,
        # Part → first page mapping.
        # Parts 1-6: start pages unknown (scraped separately, not listed here).
        # To add a part: open the chapter in browser → copy part= and page= from URL.
        "chapters": {
            7:  5602,
            8:  6325,
            9:  7139,
            10: 7922,
            11: 8922,
            12: 9936,
            13: 10985,
            14: 12166,
        },
        "output": "daifah.txt",
    },

    "taraju": {
        # Tara'ju'at al-Albani — revised rulings, categorized authentisch/schwach
        "book_id": 102882,
        "mode": "single",
        "selector": CSS_PARAGRAPH_RTL,
        "detection": "span_list",
        "gap_detect": True,
        "append": False,
        "url_params": {"part": 1, "page": 2},
        "categorize": True,
        "output": ("taraju_authentisch.txt", "taraju_schwach.txt"),
    },

    "tafsir": {
        # Tafsir Ibn Kathir — raw paragraph dump, no block grouping
        "book_id": 24539,
        "mode": "single",
        "selector": CSS_PARAGRAPH_RTL,
        "detection": None,
        "gap_detect": False,
        "append": False,
        "url_params": {"part": 1, "page": 2},
        "output": "tafsir_p_tags.txt",
    },

    "sahihah_missing": {
        # Silsilah al-Ahadith al-Sahihah — fetch individual missing pages.
        # Use this after a full scrape to fill gaps found with data-quality/check_sequence.py.
        # Pass missing page numbers via --missing-file (one number per line).
        "book_id": 40585,
        "mode": "missing",
        "selector": CSS_BOOK_PAGE,
        "detection": None,
        "gap_detect": False,
        "append": True,
        "missing_pages": [],  # populated via --missing-file or set directly here
        "output": "sahihah_fixed.txt",
    },
}


# =============================================================================
# DRIVER

def build_driver(headless: bool = True) -> webdriver.Chrome:
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    if headless:
        options.add_argument("--headless=new")
    return webdriver.Chrome(options=options)


# =============================================================================
# SCROLL

def scroll_to_bottom(driver: webdriver.Chrome, pause: float) -> None:
    last_height = driver.execute_script("return document.body.scrollHeight")
    while True:
        driver.execute_script(
            "window.scrollTo({top: document.body.scrollHeight, behavior: 'smooth'});"
        )
        time.sleep(pause)
        new_height = driver.execute_script("return document.body.scrollHeight")
        print(f"  scrolling... height={new_height}", end="\r")
        if new_height == last_height:
            break
        last_height = new_height


# =============================================================================
# SELECTOR BUILDER
#
# Appends [id^='p-<book_id>-'] to restrict to this book's paragraphs only.
# Without this suffix, a page that embeds multiple books could mix paragraphs.
# Example result: "p.g-paragraph.g-rtl.p-ctrl[id^='p-102882-']"

def para_selector(base: str, book_id: int) -> str:
    return f"{base}[id^='p-{book_id}-']"


# =============================================================================
# BLOCK EXTRACTION

def extract_blocks_number_text(paragraphs, label: str = "") -> List[str]:
    """Group paragraphs into hadith blocks using leading number detection.

    A new block starts when a paragraph's text matches BLOCK_NUMBER_RE and the
    number is strictly greater than the previous block's number (monotonic).
    Continuation paragraphs are joined into the current block.
    """
    blocks: List[str] = []
    buffer: List[str] = []
    last_nr: Optional[int] = None

    for p in paragraphs:
        text = " ".join(p.text.split()).strip()
        if not text:
            continue

        m = BLOCK_NUMBER_RE.match(text)
        nr = None
        if m:
            temp = int(m.group(1))
            if last_nr is None or temp > last_nr:
                nr = temp

        if nr is not None:
            if buffer:
                blocks.append(" ".join(buffer))
            buffer = [text]
            last_nr = nr
        else:
            buffer.append(text)

    if buffer:
        blocks.append(" ".join(buffer))

    return blocks


def extract_blocks_span_list(driver, paragraphs) -> List[str]:
    """Group paragraphs into blocks by span.g-list child with leading digit.

    Used for taraju: each numbered entry has a <span class="g-list">N -</span>
    child. When such a span is found and starts with a digit, it signals a new block.
    """
    blocks: List[str] = []
    buffer: List[str] = []

    for p in paragraphs:
        is_new = False
        try:
            spans = p.find_elements(By.CSS_SELECTOR, CSS_SPAN_LIST)
            if spans and re.match(r"^\d+", spans[0].text.strip()):
                is_new = True
        except Exception:
            pass

        text = p.text.strip()
        if not text:
            continue

        if is_new:
            if buffer:
                blocks.append(" ".join(buffer))
            buffer = [text]
        else:
            buffer.append(text)

    if buffer:
        blocks.append(" ".join(buffer))

    return blocks


def extract_raw(paragraphs) -> List[str]:
    """No block grouping — each paragraph becomes one output line."""
    result = []
    for p in paragraphs:
        text = " ".join(p.text.split()).strip()
        if text:
            result.append(text)
    return result


# =============================================================================
# TARAJU CATEGORIZATION

def categorize_taraju(block: str) -> Optional[str]:
    """Return 'authentisch', 'schwach', or None based on last revision bracket."""
    brackets = TARAJU_BRACKET_RE.findall(block)
    if not brackets:
        return None

    content = brackets[-1]
    hits: List[Tuple[int, str]] = []

    for word in TARAJU_KEYWORDS_AUTH:
        for m in re.finditer(word, content):
            hits.append((m.start(), "authentisch"))
    for word in TARAJU_KEYWORDS_SCHWACH:
        for m in re.finditer(word, content):
            hits.append((m.start(), "schwach"))

    if not hits:
        return None

    hits.sort(key=lambda x: x[0])
    return hits[-1][1]


# =============================================================================
# SCRAPE MODES

def scrape_chapters(
    driver: webdriver.Chrome,
    config: dict,
    output_dir: Path,
    parts_filter: Optional[Tuple[int, int]],
    scroll_pause: float,
) -> None:
    book_id = config["book_id"]
    chapters = config["chapters"]
    out_path = output_dir / config["output"]
    write_mode = "a" if config["append"] else "w"
    label = config["output"].replace(".txt", "")

    parts = sorted(chapters.keys())
    if parts_filter:
        start, end = parts_filter
        parts = [p for p in parts if start <= p <= end]

    if not parts:
        print(f"No parts to scrape. Available: {sorted(chapters.keys())}")
        return

    for part in parts:
        page = chapters[part]
        url = BASE_URL.format(book_id=book_id) + f"?part={part}&page={page}"
        print(f"\n[{label}] part={part}  page={page}")
        driver.get(url)

        wait = WebDriverWait(driver, PAGE_LOAD_TIMEOUT)
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, CSS_BOOK_PAGE)))
        scroll_to_bottom(driver, scroll_pause)

        selector = para_selector(config["selector"], book_id)
        paragraphs = driver.find_elements(By.CSS_SELECTOR, selector)

        if not paragraphs:
            print(f"  ⚠ no paragraphs found in part {part}")
            continue

        blocks = extract_blocks_number_text(paragraphs, label=label)
        if config["gap_detect"]:
            blocks = apply_gap_detection(blocks, label=label)

        with open(out_path, write_mode, encoding="utf-8") as f:
            for block in blocks:
                f.write(block + "\n")
            f.flush()

        print(f"  ✓ part {part} → {len(blocks)} blocks → {out_path.name}")
        write_mode = "a"  # always append after the first part


def scrape_single(
    driver: webdriver.Chrome,
    config: dict,
    output_dir: Path,
    scroll_pause: float,
) -> None:
    book_id = config["book_id"]
    params = config["url_params"]
    url = BASE_URL.format(book_id=book_id) + f"?part={params['part']}&page={params['page']}"
    label = config["output"] if isinstance(config["output"], str) else config["output"][0]
    label = str(label).replace(".txt", "")

    print(f"\n[{label}] loading {url}")
    driver.get(url)

    wait = WebDriverWait(driver, PAGE_LOAD_TIMEOUT)
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, config["selector"])))
    scroll_to_bottom(driver, scroll_pause)

    selector = para_selector(config["selector"], book_id)
    paragraphs = driver.find_elements(By.CSS_SELECTOR, selector)

    if not paragraphs:
        print("  ⚠ no paragraphs found")
        return

    detection = config["detection"]
    if detection == "span_list":
        blocks = extract_blocks_span_list(driver, paragraphs)
    elif detection == "number_text":
        blocks = extract_blocks_number_text(paragraphs, label=label)
    else:
        blocks = extract_raw(paragraphs)

    if config["gap_detect"]:
        blocks = apply_gap_detection(blocks, label=label)

    if config.get("categorize"):
        out_auth, out_schwach = config["output"]
        mode = "a" if config["append"] else "w"
        count_a = count_s = 0
        with open(output_dir / out_auth, mode, encoding="utf-8") as fa, \
             open(output_dir / out_schwach, mode, encoding="utf-8") as fs:
            for block in blocks:
                clean = " ".join(block.split())
                cat = categorize_taraju(clean)
                if cat == "authentisch":
                    fa.write(clean + "\n")
                    count_a += 1
                elif cat == "schwach":
                    fs.write(clean + "\n")
                    count_s += 1
        print(f"  ✓ authentisch={count_a}  schwach={count_s}")
    else:
        out_path = output_dir / config["output"]
        mode = "a" if config["append"] else "w"
        with open(out_path, mode, encoding="utf-8") as f:
            for block in blocks:
                f.write(block + "\n")
        print(f"  ✓ {len(blocks)} entries → {out_path.name}")


def scrape_missing(config: dict, output_dir: Path, headless: bool = True) -> None:
    book_id = config["book_id"]
    pages = sorted(config["missing_pages"])
    out_path = output_dir / config["output"]
    write_mode = "a" if config["append"] else "w"

    if not pages:
        print("  ⚠ missing_pages is empty. Use --missing-file or edit BOOKS config.")
        return

    print(f"\n[sahihah_missing] fetching {len(pages)} pages")
    driver = build_driver(headless=headless)
    count = 0

    try:
        for i, nr in enumerate(pages):
            url = BASE_URL.format(book_id=book_id) + f"?page={nr}"
            print(f"  fetching page {nr}...", end="\r")
            driver.get(url)

            wait = WebDriverWait(driver, SINGLE_PAGE_TIMEOUT)
            try:
                container = wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, CSS_BOOK_PAGE))
                )
                time.sleep(1)
                raw = container.text
                if raw:
                    clean = " ".join(raw.split()).strip()
                    with open(out_path, write_mode, encoding="utf-8") as f:
                        f.write(clean + "\n")
                        f.flush()
                    write_mode = "a"
                    count += 1
            except Exception as e:
                print(f"\n  ⚠ page {nr}: {e}")

            if (i + 1) % DRIVER_RESTART_EVERY == 0:
                driver.quit()
                driver = build_driver(headless=headless)
    finally:
        driver.quit()

    print(f"\n  ✓ {count}/{len(pages)} pages saved → {out_path.name}")


# =============================================================================
# CLI

def parse_parts(s: str) -> Tuple[int, int]:
    if "-" in s:
        a, b = s.split("-", 1)
        return int(a.strip()), int(b.strip())
    n = int(s.strip())
    return n, n


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="ketabonline.com scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--book", choices=list(BOOKS.keys()), help="Book to scrape")
    p.add_argument("--list-books", action="store_true", help="List available books and exit")
    p.add_argument(
        "--parts",
        help="Part range for chapters mode. Examples: '7-14' or '9'",
    )
    p.add_argument(
        "--missing-file",
        help="File with page numbers to fetch, one per line (sahihah_missing mode)",
    )
    p.add_argument(
        "--output-dir",
        default="output",
        help="Directory for output files (default: output/)",
    )
    p.add_argument(
        "--scroll-pause",
        type=float,
        default=SCROLL_PAUSE_DEFAULT,
        help=f"Seconds between scroll steps (default: {SCROLL_PAUSE_DEFAULT})",
    )
    p.add_argument(
        "--no-headless",
        action="store_true",
        help="Show browser window instead of running headless",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if args.list_books:
        print("Available books:")
        for name, cfg in BOOKS.items():
            print(f"  {name:25s}  book_id={cfg['book_id']}  mode={cfg['mode']}")
        sys.exit(0)

    if not args.book:
        print("Error: --book required. Use --list-books to see options.")
        sys.exit(1)

    config = dict(BOOKS[args.book])  # shallow copy to avoid mutating global
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    headless = not args.no_headless

    if args.missing_file:
        path = Path(args.missing_file)
        config["missing_pages"] = [
            int(line.strip())
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip().isdigit()
        ]

    parts_filter = parse_parts(args.parts) if args.parts else None
    mode = config["mode"]

    if mode == "missing":
        scrape_missing(config, output_dir, headless=headless)
        return

    driver = build_driver(headless=headless)
    try:
        if mode == "chapters":
            scrape_chapters(driver, config, output_dir, parts_filter, args.scroll_pause)
        elif mode == "single":
            scrape_single(driver, config, output_dir, args.scroll_pause)
        else:
            print(f"Unknown mode: {mode}")
            sys.exit(1)
    finally:
        driver.quit()
        print("\n--- done ---")


if __name__ == "__main__":
    main()
