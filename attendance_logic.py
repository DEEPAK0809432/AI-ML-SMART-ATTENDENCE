"""
Period-timetable logic + the attendance-marking rules built on top of
database.mark_attendance().
"""

from datetime import datetime, date
from config import PERIODS
import database


def get_current_period(now=None):
    """
    Return the period name active right now based on config.PERIODS,
    or None if we're outside all defined periods (e.g. before 9am,
    after 4:50pm, or on a gap).
    """
    now = now or datetime.now()
    now_str = now.strftime("%H:%M")

    for name, start, end in PERIODS:
        if start <= now_str < end:
            return name
    return None


def is_attendance_period(period_name):
    return period_name not in (None, "Lunch", "Break")


def mark_present(roll_no, name, period=None):
    """
    Mark a student present for the given period (defaults to the current
    period based on system clock). Returns a dict describing what happened
    so the caller (Flask route) can show live feedback in the UI.
    """
    period = period or get_current_period()

    if period is None:
        return {"ok": False, "reason": "No active period right now."}

    if not is_attendance_period(period):
        return {"ok": False, "reason": f"{period} is a break -- attendance not taken."}

    inserted = database.mark_attendance(roll_no, name, period)
    if inserted:
        return {"ok": True, "reason": f"Marked present for {period}.", "period": period}
    else:
        return {"ok": False, "reason": f"Already marked for {period}.", "period": period}


def today_summary():
    """Present/Absent/% for today's current period, for the dashboard cards."""
    today = date.today().isoformat()
    period = get_current_period()
    total_students = database.student_count()

    if period is None or not is_attendance_period(period):
        return {
            "period": period or "No active period",
            "present": 0,
            "absent": total_students,
            "total": total_students,
            "percent": 0,
        }

    present_roll_nos = database.get_present_roll_numbers(today, period)
    present = len(present_roll_nos)
    absent = max(total_students - present, 0)
    percent = round((present / total_students) * 100, 1) if total_students else 0

    return {
        "period": period,
        "present": present,
        "absent": absent,
        "total": total_students,
        "percent": percent,
    }
