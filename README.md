# Imti7an OMR Exam Grader

An Optical Mark Recognition (OMR) web app for grading multiple-choice exam sheets. Choose either Python or Docker to start the app; in both cases, select your exam images and Excel answer key in your browser.

## Option 1: Run with Python

From the project folder, create and activate a virtual environment, then install the packages listed in `requirements.txt`:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the web app:

```powershell
python main.py
```

Open [http://localhost:8000](http://localhost:8000) if it does not open automatically.

## Option 2: Run with Docker

Build the Docker image from the project folder:

```powershell
docker build -t imti7an-grader .
```

Start the web app:

```powershell
docker run --rm -p 8000:8000 imti7an-grader
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

## Grade Exams in the Web App

1. Select one or more exam sheet images from `examples/exams/`.
2. Select the answer key at `examples/answers/answers.xlsx`.
3. Click **Grade Exams**, then download the generated `results.xlsx`.

The answer key must contain exactly 3 columns and 21 rows: a header row followed by questions `1`–`20`. Multiple correct answers can be comma-separated, such as `A,D`.

## Video Explanation

Watch this video for an explanation of how to use the application. The explanation is in Arabic:
[Watch the video on YouTube](https://www.youtube.com/watch?v=-t3uW-Tzqfs)
