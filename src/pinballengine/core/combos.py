"""Recognize ordered combos of completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import ComboCompleted, GroupCompleted


class ComboEngine:
    """Track progress through configured group combos."""

    def __init__(self, dispatcher: EventDispatcher, combos: list[dict]) -> None:
        self.dispatcher = dispatcher
        self.combos = combos
        self._progress = {combo["id"]: 0 for combo in combos}
        self._started_at_ns: dict[str, int | None] = {
            combo["id"]: None for combo in combos
        }
        self._streak_counts = {combo["id"]: 0 for combo in combos}
        self._last_completed_at_ns: dict[str, int | None] = {
            combo["id"]: None for combo in combos
        }
        dispatcher.subscribe(GroupCompleted, self.on_group_completed)

    def on_group_completed(self, event: GroupCompleted) -> None:
        """Advance matching combos and reset any interrupted combo attempt."""
        for combo in self.combos:
            combo_id = combo["id"]
            groups = combo["groups"]
            progress = self._progress[combo_id]
            started_at_ns = self._started_at_ns[combo_id]
            window_ns = combo["window_ms"] * 1_000_000
            streak_window_ns = combo["streak_window_ms"] * 1_000_000

            if (
                progress
                and started_at_ns is not None
                and event.timestamp_ns - started_at_ns >= window_ns
            ):
                self._reset_attempt(combo_id)
                self._reset_streak(combo_id)
                progress = 0

            if progress == 0:
                if event.group_id == groups[0]:
                    last_completed = self._last_completed_at_ns[combo_id]
                    if (
                        last_completed is not None
                        and event.timestamp_ns - last_completed >= streak_window_ns
                    ):
                        self._reset_streak(combo_id)
                    self._progress[combo_id] = 1
                    self._started_at_ns[combo_id] = event.timestamp_ns
                else:
                    self._reset_streak(combo_id)
                continue

            if event.group_id == groups[progress]:
                progress += 1
                if progress == len(groups):
                    last_completed = self._last_completed_at_ns[combo_id]
                    if (
                        last_completed is not None
                        and event.timestamp_ns - last_completed < streak_window_ns
                    ):
                        self._streak_counts[combo_id] += 1
                    else:
                        self._streak_counts[combo_id] = 1
                    streak_count = self._streak_counts[combo_id]
                    self._reset_attempt(combo_id)
                    self._last_completed_at_ns[combo_id] = event.timestamp_ns
                    self.dispatcher.publish(
                        ComboCompleted(combo_id=combo_id, streak_count=streak_count)
                    )
                else:
                    self._progress[combo_id] = progress
            else:
                self._reset_attempt(combo_id)
                self._reset_streak(combo_id)
                if event.group_id == groups[0]:
                    self._progress[combo_id] = 1
                    self._started_at_ns[combo_id] = event.timestamp_ns

    def expire_combos(self, now_ns: int) -> None:
        """Clear incomplete combo attempts after their time window."""
        for combo in self.combos:
            combo_id = combo["id"]
            started_at_ns = self._started_at_ns[combo_id]
            last_completed_at_ns = self._last_completed_at_ns[combo_id]
            streak_window_ns = combo["streak_window_ms"] * 1_000_000
            if (
                self._progress[combo_id]
                and started_at_ns is not None
                and now_ns - started_at_ns >= combo["window_ms"] * 1_000_000
            ):
                self._reset_attempt(combo_id)
                self._reset_streak(combo_id)
            elif (
                self._streak_counts[combo_id]
                and last_completed_at_ns is not None
                and now_ns - last_completed_at_ns >= streak_window_ns
            ):
                self._reset_streak(combo_id)

    def _reset_attempt(self, combo_id: str) -> None:
        self._progress[combo_id] = 0
        self._started_at_ns[combo_id] = None

    def _reset_streak(self, combo_id: str) -> None:
        self._streak_counts[combo_id] = 0
        self._last_completed_at_ns[combo_id] = None