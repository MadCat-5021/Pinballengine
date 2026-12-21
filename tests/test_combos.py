"""Tests for ordered group combos."""

from pinballengine.core.combos import ComboEngine
from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import ComboCompleted, GroupCompleted

COMBO = {
    "id": "left_ramp_alta_curva",
    "groups": ["left_ramp", "alta_curva"],
    "window_ms": 5000,
    "streak_window_ms": 8000,
    "bonus_score": 500,
    "repeat_bonus": 250,
}


def test_combo_completes_in_order_within_window() -> None:
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(ComboCompleted, completed.append)
    ComboEngine(
        dispatcher,
        [COMBO],
    )

    dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=5_999_999_999))
    dispatcher.process()

    assert [event.combo_id for event in completed] == ["left_ramp_alta_curva"]


def test_combo_resets_on_unrelated_group_and_can_restart() -> None:
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(ComboCompleted, completed.append)
    ComboEngine(
        dispatcher,
        [COMBO],
    )

    dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="gates", timestamp_ns=2_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=3_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=4_000_000_000))
    dispatcher.process()

    assert [event.combo_id for event in completed] == ["left_ramp_alta_curva"]


def test_combo_does_not_complete_at_or_after_window() -> None:
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(ComboCompleted, completed.append)
    ComboEngine(
        dispatcher,
        [COMBO],
    )

    dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=6_000_000_000))
    dispatcher.process()

    assert completed == []


def test_repeated_combo_increases_streak_linearly() -> None:
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(ComboCompleted, completed.append)
    ComboEngine(dispatcher, [COMBO])

    for start_ns in (1_000_000_000, 4_000_000_000):
        dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=start_ns))
        dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=start_ns + 1_000_000_000))
    dispatcher.process()

    assert [event.streak_count for event in completed] == [1, 2]


def test_unrelated_group_resets_completed_combo_streak() -> None:
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(ComboCompleted, completed.append)
    ComboEngine(dispatcher, [COMBO])

    for start_ns in (1_000_000_000, 4_000_000_000):
        dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=start_ns))
        dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=start_ns + 1_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="gates", timestamp_ns=6_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="left_ramp", timestamp_ns=7_000_000_000))
    dispatcher.publish(GroupCompleted(group_id="alta_curva", timestamp_ns=8_000_000_000))
    dispatcher.process()

    assert [event.streak_count for event in completed] == [1, 2, 1]