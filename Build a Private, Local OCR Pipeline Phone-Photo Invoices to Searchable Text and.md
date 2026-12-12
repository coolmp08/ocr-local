# Build a Private, Local OCR Pipeline: Phone-Photo Invoices to Searchable Text and CSV

A step-by-step guide for beginners. You will build a command-line tool that reads photos and PDFs of invoices, and produces searchable PDFs, plain text, CSV tables and a confidence report. Everything runs on your own computer, with no cloud service involved.

**Who this is for:** people who can follow terminal commands and have done the *Beginner's Guide: Build and Deploy a Local LLM/RAG Pipeline* (Python, virtual environments, Docker basics).

**What you will build:** drop invoice photos or PDFs into an `inbox` folder, run one command, and get these in `outbox`:

- a **searchable PDF** (the original with an invisible text layer)
- a **text file** with the recognised text
- a **CSV file** with the invoice's table rows
- a **report** with confidence scores that flags pages needing human review

**Languages:** English first, with optional Hindi and Marathi (Devanagari script).

**Be realistic about accuracy.** OCR on phone photos is imperfect. Plain printed English text usually comes out well. Tables, small print, shadows and Devanagari are harder. Treat the CSV as a draft, and always verify amounts before using them. The pipeline marks low-confidence pages so you know where to look.

## How it works

```text
Inbox (photos, PDFs)
  -> load, apply the phone's rotation
  -> flatten the page (perspective fix), even out lighting, enlarge
  -> OCR with Tesseract (words, positions, confidence)
  -> group words into lines and split lines into table cells
  -> optional redaction of personal identifiers
  -> outbox: .txt, .csv, .report.json  (PDFs can also become searchable PDFs)
```

## Project layout

```text
ocr-local/
├── inbox/              # your scans go here (git-ignored)
├── outbox/             # results (git-ignored)
├── src/
│   ├── __init__.py
│   ├── preprocess.py   # clean up phone photos
│   ├── ocr.py          # run Tesseract, group words into lines
│   ├── tables.py       # lines -> table rows -> CSV
│   ├── redact.py       # mask personal identifiers
│   └── pipeline.py     # the command-line tool
├── tests/
├── requirements.txt
├── pytest.ini
└── .gitignore
```

## Step 1: Privacy rules and threat model

Privacy is the main design goal, so decide the rules before writing code.

| Risk | Control we will use |
| --- | --- |
| Documents sent to a cloud service | Fully offline tools only. No cloud OCR, no cloud AI. Models are downloaded once, then the pipeline runs with no network |
| Laptop lost or stolen | FileVault disk encryption, plus an encrypted vault folder for inputs and outputs |
| Forgotten copies | Temporary files are never written next to your documents, and outputs expire |
| Sensitive text in logs | Logs record counts, timings and hashed file names, never document content |
| Personal data in outputs | Optional redaction of Aadhaar, PAN, phone numbers and emails |
| Malicious or changed libraries | Pinned versions, official sources only, and a network-blocked container |
| Documents committed to git | `.gitignore` covers inbox, outbox and all scan file types |

**Two more rules:**

- **Build with fake documents only.** Use invented invoices while learning. Never paste real document text into a chat, a forum or an AI service, including when you ask for help debugging.
- **Know the law that applies to you.** If you process other people's personal data, India's data protection law may apply. I am not a lawyer, so check with legal counsel for your situation.

## Step 2: Prepare the machine

**Goal:** install Tesseract (the OCR engine), OCRmyPDF, and a Python environment.

```bash
brew install tesseract tesseract-lang ocrmypdf poppler
tesseract --version
tesseract --list-langs
```

`tesseract-lang` installs language data for many languages and is large. You only need `eng`, `hin`, `mar` and `osd` (which detects page rotation). If disk space matters, skip `tesseract-lang` and instead download `hin.traineddata` and `mar.traineddata` from Tesseract's official `tessdata` repository into the folder shown by `ls $(brew --prefix)/share/tessdata`.

**Expected output:** a version number, and a language list that includes `eng`, `hin`, `mar` and `osd`.

Now create the project:

```bash
mkdir ocr-local && cd ocr-local
git init -b main
python3.12 -m venv .venv
source .venv/bin/activate
mkdir -p src tests inbox outbox
touch src/__init__.py tests/__init__.py
printf '[pytest]\npythonpath = .\n' > pytest.ini
```

Create `requirements.txt`:

```text
pytesseract
pillow
opencv-python-headless
numpy
pandas
pdf2image
pytest
```

```bash
pip install -r requirements.txt
```

Create `.gitignore` before anything else is committed. It is deliberately broad, so scans can never be committed by accident:

```bash
cat > .gitignore << 'EOF'
.venv/
__pycache__/
.pytest_cache/
.DS_Store
.env
inbox/
outbox/
*.pdf
*.jpg
*.jpeg
*.png
*.tif
*.tiff
*.heic
*.csv
EOF
```

**What if it fails?**

- *`python3.12: command not found`:* install it with `brew install python@3.12`, or use whichever 3.11 or 3.12 you have.
- *Tesseract language missing:* `tesseract --list-langs` must show it. Reinstall `tesseract-lang`.
- *Prompt does not start with `(.venv)`:* run `source .venv/bin/activate` from the project folder.

