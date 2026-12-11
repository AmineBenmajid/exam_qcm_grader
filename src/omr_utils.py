"""Geometric computer-vision helpers for contour detection and grid splitting."""

import cv2
import numpy as np


def reorder_corners(points: np.ndarray) -> np.ndarray:
    """Order 4 contour corner points as [top-left, top-right, bottom-left, bottom-right].

    In image coordinates (x right, y down), top-left minimizes x+y and bottom-right
    maximizes x+y, while top-right minimizes y-x and bottom-left maximizes y-x.
    """
    reshaped = points.reshape((4, 2))
    ordered = np.zeros((4, 1, 2), dtype=np.int32)

    coord_sum = reshaped.sum(axis=1)
    ordered[0] = reshaped[np.argmin(coord_sum)]
    ordered[3] = reshaped[np.argmax(coord_sum)]

    coord_diff = np.diff(reshaped, axis=1)
    ordered[1] = reshaped[np.argmin(coord_diff)]
    ordered[2] = reshaped[np.argmax(coord_diff)]
    return ordered


def find_rectangular_contours(contours: tuple[np.ndarray, ...], min_area: float = 50.0) -> list[np.ndarray]:
    """Filter contours to 4-vertex polygons above `min_area`, sorted largest-first."""
    rectangles: list[np.ndarray] = []
    for contour in contours:
        if cv2.contourArea(contour) <= min_area:
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4:
            rectangles.append(contour)

    return sorted(rectangles, key=cv2.contourArea, reverse=True)


def get_corner_points(contour: np.ndarray) -> np.ndarray:
    """Approximate a contour to its corner vertices."""
    perimeter = cv2.arcLength(contour, True)
    return cv2.approxPolyDP(contour, 0.02 * perimeter, True)


def split_boxes(image: np.ndarray, rows: int, cols: int) -> list[np.ndarray]:
    """Slice a thresholded grid image evenly into `rows * cols` individual bubble cells."""
    boxes: list[np.ndarray] = []
    for row_slice in np.vsplit(image, rows):
        for cell in np.hsplit(row_slice, cols):
            boxes.append(cell)
    return boxes
