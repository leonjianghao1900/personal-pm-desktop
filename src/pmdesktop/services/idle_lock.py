"""Idle auto-lock controller. UI wires this to a QTimer and activity events."""

from __future__ import annotations

ALLOWED_IDLE_MINUTES = (0, 5, 15, 30)


def normalize_idle_minutes(value) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return 0
    return minutes if minutes in ALLOWED_IDLE_MINUTES else 0


class IdleLockController:
    """Tracks idle time without talking to the network or the database."""

    def __init__(self, timeout_minutes: int = 0):
        self.timeout_minutes = normalize_idle_minutes(timeout_minutes)
        self.locked = False
        self._elapsed_ms = 0

    @property
    def timeout_ms(self) -> int:
        return self.timeout_minutes * 60 * 1000

    @property
    def enabled(self) -> bool:
        return self.timeout_minutes > 0

    def set_timeout_minutes(self, minutes: int) -> None:
        self.timeout_minutes = normalize_idle_minutes(minutes)
        self._elapsed_ms = 0

    def note_activity(self) -> None:
        if not self.locked:
            self._elapsed_ms = 0

    def tick(self, delta_ms: int) -> bool:
        """Advance idle time. Returns True when the session should lock."""
        if self.locked or not self.enabled:
            return False
        self._elapsed_ms += max(int(delta_ms), 0)
        if self._elapsed_ms >= self.timeout_ms:
            self.locked = True
            return True
        return False

    def lock_now(self) -> None:
        self.locked = True

    def unlock(self) -> None:
        self.locked = False
        self._elapsed_ms = 0
