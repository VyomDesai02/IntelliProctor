import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from database import Base

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def ist_now():
    """Returns naive datetime representing current Indian Standard Time (UTC+05:30)."""
    return datetime.datetime.now(IST).replace(tzinfo=None)

class Session(Base):
    """
    Represents an active or completed exam proctoring session for a student.
    """
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    student_name = Column(String, nullable=False)
    exam_id = Column(String, nullable=False)
    start_time = Column(DateTime, default=ist_now, nullable=False)
    end_time = Column(DateTime, nullable=True)
    final_score = Column(Integer, default=0, nullable=False)
    terminated = Column(Boolean, default=False, nullable=False)

    # Creates a relationship to the Violation model.
    # cascade="all, delete-orphan" ensures that deleting a session also deletes its violations.
    violations = relationship("Violation", back_populates="session", cascade="all, delete-orphan")


class Violation(Base):
    """
    Represents an individual violation event detected by the AI proctor.
    """
    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    status = Column(String, nullable=False)          # 'Suspicious' or 'Violation'
    score = Column(Integer, nullable=False)           # The cumulative score at the time of the violation
    reasons = Column(String, nullable=False)          # Comma-separated reasons, e.g., 'Phone Detected, Face Missing'
    timestamp = Column(DateTime, default=ist_now, nullable=False)
    snapshot_path = Column(String, nullable=True)     # Path to saved JPEG frame showing the violation

    # Relationship to link back to the parent session.
    session = relationship("Session", back_populates="violations")


# --- SQLAlchemy Lifecycle Event Listeners ---
import os
from sqlalchemy import event

@event.listens_for(Violation, 'after_delete')
def receive_after_delete(mapper, connection, target):
    """
    Automatically deletes the saved JPEG snapshot file from the local file system
    when a Violation row is deleted (including cascade session deletions).
    """
    if target.snapshot_path:
        try:
            if os.path.exists(target.snapshot_path):
                os.remove(target.snapshot_path)
                print(f"    [Cleanup] Deleted orphan snapshot file from disk: {target.snapshot_path}")
        except Exception as e:
            print(f"    [Cleanup Error] Failed to delete snapshot file {target.snapshot_path}: {e}")

