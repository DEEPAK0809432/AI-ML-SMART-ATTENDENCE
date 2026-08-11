import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---- Paths & Database ----
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://deepak:5km26wBThVrraoOv@cluster0.bmoy5ie.mongodb.net/?appName=Cluster0&tls=true&tlsAllowInvalidCertificates=true")
MONGO_DB_NAME = "attendai"
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
MODEL_DIR = os.path.join(BASE_DIR, "trained_model")
EMBEDDINGS_PATH = os.path.join(MODEL_DIR, "embeddings.pkl")
EXCEL_DIR = os.path.join(BASE_DIR, "attendance", "excel")

# ---- Phase 1 scale ----
NUM_STUDENTS = 5
IMAGES_PER_STUDENT = 20

# ---- Face recognition ----
# Cosine similarity cutoff for a positive match. Tune this after testing
# with your real students -- lower = more lenient, higher = stricter.
RECOGNITION_THRESHOLD = 0.45
DET_SIZE = (640, 640)          # InsightFace detector input size
INSIGHTFACE_MODEL_PACK = "buffalo_l"

# ---- Period timetable ----
# (period_name, start "HH:MM", end "HH:MM")
PERIODS = [
    ("P1", "09:00", "09:50"),
    ("P2", "09:50", "10:40"),
    ("P3", "10:55", "11:45"),
    ("P4", "11:45", "12:35"),
    ("Lunch", "12:35", "13:15"),
    ("P5", "13:15", "14:05"),
    ("P6", "14:05", "14:55"),
    ("Break", "14:55", "15:10"),
    ("P7", "15:10", "16:00"),
    ("P8", "16:00", "16:50"),
]

# Periods that actually take attendance (skip Lunch / Break)
ATTENDANCE_PERIODS = [p[0] for p in PERIODS if p[0] not in ("Lunch", "Break")]

SECRET_KEY = "attendai-dev-secret-change-me"
