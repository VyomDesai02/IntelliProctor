import os
import sys
import time
import numpy as np

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from ai.cheating_logic import ProctoringSession

def run_simulation_test():
    print("=== STARTING INTELLIPROCTOR AI DECAY SIMULATION TEST ===")
    
    # Create a mock blank frame for AI inputs (zeros matrix representing a black frame)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    session = ProctoringSession()
    
    # 1. Build initial score simulation
    print("[1] Building up initial cheating score...")
    session.total_score = 5
    session.last_violation_time = time.time()
    
    print(f"    Initial Score: {session.total_score}")
    print(f"    Last Violation Time: {session.last_violation_time}")
    
    # 2. Run frame at t = 0 (immediately after violation)
    print("\n[2] Simulating a clean frame at t = 0 (immediately after violation)...")
    res = session.analyze_frame(frame)
    print(f"    Score (expected 5): {res['score']}")
    assert res['score'] == 5
    
    # 3. Simulate clean behavior for 15 seconds (below the 20-second grace period)
    print("\n[3] Simulating 15 seconds of clean behavior (grace period not met)...")
    now = time.time()
    session.last_violation_time = now - 15.0  # Simulated 15s ago
    
    res = session.analyze_frame(frame)
    print(f"    Score (expected 5): {res['score']}")
    assert res['score'] == 5
    
    # 4. Simulate clean behavior for 22 seconds (grace period met, but first decay interval not reached)
    print("\n[4] Simulating 22 seconds of clean behavior (grace period met, but first decay interval not reached)...")
    session.last_violation_time = now - 22.0
    
    res = session.analyze_frame(frame)
    print(f"    Score (expected 5): {res['score']}")
    assert res['score'] == 5
    assert session.last_decay_time is not None
    
    # 5. Simulate 12 seconds passing since decay window opened (total 34 seconds since violation)
    print("\n[5] Simulating 32 seconds of clean behavior (12 seconds since decay window opened, should trigger first decay)...")
    session.last_decay_time = now - 12.0
    
    res = session.analyze_frame(frame)
    print(f"    Score (expected 4): {res['score']}")
    print(f"    Reasons logged: {res['reasons']}")
    assert res['score'] == 4
    assert "Good behavior score recovery (-1)" in res['reasons']
    
    # 6. Verify score decay stops at 0 and cleans up timers
    print("\n[6] Verifying score decays down to 0 and resets timers...")
    session.total_score = 1
    session.last_violation_time = now - 30.0
    session.last_decay_time = now - 12.0
    
    res = session.analyze_frame(frame)
    print(f"    Score (expected 0): {res['score']}")
    assert res['score'] == 0
    assert session.last_violation_time is None
    assert session.last_decay_time is None
    
    print("\n*** ALL AI DECAY SIMULATION TESTS PASSED SUCCESSFULLY! ***")

if __name__ == "__main__":
    run_simulation_test()
