"""Excel answer-key validation and graded results export."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import openpyxl
from openpyxl.styles import PatternFill

from .config import CHOICE_LETTERS, EXCEL_VALIDATION_ERRORS, VALID_ANSWER_CHARS


GREEN_FILL = PatternFill(start_color="00FF00", end_color="00FF00", fill_type="solid")
RED_FILL = PatternFill(start_color="FF0000", end_color="FF0000", fill_type="solid")
BLUE_FILL = PatternFill(start_color="0000FF", end_color="0000FF", fill_type="solid")


@dataclass(frozen=True)
class StudentGradeRecord:
    """Graded summary row written to the output Excel workbook."""

    image_name: str
    student_id: str
    final_score: float


def validate_answer_key(file_path: Path, expected_questions: int = 20) -> tuple[bool, int, str]:
    """Validate the answer-key Excel structure and contents.

    Returns:
        (is_valid, error_code, message) where error_code == 0 means valid.
    """
    try:
        workbook = openpyxl.load_workbook(file_path)
        sheet = workbook.active
    except Exception as exc:
        return False, 6, f"{EXCEL_VALIDATION_ERRORS[6]} ({exc})"

    if sheet.max_column != 3:
        return False, 1, EXCEL_VALIDATION_ERRORS[1]

    expected_rows = expected_questions + 1
    if sheet.max_row != expected_rows:
        return False, 2, EXCEL_VALIDATION_ERRORS[2]

    for row in range(2, expected_rows + 1):
        if sheet.cell(row=row, column=1).value != row - 1:
            return False, 3, EXCEL_VALIDATION_ERRORS[3]

    for row in range(1, expected_rows + 1):
        for col in range(1, 4):
            if sheet.cell(row=row, column=col).value is None:
                return False, 5, EXCEL_VALIDATION_ERRORS[5]

    for row in range(2, expected_rows + 1):
        raw_answer = str(sheet.cell(row=row, column=2).value)
        for token in raw_answer.split(","):
            if token.strip() not in VALID_ANSWER_CHARS:
                return False, 4, EXCEL_VALIDATION_ERRORS[4]

    return True, 0, "Answer key Excel file is valid."


def _normalize_cell(value: object) -> object:
    """Uppercase string values and strip whitespace around comma-separated answer keys."""
    if not isinstance(value, str):
        return value
    if "," in value:
        return ",".join(part.strip().upper() for part in value.split(","))
    return value.strip().upper()


def initialize_results_workbook(answer_key_path: Path, output_path: Path, num_questions: int = 20) -> None:
    """Transpose the vertical answer key into horizontal header rows and create the results workbook."""
    workbook = openpyxl.load_workbook(answer_key_path)
    sheet = workbook.active

    rows = [[_normalize_cell(cell) for cell in row] for row in sheet.iter_rows(values_only=True)]
    transposed_rows = list(zip(*rows))

    result_wb = openpyxl.Workbook()
    result_sheet = result_wb.active

    for row_idx, row in enumerate(transposed_rows, start=1):
        result_sheet.cell(row=row_idx, column=1, value=row[0])
        for col_idx, value in enumerate(row[1:], start=3):
            result_sheet.cell(row=row_idx, column=col_idx, value=value)

    headers = ["Le Numéro D' Étudiant", "Note Finale"] + [f"Q{i}" for i in range(1, num_questions + 1)]
    for col_idx, title in enumerate(headers, start=1):
        result_sheet.cell(row=4, column=col_idx, value=title)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result_wb.save(output_path)


def append_student_result(
    student_answers: np.ndarray,
    student_id: str,
    image_name: str,
    results_excel_path: Path,
    num_questions: int = 20,
) -> StudentGradeRecord:
    """Score one student's extracted answers against the key and append a color-coded row."""
    workbook = openpyxl.load_workbook(results_excel_path)
    sheet = workbook.active

    next_row = sheet.max_row + 1
    sheet.cell(row=next_row, column=1, value=student_id)

    final_score = 0.0

    for q_idx in range(num_questions):
        selected = [CHOICE_LETTERS[i] for i, marked in enumerate(student_answers[q_idx]) if marked == 1]
        col_idx = q_idx + 3

        correct_answer = sheet.cell(row=2, column=col_idx).value
        marks = sheet.cell(row=3, column=col_idx).value
        cell = sheet.cell(row=next_row, column=col_idx)

        if not selected:
            cell.value = "_"
            cell.fill = BLUE_FILL
            continue

        formatted_choice = ",".join(selected)
        cell.value = formatted_choice

        if correct_answer is not None and marks is not None:
            if formatted_choice == str(correct_answer).strip().upper():
                final_score += marks
                cell.fill = GREEN_FILL
            else:
                cell.fill = RED_FILL

    # Preserve integer formatting when scores are whole numbers
    clean_score: int | float = int(final_score) if float(final_score).is_integer() else final_score
    sheet.cell(row=next_row, column=2, value=clean_score)
    workbook.save(results_excel_path)

    return StudentGradeRecord(image_name=image_name, student_id=student_id, final_score=clean_score)
