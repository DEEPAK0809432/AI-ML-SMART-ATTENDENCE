"""
Face recognition engine for AttendAI.

This module is the single source of truth for all face-recognition logic.
Import it from both the Jupyter notebook (for prototyping/tuning) and
app.py (for the live Flask camera route) so the two never drift apart.
"""

import os
import pickle
import numpy as np
import cv2

from config import (
    DATASET_DIR, EMBEDDINGS_PATH, MODEL_DIR,
    RECOGNITION_THRESHOLD, DET_SIZE, INSIGHTFACE_MODEL_PACK
)

_face_app = None  # lazy singleton, loaded once per process


def get_face_app():
    """Load the InsightFace analysis app once and reuse it everywhere."""
    global _face_app
    if _face_app is None:
        from insightface.app import FaceAnalysis
        _face_app = FaceAnalysis(name=INSIGHTFACE_MODEL_PACK)
        # ctx_id=0 tries GPU first; InsightFace/onnxruntime falls back to
        # CPU automatically if no GPU/CUDA is available.
        _face_app.prepare(ctx_id=0, det_size=DET_SIZE)
    return _face_app


def get_embedding(image):
    """
    Run detection on a single BGR image (as read by cv2.imread) and return
    the 512-d embedding of the LARGEST detected face, or None if no face
    was found. Using the largest face keeps registration robust against
    accidental extra faces in the background of a photo.
    """
    app = get_face_app()
    faces = app.get(image)
    if not faces:
        return None
    largest = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    return largest.embedding


def get_all_faces(image):
    """Return the full list of detected face objects (used by live recognition,
    where we want to identify every face in the frame, not just one)."""
    app = get_face_app()
    return app.get(image)


def cosine_similarity(a, b):
    a = a / (np.linalg.norm(a) + 1e-8)
    b = b / (np.linalg.norm(b) + 1e-8)
    return float(np.dot(a, b))


# ------------------------------------------------------------------
# Building the face database (training)
# ------------------------------------------------------------------

def build_face_db(dataset_dir=DATASET_DIR, students_meta=None, progress_cb=None):
    """
    Walk every student folder under dataset_dir, compute an embedding for
    each image, and average them into ONE representative embedding per
    student. Averaging over ~20 images makes recognition far more robust
    than relying on a single photo.

    students_meta: optional dict {roll_no: display_name}. If not given,
    the folder name itself is used as both roll_no and name.

    Returns a dict: {roll_no: {"name": ..., "embedding": np.array(512,)}}
    and also writes it to EMBEDDINGS_PATH.
    """
    os.makedirs(MODEL_DIR, exist_ok=True)
    students_meta = students_meta or {}
    face_db = {}

    roll_folders = sorted(
        d for d in os.listdir(dataset_dir)
        if os.path.isdir(os.path.join(dataset_dir, d))
    )

    for roll_no in roll_folders:
        folder_path = os.path.join(dataset_dir, roll_no)
        image_files = [f for f in os.listdir(folder_path)
                        if f.lower().endswith((".jpg", ".jpeg", ".png"))]

        embeddings = []
        for fname in image_files:
            base_name, _ = os.path.splitext(fname)
            npy_path = os.path.join(folder_path, f"{base_name}.npy")
            
            # Try to load cached embedding first
            if os.path.exists(npy_path):
                try:
                    emb = np.load(npy_path)
                    embeddings.append(emb)
                    continue
                except Exception:
                    pass

            img_path = os.path.join(folder_path, fname)
            img = cv2.imread(img_path)
            if img is None:
                continue
            emb = get_embedding(img)
            if emb is not None:
                embeddings.append(emb)
                # Cache it for next time
                try:
                    np.save(npy_path, emb)
                except Exception:
                    pass

        if progress_cb:
            progress_cb(roll_no, len(embeddings), len(image_files))

        if not embeddings:
            # No usable face found in any image for this student -- skip
            # rather than poison the DB with a zero vector.
            continue

        avg_embedding = np.mean(embeddings, axis=0)
        name = students_meta.get(roll_no, roll_no)
        face_db[roll_no] = {"name": name, "embedding": avg_embedding}

    with open(EMBEDDINGS_PATH, "wb") as f:
        pickle.dump(face_db, f)

    return face_db


def load_face_db():
    if not os.path.exists(EMBEDDINGS_PATH):
        return {}
    with open(EMBEDDINGS_PATH, "rb") as f:
        return pickle.load(f)


# ------------------------------------------------------------------
# Recognition
# ------------------------------------------------------------------

def recognize_embedding(embedding, face_db=None, threshold=RECOGNITION_THRESHOLD):
    """
    Compare a single embedding against every entry in face_db and return
    (roll_no, name, score) for the best match ABOVE threshold, or
    (None, "Unknown", best_score) if nothing clears the bar.
    """
    face_db = face_db if face_db is not None else load_face_db()

    best_roll_no, best_name, best_score = None, "Unknown", -1.0
    for roll_no, entry in face_db.items():
        score = cosine_similarity(embedding, entry["embedding"])
        if score > best_score:
            best_score = score
            best_roll_no = roll_no
            best_name = entry["name"]

    if best_score >= threshold:
        return best_roll_no, best_name, best_score
    return None, "Unknown", best_score


def recognize_frame(frame, face_db=None, threshold=RECOGNITION_THRESHOLD):
    """
    Detect ALL faces in a frame and recognize each one.
    Returns a list of dicts: [{bbox, roll_no, name, score}, ...]
    Used by the live camera route to draw boxes + labels for every face
    in view, not just one.
    """
    face_db = face_db if face_db is not None else load_face_db()
    faces = get_all_faces(frame)

    results = []
    for face in faces:
        roll_no, name, score = recognize_embedding(face.embedding, face_db, threshold)
        results.append({
            "bbox": face.bbox.astype(int).tolist(),
            "roll_no": roll_no,
            "name": name,
            "score": round(score, 3),
        })
    return results
