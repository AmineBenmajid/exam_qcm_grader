"""Lightweight zero-dependency web UI server on http://localhost:8000."""

import json
import re
import tempfile
import threading
import uuid
import webbrowser
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .grader import grade_exams

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
JOB_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Imti7an — OMR Exam Grader</title>
  <style>
    :root {
      --bg: #f4f6f9;
      --card: #ffffff;
      --text: #1e293b;
      --muted: #64748b;
      --border: #cbd5e1;
      --primary: #2563eb;
      --primary-hover: #1d4ed8;
      --success: #16a34a;
      --success-bg: #f0fdf4;
      --error: #dc2626;
      --error-bg: #fef2f2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 2rem 1rem;
    }
    .container {
      max-width: 720px;
      margin: 0 auto;
      background: var(--card);
      border-radius: 12px;
      box-shadow: 0 4px 20px rgba(15, 23, 42, 0.08);
      padding: 2rem;
    }
    h1 { margin: 0 0 0.4rem; font-size: 1.65rem; }
    .subtitle { margin: 0 0 1.5rem; color: var(--muted); font-size: 0.95rem; line-height: 1.5; }
    .field {
      border: 1.5px dashed var(--border);
      border-radius: 10px;
      padding: 1.15rem;
      margin-bottom: 1.1rem;
      background: #f8fafc;
    }
    .field label {
      display: block;
      font-weight: 600;
      margin-bottom: 0.45rem;
    }
    .hint {
      font-size: 0.85rem;
      color: var(--muted);
      margin-bottom: 0.65rem;
    }
    input[type="file"] { width: 100%; font-size: 0.95rem; }
    .file-list {
      margin-top: 0.5rem;
      font-size: 0.85rem;
      color: var(--muted);
    }
    button[type="submit"] {
      width: 100%;
      padding: 0.85rem 1.2rem;
      font-size: 1rem;
      font-weight: 600;
      color: #fff;
      background: var(--primary);
      border: none;
      border-radius: 8px;
      cursor: pointer;
    }
    button[type="submit"]:hover { background: var(--primary-hover); }
    button[type="submit"]:disabled { opacity: 0.65; cursor: wait; }
    .alert {
      display: none;
      margin-top: 1.25rem;
      padding: 0.95rem 1rem;
      border-radius: 8px;
      font-size: 0.95rem;
    }
    .alert.error {
      display: block;
      background: var(--error-bg);
      color: var(--error);
      border: 1px solid #fecaca;
    }
    .results {
      display: none;
      margin-top: 1.5rem;
      padding-top: 1.25rem;
      border-top: 1px solid #e2e8f0;
    }
    .results.visible { display: block; }
    .results-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-bottom: 1rem;
    }
    .download-btn {
      display: inline-block;
      text-decoration: none;
      background: var(--success);
      color: #fff;
      font-weight: 600;
      padding: 0.65rem 1.1rem;
      border-radius: 8px;
      font-size: 0.95rem;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.95rem;
    }
    th, td {
      text-align: left;
      padding: 0.65rem 0.75rem;
      border-bottom: 1px solid #e2e8f0;
    }
    th { background: #f8fafc; font-weight: 600; }
  </style>
</head>
<body>
  <div class="container">
    <h1>Imti7an — OMR Exam Grader</h1>
    <p class="subtitle">
      Upload graded QCM exam sheet image(s) (20 questions A–D, 4-digit Student ID) and the
      21&times;3 Excel answer key to generate a color-coded <code>results.xlsx</code> gradebook.
    </p>

    <form id="grade-form">
      <div class="field">
        <label for="exams">1. Graded Exam Image(s)</label>
        <div class="hint">Select one or multiple exam images (.jpg, .jpeg, .png, .bmp, .tiff).</div>
        <input id="exams" name="exams" type="file" multiple accept=".png,.jpg,.jpeg,.bmp,.tiff" required />
        <div id="exams-info" class="file-list"></div>
      </div>

      <div class="field">
        <label for="answers">2. Correct Answers Excel File</label>
        <div class="hint">Select the answer key workbook (.xlsx, 3 columns &times; 21 rows).</div>
        <input id="answers" name="answers" type="file" accept=".xlsx" required />
      </div>

      <button id="submit-btn" type="submit">Grade Exams</button>
    </form>

    <div id="error-box" class="alert"></div>

    <div id="results-box" class="results">
      <div class="results-header">
        <h2 style="margin:0;font-size:1.2rem;">Grading Results</h2>
        <a id="download-link" class="download-btn" href="#">Download results.xlsx</a>
      </div>
      <table>
        <thead>
          <tr>
            <th>Exam File</th>
            <th>Student ID</th>
            <th>Final Score</th>
          </tr>
        </thead>
        <tbody id="results-body"></tbody>
      </table>
    </div>
  </div>

  <script>
    const examsInput = document.getElementById("exams");
    const examsInfo = document.getElementById("exams-info");
    const form = document.getElementById("grade-form");
    const submitBtn = document.getElementById("submit-btn");
    const errorBox = document.getElementById("error-box");
    const resultsBox = document.getElementById("results-box");
    const resultsBody = document.getElementById("results-body");
    const downloadLink = document.getElementById("download-link");

    examsInput.addEventListener("change", () => {
      const files = Array.from(examsInput.files);
      examsInfo.textContent = files.length
        ? `${files.length} file(s) selected: ${files.map(f => f.name).join(", ")}`
        : "";
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorBox.className = "alert";
      errorBox.textContent = "";
      resultsBox.classList.remove("visible");
      submitBtn.disabled = true;
      submitBtn.textContent = "Grading...";

      try {
        const response = await fetch("/grade", {
          method: "POST",
          body: new FormData(form),
        });
        const data = await response.json();
        if (!response.ok) {
          throw new Error(data.error || "Grading failed.");
        }

        resultsBody.innerHTML = "";
        for (const row of data.records) {
          const tr = document.createElement("tr");
          const tdFile = document.createElement("td");
          const tdId = document.createElement("td");
          const tdScore = document.createElement("td");
          tdFile.textContent = row.image_name;
          tdId.textContent = row.student_id;
          tdScore.textContent = row.final_score;
          tr.append(tdFile, tdId, tdScore);
          resultsBody.appendChild(tr);
        }
        downloadLink.href = data.download_url;
        resultsBox.classList.add("visible");
      } catch (err) {
        errorBox.textContent = err.message;
        errorBox.className = "alert error";
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Grade Exams";
      }
    });
  </script>
</body>
</html>
"""


def parse_multipart_form(
    content_type: str,
    body: bytes,
) -> tuple[list[tuple[str, bytes]], tuple[str, bytes] | None]:
    """Parse uploaded `exams` images and `answers` workbook from multipart/form-data bytes."""
    if "multipart/form-data" not in content_type.lower():
        raise ValueError("Request must use multipart/form-data.")

    raw_mime = (
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
    )
    message = BytesParser(policy=email_default_policy).parsebytes(raw_mime)
    if not message.is_multipart():
        raise ValueError("Invalid multipart form payload.")

    exam_files: list[tuple[str, bytes]] = []
    answer_file: tuple[str, bytes] | None = None

    for part in message.get_payload():
        field_name = part.get_param("name", header="content-disposition")
        raw_filename = part.get_filename()
        if not raw_filename:
            continue

        safe_name = Path(raw_filename).name
        payload = part.get_payload(decode=True) or b""
        if not payload:
            continue

        if field_name == "exams":
            exam_files.append((safe_name, payload))
        elif field_name == "answers":
            answer_file = (safe_name, payload)

    return exam_files, answer_file


class WebGraderServer(ThreadingHTTPServer):
    """HTTP server holding isolated temporary storage for graded output workbooks."""

    def __init__(self, server_address: tuple[str, int], RequestHandlerClass: type[BaseHTTPRequestHandler]):
        self.results_root = Path(tempfile.mkdtemp(prefix="imti7an_web_"))
        self.jobs_lock = threading.Lock()
        self.jobs: dict[str, Path] = {}
        super().__init__(server_address, RequestHandlerClass)


class GraderRequestHandler(BaseHTTPRequestHandler):
    """Serve the upload UI, process grading requests, and stream results.xlsx downloads."""

    server: WebGraderServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            encoded = HTML_PAGE.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
            return

        if self.path.startswith("/download/"):
            job_id = self.path.removeprefix("/download/").strip()
            if not JOB_ID_PATTERN.match(job_id):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid download token."})
                return

            with self.server.jobs_lock:
                result_path = self.server.jobs.get(job_id)

            if result_path is None or not result_path.exists():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Result file not found."})
                return

            data = result_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header(
                "Content-Type",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            self.send_header("Content-Disposition", 'attachment; filename="results.xlsx"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/grade":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > MAX_UPLOAD_BYTES:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Upload must be non-empty and under 50 MB."},
            )
            return

        body = self.rfile.read(content_length)
        content_type = self.headers.get("Content-Type", "")

        try:
            exam_files, answer_file = parse_multipart_form(content_type, body)
            if not exam_files:
                raise ValueError("Please upload at least one graded exam image.")
            if answer_file is None:
                raise ValueError("Please upload the correct answers Excel (.xlsx) file.")

            job_id = uuid.uuid4().hex
            output_path = self.server.results_root / f"{job_id}_results.xlsx"

            with tempfile.TemporaryDirectory(prefix="imti7an_upload_") as tmp_dir:
                tmp_path = Path(tmp_dir)
                exams_dir = tmp_path / "exams"
                exams_dir.mkdir()

                saved_exams: list[Path] = []
                for filename, data in exam_files:
                    target = exams_dir / filename
                    target.write_bytes(data)
                    saved_exams.append(target)

                answers_path = tmp_path / answer_file[0]
                answers_path.write_bytes(answer_file[1])

                summary = grade_exams(saved_exams, answers_path, output_path)

            with self.server.jobs_lock:
                self.server.jobs[job_id] = output_path

            self._send_json(
                HTTPStatus.OK,
                {
                    "records": [
                        {
                            "image_name": r.image_name,
                            "student_id": r.student_id,
                            "final_score": r.final_score,
                        }
                        for r in summary.records
                    ],
                    "download_url": f"/download/{job_id}",
                },
            )
        except (FileNotFoundError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive fallback for unexpected failures
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"Unexpected error: {exc}"})


def run_web_server(host: str = "0.0.0.0", port: int = 8000, open_browser: bool = True) -> None:
    """Start the local web UI server and block until interrupted."""
    server = WebGraderServer((host, port), GraderRequestHandler)
    display_host = "localhost" if host == "0.0.0.0" else host
    url = f"http://{display_host}:{port}"
    print(f"Imti7an OMR Web UI running at {url}")
    print("Press Ctrl+C to stop the server.")

    if open_browser and not Path("/.dockerenv").exists():
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()
