import time
from .face_detection  import check_face_presence
from .eye_tracking    import check_eye_gaze
from .phone_detection import check_phone_and_person

MAX_SCORE = 20


class ProctoringSession:
    """
    Holds state for one student's exam session.
    Create one instance per student, call analyze_frame() on each frame.
    """

    def __init__(self):
        self.face_missing_start = None
        self.look_away_start    = None
        self.total_score        = 0     # cumulative, caps at MAX_SCORE

        # --- Grace Period Recovery (Score Decay) Tracking ---
        self.last_violation_time = None
        self.last_decay_time = None

    def analyze_frame(self, frame, noise_detected=False, tab_switched=False):

        frame_score = 0   # points earned THIS frame
        reasons     = []

        # --- Face detection ---
        face_violation, face_status, self.face_missing_start = check_face_presence(
            frame, self.face_missing_start
        )
        if face_violation:
            frame_score += 3
            reasons.append(face_status)

        # --- Eye tracking ---
        eye_violation, eye_status, self.look_away_start = check_eye_gaze(
            frame, self.look_away_start
        )
        if eye_violation:
            frame_score += 3
            reasons.append(eye_status)

        # --- YOLO detection ---
        yolo_violation, yolo_reasons = check_phone_and_person(frame)
        for reason in yolo_reasons:
            if reason == "Phone Detected":
                frame_score += 5
            elif reason == "Multiple Persons Detected":
                frame_score += 5
        reasons.extend(yolo_reasons)

        # --- Audio detection ---
        if noise_detected:
            frame_score += 3
            reasons.append("Suspicious Audio/Talking Detected")

        # --- Tab switching detection ---
        if tab_switched:
            frame_score += 5
            reasons.append("Tab Switched / Left Exam Window")

        # --- Add to cumulative score, cap at MAX_SCORE ---
        self.total_score = min(self.total_score + frame_score, MAX_SCORE)

        # --- Grace Period Recovery (Score Decay) Logic ---
        if frame_score > 0:
            # Violation detected this frame: update last violation timestamp and reset decay timer
            self.last_violation_time = time.time()
            self.last_decay_time = None
        elif self.total_score > 0:
            # Student is behaving normally: calculate elapsed clean time
            if self.last_violation_time is None:
                self.last_violation_time = time.time()
            else:
                elapsed_clean_time = time.time() - self.last_violation_time
                if elapsed_clean_time >= 20.0:  # 20 seconds grace period
                    if self.last_decay_time is None:
                        self.last_decay_time = time.time()
                    else:
                        decay_elapsed = time.time() - self.last_decay_time
                        if decay_elapsed >= 10.0:  # decay every 10 seconds
                            self.total_score = max(0, self.total_score - 1)
                            self.last_decay_time = time.time()
                            reasons.append("Good behavior score recovery (-1)")

        # Reset timers if score decays back to 0
        if self.total_score == 0:
            self.last_violation_time = None
            self.last_decay_time = None

        # --- Final verdict based on cumulative score ---
        if self.total_score >= 10:
            status = "Violation"
        elif self.total_score >= 5:
            status = "Suspicious"
        else:
            status = "Normal"

        return {
            "status":      status,
            "score":       self.total_score,
            "frame_score": frame_score,      # points added this frame
            "reasons":     reasons
        }