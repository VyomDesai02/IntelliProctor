import os
from ultralytics import YOLO

YOLO_MODEL_PATH = os.getenv("YOLO_MODEL", "yolov8s.pt")
model = YOLO(YOLO_MODEL_PATH)   # configurable via YOLO_MODEL env var (e.g. yolov8n.pt for low-RAM hosts)

CONF_THRESHOLD  = 0.6        # slightly stricter
PERSON_CLASS_ID = 0
PHONE_CLASS_ID  = 67


def check_phone_and_person(frame):
    """
    Detects phones and multiple persons in a frame.

    Args:
        frame: Current video frame (numpy array)

    Returns:
        violation (bool)
        reasons   (list)
    """

    results = model(frame, verbose=False)

    person_count   = 0
    phone_detected = False
    reasons        = []

    for result in results:
        for box in result.boxes:
            cls_id     = int(box.cls)
            confidence = float(box.conf)

            if confidence < CONF_THRESHOLD:
                continue

            if cls_id == PERSON_CLASS_ID:
                person_count += 1

            if cls_id == PHONE_CLASS_ID:
                phone_detected = True

    if phone_detected:
        reasons.append("Phone Detected")

    if person_count > 1:
        reasons.append("Multiple Persons Detected")

    violation = len(reasons) > 0

    return violation, reasons