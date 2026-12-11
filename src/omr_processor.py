"""OMR vision pipeline for extracting QCM answers and student IDs from exam sheets."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import OMRConfig
from .omr_utils import (
    find_rectangular_contours,
    get_corner_points,
    reorder_corners,
    split_boxes,
)


@dataclass(frozen=True)
class ParsedExamSheet:
    """Extracted OMR data for a single graded exam image."""

    image_path: Path
    student_id: str
    answers: np.ndarray


def load_and_detect_contours(image_path: Path, config: OMRConfig) -> tuple[np.ndarray, list[np.ndarray]]:
    """Read an exam sheet image, normalize its size, and detect rectangular block contours."""
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(f"Unable to read exam image at '{image_path}'.")

    resized = cv2.resize(image, (config.image_width, config.image_height))
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 1)
    edges = cv2.Canny(blurred, 10, 70)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    rect_contours = find_rectangular_contours(contours)

    if len(rect_contours) < 2:
        raise ValueError(
            f"Expected at least 2 rectangular regions (questions and student ID) in '{image_path.name}', "
            f"found {len(rect_contours)}."
        )

    return resized, rect_contours


def _extract_region_pixel_counts(
    image: np.ndarray,
    contour: np.ndarray,
    crop_bounds: tuple[int, int, int, int],
    binary_threshold: int,
    rows: int,
    cols: int,
    config: OMRConfig,
) -> np.ndarray:
    """Warp a rectangular contour to flat view, crop margins, threshold, and count dark pixels per cell."""
    corner_points = get_corner_points(contour)
    if corner_points.size == 0:
        raise ValueError("Failed to extract corner points from exam region contour.")

    ordered = reorder_corners(corner_points)
    src_pts = np.float32(ordered)
    dst_pts = np.float32(
        [[0, 0], [config.image_width, 0], [0, config.image_height], [config.image_width, config.image_height]]
    )
    transform = cv2.getPerspectiveTransform(src_pts, dst_pts)
    warped = cv2.warpPerspective(image, transform, (config.image_width, config.image_height))

    top, bottom, left, right = crop_bounds
    cropped = warped[top:bottom, left:right]
    normalized = cv2.resize(cropped, (config.image_width, config.image_height))

    gray = cv2.cvtColor(normalized, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, binary_threshold, 255, cv2.THRESH_BINARY_INV)

    boxes = split_boxes(thresh, rows, cols)
    pixel_counts = np.zeros((rows, cols), dtype=int)
    for idx, cell in enumerate(boxes):
        row_idx, col_idx = divmod(idx, cols)
        pixel_counts[row_idx, col_idx] = cv2.countNonZero(cell)

    return pixel_counts


def balance_question_pixels(pixel_counts: np.ndarray, config: OMRConfig) -> np.ndarray:
    """Reduce pixel counts progressively down the sheet to compensate for uneven photo lighting."""
    balanced = np.array(pixel_counts, dtype=int)
    start = config.row_brightness_start_index
    if balanced.shape[0] <= start:
        return balanced

    offsets = config.row_brightness_decay * np.arange(1, balanced.shape[0] - start + 1)[:, None]
    balanced[start:] = np.clip(balanced[start:] - offsets, 0, None)
    return balanced


def decode_student_answers(pixel_counts: np.ndarray, config: OMRConfig) -> np.ndarray:
    """Convert raw cell pixel counts into a binary (questions x choices) selection matrix."""
    return (pixel_counts > config.threshold_questions).astype(int)


def decode_student_id(pixel_counts: np.ndarray, config: OMRConfig) -> str:
    """Convert raw ID grid pixel counts into a 4-digit student ID string.

    Flags ambiguous columns (multiple filled bubbles) with an `erreur_` prefix
    and missing digits with `_`.
    """
    id_matrix = (pixel_counts > config.threshold_student_id).astype(int)
    digits: list[str] = []
    has_ambiguity = False

    for digit_col in range(config.id_digits):
        selected = np.where(id_matrix[:, digit_col] == 1)[0]
        if len(selected) == 1:
            digits.append(str(selected[0]))
        elif len(selected) > 1:
            digits.append("".join(map(str, selected)))
            has_ambiguity = True
        else:
            digits.append("_")

    raw_id = "".join(digits)
    return f"erreur_{raw_id}" if has_ambiguity else raw_id


def parse_exam_image(image_path: Path, config: OMRConfig) -> ParsedExamSheet:
    """Run the complete OMR extraction pipeline on one exam sheet image."""
    image, rect_contours = load_and_detect_contours(image_path, config)

    # Largest rectangle is the QCM answer grid; second largest is the student ID grid.
    raw_question_pixels = _extract_region_pixel_counts(
        image=image,
        contour=rect_contours[0],
        crop_bounds=config.questions_crop,
        binary_threshold=config.questions_binary_threshold,
        rows=config.questions,
        cols=config.choices,
        config=config,
    )
    question_pixels = balance_question_pixels(raw_question_pixels, config)

    id_pixels = _extract_region_pixel_counts(
        image=image,
        contour=rect_contours[1],
        crop_bounds=config.student_id_crop,
        binary_threshold=config.student_id_binary_threshold,
        rows=config.id_options,
        cols=config.id_digits,
        config=config,
    )

    answers = decode_student_answers(question_pixels, config)
    student_id = decode_student_id(id_pixels, config)
    return ParsedExamSheet(image_path=image_path, student_id=student_id, answers=answers)