## Step 3: Create fake sample documents

**Goal:** test data with no real information in it.

**Option A: a real phone photo of a fake invoice.** Create an invoice in a spreadsheet or word processor with an invented company, invented names and numbers, and a table of items (item, quantity, rate, amount). Print it, put it on a table in good light, and photograph it with your phone. For a Hindi or Marathi sample, write a few invented lines in Devanagari and photograph those too. Copy the photos into `inbox/`.

IPhone photos are often HEIC files. Convert them with the tool built into macOS:

```bash
sips -s format jpeg inbox/photo.heic --out inbox/photo.jpg
```

**Option B: a synthetic invoice for automatic tests.** Create `tests/sample.py`:

```python
from PIL import Image, ImageDraw, ImageFont

ROWS = [
    ("Item", "Qty", "Rate", "Amount"),
    ("Notebook A5", "10", "45.00", "450.00"),
    ("Pen Blue", "25", "10.00", "250.00"),
    ("Stapler", "2", "120.00", "240.00"),
]


def make_invoice(path):
    """Draw a clean fake invoice image with a 4-column table."""
    img = Image.new("RGB", (1400, 700), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=34)
    draw.text((60, 40), "ACME STATIONERS  INVOICE 1001", fill="black", font=font)
    for r, row in enumerate(ROWS):
        for x, cell in zip((60, 700, 900, 1150), row):
            draw.text((x, 160 + r * 70), cell, fill="black", font=font)
    draw.text((900, 160 + len(ROWS) * 70 + 20), "TOTAL 940.00", fill="black", font=font)
    img.save(path)
```

**Photography tips for real scans:** lay the page flat, shoot straight from above, fill the frame, avoid shadows and flash glare, turn off camera filters, and keep the phone steady. The built-in document scanner in your phone's Notes app flattens and crops the page on the device and gives much better input than a casual photo.

## Step 4: Your first OCR

**Goal:** see what Tesseract produces before building anything.

```bash
tesseract inbox/photo.jpg stdout -l eng --psm 6
```

- `-l eng` is the language. Use `-l hin` for Hindi, `-l mar` for Marathi, and `-l eng+hin` for mixed text.
- `--psm` is the page layout mode. `6` assumes one block of text, `4` assumes columns of different sizes, and `11` finds scattered text. Try all three on an invoice and compare.

```bash
tesseract inbox/photo.jpg stdout -l eng --psm 4
tesseract inbox/hindi_sample.jpg stdout -l hin --psm 6
```

**What to notice:**

- Clean English text should read well, and tables come out as lines of text with odd spacing.
- Devanagari accuracy is usually lower than English, especially from phone photos. Higher resolution and good lighting help the most.
- Using many languages at once, such as `eng+hin+mar`, is slower and can slightly hurt English accuracy. Use the combination only when a document needs it.

**What if it fails?** `Failed loading language 'hin'` means the language data is missing. Check `tesseract --list-langs`.

## Step 5: A searchable PDF with OCRmyPDF

**Goal:** the quickest route to "searchable text" for scanned PDFs and photos.

OCRmyPDF adds an invisible text layer to a scanned PDF, so you can search and copy text while the page still looks like the original. It runs entirely on your computer.

```bash
# a scanned PDF
ocrmypdf -l eng --deskew --rotate-pages --sidecar outbox/scan.txt inbox/scan.pdf outbox/scan_searchable.pdf

# a photo (tell it the resolution, since photos have none)
ocrmypdf -l eng --image-dpi 300 --deskew inbox/photo.jpg outbox/photo_searchable.pdf

# mixed English and Hindi
ocrmypdf -l eng+hin --deskew inbox/scan.pdf outbox/scan_hi.pdf
```

- `--sidecar` also writes the text to a plain `.txt` file.
- If a PDF already has real text, add `--skip-text` so those pages are left alone.

**Expected output:** a `_searchable.pdf` you can open and search with Cmd+F.

**What if it fails?**

- *`PriorOcrFoundError`:* the PDF already has text. Use `--skip-text`.
- *Slow:* large photos at high resolution take time. This is normal on a laptop.

OCRmyPDF is great for PDFs, but it does not give you tables or confidence scores. The rest of this guide builds a pipeline that does.

## Step 6: Clean up phone photos

**Goal:** improve the image before OCR. Good input matters more than any setting.

Create `src/preprocess.py`:

