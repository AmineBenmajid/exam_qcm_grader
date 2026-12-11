"""Configuration constants and validation mappings for the OMR exam grader."""

from dataclasses import dataclass


CHOICE_LETTERS: tuple[str, ...] = ("A", "B", "C", "D")
VALID_ANSWER_CHARS: set[str] = {"A", "B", "C", "D", "a", "b", "c", "d"}
SUPPORTED_IMAGE_EXTENSIONS: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".bmp", ".tiff")

EXCEL_VALIDATION_ERRORS: dict[int, str] = {
    1: "Excel file must contain exactly 3 columns (Question, Correct Answer, Points).",
    2: "Excel file must contain exactly 21 rows (1 header row + 20 question rows).",
    3: "Question numbers in column 1 must be ordered sequentially from 1 to 20.",
    4: "Correct answers in column 2 must only contain A, B, C, or D (comma-separated for multiple).",
    5: "Excel file contains empty cells within the 21x3 answer key table.",
    6: "Failed to read the Excel file; ensure it exists and is a valid .xlsx workbook.",
}


@dataclass(frozen=True)
class OMRConfig:
    """Standard exam template geometry and calibrated OMR thresholds."""

    image_width: int = 800
    image_height: int = 1100
    questions: int = 20
    choices: int = 4
    id_digits: int = 4
    id_options: int = 10

    # Per-region binary grayscale cutoffs and filled-bubble pixel count thresholds
    questions_binary_threshold: int = 90
    student_id_binary_threshold: int = 65
    threshold_questions: int = 2200
    threshold_student_id: int = 4500

    # Crop margins (top, bottom, left, right) applied after perspective warp to remove borders/labels
    questions_crop: tuple[int, int, int, int] = (70, -30, 230, -100)
    student_id_crop: tuple[int, int, int, int] = (200, -50, 260, -160)

    # Progressive vertical lighting compensation from question 10 (index 9) onward
    row_brightness_start_index: int = 9
    row_brightness_decay: int = 80
