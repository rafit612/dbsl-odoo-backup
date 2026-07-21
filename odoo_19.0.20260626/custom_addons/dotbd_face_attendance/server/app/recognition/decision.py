"""The attendance decision brain — pure Python, no heavy deps, unit-testable.

Guarantees the core requirement: check IN on arrival, check OUT on leaving, and do NOTHING
while a known person merely moves around inside the covered area. Three pluggable strategies
(presence-timeout / entry-exit cameras / line-crossing) sit on top of one shared
PresenceStateMachine, and a CompositeDecider can layer them per client.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Action(str, Enum):
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    IGNORE = "ignore"


class State(str, Enum):
    INSIDE = "inside"
    OUTSIDE = "outside"


@dataclass
class Sighting:
    """One recognized appearance of a known identity, fed to a decider."""
    identity_id: int
    ts: float                       # epoch seconds
    camera_id: str
    camera_role: str = "area"       # entry | exit | area
    direction: str | None = None    # "in" | "out" | None (from line-crossing)


@dataclass
class _Presence:
    state: State = State.OUTSIDE
    last_seen: float = 0.0
    last_camera: str | None = None
    last_action_ts: float = 0.0


class PresenceStateMachine:
    """Tracks INSIDE/OUTSIDE per identity and debounces transitions.

    `cooldown_s` prevents a burst of frames from producing multiple check-ins; a person
    already INSIDE who is seen again just refreshes last_seen (→ IGNORE).
    """

    def __init__(self, cooldown_s: float = 120.0):
        self.cooldown_s = cooldown_s
        self._by_id: dict[int, _Presence] = {}

    def get(self, identity_id: int) -> _Presence:
        return self._by_id.setdefault(identity_id, _Presence())

    def _cooling_down(self, p: _Presence, ts: float) -> bool:
        return (ts - p.last_action_ts) < self.cooldown_s

    def enter(self, s: Sighting) -> Action:
        p = self.get(s.identity_id)
        p.last_seen, p.last_camera = s.ts, s.camera_id
        if p.state == State.INSIDE or self._cooling_down(p, s.ts):
            return Action.IGNORE
        p.state, p.last_action_ts = State.INSIDE, s.ts
        return Action.CHECK_IN

    def leave(self, s: Sighting) -> Action:
        p = self.get(s.identity_id)
        p.last_seen, p.last_camera = s.ts, s.camera_id
        if p.state == State.OUTSIDE or self._cooling_down(p, s.ts):
            return Action.IGNORE
        p.state, p.last_action_ts = State.OUTSIDE, s.ts
        return Action.CHECK_OUT

    def timed_out_identities(self, now: float, exit_timeout_s: float) -> list[int]:
        """Identities that are INSIDE but haven't been seen for exit_timeout_s."""
        return [
            i for i, p in self._by_id.items()
            if p.state == State.INSIDE and (now - p.last_seen) >= exit_timeout_s
        ]


class AttendanceDecider:
    """Strategy interface: turn a Sighting into an Action."""

    def decide(self, s: Sighting) -> Action:  # pragma: no cover - interface
        raise NotImplementedError


class PresenceTimeoutDecider(AttendanceDecider):
    """One camera per area. First sighting → check-in; seen again → ignore; not seen for
    `exit_timeout_s` → auto check-out (call sweep() periodically)."""

    def __init__(self, psm: PresenceStateMachine, exit_timeout_s: float = 600.0):
        self.psm = psm
        self.exit_timeout_s = exit_timeout_s

    def decide(self, s: Sighting) -> Action:
        return self.psm.enter(s)

    def sweep(self, now: float) -> list[tuple[int, Action]]:
        out = []
        for identity_id in self.psm.timed_out_identities(now, self.exit_timeout_s):
            p = self.psm.get(identity_id)
            p.state, p.last_action_ts = State.OUTSIDE, now
            out.append((identity_id, Action.CHECK_OUT))
        return out


class EntryExitCameraDecider(AttendanceDecider):
    """Camera role decides: entry → check-in, exit → check-out, area → treat as presence."""

    def __init__(self, psm: PresenceStateMachine):
        self.psm = psm

    def decide(self, s: Sighting) -> Action:
        if s.camera_role == "entry":
            return self.psm.enter(s)
        if s.camera_role == "exit":
            return self.psm.leave(s)
        return self.psm.enter(s)


class LineCrossingDecider(AttendanceDecider):
    """Single camera; the crossing direction (set by the vision layer) decides in vs out."""

    def __init__(self, psm: PresenceStateMachine):
        self.psm = psm

    def decide(self, s: Sighting) -> Action:
        if s.direction == "in":
            return self.psm.enter(s)
        if s.direction == "out":
            return self.psm.leave(s)
        return Action.IGNORE


class CompositeDecider(AttendanceDecider):
    """Layer strategies: the first non-IGNORE wins (e.g. line-crossing primary, presence
    fallback). Order matters — most specific first."""

    def __init__(self, deciders: list[AttendanceDecider] = None):
        self.deciders = deciders or []

    def decide(self, s: Sighting) -> Action:
        for d in self.deciders:
            action = d.decide(s)
            if action != Action.IGNORE:
                return action
        return Action.IGNORE


def build_decider(mode: str, psm: PresenceStateMachine, **kw) -> AttendanceDecider:
    """Factory keyed by face.camera.decision_mode."""
    if mode == "presence_timeout":
        return PresenceTimeoutDecider(psm, exit_timeout_s=kw.get("exit_timeout_s", 600.0))
    if mode == "entry_exit":
        return EntryExitCameraDecider(psm)
    if mode == "line_crossing":
        return LineCrossingDecider(psm)
    if mode == "composite":
        return CompositeDecider([LineCrossingDecider(psm), EntryExitCameraDecider(psm)])
    raise ValueError(f"unknown decision mode: {mode}")
