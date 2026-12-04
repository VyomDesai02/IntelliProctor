import cv2
import mediapipe as mp
import time

mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    max_num_faces=1,
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

LEFT_EYE = [33, 133]
RIGHT_EYE = [362, 263]
LEFT_IRIS = 468
RIGHT_IRIS = 473
VIOLATION_TIME = 4  # seconds of continuous looking away before flagging


def _iris_ratio(landmarks, corner_a_idx, corner_b_idx, iris_idx):
    min_x = min(landmarks[corner_a_idx].x, landmarks[corner_b_idx].x)
    max_x = max(landmarks[corner_a_idx].x, landmarks[corner_b_idx].x)
    eye_width = max_x - min_x
    if eye_width < 1e-6:
        return 0.5
    return (landmarks[iris_idx].x - min_x) / eye_width


def check_eye_gaze(frame, look_away_start):
    """
    Checks if candidate is looking away from screen using head pose (yaw/pitch)
    and iris gaze position relative to eye corners.

    Args:
        frame:           Current video frame (numpy array)
        look_away_start: Timestamp when looking away started, or None

    Returns:
        is_violation (bool), status_text (str), updated look_away_start
    """
    if frame is None or frame.size == 0:
        return False, "Invalid Frame", look_away_start

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = face_mesh.process(rgb)

    if not result.multi_face_landmarks:
        # Preserve an active look-away timer so extreme head turns don't reset it
        return False, "No Face for Eye Tracking", look_away_start

    landmarks = result.multi_face_landmarks[0].landmark

    # 1. Head Yaw (left/right turn): nose tip (1) relative to face edges (234, 454)
    min_face_x = min(landmarks[234].x, landmarks[454].x)
    max_face_x = max(landmarks[234].x, landmarks[454].x)
    face_width = max(max_face_x - min_face_x, 1e-6)
    yaw_ratio = (landmarks[1].x - min_face_x) / face_width

    # 2. Head Pitch (looking down/up): nose tip (1) relative to forehead (10), eyes (33, 263), chin (152)
    forehead_y = landmarks[10].y
    chin_y = landmarks[152].y
    nose_y = landmarks[1].y
    eye_mid_y = (landmarks[33].y + landmarks[263].y) / 2.0
    face_height = max(chin_y - forehead_y, 1e-6)
    nose_to_chin_ratio = (chin_y - nose_y) / face_height
    eyes_to_nose_ratio = (nose_y - eye_mid_y) / face_height

    # 3. Iris Gaze (left/right eye movement without turning head)
    avg_iris_ratio = 0.5
    if len(landmarks) > RIGHT_IRIS:
        left_iris_ratio = _iris_ratio(landmarks, LEFT_EYE[0], LEFT_EYE[1], LEFT_IRIS)
        right_iris_ratio = _iris_ratio(landmarks, RIGHT_EYE[0], RIGHT_EYE[1], RIGHT_IRIS)
        avg_iris_ratio = (left_iris_ratio + right_iris_ratio) / 2.0

    looking_away = (
        yaw_ratio < 0.32 or yaw_ratio > 0.68
        or nose_to_chin_ratio < 0.27
        or eyes_to_nose_ratio < 0.08
        or avg_iris_ratio < 0.34 or avg_iris_ratio > 0.66
    )

    if not looking_away:
        return False, "Looking Center", None   # reset timer

    # Looking away — start timer if not already started
    if look_away_start is None:
        look_away_start = time.time()

    elapsed = time.time() - look_away_start

    if elapsed >= VIOLATION_TIME:
        return True, "VIOLATION: Looking Away", look_away_start

    return False, "Warning: Looking Away", look_away_start
