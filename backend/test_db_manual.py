import datetime
import os
import sys

# Ensure backend folder is in import path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import SessionLocal, engine
import models

def run_test():
    print("=== STARTING INTELLIPROCTOR DB TEST ===")
    
    # 1. Create tables
    print("[1] Creating database tables if they do not exist...")
    models.Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 2. Insert test session
        print("[2] Creating a dummy exam session...")
        test_session = models.Session(
            student_name="Jane Doe",
            exam_id="CSE-302-FINAL",
            start_time=models.ist_now(),
            final_score=0,
            terminated=False
        )
        db.add(test_session)
        db.commit()
        db.refresh(test_session)
        print(f"    Successfully created session. ID: {test_session.id}")

        # 3. Insert test violation & create dummy file
        print("[3] Adding a violation event linked to this session...")
        dummy_snapshot_path = "snapshots/session_test_phone.jpg"
        os.makedirs(os.path.dirname(dummy_snapshot_path), exist_ok=True)
        with open(dummy_snapshot_path, "w") as f:
            f.write("dummy-image-data")
        print(f"    Created dummy snapshot file at: {dummy_snapshot_path}")

        test_violation = models.Violation(
            session_id=test_session.id,
            status="Suspicious",
            score=5,
            reasons="Phone Detected, Looking Away",
            timestamp=models.ist_now(),
            snapshot_path=dummy_snapshot_path
        )
        db.add(test_violation)
        db.commit()
        db.refresh(test_violation)
        print(f"    Successfully created violation. ID: {test_violation.id}")

        # 4. Fetch and query data back
        print("[4] Querying the data back and verifying relationships...")
        fetched_session = db.query(models.Session).filter(models.Session.id == test_session.id).first()
        print(f"    Fetched Session Student: {fetched_session.student_name}")
        print(f"    Fetched Session Exam ID: {fetched_session.exam_id}")
        print(f"    Number of violations linked: {len(fetched_session.violations)}")
        for v in fetched_session.violations:
            print(f"      -> Violation ID {v.id}: Status: {v.status}, Reasons: {v.reasons}, Score: {v.score}")

        assert fetched_session.student_name == "Jane Doe"
        assert len(fetched_session.violations) == 1
        assert fetched_session.violations[0].status == "Suspicious"

        # 5. Verify Cascade Deletion
        print("[5] Verifying cascade deletion behavior...")
        db.delete(fetched_session)
        db.commit()

        # Check if the child violation is also deleted
        violation_count = db.query(models.Violation).filter(models.Violation.session_id == test_session.id).count()
        print(f"    Violations remaining for deleted session: {violation_count}")
        assert violation_count == 0

        # Check if the physical snapshot file was cleaned up from disk
        file_exists = os.path.exists(dummy_snapshot_path)
        print(f"    Snapshot file still exists on disk (should be False): {file_exists}")
        assert not file_exists, "Dummy snapshot file was not cleaned up from disk!"

        print("\n*** ALL DATABASE SCHEMA TESTS PASSED SUCCESSFULLY! ***")

    except AssertionError as e:
        print(f"\n[FAIL] Assertion check failed during verification: {e}")
    except Exception as e:
        print(f"\n[FAIL] Database check encountered an error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    run_test()
