"""Phase 5b test: storage-cap recycling deletes oldest-first down to the low-water mark.

Run: python -m tests.test_retention   (from server/)
"""
import os
import tempfile
import time

from app.retention import StorageManager

_fail = 0


def check(label, got, want):
    global _fail
    ok = got == want
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: got={got} want={want}")
    if not ok:
        _fail += 1


def test_recycle_oldest_first():
    d = tempfile.mkdtemp()
    # 10 files x 1 MB = 10 MB. Quota 8 MB, high 80% (6.4), low 50% (4.0).
    for i in range(10):
        p = os.path.join(d, f"snap_{i:02d}.jpg")
        with open(p, "wb") as f:
            f.write(b"\0" * (1024 * 1024))
        os.utime(p, (time.time() + i, time.time() + i))  # snap_00 oldest ... snap_09 newest

    sm = StorageManager({"retention": {
        "snapshot_dir": d, "quota_mb": 8, "high_water_pct": 80, "low_water_pct": 50,
    }})
    res = sm.sweep_once()

    remaining = sorted(os.listdir(d))
    total_mb = sum(os.path.getsize(os.path.join(d, f)) for f in remaining) / (1024 * 1024)
    # 10MB > high(6.4) -> delete oldest until <= low(4.0): removes 6 oldest, keeps newest 4.
    check("removed 6 oldest", res["removed_cap"], 6)
    check("kept newest 4", remaining, ["snap_06.jpg", "snap_07.jpg", "snap_08.jpg", "snap_09.jpg"])
    check("under low-water (<=4MB)", total_mb <= 4.0, True)


def test_no_action_under_high_water():
    d = tempfile.mkdtemp()
    for i in range(3):  # 3 MB, well under quota
        with open(os.path.join(d, f"s{i}.jpg"), "wb") as f:
            f.write(b"\0" * (1024 * 1024))
    sm = StorageManager({"retention": {"snapshot_dir": d, "quota_mb": 8,
                                       "high_water_pct": 80, "low_water_pct": 50}})
    res = sm.sweep_once()
    check("nothing recycled under high-water", res["removed_cap"], 0)


if __name__ == "__main__":
    test_recycle_oldest_first()
    test_no_action_under_high_water()
    print("\nRESULT:", "ALL PASS" if _fail == 0 else f"{_fail} FAILURES")
    raise SystemExit(1 if _fail else 0)
