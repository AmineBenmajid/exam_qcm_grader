"""Automated tests for the Imti7an OMR Exam Grader."""

import io
import json
import tempfile
import threading
import unittest
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import openpyxl

from main import main
from src.excel_handler import validate_answer_key
from src.grader import grade_exams
from src.web_app import GraderRequestHandler, WebGraderServer

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES_EXAMS_DIR = PROJECT_ROOT / "examples" / "exams"
EXAMPLES_ANSWERS = PROJECT_ROOT / "examples" / "answers" / "answers.xlsx"


def _build_multipart_body(
    exam_paths: list[Path],
    answers_path: Path,
    boundary: str = "----Imti7anTestBoundary",
) -> tuple[bytes, str]:
    """Encode exam images and answer-key workbook as multipart/form-data."""
    parts: list[bytes] = []
    b = boundary.encode("ascii")

    for img_path in exam_paths:
        parts.append(
            b"--" + b + b"\r\n"
            + f'Content-Disposition: form-data; name="exams"; filename="{img_path.name}"\r\n'.encode("utf-8")
            + b"Content-Type: image/jpeg\r\n\r\n"
            + img_path.read_bytes()
            + b"\r\n"
        )

    parts.append(
        b"--" + b + b"\r\n"
        + f'Content-Disposition: form-data; name="answers"; filename="{answers_path.name}"\r\n'.encode("utf-8")
        + b"Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n"
        + answers_path.read_bytes()
        + b"\r\n"
    )
    parts.append(b"--" + b + b"--\r\n")
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class TestExcelValidation(unittest.TestCase):
    def test_valid_example_answer_key(self) -> None:
        is_valid, code, _ = validate_answer_key(EXAMPLES_ANSWERS)
        self.assertTrue(is_valid)
        self.assertEqual(code, 0)

    def test_invalid_column_count_returns_error_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_xlsx = Path(tmp) / "bad_cols.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["Q", "Ans"])
            wb.save(bad_xlsx)

            is_valid, code, _ = validate_answer_key(bad_xlsx)
            self.assertFalse(is_valid)
            self.assertEqual(code, 1)

    def test_invalid_answer_letter_returns_error_4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_xlsx = Path(tmp) / "bad_ans.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["Question", "Answer", "Points"])
            for i in range(1, 21):
                ws.append([i, "Z" if i == 1 else "A", 1])
            wb.save(bad_xlsx)

            is_valid, code, _ = validate_answer_key(bad_xlsx)
            self.assertFalse(is_valid)
            self.assertEqual(code, 4)


