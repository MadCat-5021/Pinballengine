"""Recognize ALL and SEQUENCE switch groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    GroupCompleted,
    SequenceFailed,
    SwitchClosed,
)

class GroupEngine:
    """Track independent progress for configured switch groups."""
    def __init__(self, dispatcher: EventDispatcher, groups: list[dict]) -> None:
        """Initialize group state and subscribe to switch events."""
        self.dispatcher = dispatcher
        self.groups = groups
        self._all_progress: dict[str, set[str]] = {}
        self._sequence_progress: dict[str, int | None] = {}
        self._sequence_last_activity_ns: dict[str, int | None] = {}
        self._sequence_timeouts_ns: dict[str, int] = {}
        for group in groups:
            group_id = group["id"]
            if group["type"] == "ALL":
                self._all_progress[group_id] = set()
            else:
                self._sequence_progress[group_id] = None
                self._sequence_last_activity_ns[group_id] = None
                self._sequence_timeouts_ns[group_id] = group.get("timeout_ms", 0) * 1_000_000
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)
    def on_switch_closed(self, event: SwitchClosed) -> None:
        """Process one switch activation for every configured group."""
        for group in self.groups:
            if group["type"] == "ALL":
                self._process_all(group, event.switch_id)
            else:
                self._process_sequence(group, event)
    def _process_all(self, group: dict, switch_id: str) -> None:
        """Update progress for an ALL group."""
        group_id = group["id"]
        required = set(group["switches"])
        if switch_id not in required:
            return
        progress = self._all_progress[group_id]
        progress.add(switch_id)
        if progress == required:
            self._all_progress[group_id] = set()
            self.dispatcher.publish(GroupCompleted(group_id=group_id))
    def _process_sequence(self, group: dict, event: SwitchClosed) -> None:
        """Update progress for a SEQUENCE group."""
        group_id = group["id"]
        switches = group["switches"]
        progress = self._sequence_progress[group_id]
        last_activity_ns = self._sequence_last_activity_ns[group_id]
        timeout_ns = group.get("timeout_ms", 0) * 1_000_000
        if (
            progress is not None
            and timeout_ns
            and last_activity_ns is not None
            and event.timestamp_ns - last_activity_ns >= timeout_ns
        ):
            self._reset_sequence(group_id)
            self.dispatcher.publish(SequenceFailed(group_id=group_id, reason="TIMEOUT"))
            return
        if progress is None:
            if event.switch_id == switches[0]:
                self._sequence_progress[group_id] = 1
                self._sequence_last_activity_ns[group_id] = event.timestamp_ns
            return
        if event.switch_id == switches[0]:
            if group.get("entry_repeat_policy", "ROLLBACK") == "REFRESH_TIMEOUT":
                self._sequence_last_activity_ns[group_id] = event.timestamp_ns
                return
            self._reset_sequence(group_id)
            self.dispatcher.publish(SequenceFailed(group_id=group_id, reason="ROLLBACK"))
            return
        if event.switch_id != switches[progress]:
            self._reset_sequence(group_id)
            self.dispatcher.publish(SequenceFailed(group_id=group_id, reason="WRONG_SWITCH"))
            return
        if progress == len(switches) - 1:
            self._reset_sequence(group_id)
            self.dispatcher.publish(GroupCompleted(group_id=group_id))
            return
        self._sequence_progress[group_id] = progress + 1
        self._sequence_last_activity_ns[group_id] = event.timestamp_ns

    def _reset_sequence(self, group_id: str) -> None:
        self._sequence_progress[group_id] = None
        self._sequence_last_activity_ns[group_id] = None

    def expire_sequences(self, now_ns: int) -> None:
        """Reset timed-out sequences and publish their failure events."""
        for group_id, progress in self._sequence_progress.items():
            last_activity_ns = self._sequence_last_activity_ns[group_id]
            timeout_ns = self._sequence_timeouts_ns[group_id]
            if (
                progress is not None
                and timeout_ns
                and last_activity_ns is not None
                and now_ns - last_activity_ns >= timeout_ns
            ):
                self._reset_sequence(group_id)
                self.dispatcher.publish(SequenceFailed(group_id=group_id, reason="TIMEOUT"))