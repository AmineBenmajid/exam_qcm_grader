"""Imti7an OMR Exam Grader package."""

from .config import OMRConfig
from .grader import GradingSummary, grade_exams

__all__ = ["OMRConfig", "GradingSummary", "grade_exams"]
