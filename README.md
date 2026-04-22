# ketabonline-scraper

Selenium scraper for [ketabonline.com](https://ketabonline.com) Arabic book reader.

## Setup

```bash
pip install -r requirements.txt
# ChromeDriver must be on PATH and match your Chrome version
```

## Usage

```bash
# List available books
python scraper.py --list-books

# Scrape daifah parts 7-14 (default range from config)
python scraper.py --book daifah --parts 7-14

# Scrape a single part
python scraper.py --book daifah --parts 9

# Scrape taraju (single page, auto-categorizes into authentisch/schwach)
python scraper.py --book taraju

# Scrape tafsir (raw paragraph dump)
python scraper.py --book tafsir

# Fetch missing pages for sahihah (provide a file with one page number per line)
python scraper.py --book sahihah_missing --missing-file missing.txt

# Show browser window (disable headless)
python scraper.py --book taraju --no-headless

# Custom output directory
python scraper.py --book daifah --parts 7-14 --output-dir /path/to/output

# Slower scroll (for slow connections or heavy pages)
python scraper.py --book daifah --parts 7-14 --scroll-pause 5.0
```

Output files are written to `output/` by default.

---

## Adding a new book

**Step 1 — Find the book_id**

Open the book on ketabonline.com. The URL looks like:
```
https://ketabonline.com/ar/books/1423/read
                                   ^^^^
                                   book_id
```

**Step 2 — Find part + page numbers**

Navigate to the first page of each chapter you want to scrape.
Copy `part=` and `page=` from the URL bar.

**Step 3 — Verify the CSS selector**

Open the book page in Chrome → F12 → Elements tab → Ctrl+Shift+C → click a paragraph.

Check the `class` attribute of the `<p>` element:
- Has `g-rtl`? → use `CSS_PARAGRAPH_RTL`
- Missing `g-rtl`? → use `CSS_PARAGRAPH_NORTL`

Confirm in the DevTools Console:
```js
document.querySelectorAll('p.g-paragraph.g-rtl.p-ctrl').length
// should return > 0
```

**Step 4 — Determine block detection**

- Entries numbered inline in paragraph text → `"number_text"`
- Entries numbered via `<span class="g-list">` child → `"span_list"`
- No numbering / raw dump → `None`

**Step 5 — Add entry to BOOKS in `scraper.py`**

```python
"my_book": {
    "book_id": 99999,
    "mode": "chapters",          # or "single" or "missing"
    "selector": CSS_PARAGRAPH_RTL,
    "detection": "number_text",
    "gap_detect": True,
    "append": True,
    "chapters": {
        1: 100,
        2: 450,
    },
    "output": "my_book.txt",
},
```

---

## Modes

| Mode | Description | Books |
|------|-------------|-------|
| `chapters` | Loops over `{part: page}` dict, scrolls each part | daifah |
| `single` | Loads one URL, scrolls entire page | taraju, tafsir |
| `missing` | Fetches individual page numbers from a list | sahihah_missing |

## How ketabonline lazy-loading works

ketabonline renders content progressively as you scroll. The scraper:
1. Loads the page and waits for the first paragraph to appear
2. Scrolls smoothly to the bottom in a loop, pausing between steps
3. Stops when scroll height stops growing (all content loaded)
4. Collects all matching `<p>` elements and extracts their text

`SCROLL_PAUSE_DEFAULT` (default: 3.5s) controls how long to wait between
scroll steps. Increase it if content fails to load on slow connections.
