"""High-level orchestration connecting OMR parsing and Excel grading export."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .config import OMRConfig, SUPPORTED_IMAGE_EXTENSIONS
from .excel_handler import (
    StudentGradeRecord,
    append_student_result,
    initialize_results_workbook,
    validate_answer_key,
)
from .omr_processor import parse_exam_image


@dataclass(frozen=True)
class GradingSummary:
    """Result summary for a grading run."""

    output_excel_path: Path
    records: list[StudentGradeRecord]


def _validate_image_file(image_path: Path) -> Path:
    """Verify that a single path exists and has a supported image extension."""
    if not image_path.exists() or not image_path.is_file():
        raise FileNotFoundError(f"Exam image file does not exist: '{image_path}'")
    if image_path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported image format '{image_path.suffix}' for '{image_path.name}'. "
            f"Supported formats: {', '.join(SUPPORTED_IMAGE_EXTENSIONS)}"
        )
    return image_path


def collect_exam_images(exam_input: Path | Sequence[Path]) -> list[Path]:
    """Resolve a single image, a sequence of images, or a directory into sorted image paths."""
    if not isinstance(exam_input, Path):
        if not exam_input:
            raise ValueError("No exam image files were provided.")
        return sorted((_validate_image_file(Path(path)) for path in exam_input), key=lambda p: p.name)

    if not exam_input.exists():
        raise FileNotFoundError(f"Exam path does not exist: '{exam_input}'")

    if exam_input.is_file():
        return [_validate_image_file(exam_input)]

    images = sorted(
        path
        for path in exam_input.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    )
    if not images:
        raise FileNotFoundError(f"No supported exam images found inside directory '{exam_input}'.")
    return images


def grade_exams(
    exam_input: Path | Sequence[Path],
    answers_excel_path: Path,
    output_excel_path: Path,
    config: OMRConfig | None = None,
) -> GradingSummary:
    """Validate inputs, extract OMR answers for every exam sheet, and export graded results."""
    cfg = config or OMRConfig()

    if not answers_excel_path.exists() or not answers_excel_path.is_file():
        raise FileNotFoundError(f"Answer key Excel file not found: '{answers_excel_path}'")

    is_valid, error_code, message = validate_answer_key(answers_excel_path, expected_questions=cfg.questions)
    if not is_valid:
        raise ValueError(f"Invalid answer key (error {error_code}): {message}")

    exam_images = collect_exam_images(exam_input)
    initialize_results_workbook(answers_excel_path, output_excel_path, num_questions=cfg.questions)

    records: list[StudentGradeRecord] = []
    for image_path in exam_images:
        parsed = parse_exam_image(image_path, cfg)
        record = append_student_result(
            student_answers=parsed.answers,
            student_id=parsed.student_id,
            image_name=image_path.name,
            results_excel_path=output_excel_path,
            num_questions=cfg.questions,
        )
        records.append(record)

    return GradingSummary(output_excel_path=output_excel_path, records=records)