```python
import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps


def load_upright(path):
    """Open an image, apply the phone's rotation flag, return a BGR array."""
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def _order(pts):
    """Order four corners as top-left, top-right, bottom-right, bottom-left."""
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], dtype="float32")


def flatten_page(img):
    """Find the page outline and straighten its perspective. Returns the image unchanged if no page is found."""
    scale = min(1.0, 1000 / max(img.shape[:2]))
    small = cv2.resize(img, None, fx=scale, fy=scale) if scale < 1 else img
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(gray, 50, 150), None, iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    min_area = 0.3 * small.shape[0] * small.shape[1]
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.contourArea(approx) > min_area:
            tl, tr, br, bl = pts = _order(approx.reshape(4, 2).astype("float32") / scale)
            w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
            h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
            dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype="float32")
            return cv2.warpPerspective(img, cv2.getPerspectiveTransform(pts, dst), (w, h))
    return img


def enhance(img, min_width=2000):
    """Grayscale, enlarge small images, and even out uneven lighting."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] < min_width:
        factor = min_width / gray.shape[1]
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    background = cv2.GaussianBlur(gray, (0, 0), 30)
    return cv2.divide(gray, background, scale=255)


def fix_orientation(gray):
    """Use Tesseract's orientation detection to turn a sideways or upside-down page upright."""
    try:
        osd = pytesseract.image_to_osd(gray, output_type=pytesseract.Output.DICT)
    except Exception:
        return gray
    if float(osd.get("orientation_conf", 0)) < 1.5:
        return gray
    rotations = {
        90: cv2.ROTATE_90_CLOCKWISE,
        180: cv2.ROTATE_180,
        270: cv2.ROTATE_90_COUNTERCLOCKWISE,
    }
    code = rotations.get(int(osd["rotate"]))
    return cv2.rotate(gray, code) if code is not None else gray
```

What each function does:

| Function | Why it matters |
| --- | --- |
| `load_upright` | Phones store photos sideways and add a rotation flag. This applies it |
| `flatten_page` | A page photographed at an angle looks like a trapezoid. This finds the page edges and straightens it |
| `enhance` | Enlarges small images (Tesseract works best near 300 DPI) and divides out the uneven background, so shadows fade |
| `fix_orientation` | Rotates a page that is still sideways or upside-down |

Try it on a real photo, and look at the result:

```bash
python -c "
import cv2
from src import preprocess as p
img = p.load_upright('inbox/photo.jpg')
out = p.fix_orientation(p.enhance(p.flatten_page(img)))
cv2.imwrite('outbox/debug_clean.png', out)
"
open outbox/debug_clean.png
```

**Expected output:** a straight, evenly lit, grayscale page. Delete the debug file afterwards, because it contains your document.

**What if it fails?**

- *The flattened page is cropped wrongly:* the outline detection picked up the wrong shape, often because the page and the table have similar colours. Photograph on a dark, plain background.
- *Text is lighter or fainter than before:* very bright glare can wash out text. Re-shoot without flash.

## Step 7: Text and confidence scores

**Goal:** run Tesseract so you get each word with its position and a confidence score.

Create `src/ocr.py`:

```python
from statistics import mean, median

import pytesseract
from pytesseract import Output


def ocr_words(img, lang="eng", psm=6):
    """Run Tesseract and return one dict per recognised word, with position and confidence."""
    data = pytesseract.image_to_data(img, lang=lang, config=f"--psm {psm}", output_type=Output.DICT)
    words = []
    for i, text in enumerate(data["text"]):
        text = text.strip()
        conf = float(data["conf"][i])
        if text and conf >= 0:
            words.append({
                "text": text, "conf": conf,
                "left": data["left"][i], "top": data["top"][i],
                "width": data["width"][i], "height": data["height"][i],
            })
    return words


def group_lines(words):
    """Group words into text lines by vertical position, each line sorted left to right."""
    lines = []
    for w in sorted(words, key=lambda w: w["top"] + w["height"] / 2):
        cy = w["top"] + w["height"] / 2
        if lines and abs(cy - lines[-1]["cy"]) < 0.6 * lines[-1]["h"]:
            line = lines[-1]
            line["words"].append(w)
            line["cy"] = mean(x["top"] + x["height"] / 2 for x in line["words"])
            line["h"] = median(x["height"] for x in line["words"])
        else:
            lines.append({"cy": cy, "h": w["height"], "words": [w]})
    for line in lines:
        line["words"].sort(key=lambda w: w["left"])
    return lines


def lines_to_text(lines):
    return "\n".join(" ".join(w["text"] for w in line["words"]) for line in lines)


def confidence_summary(words, low=60):
    """Average confidence and the number of doubtful words (0 to 100 scale)."""
    if not words:
        return {"words": 0, "mean_conf": 0.0, "low_conf_words": 0}
    return {
        "words": len(words),
        "mean_conf": round(mean(w["conf"] for w in words), 1),
        "low_conf_words": sum(w["conf"] < low for w in words),
    }
```

Try it:

```bash
python -c "
from src import preprocess as p, ocr
img = p.load_upright('inbox/photo.jpg')
gray = p.fix_orientation(p.enhance(p.flatten_page(img)))
words = ocr.ocr_words(gray, 'eng')
lines = ocr.group_lines(words)
print(ocr.lines_to_text(lines))
print(ocr.confidence_summary(words))
"
```

**What to notice:**

- Each word has a confidence from 0 to 100. Below about 60 usually means a misread word. Numbers with low confidence are the ones to check by eye.
- Grouping by vertical position gives clean lines even when Tesseract splits a table row into separate blocks.
- Change `psm` to 4 or 11 and see how the lines change.

## Step 8: Tables to CSV

**Goal:** turn invoice table rows into CSV. This is the hardest step, so there are two methods.

### Method A: gaps between words (simple, no extra libraries)

A table row looks like words separated by wide gaps. Cut each line into cells wherever the gap is much wider than the text height. Create `src/tables.py`:

