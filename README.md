# AttendAI - Phase 1 MVP

AI-based face recognition attendance system. Phase 1 scope: 5 students,
20 images each, live camera recognition, SQLite storage, Excel export,
dashboard.

## 1. Setup

```bash
cd AttendAI
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

The first time InsightFace runs it downloads the `buffalo_l` model pack
(~300MB) automatically -- make sure you have internet access on first run.

Register the Jupyter kernel (optional, only if you want to prototype in
`notebooks/`):

```bash
python -m ipykernel install --user --name=attendai --display-name "AttendAI"
```

## 2. Initialize the database

```bash
python database.py
```

This creates `database/attendance.db` with the `students` and `attendance`
tables.

## 3. Run the app

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## 4. Workflow

1. **Register** — go to *Register*, add a student (roll no, name, dept,
   semester, section, phone). You'll be redirected to the photo capture
   page automatically.
2. **Capture photos** — click *Start Auto-Capture*; it grabs a webcam frame
   roughly every 0.7s and only saves it if a face is detected, until 20
   images are collected. Ask the student to slowly turn their head across
   the capture so the dataset has some pose variety.
3. Repeat steps 1-2 for all 5 students.
4. **Train** — go to *Train Model*, click *Start Training*. This builds one
   averaged face embedding per student from their 20 images and saves it to
   `trained_model/embeddings.pkl`.
5. **Live Attendance** — go to *Live Attendance*. The camera stream detects
   and labels every face in view; recognized students are automatically
   marked present for the current period (based on the timetable in
   `config.py`) and cannot be marked twice in the same period.
6. **Dashboard** — auto-refreshing stats (present/absent/%) and a live feed
   of recent check-ins.
7. **History / Excel export** — go to *History*, pick a date, and click
   *Export to Excel* to download a `.xlsx` with one row per student and one
   column per period (P/A), color-coded.

## 5. Tuning recognition accuracy

If the notebook prototyping in `notebooks/01_face_recognition_prototype.ipynb`
shows real students scoring just under the cutoff, or strangers scoring
just above it, adjust in `config.py`:

```python
RECOGNITION_THRESHOLD = 0.45   # raise = stricter, lower = more lenient
```

## 6. Project structure

```
AttendAI/
    app.py                  Flask routes
    config.py                Settings: paths, threshold, timetable
    database.py               SQLite schema + all DB access
    face_engine.py            InsightFace wrapper (shared by notebook + app)
    attendance_logic.py       Period detection, duplicate-safe marking
    excel_export.py           openpyxl report generation
    requirements.txt
    database/attendance.db     (created on first run)
    dataset/<roll_no>/*.jpg    Student face images
    trained_model/embeddings.pkl  (created by Train Model)
    attendance/excel/*.xlsx     Exported reports
    static/css, static/js       Frontend assets
    templates/                  Jinja2 HTML pages
    notebooks/                  Jupyter prototyping notebook
```

## 7. Known Phase 1 limitations (by design -- see roadmap)

- No anti-spoofing (photo-of-a-photo could theoretically fool it) -- planned
  for Phase 2 (Week 4).
- No login/auth on the dashboard yet.
- Recognition threshold is a single global value, not tuned per student.
- Scales fine to 10/20/40 students; beyond ~100 you'd want to move from a
  flat pickle file to a proper vector index (e.g. FAISS).

## 8. Next steps (Weeks 2-4 per the roadmap)

- Test live recognition accuracy with real students, tune threshold.
- Add anti-spoofing (blink/liveness detection).
- Add analytics (weekly/monthly attendance trends).
- Polish UI, add login page, prepare for deployment.
