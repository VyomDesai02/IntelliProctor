import cv2
import mediapipe as mp
import time

VIOLATION_TIME = 8  # seconds


def check_face_presence(frame, face_missing_start):
    """
    Checks if face is missing for more than VIOLATION_TIME seconds.

    Args:
        frame:              Current video frame (numpy array)
        face_missing_start: Timestamp when face first went missing, or None

    Returns:
        is_violation (bool), status_text (str), updated face_missing_start
    """

    # Validate frame before doing anything
    if frame is None or frame.size == 0:
        return False, "Invalid Frame", face_missing_start

    # Create detector fresh each call — avoids threading issues
    with mp.solutions.face_detection.FaceDetection(
        model_selection=0,
        min_detection_confidence=0.6
    ) as detector:

        rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = detector.process(rgb)

    # Face is present — reset timer
    if result.detections:
        return False, "Face Detected", None

    # Face is missing — start timer if not already started
    if face_missing_start is None:
        face_missing_start = time.time()

    elapsed = time.time() - face_missing_start

    if elapsed > VIOLATION_TIME:
        return True, "VIOLATION: Face Missing", face_missing_start

    return False, "Warning: Face Not Detected", face_missing_start