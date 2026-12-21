"""Track repeated completions of individual groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, GroupStreakAdvanced


class GroupStreakEngine:
    """Publish streak events when a configured group repeats in time."""

    def __init__(self, dispatcher: EventDispatcher, groups: list[dict]) -> None:
        self.dispatcher = dispatcher
        self._streak_windows_ns = {
            group["id"]: group["streak_window_ms"] * 1_000_000
            for group in groups
            if "streak_window_ms" in group
        }
        self._streak_counts = {group_id: 0 for group_id in self._streak_windows_ns}
        self._last_completed_at_ns: dict[str, int | None] = {
            group_id: None for group_id in self._streak_windows_ns
        }
        dispatcher.subscribe(GroupCompleted, self.on_group_completed)

    def on_group_completed(self, event: GroupCompleted) -> None:
        """Advance the matching group streak and reset it on other groups."""
        for group_id in self._streak_counts:
            if group_id != event.group_id:
                self._reset(group_id)

        if event.group_id not in self._streak_counts:
            return

        last_completed_at_ns = self._last_completed_at_ns[event.group_id]
        if (
            last_completed_at_ns is not None
            and event.timestamp_ns - last_completed_at_ns < self._streak_windows_ns[event.group_id]
        ):
            self._streak_counts[event.group_id] += 1
            self.dispatcher.publish(
                GroupStreakAdvanced(
                    group_id=event.group_id,
                    streak_count=self._streak_counts[event.group_id],
                )
            )
        else:
            self._streak_counts[event.group_id] = 1
        self._last_completed_at_ns[event.group_id] = event.timestamp_ns

    def expire_streaks(self, now_ns: int) -> None:
        """Reset streaks whose inactivity window has elapsed."""
        for group_id, last_completed_at_ns in self._last_completed_at_ns.items():
            if (
                self._streak_counts[group_id]
                and last_completed_at_ns is not None
                and now_ns - last_completed_at_ns >= self._streak_windows_ns[group_id]
            ):
                self._reset(group_id)

    def _reset(self, group_id: str) -> None:
        self._streak_counts[group_id] = 0
        self._last_completed_at_ns[group_id] = None