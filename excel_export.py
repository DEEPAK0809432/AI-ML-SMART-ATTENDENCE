"""
Excel export -- one workbook per day, columns = periods, 'P'/'A' per student.
"""

import os
from datetime import date
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from config import EXCEL_DIR, ATTENDANCE_PERIODS
import database


def export_day_to_excel(the_date=None):
    the_date = the_date or date.today().isoformat()
    os.makedirs(EXCEL_DIR, exist_ok=True)

    students = database.get_all_students()
    day_records = database.get_attendance_for_date(the_date)

    # Build lookup: {roll_no: {period: status}}
    status_lookup = {}
    for row in day_records:
        status_lookup.setdefault(row["roll_no"], {})[row["period"]] = row["status"]

    wb = Workbook()
    ws = wb.active
    ws.title = the_date

    headers = ["Roll No", "Name"] + ATTENDANCE_PERIODS
    ws.append(headers)

    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    present_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    absent_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

    for student in students:
        roll_no = student["roll_no"]
        row = [roll_no, student["name"]]
        marks = status_lookup.get(roll_no, {})
        for period in ATTENDANCE_PERIODS:
            row.append("P" if period in marks else "A")
        ws.append(row)

        # Color the P/A cells on the row we just added
        row_idx = ws.max_row
        for col_idx, period in enumerate(ATTENDANCE_PERIODS, start=3):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(horizontal="center")
            cell.fill = present_fill if cell.value == "P" else absent_fill

    # Auto-width columns
    for col_cells in ws.columns:
        length = max(len(str(c.value)) if c.value is not None else 0 for c in col_cells)
        ws.column_dimensions[col_cells[0].column_letter].width = max(10, length + 2)

    filepath = os.path.join(EXCEL_DIR, f"{the_date}.xlsx")
    wb.save(filepath)
    return filepath


def export_range_to_excel(start_date, end_date, dept=None, sem=None, section=None):
    os.makedirs(EXCEL_DIR, exist_ok=True)
    
    # Get all students, potentially filtered by dept/sem/section
    all_students = database.get_all_students()
    students = []
    for s in all_students:
        if dept and s["department"] != dept:
            continue
        if sem and s["semester"] != sem:
            continue
        if section and s["section"] != section:
            continue
        students.append(s)
        
    # Get all attendance records in the range
    records = database.get_attendance_for_range(start_date, end_date, dept, sem, section)
    
    # Get list of unique dates sorted
    unique_dates = sorted(list({r["date"] for r in records}))
    if not unique_dates:
        unique_dates = [start_date]
        
    # Build lookup: {roll_no: {date: True}} (if present on that date)
    presence_lookup = {}
    for r in records:
        presence_lookup.setdefault(r["roll_no"], {})[r["date"]] = True
        
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance Report"
    
    # Build headers
    headers = ["Roll No", "Name", "Department", "Semester", "Section"] + unique_dates + ["Total Classes", "Attended", "Attendance %"]
    ws.append(headers)
    
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
        
    present_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    absent_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    
    for student in students:
        roll_no = student["roll_no"]
        attended_count = 0
        
        row = [roll_no, student["name"], student["department"], student["semester"], student["section"]]
        
        for d in unique_dates:
            is_present = presence_lookup.get(roll_no, {}).get(d, False)
            if is_present:
                row.append("P")
                attended_count += 1
            else:
                row.append("A")
                
        total_days = len(unique_dates)
        pct = round((attended_count / total_days) * 100, 1) if total_days else 0
        
        row += [total_days, attended_count, f"{pct}%"]
        ws.append(row)
        
        row_idx = ws.max_row
        # Color P/A cells
        for col_idx in range(6, 6 + len(unique_dates)):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(horizontal="center")
            cell.fill = present_fill if cell.value == "P" else absent_fill
            
        # Center stats columns
        for col_idx in range(6 + len(unique_dates), 9 + len(unique_dates)):
            ws.cell(row=row_idx, column=col_idx).alignment = Alignment(horizontal="center")
            
    # Auto-width columns
    for col_cells in ws.columns:
        length = max(len(str(c.value)) if c.value is not None else 0 for c in col_cells)
        ws.column_dimensions[col_cells[0].column_letter].width = max(10, length + 2)
        
    filename = f"Attendance_Report_{start_date}_to_{end_date}.xlsx"
    filepath = os.path.join(EXCEL_DIR, filename)
    wb.save(filepath)
    return filepath

