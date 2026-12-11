"""Web UI, desktop file-picker, and CLI entrypoint for the Imti7an OMR Exam Grader."""

import argparse
import sys
from pathlib import Path

from src.grader import GradingSummary, grade_exams
from src.web_app import run_web_server


def _clean_path_input(raw_path: str) -> Path:
    """Strip surrounding quotes and whitespace from user-provided file paths."""
    cleaned = raw_path.strip().strip('"').strip("'")
    return Path(cleaned).expanduser()


def _format_summary(summary: GradingSummary) -> str:
    """Build a human-readable summary of graded students and the saved Excel path."""
    lines = [f"Processed {len(summary.records)} exam sheet(s):"]
    for record in summary.records:
        lines.append(f"  - {record.image_name} | Student ID: {record.student_id} | Score: {record.final_score}")
    lines.append(f"\nGraded results saved to:\n{summary.output_excel_path}")
    return "\n".join(lines)


def _select_files_with_gui(explicit_output: str | None) -> tuple[list[Path], Path, Path] | None:
    """Open native OS file-picker pop-ups for exam images and the Excel answer key."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    try:
        selected_images = filedialog.askopenfilenames(
            parent=root,
            title="Step 1: Select Graded Exam Image(s)",
            filetypes=[
                ("Exam Images", "*.png *.jpg *.jpeg *.bmp *.tiff"),
                ("All files", "*.*"),
            ],
        )
        if not selected_images:
            return None

        selected_excel = filedialog.askopenfilename(
            parent=root,
            title="Step 2: Select Correct Answers Excel File (.xlsx)",
            filetypes=[
                ("Excel files", "*.xlsx"),
                ("All files", "*.*"),
            ],
        )
        if not selected_excel:
            return None
    finally:
        root.destroy()

    exam_paths = [Path(p) for p in selected_images]
    answers_path = Path(selected_excel)
    output_path = _clean_path_input(explicit_output) if explicit_output else exam_paths[0].parent / "results.xlsx"
    return exam_paths, answers_path, output_path


def _show_gui_message(title: str, message: str, is_error: bool = False) -> None:
    """Display a native completion or error pop-up when running in desktop GUI mode."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if is_error:
            messagebox.showerror(title, message, parent=root)
        else:
            messagebox.showinfo(title, message, parent=root)
    finally:
        root.destroy()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options for Web UI (default), desktop Tkinter GUI, or CLI grading."""
    parser = argparse.ArgumentParser(
        description="Grade QCM exam sheet image(s) against an Excel answer key using OpenCV OMR."
    )
    parser.add_argument(
        "-e",
        "--exam",
        type=str,
        help="CLI mode: path to a graded exam image file OR a directory containing exam images.",
    )
    parser.add_argument(
        "-a",
        "--answers",
        type=str,
        help="CLI mode: path to the Excel (.xlsx) file containing the correct answers.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Output path for the graded Excel workbook (default: results.xlsx).",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch native desktop Tkinter file-picker pop-ups instead of the web UI.",
    )
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Web UI bind host (default: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8000, help="Web UI port (default: 8000).")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser when starting web UI.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Launch the localhost:8000 web UI by default, or run desktop GUI / CLI grading."""
    args = parse_args(argv)

    if args.exam and args.answers:
        exam_input: Path | list[Path] = _clean_path_input(args.exam)
        answers_path = _clean_path_input(args.answers)
        output_path = _clean_path_input(args.output or "results.xlsx")
        used_gui = False
    elif args.gui:
        selection = _select_files_with_gui(args.output)
        if selection is None:
            print("Selection cancelled by user.")
            return 0
        exam_input, answers_path, output_path = selection
        used_gui = True
    else:
        run_web_server(host=args.host, port=args.port, open_browser=not args.no_browser)
        return 0

    try:
        summary = grade_exams(exam_input, answers_path, output_path)
    except (FileNotFoundError, ValueError) as exc:
        error_text = f"Error: {exc}"
        print(f"\n{error_text}", file=sys.stderr)
        if used_gui:
            _show_gui_message("Imti7an OMR — Error", str(exc), is_error=True)
        return 1
    except Exception as exc:  # pragma: no cover - defensive catch for unexpected OpenCV/IO issues
        error_text = f"Unexpected error while grading exams: {exc}"
        print(f"\n{error_text}", file=sys.stderr)
        if used_gui:
            _show_gui_message("Imti7an OMR — Error", error_text, is_error=True)
        return 1

    summary_text = _format_summary(summary)
    print(f"\n{summary_text}")
    if used_gui:
        _show_gui_message("Imti7an OMR — Grading Complete", summary_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
