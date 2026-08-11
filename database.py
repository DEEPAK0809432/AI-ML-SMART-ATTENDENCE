"""
Database layer for AttendAI (Multi-Tenant).
All data is scoped by org_id. Functions accept org_id to isolate data per organization.
"""

from datetime import date, datetime
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import DuplicateKeyError

from config import MONGO_URI, MONGO_DB_NAME

# Global client cache
_client = None
_db = None

import certifi

def get_db():
    global _client, _db
    if _client is None:
        _client = MongoClient(MONGO_URI, tlsCAFile=certifi.where())
        _db = _client[MONGO_DB_NAME]
    return _db


def init_db():
    """Ensure collections and indexes exist."""
    db = get_db()

    # Students: unique roll_no within same org
    db.students.create_index(
        [("org_id", ASCENDING), ("roll_no", ASCENDING)],
        unique=True
    )

    # Attendance: unique (org_id, date, period, roll_no)
    db.attendance.create_index(
        [("org_id", ASCENDING), ("date", ASCENDING), ("period", ASCENDING), ("roll_no", ASCENDING)],
        unique=True
    )
    db.attendance.create_index([("org_id", ASCENDING), ("date", ASCENDING)])

    # Users: unique email
    db.users.create_index("email", unique=True)
    db.users.create_index("user_id", unique=True)

    # Organizations
    db.organizations.create_index("org_id", unique=True)


# ==================================================================
# Organization CRUD
# ==================================================================

def create_organization(org_id, name, org_type, member_label="Members"):
    db = get_db()
    db.organizations.insert_one({
        "org_id": org_id,
        "name": name,
        "type": org_type,
        "member_label": member_label,
        "created_at": datetime.utcnow().isoformat()
    })


def get_organization(org_id):
    db = get_db()
    doc = db.organizations.find_one({"org_id": org_id})
    if doc:
        doc.pop("_id", None)
    return doc


# ==================================================================
# User CRUD
# ==================================================================

def create_user(user_id, email, password_hash, name, role, org_id):
    db = get_db()
    db.users.insert_one({
        "user_id": user_id,
        "email": email,
        "password_hash": password_hash,
        "name": name,
        "role": role,
        "org_id": org_id,
        "created_at": datetime.utcnow().isoformat()
    })


def get_user_by_email(email):
    db = get_db()
    doc = db.users.find_one({"email": email})
    if doc:
        doc.pop("_id", None)
    return doc


def get_user_by_id(user_id):
    db = get_db()
    doc = db.users.find_one({"user_id": user_id})
    if doc:
        doc.pop("_id", None)
    return doc


def get_users_by_org(org_id):
    db = get_db()
    docs = list(db.users.find({"org_id": org_id}).sort("name", ASCENDING))
    for d in docs:
        d.pop("_id", None)
        d.pop("password_hash", None)  # Never expose password hash
    return docs


def delete_user(user_id, org_id):
    db = get_db()
    db.users.delete_one({"user_id": user_id, "org_id": org_id})


# ==================================================================
# Student CRUD (org-scoped)
# ==================================================================

def add_student(roll_no, name, department, semester, section, phone, image_folder, org_id=None):
    db = get_db()
    doc = {
        "roll_no": roll_no,
        "name": name,
        "department": department,
        "semester": semester,
        "section": section,
        "phone": phone,
        "image_folder": image_folder,
        "image_count": 0,
        "is_trained": 0,
        "created_at": datetime.utcnow().isoformat()
    }
    if org_id:
        doc["org_id"] = org_id
    db.students.update_one(
        {"roll_no": roll_no, "org_id": org_id},
        {"$set": doc},
        upsert=True
    )


def get_all_students(org_id=None):
    db = get_db()
    query = {"org_id": org_id} if org_id else {}
    docs = list(db.students.find(query).sort("roll_no", ASCENDING))
    for d in docs:
        d.pop("_id", None)
    return docs


def get_student(roll_no, org_id=None):
    db = get_db()
    query = {"roll_no": roll_no}
    if org_id:
        query["org_id"] = org_id
    doc = db.students.find_one(query)
    if doc:
        doc.pop("_id", None)
    return doc


def update_image_count(roll_no, count, org_id=None):
    db = get_db()
    query = {"roll_no": roll_no}
    if org_id:
        query["org_id"] = org_id
    db.students.update_one(query, {"$set": {"image_count": count}})


def delete_student(roll_no, org_id=None):
    """Delete a student and all their attendance records."""
    db = get_db()
    query = {"roll_no": roll_no}
    if org_id:
        query["org_id"] = org_id
    db.attendance.delete_many(query)
    db.students.delete_one(query)


def mark_students_trained(roll_numbers, org_id=None):
    db = get_db()
    query = {"roll_no": {"$in": roll_numbers}}
    if org_id:
        query["org_id"] = org_id
    db.students.update_many(query, {"$set": {"is_trained": 1}})


