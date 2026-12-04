import base64
import hashlib
import hmac
import time
import os
import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ai.cheating_logic import ProctoringSession
from database import get_db, engine
import models

# Initialize the database tables if they do not exist
models.Base.metadata.create_all(bind=engine)

router = APIRouter()

# Directory for violation snapshot images
SNAPSHOTS_DIR = "snapshots"
os.makedirs(SNAPSHOTS_DIR, exist_ok=True)

# In-memory tracking of active AI session states mapping:
# session_id (int) -> { "proctor_session": ProctoringSession, "last_reasons": set }
active_sessions = {}


ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
ADMIN_TOKEN = hashlib.sha256(f"intelliproctor:{ADMIN_PASSWORD}".encode("utf-8")).hexdigest()


def verify_admin_token(x_admin_token: str | None = Header(default=None)):
    """Ensures admin-only routes receive a valid X-Admin-Token header."""
    if not x_admin_token or not hmac.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized admin access")


class AdminAuthRequest(BaseModel):
    password: str


class SessionStartRequest(BaseModel):
    student_name: str
    exam_id: str


class AnalyzeRequest(BaseModel):
    frame: str
    session_id: int
    noise_detected: bool = False
    tab_switched: bool = False


@router.post("/admin/auth")
def admin_auth(request: AdminAuthRequest):
    """
    Verifies the admin dashboard password and returns an auth token.
    """
    if not hmac.compare_digest(request.password, ADMIN_PASSWORD):
        raise HTTPException(status_code=401, detail="Invalid admin password")
    return {"authenticated": True, "token": ADMIN_TOKEN}


@router.post("/session/start")
def start_session(request: SessionStartRequest, db: Session = Depends(get_db)):
    """
    Creates a new exam session in the database and initializes its AI tracking state.
    """
    # Create DB entry for the new session
    db_session = models.Session(
        student_name=request.student_name,
        exam_id=request.exam_id,
        start_time=models.ist_now(),
        final_score=0,
        terminated=False
    )
    db.add(db_session)
    db.commit()
    db.refresh(db_session)

    # Initialize in-memory AI tracking state for this specific database session ID
    active_sessions[db_session.id] = {
        "proctor_session": ProctoringSession(),
        "last_reasons": set()
    }

    return {"session_id": db_session.id}


@router.post("/analyze")
def analyze(request: AnalyzeRequest, db: Session = Depends(get_db)):
    """
    Analyzes a base64 frame for cheating. Logs any new violation events to the database
    and updates the session's cumulative score.
    """
    # Decode base64 → OpenCV frame
    try:
        img_bytes = base64.b64decode(request.frame)
        np_arr    = np.frombuffer(img_bytes, np.uint8)
        frame     = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not decode base64 frame image")

    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode image")

    # Fetch database session
    db_session = db.query(models.Session).filter(models.Session.id == request.session_id).first()
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if db_session.end_time is not None:
        raise HTTPException(status_code=400, detail="Session has already ended")

    # Retrieve or initialize the in-memory tracking session
    if request.session_id not in active_sessions:
        active_sessions[request.session_id] = {
            "proctor_session": ProctoringSession(),
            "last_reasons": set()
        }
    
    session_state = active_sessions[request.session_id]
    proctor_session = session_state["proctor_session"]
    last_snapshot_reasons = session_state["last_reasons"]

    # Run AI analysis with optional audio/noise and tab-switch detection
    result = proctor_session.analyze_frame(
        frame,
        noise_detected=request.noise_detected,
        tab_switched=request.tab_switched
    )

    # Save snapshot if suspicious/violation and a NEW reason is detected
    snapshot_path = None
    if result["status"] in ("Suspicious", "Violation"):
        current_reasons = set(result["reasons"])
        new_reasons     = current_reasons - last_snapshot_reasons

        if new_reasons:
            filename      = f"session_{request.session_id}_{int(time.time())}.jpg"
            snapshot_path = os.path.join(SNAPSHOTS_DIR, filename)
            cv2.imwrite(snapshot_path, frame)
            
            # Update reasons list that have been snapshotted
            session_state["last_reasons"] = current_reasons

        # Save the violation event to the database
        violation_record = models.Violation(
            session_id=request.session_id,
            status=result["status"],
            score=result["score"],
            reasons=", ".join(result["reasons"]) if result["reasons"] else "Suspicious score build up",
            timestamp=models.ist_now(),
            snapshot_path=snapshot_path
        )
        db.add(violation_record)

    # Reset snapshot history when student behavior goes back to normal
    if result["status"] == "Normal":
        session_state["last_reasons"] = set()

    # Update cumulative final score in the database
    db_session.final_score = result["score"]

    # Auto-terminate if score reaches the max limit (20)
    if result["score"] >= 20:
        db_session.terminated = True
        db_session.end_time = models.ist_now()
        # Clean up memory state
        active_sessions.pop(request.session_id, None)

    db.commit()

    return {
        "status":        result["status"],
        "score":         result["score"],
        "frame_score":   result["frame_score"],
        "reasons":       result["reasons"],
        "timestamp":     time.time(),
        "snapshot_saved": snapshot_path is not None
    }


@router.post("/session/{session_id}/end")
def end_session(session_id: int, db: Session = Depends(get_db)):
    """
    Manually ends a proctoring session, marking the end time in the database.
    """
    db_session = db.query(models.Session).filter(models.Session.id == session_id).first()
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if db_session.end_time is None:
        db_session.end_time = models.ist_now()
        # Clean up tracking session from memory
        active_sessions.pop(session_id, None)
        db.commit()
        db.refresh(db_session)

    duration = int((db_session.end_time - db_session.start_time).total_seconds())
    return {
        "message": "Session ended successfully",
        "final_score": db_session.final_score,
        "duration_seconds": duration,
        "terminated": db_session.terminated
    }


@router.get("/session/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db), _: None = Depends(verify_admin_token)):
    """
    Retrieves the complete data of a specific session, including its violation log.
    """
    db_session = db.query(models.Session).filter(models.Session.id == session_id).first()
    if not db_session:
        raise HTTPException(status_code=404, detail="Session not found")

    violations_list = []
    for v in db_session.violations:
        violations_list.append({
            "id": v.id,
            "status": v.status,
            "score": v.score,
            "reasons": v.reasons.split(", ") if v.reasons else [],
            "timestamp": v.timestamp.isoformat(),
            "snapshot_path": v.snapshot_path
        })

    return {
        "id": db_session.id,
        "student_name": db_session.student_name,
        "exam_id": db_session.exam_id,
        "start_time": db_session.start_time.isoformat(),
        "end_time": db_session.end_time.isoformat() if db_session.end_time else None,
        "final_score": db_session.final_score,
        "terminated": db_session.terminated,
        "violations": violations_list
    }


@router.get("/sessions")
def get_all_sessions(db: Session = Depends(get_db), _: None = Depends(verify_admin_token)):
    """
    Lists all past and active proctoring sessions (Admin view).
    """
    sessions = db.query(models.Session).all()
    result_list = []
    for s in sessions:
        result_list.append({
            "id": s.id,
            "student_name": s.student_name,
            "exam_id": s.exam_id,
            "start_time": s.start_time.isoformat(),
            "end_time": s.end_time.isoformat() if s.end_time else None,
            "final_score": s.final_score,
            "terminated": s.terminated
        })
    return result_list


@router.post("/session/reset")
def reset_session(_: None = Depends(verify_admin_token)):
    """
    Legacy support route: Clears all active session states in memory.
    """
    active_sessions.clear()
    return {"message": "All active session states cleared"}