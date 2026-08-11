import os
import base64
import time
from datetime import date, datetime

import cv2
import numpy as np
from flask import (
    Flask, render_template, request, redirect, url_for,
    jsonify, flash, Response, send_file
)
from flask_login import login_required, current_user

import config
import database
import face_engine
import attendance_logic
from excel_export import export_day_to_excel, export_range_to_excel
from auth import auth_bp, login_manager, get_current_org_id

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

# Init Flask-Login
login_manager.init_app(app)

# Register auth blueprint
app.register_blueprint(auth_bp)

# Cache the trained face DB in memory; reload after every /train call.
_FACE_DB_CACHE = None


def get_face_db_cached():
    global _FACE_DB_CACHE
    if _FACE_DB_CACHE is None:
        _FACE_DB_CACHE = face_engine.load_face_db()
    return _FACE_DB_CACHE


def invalidate_face_db_cache():
    global _FACE_DB_CACHE
    _FACE_DB_CACHE = None


# ------------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    org = database.get_organization(current_user.org_id)
    return render_template("dashboard.html", org=org)


@app.route("/api/dashboard_stats")
@login_required
def api_dashboard_stats():
    org_id = get_current_org_id()
    summary = attendance_logic.today_summary(org_id=org_id)
    recent = database.get_recent_attendance(limit=10, org_id=org_id)
    return jsonify({"summary": summary, "recent": recent})


# ------------------------------------------------------------------
# Student registration
# ------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
@login_required
def register():
    org_id = get_current_org_id()
    if request.method == "POST":
        roll_no = request.form["roll_no"].strip()
        name = request.form["name"].strip()
        department = request.form.get("department", "").strip()
        semester = request.form.get("semester", "").strip()
        section = request.form.get("section", "").strip()
        phone = request.form.get("phone", "").strip()

        if database.get_student(roll_no, org_id=org_id):
            flash(f"ID {roll_no} is already registered.", "danger")
            return redirect(url_for("register"))

        image_folder = f"{org_id}_{roll_no}"
        os.makedirs(os.path.join(config.DATASET_DIR, image_folder), exist_ok=True)

        database.add_student(roll_no, name, department, semester, section, phone, image_folder, org_id=org_id)
        
        org = database.get_organization(org_id)
        label = org.get("member_label", "Member") if org else "Member"
        flash(f"{name} registered. Now capture {config.IMAGES_PER_STUDENT} face images.", "success")
        return redirect(url_for("capture", roll_no=roll_no))

    org = database.get_organization(org_id)
    return render_template("register.html", org=org)


@app.route("/students")
@login_required
def students():
    org_id = get_current_org_id()
    dept = request.args.get("dept", "").strip() or None
    sem  = request.args.get("sem",  "").strip() or None
    sec  = request.args.get("sec",  "").strip() or None

    all_students = database.get_all_students(org_id=org_id)

    # Filter students
    filtered = [s for s in all_students if
                (not dept or s.get("department") == dept) and
                (not sem  or s.get("semester")   == sem) and
                (not sec  or s.get("section")    == sec)]

    # Get distinct options for dropdowns
    departments = sorted({s["department"] for s in all_students if s.get("department")})
    semesters   = sorted({s["semester"]   for s in all_students if s.get("semester")})
    sections    = sorted({s["section"]    for s in all_students if s.get("section")})

    org = database.get_organization(org_id)
    return render_template("students.html",
                           students=filtered,
                           dept=dept or "",
                           sem=sem or "",
                           sec=sec or "",
                           departments=departments,
                           semesters=semesters,
                           sections=sections,
                           org=org)


@app.route("/students/delete/<roll_no>", methods=["POST"])
@login_required
def delete_student(roll_no):
    org_id = get_current_org_id()
    student = database.get_student(roll_no, org_id=org_id)
    if not student:
        flash("Member not found.", "danger")
        return redirect(url_for("students"))

    name = student["name"]

    # Remove dataset images folder (handle read-only files on Windows)
    import shutil, stat
    image_folder = student.get("image_folder", roll_no)
    dataset_folder = os.path.join(config.DATASET_DIR, image_folder)
    if os.path.exists(dataset_folder):
        def _remove_readonly(func, path, _):
            os.chmod(path, stat.S_IWRITE)
            func(path)
        shutil.rmtree(dataset_folder, onerror=_remove_readonly)

    database.delete_student(roll_no, org_id=org_id)
    invalidate_face_db_cache()

    flash(f"'{name}' ({roll_no}) has been deleted successfully.", "success")
    return redirect(url_for("students"))


