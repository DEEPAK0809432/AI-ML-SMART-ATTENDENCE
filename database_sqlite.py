"""
Database layer for AttendAI.
Everything else in the app talks to SQLite only through the functions here --
this keeps SQL in one place so Step 5 (dashboard/reports) stays simple.
"""

import sqlite3
from datetime import date
from config import DATABASE_PATH


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            roll_no TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            department TEXT,
            semester TEXT,
            section TEXT,
            phone TEXT,
            image_folder TEXT,
            image_count INTEGER DEFAULT 0,
            is_trained INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            period TEXT NOT NULL,
            roll_no TEXT NOT NULL,
            name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Present',
            time TEXT NOT NULL,
            FOREIGN KEY (roll_no) REFERENCES students (roll_no),
            UNIQUE (date, period, roll_no)
        )
    """)

    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# Student CRUD
# ------------------------------------------------------------------

def add_student(roll_no, name, department, semester, section, phone, image_folder):
    conn = get_connection()
    conn.execute("""
        INSERT INTO students (roll_no, name, department, semester, section, phone, image_folder)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (roll_no, name, department, semester, section, phone, image_folder))
    conn.commit()
    conn.close()


def get_all_students():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM students ORDER BY roll_no").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_student(roll_no):
    conn = get_connection()
    row = conn.execute("SELECT * FROM students WHERE roll_no = ?", (roll_no,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_image_count(roll_no, count):
    conn = get_connection()
    conn.execute("UPDATE students SET image_count = ? WHERE roll_no = ?", (count, roll_no))
    conn.commit()
    conn.close()


def delete_student(roll_no):
    """Delete a student and all their attendance records from the database."""
    conn = get_connection()
    conn.execute("DELETE FROM attendance WHERE roll_no = ?", (roll_no,))
    conn.execute("DELETE FROM students WHERE roll_no = ?", (roll_no,))
    conn.commit()
    conn.close()


def mark_students_trained(roll_numbers):
    conn = get_connection()
    conn.executemany("UPDATE students SET is_trained = 1 WHERE roll_no = ?",
                      [(r,) for r in roll_numbers])
    conn.commit()
    conn.close()


def student_count():
    conn = get_connection()
    n = conn.execute("SELECT COUNT(*) c FROM students").fetchone()["c"]
    conn.close()
    return n


# ------------------------------------------------------------------
# Attendance
# ------------------------------------------------------------------

def mark_attendance(roll_no, name, period, status="Present", the_date=None, the_time=None):
    """
    Insert an attendance row. Relies on the UNIQUE(date, period, roll_no)
    constraint to silently reject duplicates within the same period.
    Returns True if a new row was inserted, False if already marked.
    """
    the_date = the_date or date.today().isoformat()
    the_time = the_time or _now_time()

    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO attendance (date, period, roll_no, name, status, time)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (the_date, period, roll_no, name, status, the_time))
        conn.commit()
        inserted = True
    except sqlite3.IntegrityError:
        inserted = False
    finally:
        conn.close()
    return inserted


def _now_time():
    from datetime import datetime
    return datetime.now().strftime("%H:%M:%S")


def get_attendance_for_period(the_date, period):
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM attendance WHERE date = ? AND period = ? ORDER BY time
    """, (the_date, period)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_attendance(limit=10):
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM attendance ORDER BY id DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_attendance_for_date(the_date):
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM attendance WHERE date = ?
    """, (the_date,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_present_roll_numbers(the_date, period):
    conn = get_connection()
    rows = conn.execute("""
        SELECT roll_no FROM attendance WHERE date = ? AND period = ?
    """, (the_date, period)).fetchall()
    conn.close()
    return {r["roll_no"] for r in rows}
def get_attendance_for_range(start_date, end_date, dept=None, sem=None, section=None):
    conn = get_connection()
    query = """
        SELECT a.*, s.department, s.semester, s.section 
        FROM attendance a
        JOIN students s ON a.roll_no = s.roll_no
        WHERE a.date >= ? AND a.date <= ?
    """
    params = [start_date, end_date]
    if dept:
        query += " AND s.department = ?"
        params.append(dept)
    if sem:
        query += " AND s.semester = ?"
        params.append(sem)
    if section:
        query += " AND s.section = ?"
        params.append(section)
    query += " ORDER BY a.date ASC, a.time ASC"
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_daily_attendance_rates(start_date, end_date, dept=None, section=None):
    conn = get_connection()
    
    student_query = "SELECT COUNT(*) c FROM students WHERE 1=1"
    student_params = []
    
    if dept:
        student_query += " AND department = ?"
        student_params.append(dept)
    if section:
        student_query += " AND section = ?"
        student_params.append(section)
        
    student_count = conn.execute(student_query, student_params).fetchone()["c"]
        
    if student_count == 0:
        conn.close()
        return []
        
    query = """
        SELECT a.date, COUNT(DISTINCT a.roll_no) as present_count
        FROM attendance a
        JOIN students s ON a.roll_no = s.roll_no
        WHERE a.date >= ? AND a.date <= ?
    """
    params = [start_date, end_date]
    if dept:
        query += " AND s.department = ?"
        params.append(dept)
    if section:
        query += " AND s.section = ?"
        params.append(section)
    query += " GROUP BY a.date ORDER BY a.date ASC"
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    
    rates = []
    for r in rows:
        pct = round((r["present_count"] / student_count) * 100, 1)
        rates.append({"date": r["date"], "rate": pct})
    return rates



if __name__ == "__main__":
    init_db()
    print("Database initialized at", DATABASE_PATH)
