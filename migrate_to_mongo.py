import sqlite3
import os
import sys

# Import our new MongoDB-based database module
import database as mongo_db
from config import BASE_DIR, MONGO_URI

SQLITE_DB_PATH = os.path.join(BASE_DIR, "database", "attendance.db")

def migrate():
    print(f"Connecting to MongoDB at: {MONGO_URI}")
    try:
        # This will test the connection and create indexes
        mongo_db.init_db()
        print("Connected to MongoDB successfully.")
    except Exception as e:
        print(f"Failed to connect to MongoDB: {e}")
        print("Please check your MONGO_URI in config.py")
        sys.exit(1)

    if not os.path.exists(SQLITE_DB_PATH):
        print(f"SQLite database not found at {SQLITE_DB_PATH}. Nothing to migrate.")
        sys.exit(0)

    print(f"Reading from SQLite database: {SQLITE_DB_PATH}")
    
    # Connect to the OLD SQLite database directly
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # 1. Migrate Students
    print("\n--- Migrating Students ---")
    students = conn.execute("SELECT * FROM students").fetchall()
    
    db = mongo_db.get_db()
    
    success_students = 0
    for s in students:
        s_dict = dict(s)
        # Using upsert so this script can be run multiple times safely
        db.students.update_one(
            {"roll_no": s_dict["roll_no"]},
            {"$set": s_dict},
            upsert=True
        )
        success_students += 1
        
    print(f"Migrated {success_students} students.")
    
    # 2. Migrate Attendance
    print("\n--- Migrating Attendance Records ---")
    attendance = conn.execute("SELECT * FROM attendance").fetchall()
    
    success_attendance = 0
    skipped_attendance = 0
    for a in attendance:
        a_dict = dict(a)
        # Remove sqlite auto-increment id, let Mongo assign _id
        a_dict.pop("id", None)
        
        try:
            db.attendance.insert_one(a_dict)
            success_attendance += 1
        except Exception as e:
            # DuplicateKeyError if the (date, period, roll_no) unique index trips
            skipped_attendance += 1
            
    print(f"Migrated {success_attendance} attendance records.")
    if skipped_attendance > 0:
        print(f"Skipped {skipped_attendance} duplicate attendance records.")
        
    conn.close()
    
    print("\nMigration complete!")

if __name__ == "__main__":
    migrate()
