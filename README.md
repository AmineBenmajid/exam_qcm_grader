# Imti7an — Open-Source OMR Exam Grader

An open-source **Optical Mark Recognition (OMR)** tool in pure Python that grades standardized multiple-choice (QCM) exam sheets from images and exports a color-coded Excel gradebook.

---

## Key Capabilities & Constraints

- **Standardized Template:** Designed for the included Imti7an exam sheet template (`examples/templates/exam_sheet_template.pdf`):
  - **20 QCM questions** (`Q1`–`Q20`) with **4 choices each (`A`, `B`, `C`, `D`)**
  - **4-digit Student ID grid** (`0`–`9` per digit column)
- **Single Image or Batch Folder:** Pass a single graded exam image or a directory containing multiple exam images.
- **Excel Validation & Color-Coded Export:**
  - Validates the answer key before grading (3 columns, 21 rows, sequential question numbers `1`–`20`, valid choices `A`–`D`, no empty cells).
  - Transposes the answer key into the top summary rows and appends one row per student with:
    - **Green** cell: correct answer (adds question points to `Note Finale`)
    - **Red** cell: incorrect answer
    - **Blue** cell: unanswered (`_`)
  - Flags ambiguous student ID columns (multiple filled bubbles) with `erreur_` and missing digits with `_`.

---

## Project Architecture

```text
.
├── main.py                  # Interactive & CLI entrypoint
├── src/
│   ├── config.py            # OMR geometry, thresholds, and validation error messages
│   ├── omr_utils.py         # Contour filtering, corner ordering, and grid box splitting
│   ├── omr_processor.py     # Perspective warp, thresholding, and answer/ID decoding
│   ├── excel_handler.py     # Excel answer-key validation and color-coded workbook export
│   ├── grader.py            # End-to-end orchestration for single files or directories
│   └── web_app.py           # Zero-dependency localhost:8000 upload & grading web UI
├── examples/
│   ├── exams/               # Sample real-photo exam images (IMG-20250407-WA0028..32.jpg)
│   ├── answers/             # Sample answer key (answers.xlsx)
│   └── templates/           # Blank exam sheet PDF & Excel answer-key template
├── tests/
│   └── test_grader.py       # Automated unit and integration tests
├── Dockerfile
└── requirements.txt
```

### How the Pipeline Works (Under the Hood)

1. **Contour Detection & Region Selection (`omr_processor.py`, `omr_utils.py`):**
   The input image is resized to `800x1100`, converted to grayscale, blurred (`5x5` Gaussian), and passed through Canny edge detection (`10, 70`). Rectangular 4-vertex contours are extracted and sorted by area:
   - Largest rectangle → **20×4 QCM answer grid**
   - Second-largest rectangle → **10×4 Student ID bubble grid**
2. **Perspective Warp & Thresholding:**
   Each rectangle's 4 corners are ordered (`top-left`, `top-right`, `bottom-left`, `bottom-right`) and warped to a flat frontal view via `cv2.getPerspectiveTransform` / `cv2.warpPerspective`, cropped to remove border labels, and binarized with `THRESH_BINARY_INV` (`170`).
3. **Bubble Counting & Decoding:**
   Each grid is evenly split into cells (`split_boxes`). Non-zero (dark mark) pixels are counted per cell, adjusted for vertical lighting drift (`balance_question_pixels`), and compared against calibrated thresholds (`2200` for questions, `4500` for student IDs).
4. **Scoring & Excel Export (`excel_handler.py`):**
   Validates the 21×3 answer key workbook, transposes it into the header rows of the results workbook, and scores each student row by row.

---

## Quick Start (Local Python)

```bash
pip install -r requirements.txt
```

### Browser Upload UI (`http://localhost:8000` — Default)

```bash
python main.py
```

Open **`http://localhost:8000`** (opens automatically locally):
1. **Graded Exam Image(s):** Click **Choose Files**, navigate to `examples/exams/`, and select one or multiple exam images.
2. **Correct Answers Excel File:** Click **Choose File** and select `examples/answers/answers.xlsx`.
3. Click **Grade Exams** to view the scores table on screen and download the color-coded **`results.xlsx`**.

### Alternative Modes (Desktop Pop-Ups or CLI Flags)

```bash
# Desktop Tkinter file-picker pop-ups (local desktop)
python main.py --gui

# Grade a single exam image via CLI
python main.py --exam examples/exams/IMG-20250407-WA0028.jpg --answers examples/answers/answers.xlsx --output results.xlsx

# Grade all exam images in a folder via CLI
python main.py --exam examples/exams --answers examples/answers/answers.xlsx --output results.xlsx
```

---

## Quick Start (Docker)

### 1. Build the Image

```bash
docker build -t imti7an-grader .
```

### 2. Run the Web UI Container

```bash
docker run --rm -p 8000:8000 imti7an-grader
```

Then open **`http://localhost:8000`** in your browser and select your exam images + `answers.xlsx` (for a quick test, pick the files inside `examples/exams/` and `examples/answers/answers.xlsx` from your repo).

### 3. Optional Headless CLI Mode in Docker

```bash
docker run --rm -v "$(pwd)/my_data:/data" imti7an-grader \
  --exam /data/exams \
  --answers /data/answers.xlsx \
  --output /data/results.xlsx
```

---

## Answer Key Excel Format (`answers.xlsx`)

| Question Number | Correct Answer(s) | Points |
|---|---|---|
| `1` | `A` | `1` |
| `2` | `C` | `1` |
| `3` | `A,D` | `2` |
| ... | ... | ... |
| `20` | `A,D` | `2` |

- Must have **exactly 3 columns** and **21 rows** (1 header + 20 questions numbered `1`–`20`).
- Multiple valid choices for a question are comma-separated (e.g., `A,D`).
- No empty cells are allowed.

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```