```python
import csv


def split_cells(line, gap_factor=1.5):
    """Split one text line into cells wherever the gap between words is wide."""
    words = line["words"]
    cells, current = [], [words[0]]
    for prev, word in zip(words, words[1:]):
        gap = word["left"] - (prev["left"] + prev["width"])
        if gap > gap_factor * line["h"]:
            cells.append(current)
            current = [word]
        else:
            current.append(word)
    cells.append(current)
    return [" ".join(w["text"] for w in cell) for cell in cells]


def rows_from_lines(lines, min_cells=2, gap_factor=1.5):
    """Keep only lines that look like table rows (at least min_cells cells)."""
    rows = [split_cells(line, gap_factor) for line in lines]
    return [row for row in rows if len(row) >= min_cells]


def write_csv(rows, path):
    """Write rows to CSV, padding short rows. The BOM lets Excel read Devanagari correctly."""
    width = max((len(r) for r in rows), default=0)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([r + [""] * (width - len(r)) for r in rows])
```

Tune `gap_factor`: a smaller value splits more often, and a larger value merges more. Start at 1.5 and adjust.

**Known limits of Method A:**

- If a cell is empty in the middle of a row, the cells after it shift left, so columns misalign.
- A description that wraps onto two lines becomes two rows.
- Lines that are not part of the table but have wide gaps, like a header with name and date on opposite sides, can show up as rows.

It works well on simple, regular tables, and it is easy to understand and debug.

### Method B: a layout-aware tool (Docling), for harder tables

Docling is an open-source (MIT) document converter that runs locally and includes a table-structure model, so it understands rows and columns even without ruling lines. The cost is a larger install (it pulls in machine-learning libraries) and slower processing.

```bash
pip install docling
```

