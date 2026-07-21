"""Phase 4 tests: the attendance decision brain. Pure Python, no ML deps.

Run: python -m tests.test_decision   (from the server/ dir)
"""
from app.recognition.decision import (
    Action, PresenceStateMachine, Sighting, build_decider)

_fail = 0


def check(label, got, want):
    global _fail
    ok = got == want
    print(f"[{'PASS' if ok else 'FAIL'}] {label}: got={got} want={want}")
    if not ok:
        _fail += 1


def test_presence_timeout():
    psm = PresenceStateMachine(cooldown_s=120)
    d = build_decider("presence_timeout", psm, exit_timeout_s=600)
    t = 1000.0
    check("arrive->check_in", d.decide(Sighting(1, t, "cam")).value, "check_in")
    check("wander->ignore", d.decide(Sighting(1, t + 5, "cam")).value, "ignore")
    check("wander2->ignore", d.decide(Sighting(1, t + 200, "cam")).value, "ignore")
    swept = d.sweep(now=t + 1300)
    check("timeout->check_out", [(i, a.value) for i, a in swept], [(1, "check_out")])
    # genuine re-arrival AFTER cooldown -> check_in again
    check("re-enter->check_in", d.decide(Sighting(1, t + 2000, "cam")).value, "check_in")


def test_entry_exit():
    psm = PresenceStateMachine(cooldown_s=1)
    d = build_decider("entry_exit", psm)
    check("entry->check_in", d.decide(Sighting(2, 2000, "A", camera_role="entry")).value, "check_in")
    check("exit->check_out", d.decide(Sighting(2, 2100, "B", camera_role="exit")).value, "check_out")
    # re-tap same entry within nothing-changed -> already outside, so entry checks in again
    check("entry-again->check_in", d.decide(Sighting(2, 2200, "A", camera_role="entry")).value, "check_in")


def test_line_crossing():
    psm = PresenceStateMachine(cooldown_s=1)
    d = build_decider("line_crossing", psm)
    check("in->check_in", d.decide(Sighting(3, 3000, "C", direction="in")).value, "check_in")
    check("no-dir->ignore", d.decide(Sighting(3, 3050, "C", direction=None)).value, "ignore")
    check("out->check_out", d.decide(Sighting(3, 3100, "C", direction="out")).value, "check_out")


def test_no_double_checkin():
    psm = PresenceStateMachine(cooldown_s=120)
    d = build_decider("presence_timeout", psm, exit_timeout_s=600)
    first = d.decide(Sighting(4, 5000, "cam")).value
    dupes = [d.decide(Sighting(4, 5000 + i, "cam")).value for i in range(1, 10)]
    check("first->check_in", first, "check_in")
    check("burst-all-ignored", set(dupes), {"ignore"})


if __name__ == "__main__":
    test_presence_timeout()
    test_entry_exit()
    test_line_crossing()
    test_no_double_checkin()
    print("\nRESULT:", "ALL PASS" if _fail == 0 else f"{_fail} FAILURES")
    raise SystemExit(1 if _fail else 0)
