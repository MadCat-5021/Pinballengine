"""Tests for repeated group-completion streaks."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, GroupStreakAdvanced
from pinballengine.core.streaks import GroupStreakEngine


def test_repeated_group_completions_advance_streak() -> None:
    dispatcher = EventDispatcher()
    advanced = []
    dispatcher.subscribe(GroupStreakAdvanced, advanced.append)
    GroupStreakEngine(
        dispatcher,
        [{"id": "right_ramp", "streak_window_ms": 8000, "repeat_bonus": 250}],
    )

    for timestamp_ns in (1_000_000_000, 4_000_000_000, 7_000_000_000):
        dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=timestamp_ns))
    dispatcher.process()

    assert [event.streak_count for event in advanced] == [2, 3]


def test_other_group_completion_resets_group_streak() -> None:
    dispatcher = EventDispatcher()
    advanced = []
    dispatcher.subscribe(GroupStreakAdvanced, advanced.append)
    GroupStreakEngine(
        dispatcher,
        [{"id": "right_ramp", "streak_window_ms": 8000, "repeat_bonus": 250}],
    )

    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="gates", timestamp_ns=2_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=3_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=4_000_000_000))
    dispatcher.process()

    assert [event.streak_count for event in advanced] == [2]


def test_streak_timeout_resets_count() -> None:
    dispatcher = EventDispatcher()
    advanced = []
    dispatcher.subscribe(GroupStreakAdvanced, advanced.append)
    engine = GroupStreakEngine(
        dispatcher,
        [{"id": "right_ramp", "streak_window_ms": 8000, "repeat_bonus": 250}],
    )

    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=2_000_000_000))
    dispatcher.process()
    engine.expire_streaks(10_000_000_000)
    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=11_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="right_ramp", timestamp_ns=12_000_000_000))
    dispatcher.process()

    assert [event.streak_count for event in advanced] == [2, 2]