def student_count(org_id=None):
    db = get_db()
    query = {"org_id": org_id} if org_id else {}
    return db.students.count_documents(query)


# ==================================================================
# Attendance (org-scoped)
# ==================================================================

def mark_attendance(roll_no, name, period, status="Present", the_date=None, the_time=None, org_id=None):
    the_date = the_date or date.today().isoformat()
    the_time = the_time or _now_time()

    db = get_db()
    doc = {
        "date": the_date,
        "period": period,
        "roll_no": roll_no,
        "name": name,
        "status": status,
        "time": the_time
    }
    if org_id:
        doc["org_id"] = org_id

    try:
        db.attendance.insert_one(doc)
        return True
    except DuplicateKeyError:
        return False


def _now_time():
    return datetime.now().strftime("%H:%M:%S")


def get_attendance_for_period(the_date, period, org_id=None):
    db = get_db()
    query = {"date": the_date, "period": period}
    if org_id:
        query["org_id"] = org_id
    docs = list(db.attendance.find(query).sort("time", ASCENDING))
    for d in docs:
        d.pop("_id", None)
    return docs


def get_recent_attendance(limit=10, org_id=None):
    db = get_db()
    query = {"org_id": org_id} if org_id else {}
    docs = list(db.attendance.find(query).sort("_id", DESCENDING).limit(limit))
    for d in docs:
        d.pop("_id", None)
    return docs


def get_attendance_for_date(the_date, org_id=None):
    db = get_db()
    query = {"date": the_date}
    if org_id:
        query["org_id"] = org_id
    docs = list(db.attendance.find(query))
    for d in docs:
        d.pop("_id", None)
    return docs


def get_present_roll_numbers(the_date, period, org_id=None):
    db = get_db()
    query = {"date": the_date, "period": period}
    if org_id:
        query["org_id"] = org_id
    docs = db.attendance.find(query, {"roll_no": 1})
    return {doc["roll_no"] for doc in docs}


def get_attendance_for_range(start_date, end_date, dept=None, sem=None, section=None, org_id=None):
    db = get_db()

    match_query = {"date": {"$gte": start_date, "$lte": end_date}}
    if org_id:
        match_query["org_id"] = org_id

    pipeline = [
        {"$match": match_query},
        {"$lookup": {
            "from": "students",
            "localField": "roll_no",
            "foreignField": "roll_no",
            "as": "student_info"
        }},
        {"$unwind": "$student_info"}
    ]

    student_filters = {}
    if dept:
        student_filters["student_info.department"] = dept
    if sem:
        student_filters["student_info.semester"] = sem
    if section:
        student_filters["student_info.section"] = section
    if org_id:
        student_filters["student_info.org_id"] = org_id

    if student_filters:
        pipeline.append({"$match": student_filters})

    pipeline.append({"$sort": {"date": ASCENDING, "time": ASCENDING}})

    docs = list(db.attendance.aggregate(pipeline))

    result = []
    for d in docs:
        d.pop("_id", None)
        student_info = d.pop("student_info")
        d["department"] = student_info.get("department")
        d["semester"] = student_info.get("semester")
        d["section"] = student_info.get("section")
        result.append(d)

    return result


def get_daily_attendance_rates(start_date, end_date, dept=None, section=None, org_id=None):
    db = get_db()

    student_query = {}
    if org_id:
        student_query["org_id"] = org_id
    if dept:
        student_query["department"] = dept
    if section:
        student_query["section"] = section

    student_count = db.students.count_documents(student_query)

    if student_count == 0:
        return []

    match_query = {"date": {"$gte": start_date, "$lte": end_date}}
    if org_id:
        match_query["org_id"] = org_id

    pipeline = [
        {"$match": match_query},
        {"$lookup": {
            "from": "students",
            "localField": "roll_no",
            "foreignField": "roll_no",
            "as": "student_info"
        }},
        {"$unwind": "$student_info"}
    ]

    student_filters = {}
    if dept:
        student_filters["student_info.department"] = dept
    if section:
        student_filters["student_info.section"] = section
    if org_id:
        student_filters["student_info.org_id"] = org_id

    if student_filters:
        pipeline.append({"$match": student_filters})

    pipeline.extend([
        {"$group": {
            "_id": "$date",
            "present_roll_nos": {"$addToSet": "$roll_no"}
        }},
        {"$project": {
            "date": "$_id",
            "present_count": {"$size": "$present_roll_nos"}
        }},
        {"$sort": {"date": ASCENDING}}
    ])

    docs = list(db.attendance.aggregate(pipeline))

    rates = []
    for d in docs:
        pct = round((d["present_count"] / student_count) * 100, 1)
        rates.append({"date": d["date"], "rate": pct})

    return rates


if __name__ == "__main__":
    init_db()
    print("MongoDB database initialized with multi-tenant indexes.")