It downloads its models on first use, which means a network connection. To keep the pipeline offline, download the models once while you are online (`docling-tools models download`, see Docling's documentation for the current command and offline settings), and from then on run with Hugging Face offline mode on (`export HF_HUB_OFFLINE=1`) so nothing is fetched again.

Add this to `src/tables.py`. It converts the image to a temporary one-page PDF, which is the input Docling's pipeline is built around:

```python
import tempfile
from pathlib import Path

import cv2
from PIL import Image


def docling_tables(bgr_image, lang=("eng",)):
    """Return (list of pandas DataFrames, markdown text) using Docling with the local Tesseract."""
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.do_ocr = True
    options.do_table_structure = True
    options.ocr_options = TesseractCliOcrOptions(lang=list(lang), force_full_page_ocr=True)
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    rgb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
    with tempfile.TemporaryDirectory() as tmp:          # deleted automatically afterwards
        pdf = Path(tmp) / "page.pdf"
        Image.fromarray(rgb).save(pdf, "PDF", resolution=300.0)
        doc = converter.convert(str(pdf)).document
    frames = []
    for table in doc.tables:
        try:
            frames.append(table.export_to_dataframe(doc=doc))
        except TypeError:                                # older Docling versions
            frames.append(table.export_to_dataframe())
    return frames, doc.export_to_markdown()
```

Save each DataFrame with `frame.to_csv(path, index=False, encoding="utf-8-sig")`.

Docling's option names change between versions. If you get a validation error about a field such as `force_full_page_ocr`, check the Docling documentation for the version you installed and adjust. I wrote this against Docling 2.x and have not run it against every release.

**Which method should you use?** Start with Method A. If your invoices have ruled tables, merged cells or empty cells that break Method A, try Method B on the same files and compare the CSVs side by side. Never assume either is right. Check totals: the sum of the line amounts should match the invoice total.

## Step 9: The batch pipeline

**Goal:** one command that processes everything in `inbox/` and writes results to `outbox/`.

Create `src/pipeline.py`:

```python
"""Batch OCR.  Usage: python -m src.pipeline --in inbox --out outbox --lang eng [--redact] [--tables gaps|docling]"""
import argparse
import hashlib
import json
import logging
import time
from pathlib import Path

import cv2
import numpy as np
from pdf2image import convert_from_path

from src import ocr, preprocess, redact, tables

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ocr")

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
REVIEW_BELOW = 70        # pages with a lower average confidence are flagged for a human


def doc_id(path: Path) -> str:
    """A short hash of the file name, so logs never show real names."""
    return hashlib.sha256(path.name.encode()).hexdigest()[:8]


def load_pages(path: Path):
    """Yield (image, is_photo) for every page of a PDF, or the one image."""
    if path.suffix.lower() == ".pdf":
        for page in convert_from_path(str(path), dpi=300):
            yield cv2.cvtColor(np.array(page.convert("RGB")), cv2.COLOR_RGB2BGR), False
    else:
        yield preprocess.load_upright(path), True


def process_file(path, out_dir, lang="eng", psm=6, do_redact=False, table_mode="gaps"):
    started = time.time()
    texts, rows, frames, page_reports = [], [], [], []
    for number, (page, is_photo) in enumerate(load_pages(path), start=1):
        if is_photo:
            page = preprocess.flatten_page(page)
        gray = preprocess.fix_orientation(preprocess.enhance(page))
        words = ocr.ocr_words(gray, lang, psm)
        lines = ocr.group_lines(words)
        texts.append(ocr.lines_to_text(lines))
        if table_mode == "docling":
            frames += tables.docling_tables(page, tuple(lang.split("+")))[0]
        else:
            rows += tables.rows_from_lines(lines)
        report = ocr.confidence_summary(words)
        report.update(page=number, needs_review=report["mean_conf"] < REVIEW_BELOW)
        page_reports.append(report)

    text = "\n\n".join(texts)
    if do_redact:
        text = redact.redact(text)
        rows = [[redact.redact(cell) for cell in row] for row in rows]
        frames = [f.astype(str).apply(lambda col: col.map(redact.redact)) for f in frames]

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = path.stem
    (out_dir / f"{stem}.txt").write_text(text, encoding="utf-8")
    if rows:
        tables.write_csv(rows, out_dir / f"{stem}.csv")
    for k, frame in enumerate(frames, start=1):
        frame.to_csv(out_dir / f"{stem}_table{k}.csv", index=False, encoding="utf-8-sig")

    report = {
        "file_id": doc_id(path),
        "redacted": do_redact,
        "seconds": round(time.time() - started, 1),
        "pages": page_reports,
    }
    (out_dir / f"{stem}.report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Private, local OCR for invoices")
    parser.add_argument("--in", dest="inbox", default="inbox")
    parser.add_argument("--out", dest="outbox", default="outbox")
    parser.add_argument("--lang", default="eng", help="eng, eng+hin, eng+hin+mar ...")
    parser.add_argument("--psm", type=int, default=6, help="Tesseract page layout mode")
    parser.add_argument("--redact", action="store_true", help="mask personal identifiers")
    parser.add_argument("--tables", choices=["gaps", "docling"], default="gaps")
    args = parser.parse_args()

    inbox, outbox = Path(args.inbox), Path(args.outbox)
    files = sorted(p for p in inbox.iterdir() if p.suffix.lower() in IMAGE_TYPES | {".pdf"})
    if not files:
        log.warning("No supported files found in the input folder")
        return
    for path in files:
        try:
            r = process_file(path, outbox, args.lang, args.psm, args.redact, args.tables)
            flagged = sum(p["needs_review"] for p in r["pages"])
            log.info("doc=%s pages=%d need_review=%d seconds=%.1f",
                     r["file_id"], len(r["pages"]), flagged, r["seconds"])
        except Exception as exc:
            # Log the error type only. Error messages can contain document text.
            log.error("doc=%s failed: %s", doc_id(path), type(exc).__name__)


if __name__ == "__main__":
    main()
```

Privacy choices built into this file:

- Logs show a short hash instead of the file name, counts and timings, and never any recognised text.
- Failures log only the *type* of error, because error messages can include document content.
- The report file records confidence per page and a `needs_review` flag, never the text itself.

Run it:

```bash
python -m src.pipeline --in inbox --out outbox --lang eng
python -m src.pipeline --lang eng+hin+mar --redact
```

**Expected output:** one log line per document such as `doc=3fa91c2e pages=1 need_review=0 seconds=6.2`, and these files in `outbox/` for each input: `name.txt`, `name.csv` (when table rows were found) and `name.report.json`.

**Searchable PDFs** are made by OCRmyPDF from Step 5, so loop over your PDFs when you want them:

```bash
for f in inbox/*.pdf; do
  ocrmypdf -l eng --skip-text --deskew "$f" "outbox/$(basename "${f%.pdf}")_searchable.pdf"
done
```

**What to check:** open the `.txt` and `.csv` next to the original photo, then read the `.report.json`. Pages with `needs_review: true` have a low average confidence, so check those by eye first.

**What if it fails?**

- *`Unable to get page count. Is poppler installed?`:* run `brew install poppler`.
- *A document logs `failed: TesseractError` or `TesseractNotFoundError`:* Tesseract or a language is missing. Re-check Step 2.
- *No CSV for a document:* no line had two or more cells. Lower `gap_factor` in `src/tables.py`, try `--psm 4`, or try `--tables docling`.
- *Very slow on a PDF:* each page is rendered at 300 DPI, which is memory-hungry. Process long PDFs in smaller batches.

## Step 10: Redaction of personal identifiers

**Goal:** mask identifiers before text is saved or shared.

Create `src/redact.py`:

```python
import re

PATTERNS = {
    "AADHAAR": re.compile(r"(?<!\d)[2-9]\d{3}\s?\d{4}\s?\d{4}(?!\d)"),
    "PAN": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"),
    "EMAIL": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "PHONE": re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
}

# Business identifiers: often wanted in the output, so these are off unless you ask.
OPTIONAL = {
    "GSTIN": re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
}


def redact(text: str, include_optional: bool = False) -> str:
    """Replace each identifier with a label such as [PAN]. Aadhaar runs before phone numbers."""
    patterns = dict(PATTERNS)
    if include_optional:
        patterns.update(OPTIONAL)
    for label, pattern in patterns.items():
        text = pattern.sub(f"[{label}]", text)
    return text
```

Try it:

```bash
python -c "
from src.redact import redact
print(redact('PAN ABCDE1234F, phone 9876543210, mail a.b@example.com, Aadhaar 2345 6789 0123'))
"
```

**Expected output:** `PAN [PAN], phone [PHONE], mail [EMAIL], Aadhaar [AADHAAR]`

**Be clear about what this can and cannot do:**

- It is a **best-effort filter**, not a guarantee. OCR mistakes (a letter O read as a zero, an extra space) can make an identifier slip past the pattern.
- It catches only fixed formats. **Names, addresses and bank account numbers are not detected,** so do not treat redacted output as anonymous.
- It can over-match. Long invoice or reference numbers can look like phone numbers. Check redacted output before relying on it.
- Redact **before** sharing, indexing or copying text anywhere else, and keep the unredacted originals only in the encrypted vault (Step 13).

## Step 11: Test and measure accuracy

**Goal:** know how good the output is, and notice when a change makes it worse.

### Automatic tests

Create `tests/test_pipeline.py`:

```python
from src import ocr, preprocess, tables
from src.redact import redact
from tests.sample import ROWS, make_invoice


def _run(tmp_path):
    path = tmp_path / "invoice.png"
    make_invoice(path)
    img = preprocess.load_upright(path)
    gray = preprocess.fix_orientation(preprocess.enhance(preprocess.flatten_page(img)))
    words = ocr.ocr_words(gray, "eng")
    return words, ocr.group_lines(words)


def test_text_contains_key_words(tmp_path):
    _, lines = _run(tmp_path)
    text = ocr.lines_to_text(lines)
    assert "INVOICE" in text.upper()
    assert "940.00" in text


def test_table_rows_are_found(tmp_path):
    _, lines = _run(tmp_path)
    rows = tables.rows_from_lines(lines)
    joined = " ".join(" ".join(r) for r in rows)
    for amount in ("450.00", "250.00", "240.00"):
        assert amount in joined
    assert len(rows) >= len(ROWS)


def test_confidence_is_reasonable(tmp_path):
    words, _ = _run(tmp_path)
    assert ocr.confidence_summary(words)["mean_conf"] > 70


def test_redaction_masks_identifiers():
    out = redact("PAN ABCDE1234F, phone 9876543210, mail a.b@example.com, Aadhaar 2345 6789 0123")
    for secret in ("ABCDE1234F", "9876543210", "a.b@example.com", "2345 6789 0123"):
        assert secret not in out
    assert "[PAN]" in out and "[AADHAAR]" in out
```

```bash
python -m pytest -q
```

**Expected output:** `4 passed`. These tests use a clean synthetic image, so they check that the plumbing works. They do **not** measure how well your real phone photos are read.

### Measure on your own (fake) documents

Build a small "golden set" of 5 to 10 fake invoices. For each photo, type the correct text into a file with the same name. For example `golden/inv1.jpg` and `golden/inv1.txt`. Use fake documents only.

Create `tests/accuracy.py`:

```python
import difflib
import re
import sys
from pathlib import Path

from src import ocr, preprocess

NUMBER = re.compile(r"\d[\d,]*\.?\d*")


def ocr_text(path, lang):
    img = preprocess.load_upright(path)
    gray = preprocess.fix_orientation(preprocess.enhance(preprocess.flatten_page(img)))
    return ocr.lines_to_text(ocr.group_lines(ocr.ocr_words(gray, lang)))


folder = Path(sys.argv[1])
lang = sys.argv[2] if len(sys.argv) > 2 else "eng"
images = sorted(folder.glob("*.jp*g")) + sorted(folder.glob("*.png"))
for image in images:
    truth_file = image.with_suffix(".txt")
    if not truth_file.exists():
        continue
    truth = truth_file.read_text(encoding="utf-8")
    got = ocr_text(image, lang)
    similarity = difflib.SequenceMatcher(None, " ".join(truth.split()), " ".join(got.split())).ratio()
    missing = [n for n in NUMBER.findall(truth) if n not in got]
    print(f"similarity={similarity:.2f}  numbers_missing={len(missing)}  {image.name}")
```

```bash
python -m tests.accuracy golden eng
```

**What to look at:**

- **similarity** is a rough measure from 0 to 1 of how close the OCR text is to your typed text.
- **numbers\_missing** counts numbers from the truth that do not appear in the OCR text. For invoices this matters more than the similarity score. The target is zero.

Run it again after every change, and write the results down with the settings used. Changes that help one photo often hurt another.

### What to tune when results are poor

| Symptom | Try |
| --- | --- |
| Text is missing or scrambled | `--psm 4` or `--psm 11`, then re-shoot with better light |
| Words glued together or split | Photograph closer and sharper. Raise `min_width` in `enhance` |
| Columns split wrongly in the CSV | Adjust `gap_factor` (try 1.0 to 2.5) |
| Rows misaligned after an empty cell | Use `--tables docling` |
| Hindi or Marathi is garbled | `--lang eng+hin` or `--lang hin`, and a higher resolution photo |
| Digits swapped (5 and 6, 0 and O) | Better lighting. Cross-check line totals against the invoice total |

A good safety check for invoices is arithmetic: the line amounts should add up to the printed total. If they do not, something was misread, so flag that file for review.

## Step 12: Prove it works offline

**Goal:** do not just believe the pipeline is private. Show it.

There are three layers of proof, from quickest to strongest.

### 1. A test that blocks the network for the Python code

Create `tests/test_offline.py`:

```python
import socket

from src import pipeline
from tests.sample import make_invoice


def test_pipeline_makes_no_network_connections(tmp_path, monkeypatch):
    def blocked(*args, **kwargs):
        raise RuntimeError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    inbox, outbox = tmp_path / "in", tmp_path / "out"
    inbox.mkdir()
    make_invoice(inbox / "invoice.png")
    pipeline.process_file(inbox / "invoice.png", outbox, "eng", 6, False, "gaps")
    assert (outbox / "invoice.txt").exists()
```

```bash
python -m pytest -q
```

**Expected output:** `5 passed` (the four tests from Step 11 plus this one).

This only covers the Python code. Tesseract runs as a separate program, so its network behaviour is not checked here. The next two layers cover that.

### 2. A container with no network at all

Create a `Dockerfile` in the project root:

```dockerfile
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-mar tesseract-ocr-osd \
    poppler-utils libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src

RUN useradd --create-home app
USER app

ENTRYPOINT ["python", "-m", "src.pipeline"]
CMD ["--in", "/data/in", "--out", "/data/out"]
```

Create `.dockerignore`:

```text
.venv
.git
inbox
outbox
golden
__pycache__
.pytest_cache
```

Build it (this step needs internet), then run it with the network switched off:

```bash
docker build -t ocr-local .

docker run --rm --network none --read-only --tmpfs /tmp \
  --cap-drop ALL --security-opt no-new-privileges \
  -v "$(pwd)/inbox:/data/in:ro" \
  -v "$(pwd)/outbox:/data/out" \
  ocr-local --in /data/in --out /data/out --lang eng --redact
```

What each safety option does:

| Option | Effect |
| --- | --- |
| `--network none` | The container has no network interface. Nothing can be sent anywhere |
| `--read-only` and `--tmpfs /tmp` | The container cannot change its own files. Temporary files live in memory and vanish afterwards |
| `--cap-drop ALL` and `no-new-privileges` | Removes extra system powers |
| `:ro` on the inbox mount | The container can read your scans but cannot change or delete them |
| `USER app` in the Dockerfile | It does not run as root |

If the results appear in `outbox/`, the pipeline works with no network. Anything that tried to reach the internet would have failed.

**Notes:**

- Arguments after the image name replace the default `CMD`, so pass `--in` and `--out` again as shown.
- This image uses the simple table method (`--tables gaps`). Docling is not installed in it.
- On Linux, if writing to `outbox` is denied, add `--user $(id -u):$(id -g)` to the `docker run` command.

### 3. The Wi-Fi test

Switch Wi-Fi off, unplug any network cable, and run the pipeline both ways: directly (`python -m src.pipeline`) and in the container. Both should work. If something fails only when offline, it was trying to download something. Typical causes are Docling's first-run model download and a package that checks for updates.

**What if it fails?**

- *`docker: Error response ... read-only file system`:* something tried to write outside `/tmp` and `/data/out`. Check the error to see which path.
- *OpenCV import error in the container:* the `libglib2.0-0` package is missing from the Dockerfile.
- *Orientation detection never works in Docker:* `tesseract-ocr-osd` is missing.

## Step 13: Encrypted storage and retention

**Goal:** make sure scans and outputs are protected when the computer is off, lost or backed up, and that they do not stay longer than needed.

### 1. Turn on FileVault

```bash
fdesetup status
```

It should print `FileVault is On.` If not, enable it in System Settings, under Privacy and Security. Keep the recovery key somewhere safe and separate from the laptop.

### 2. Create an encrypted vault for inputs and outputs

FileVault protects the disk when the computer is off. An encrypted vault also protects your documents while you are logged in, because it is locked whenever you detach it.

```bash
hdiutil create -size 5g -fs APFS -encryption AES-256 -volname OCRVault ~/OCRVault.dmg
hdiutil attach ~/OCRVault.dmg
mkdir -p /Volumes/OCRVault/inbox /Volumes/OCRVault/outbox /Volumes/OCRVault/tmp
```

It asks for a passphrase twice. Choose a strong one, and **do not tick** "Remember password in my keychain", or the vault opens for anyone logged in as you.

Point the pipeline at the vault, including its temporary files:

```bash
export TMPDIR=/Volumes/OCRVault/tmp
python -m src.pipeline --in /Volumes/OCRVault/inbox --out /Volumes/OCRVault/outbox --lang eng --redact
```

When you are finished, lock it:

```bash
hdiutil detach /Volumes/OCRVault
```

### 3. Keep it out of the places that copy things

- **Spotlight:** add the vault to System Settings, Spotlight, Search Privacy, so your scanned text is not indexed.
- **Cloud sync:** keep `OCRVault.dmg` outside iCloud Drive, Dropbox and similar folders.
- **Backups:** decide on purpose whether the vault is backed up. An encrypted image is safe to back up, but old copies live as long as the backup does.
- **Screenshots and debug images:** delete any `debug_clean.png` or similar file you made while testing.

### 4. Retention: delete what you no longer need

Choose a lifetime for outputs, for example 30 days, and enforce it. Preview first, then delete:

```bash
find /Volumes/OCRVault/outbox -type f -mtime +30 -print
find /Volumes/OCRVault/outbox -type f -mtime +30 -delete
```

Do the same for `inbox` once a document is processed and verified. Put a recurring reminder in your calendar, or add the commands to a small script you run weekly.

On a modern Mac with an SSD, deleting a file does not reliably overwrite its data. The protection comes from **encryption**: data in the vault is unreadable without the passphrase, and deleting the whole `.dmg` file destroys it.

## Step 14: Optional: connect it to your RAG pipeline

**Goal:** ask questions about the documents you have scanned, still fully offline.

The pipeline's text output is what the RAG pipeline can index. Keep the sensitive copies in the vault too, because the search index is a copy of your text:

```bash
mkdir -p /Volumes/OCRVault/rag-docs
cp /Volumes/OCRVault/outbox/*.txt /Volumes/OCRVault/rag-docs/

cd ~/works/rag-pipeline
source .venv/bin/activate
DOCS_DIR=/Volumes/OCRVault/rag-docs CHROMA_DIR=/Volumes/OCRVault/chroma_db python -m src.ingest
```

Run the API with the same two settings so it reads the same index. Redact the text first (`--redact`), and remember that only `.txt` files are indexed, not the CSVs.

**Be careful:** everyone who can use the RAG API can read whatever you index. Do not index scanned invoices or IDs that those users should not see.

## Step 15: Troubleshooting, next steps and wrap-up

### Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `TesseractNotFoundError` | Tesseract not installed or not on the PATH | `brew install tesseract`, then reopen the terminal |
| `Failed loading language 'hin'` | Language data missing | `tesseract --list-langs`, reinstall `tesseract-lang` |
| Empty or tiny text output | Image too dark, too small or blurry | View the cleaned image (Step 6), re-shoot, try `--psm 4` or `11` |
| Garbled Hindi or Marathi | Wrong language selected, or low resolution | `--lang eng+hin+mar`, photograph closer in good light |
| Page rotated wrongly | Orientation detection unsure | Photograph the page upright. Check that `tesseract-ocr-osd` / `osd` is installed |
| CSV columns shift or merge | Empty cells or the gap setting | Tune `gap_factor`, or use `--tables docling` |
| Amounts misread | Lighting, glare, or small print | Re-shoot, and verify against the invoice total |
| `Unable to get page count` | Poppler missing | `brew install poppler` |
| Slow or out-of-memory on PDFs | 300 DPI pages are large | Process fewer pages at a time |
| Works online, fails offline | Something tried to download | Run the Wi-Fi test and read the error. Docling needs its models downloaded in advance |
| Docker cannot write to `outbox` | File ownership | Add `--user $(id -u):$(id -g)` on Linux |

### Ideas for next steps

- **Arithmetic check:** parse the amounts and flag any invoice whose line items do not add up to the total.
- **Field extraction:** pull out the invoice number, date, GSTIN and totals with patterns, into a separate summary CSV.
- **A review screen:** a small page (for example with Streamlit) that shows the photo beside the extracted table so a person can correct it.
- **A watch folder:** process new files automatically when they land in `inbox`.
- **Compare engines:** try PaddleOCR or Docling's own OCR on the same golden set and keep a scoreboard, as in the RAG experiments guide.
- **Hindi and Marathi:** build a golden set of fake Devanagari documents and measure them separately from English.

### Commit your project safely

Read the output of `git status` carefully before every commit. It must never list scans, outputs, debug images or `.env`.

```bash
echo "golden/" >> .gitignore
git status
git add src tests requirements.txt pytest.ini Dockerfile .dockerignore .gitignore
git commit -m "Local OCR pipeline for phone-photo invoices"
```

Add a short `README.md` the way you did for the RAG project: what it does, install steps, how to run it, and the privacy rules.

### Final project structure

```text
ocr-local/
├── src/
│   ├── __init__.py
│   ├── preprocess.py
│   ├── ocr.py
│   ├── tables.py
│   ├── redact.py
│   └── pipeline.py
├── tests/
│   ├── __init__.py
│   ├── sample.py
│   ├── test_pipeline.py
│   ├── test_offline.py
│   └── accuracy.py
├── Dockerfile
├── .dockerignore
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

The scans and results live in the encrypted vault, not in this folder.

## Final checklist

- [ ] Tesseract, OCRmyPDF and the language data installed (English, Hindi, Marathi)
- [ ] Only fake documents used for development
- [ ] Photos cleaned with `preprocess.py`, and the result looked at
- [ ] Pipeline produces `.txt`, `.csv` and `.report.json` for each file
- [ ] Low-confidence pages are reviewed by a person, and totals are checked
- [ ] Redaction tested, and its limits understood
- [ ] `python -m pytest -q` passes (5 tests)
- [ ] Works with Wi-Fi off, and in Docker with `--network none`
- [ ] FileVault is on, and inputs and outputs live in an encrypted vault
- [ ] Retention rule decided and scheduled
- [ ] Logs contain no document text
- [ ] `git status` shows no scans, outputs or secrets