class TestOMRGrading(unittest.TestCase):
    def test_grade_single_photo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_xlsx = Path(tmp) / "single_result.xlsx"
            summary = grade_exams(EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0028.jpg", EXAMPLES_ANSWERS, output_xlsx)

            self.assertEqual(len(summary.records), 1)
            self.assertEqual(summary.records[0].student_id, "0002")
            self.assertEqual(summary.records[0].final_score, 8)
            self.assertTrue(output_xlsx.exists())

            wb = openpyxl.load_workbook(output_xlsx)
            ws = wb.active
            self.assertEqual(ws.max_row, 5)
            self.assertEqual(ws.max_column, 22)
            self.assertEqual(ws.cell(row=5, column=1).value, "0002")
            self.assertEqual(ws.cell(row=5, column=2).value, 8)
            # Q1 is B,C (incorrect -> red), Q6 is A (correct -> green), Q18 is '_' (empty -> blue)
            self.assertEqual(ws.cell(row=5, column=3).fill.start_color.rgb, "00FF0000")
            self.assertEqual(ws.cell(row=5, column=8).fill.start_color.rgb, "0000FF00")
            self.assertEqual(ws.cell(row=5, column=20).fill.start_color.rgb, "000000FF")

    def test_grade_multiple_selected_photos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_xlsx = Path(tmp) / "multi_select_results.xlsx"
            selected = [
                EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0030.jpg",
                EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0028.jpg",
            ]
            summary = grade_exams(selected, EXAMPLES_ANSWERS, output_xlsx)

            actual = [(r.image_name, r.student_id, r.final_score) for r in summary.records]
            self.assertEqual(
                actual,
                [
                    ("IMG-20250407-WA0028.jpg", "0002", 8),
                    ("IMG-20250407-WA0030.jpg", "0033", 20),
                ],
            )

    def test_grade_directory_matches_reference_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_xlsx = Path(tmp) / "batch_results.xlsx"
            summary = grade_exams(EXAMPLES_EXAMS_DIR, EXAMPLES_ANSWERS, output_xlsx)

            expected = [
                ("IMG-20250407-WA0028.jpg", "0002", 8),
                ("IMG-20250407-WA0029.jpg", "0001", 6),
                ("IMG-20250407-WA0030.jpg", "0033", 20),
                ("IMG-20250407-WA0031.jpg", "0025", 9),
                ("IMG-20250407-WA0032.jpg", "0013", 9),
            ]
            actual = [(r.image_name, r.student_id, r.final_score) for r in summary.records]
            self.assertEqual(actual, expected)

    def test_gui_file_picker_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_xlsx = Path(tmp) / "gui_results.xlsx"
            selected_files = (
                str(EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0029.jpg"),
                str(EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0030.jpg"),
            )

            buf = io.StringIO()
            with (
                patch("tkinter.filedialog.askopenfilenames", return_value=selected_files),
                patch("tkinter.filedialog.askopenfilename", return_value=str(EXAMPLES_ANSWERS)),
                patch("tkinter.messagebox.showinfo") as mock_info,
                redirect_stdout(buf),
            ):
                exit_code = main(["--gui", "--output", str(output_xlsx)])

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_xlsx.exists())
            mock_info.assert_called_once()
            self.assertIn("Student ID: 0001 | Score: 6", buf.getvalue())
            self.assertIn("Student ID: 0033 | Score: 20", buf.getvalue())

    def test_cli_flags_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_xlsx = Path(tmp) / "cli_results.xlsx"
            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_code = main(
                    [
                        "--exam",
                        str(EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0030.jpg"),
                        "--answers",
                        str(EXAMPLES_ANSWERS),
                        "--output",
                        str(output_xlsx),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_xlsx.exists())
            self.assertIn("Student ID: 0033 | Score: 20", buf.getvalue())


class TestWebUI(unittest.TestCase):
    def test_web_ui_upload_grade_and_download(self) -> None:
        server = WebGraderServer(("127.0.0.1", 0), GraderRequestHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("Imti7an — OMR Exam Grader", html)

            payload, content_type = _build_multipart_body(
                [
                    EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0028.jpg",
                    EXAMPLES_EXAMS_DIR / "IMG-20250407-WA0030.jpg",
                ],
                EXAMPLES_ANSWERS,
            )
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/grade",
                data=payload,
                headers={"Content-Type": content_type},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                result = json.loads(resp.read().decode("utf-8"))

            self.assertEqual(
                result["records"],
                [
                    {"image_name": "IMG-20250407-WA0028.jpg", "student_id": "0002", "final_score": 8},
                    {"image_name": "IMG-20250407-WA0030.jpg", "student_id": "0033", "final_score": 20},
                ],
            )

            with urllib.request.urlopen(f"http://127.0.0.1:{port}{result['download_url']}") as dl_resp:
                self.assertEqual(dl_resp.status, 200)
                xlsx_bytes = dl_resp.read()

            with tempfile.TemporaryDirectory() as tmp:
                saved = Path(tmp) / "downloaded_results.xlsx"
                saved.write_bytes(xlsx_bytes)
                wb = openpyxl.load_workbook(saved)
                ws = wb.active
                self.assertEqual(ws.cell(row=5, column=1).value, "0002")
                self.assertEqual(ws.cell(row=5, column=2).value, 8)
                self.assertEqual(ws.cell(row=6, column=1).value, "0033")
                self.assertEqual(ws.cell(row=6, column=2).value, 20)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