# ------------------------------------------------------------------
# Photo capture
# ------------------------------------------------------------------

@app.route("/capture/<roll_no>")
@login_required
def capture(roll_no):
    org_id = get_current_org_id()
    student = database.get_student(roll_no, org_id=org_id)
    if not student:
        flash("Member not found.", "danger")
        return redirect(url_for("register"))
    return render_template("capture.html", student=student,
                            images_needed=config.IMAGES_PER_STUDENT)


@app.route("/api/capture/<roll_no>", methods=["POST"])
@login_required
def api_capture(roll_no):
    org_id = get_current_org_id()
    student = database.get_student(roll_no, org_id=org_id)
    if not student:
        return jsonify({"ok": False, "error": "Member not found"}), 404

    data = request.get_json()
    image_data = data.get("image", "")
    if "," in image_data:
        image_data = image_data.split(",", 1)[1]

    if not image_data or len(image_data) < 100:
        return jsonify({"ok": False, "error": "Empty or invalid image data received"}), 400

    try:
        img_bytes = base64.b64decode(image_data)
        if len(img_bytes) == 0:
            return jsonify({"ok": False, "error": "Decoded image is empty"}), 400
        np_arr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    except Exception as e:
        return jsonify({"ok": False, "error": f"Bad image data: {e}"}), 400

    if frame is None or frame.size == 0:
        return jsonify({"ok": False, "error": "Could not decode image — camera may not be ready"}), 400

    embedding = face_engine.get_embedding(frame)
    if embedding is None:
        return jsonify({"ok": False, "error": "No face detected -- adjust position/lighting"}), 200

    image_folder = student.get("image_folder", roll_no)
    folder = os.path.join(config.DATASET_DIR, image_folder)
    os.makedirs(folder, exist_ok=True)
    existing = [f for f in os.listdir(folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    next_index = len(existing) + 1

    filepath = os.path.join(folder, f"{next_index}.jpg")
    cv2.imwrite(filepath, frame)

    npy_path = os.path.join(folder, f"{next_index}.npy")
    np.save(npy_path, embedding)

    database.update_image_count(roll_no, next_index, org_id=org_id)

    return jsonify({"ok": True, "count": next_index, "needed": config.IMAGES_PER_STUDENT})


# ------------------------------------------------------------------
# Training
# ------------------------------------------------------------------

@app.route("/train", methods=["GET", "POST"])
@login_required
def train():
    org_id = get_current_org_id()
    if request.method == "POST":
        students_list = database.get_all_students(org_id=org_id)
        students_meta = {s["roll_no"]: s["name"] for s in students_list}

        trained_log = []

        def progress(roll_no, ok_count, total_count):
            trained_log.append({"roll_no": roll_no, "usable": ok_count, "total": total_count})

        face_db = face_engine.build_face_db(students_meta=students_meta, progress_cb=progress)
        database.mark_students_trained(list(face_db.keys()), org_id=org_id)
        invalidate_face_db_cache()

        flash(f"Training complete. {len(face_db)} members trained.", "success")
        return render_template("train.html", trained_log=trained_log, done=True)

    return render_template("train.html", trained_log=None, done=False)


# ------------------------------------------------------------------
# Live attendance camera
# ------------------------------------------------------------------

@app.route("/attendance/live")
@login_required
def attendance_live():
    period = attendance_logic.get_current_period()
    return render_template("attendance_live.html", period=period)


def generate_frames():
    face_db = get_face_db_cached()
    cap = cv2.VideoCapture(0)

    frame_count = 0
    last_results = []

    if not cap.isOpened():
        return

    try:
        while True:
            success, frame = cap.read()
            if not success:
                break

            frame_count += 1
            if frame_count % 5 == 0:
                last_results = face_engine.recognize_frame(frame, face_db)

                period = attendance_logic.get_current_period()
                for r in last_results:
                    if r["roll_no"] is not None and attendance_logic.is_attendance_period(period):
                        attendance_logic.mark_present(r["roll_no"], r["name"], period)

            for r in last_results:
                x1, y1, x2, y2 = r["bbox"]
                color = (0, 200, 0) if r["roll_no"] else (0, 0, 200)
                label = f"{r['name']} ({r['score']:.2f})"
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, max(y1 - 10, 15)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            ok, buffer = cv2.imencode(".jpg", frame)
            if not ok:
                continue
            frame_bytes = buffer.tobytes()
            yield (b"--frame\r\n"
                   b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")
    finally:
        cap.release()


@app.route("/video_feed")
@login_required
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/api/current_period")
@login_required
def api_current_period():
    org_id = get_current_org_id()
    period = attendance_logic.get_current_period()
    summary = attendance_logic.today_summary(org_id=org_id)
    return jsonify({"period": period, "summary": summary})


# ------------------------------------------------------------------
# Attendance history + Excel export
# ------------------------------------------------------------------

@app.route("/attendance/history")
@login_required
def attendance_history():
    org_id = get_current_org_id()
    today = date.today().isoformat()
    start_date = request.args.get("start_date", today)
    end_date   = request.args.get("end_date",   today)
    dept       = request.args.get("dept", "").strip() or None
    sem        = request.args.get("sem",  "").strip() or None
    sec        = request.args.get("sec",  "").strip() or None

    records = database.get_attendance_for_range(start_date, end_date, dept, sem, sec, org_id=org_id)

    unique_dates = sorted(list({r["date"] for r in records}))
    presence_map = {}
    for r in records:
        presence_map.setdefault(r["roll_no"], {})[r["date"]] = True

    all_students = database.get_all_students(org_id=org_id)
    filtered_students = [s for s in all_students if
                (not dept or s.get("department") == dept) and
                (not sem  or s.get("semester")   == sem) and
                (not sec  or s.get("section")    == sec)]

    grid_rows = []
    for s in filtered_students:
        days = [presence_map.get(s["roll_no"], {}).get(d, False) for d in unique_dates]
        attended = sum(days)
        total = len(unique_dates)
        pct = round(attended / total * 100, 1) if total else 0
        grid_rows.append({
            "roll_no": s["roll_no"], "name": s["name"],
            "dept": s.get("department", ""), "sem": s.get("semester", ""),
            "sec": s.get("section", ""),
            "days": days, "attended": attended,
            "total": total, "pct": pct
        })

    trend_data = database.get_daily_attendance_rates(start_date, end_date, dept, sec, org_id=org_id)

    departments = sorted({s["department"] for s in all_students if s.get("department")})
    semesters   = sorted({s["semester"]   for s in all_students if s.get("semester")})
    sections    = sorted({s["section"]    for s in all_students if s.get("section")})

    total_students     = len(grid_rows)
    total_present_marks = sum(r["attended"] for r in grid_rows)
    total_possible     = sum(r["total"]    for r in grid_rows)
    overall_pct        = round(total_present_marks / total_possible * 100, 1) if total_possible else 0
    total_absent_marks = total_possible - total_present_marks

    return render_template(
        "attendance_history.html",
        records=records,
        unique_dates=unique_dates,
        grid_rows=grid_rows,
        trend_data=trend_data,
        start_date=start_date,
        end_date=end_date,
        dept=dept or "",
        sem=sem or "",
        sec=sec or "",
        departments=departments,
        semesters=semesters,
        sections=sections,
        total_students=total_students,
        total_present_marks=total_present_marks,
        total_possible=total_possible,
        overall_pct=overall_pct,
        total_absent_marks=total_absent_marks,
    )


@app.route("/attendance/export")
@login_required
def attendance_export():
    start_date = request.args.get("start_date", date.today().isoformat())
    end_date   = request.args.get("end_date",   date.today().isoformat())
    dept       = request.args.get("dept", "").strip() or None
    sem        = request.args.get("sem",  "").strip() or None
    sec        = request.args.get("sec",  "").strip() or None
    filepath = export_range_to_excel(start_date, end_date, dept, sem, sec)
    return send_file(filepath, as_attachment=True)


# ------------------------------------------------------------------

if __name__ == "__main__":
    try:
        database.init_db()
    except Exception as e:
        print(f"Warning: Could not connect to MongoDB on startup: {e}")
        print("Please ensure your IP is whitelisted in MongoDB Atlas Network Access.")
    app.run(debug=True, host="0.0.0.0", port=5000)
