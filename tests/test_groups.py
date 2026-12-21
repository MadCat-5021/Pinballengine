"""Test ALL and SEQUENCE group recognition."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, SequenceFailed, SwitchClosed
from pinballengine.core.groups import GroupEngine

def test_all_group_completion() -> None:
    """Verify that all switches complete an ALL group regardless of order."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "gates", "type": "ALL", "switches": ["gate_1", "gate_2"]}])
    dispatcher.publish(SwitchClosed(switch_id="gate_2"))
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.process()
    assert [event.group_id for event in received] == ["gates"]

def test_all_group_ignores_unrelated_switches() -> None:
    """Verify that unrelated switches do not affect ALL progress."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "gates", "type": "ALL", "switches": ["gate_1", "gate_2"]}])
    dispatcher.publish(SwitchClosed(switch_id="orbit"))
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.publish(SwitchClosed(switch_id="gate_2"))
    dispatcher.process()
    assert len(received) == 1

def test_all_group_repeats_after_completion() -> None:
    """Verify that completion resets an ALL group for another cycle."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "gates", "type": "ALL", "switches": ["gate_1", "gate_2"]}])
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.publish(SwitchClosed(switch_id="gate_2"))
    dispatcher.publish(SwitchClosed(switch_id="gate_2"))
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.process()
    assert [event.group_id for event in received] == ["gates", "gates"]

def test_single_switch_all_group() -> None:
    """Verify that an ALL group with one switch completes immediately."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "gate", "type": "ALL", "switches": ["gate_1"]}])
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.process()
    assert len(received) == 1

def test_sequence_completion() -> None:
    """Verify that switches complete a SEQUENCE in exact order."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "right_ramp", "type": "SEQUENCE", "switches": ["right_ramp", "orbit_rear", "orbit_front"]}])
    dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
    dispatcher.publish(SwitchClosed(switch_id="orbit_rear"))
    dispatcher.publish(SwitchClosed(switch_id="orbit_front"))
    dispatcher.process()
    assert [event.group_id for event in received] == ["right_ramp"]

def test_sequence_wrong_switch_failure() -> None:
    """Verify that an unexpected switch invalidates a SEQUENCE."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SequenceFailed, received.append)
    GroupEngine(dispatcher, [{"id": "right_ramp", "type": "SEQUENCE", "switches": ["right_ramp", "orbit_rear", "orbit_front"]}])
    dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.process()
    assert received[0].group_id == "right_ramp"
    assert received[0].reason == "WRONG_SWITCH"

def test_sequence_rolls_back_on_entry_repeat() -> None:
    """Verify that activating the entry twice reports rollback."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SequenceFailed, received.append)
    GroupEngine(dispatcher, [{"id": "right_ramp", "type": "SEQUENCE", "switches": ["right_ramp", "orbit_rear", "orbit_front"]}])
    dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
    dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
    dispatcher.process()
    assert received[0].reason == "ROLLBACK"

def test_sequence_failure_does_not_start_new_attempt() -> None:
    """Verify that the failure event cannot start a new sequence."""
    dispatcher = EventDispatcher()
    completed = []
    dispatcher.subscribe(GroupCompleted, completed.append)
    GroupEngine(dispatcher, [{"id": "right_ramp", "type": "SEQUENCE", "switches": ["right_ramp", "orbit_rear", "orbit_front"]}])
    dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
    dispatcher.publish(SwitchClosed(switch_id="gate_1"))
    dispatcher.publish(SwitchClosed(switch_id="orbit_rear"))
    dispatcher.publish(SwitchClosed(switch_id="orbit_front"))
    dispatcher.process()
    assert completed == []

def test_sequence_repeats_after_completion() -> None:
    """Verify that a completed SEQUENCE resets for another cycle."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(GroupCompleted, received.append)
    GroupEngine(dispatcher, [{"id": "right_ramp", "type": "SEQUENCE", "switches": ["right_ramp", "orbit_rear", "orbit_front"]}])
    for _ in range(2):
        dispatcher.publish(SwitchClosed(switch_id="right_ramp"))
        dispatcher.publish(SwitchClosed(switch_id="orbit_rear"))
        dispatcher.publish(SwitchClosed(switch_id="orbit_front"))
    dispatcher.process()
    assert [event.group_id for event in received] == ["right_ramp", "right_ramp"]

def test_spinner_entry_repeats_refresh_timeout_and_complete_sequence() -> None:
    """Verify spinner rotations keep a timed sequence active."""
    dispatcher = EventDispatcher()
    completed = []
    failed = []
    dispatcher.subscribe(GroupCompleted, completed.append)
    dispatcher.subscribe(SequenceFailed, failed.append)
    GroupEngine(
        dispatcher,
        [{
            "id": "alta_curva",
            "type": "SEQUENCE",
            "switches": ["spinner", "orbit_right"],
            "completion_score": 1100,
            "timeout_ms": 1500,
            "entry_repeat_policy": "REFRESH_TIMEOUT",
        }],
    )

    dispatcher.publish(SwitchClosed(switch_id="spinner", timestamp_ns=1_000_000_000))
    dispatcher.publish(SwitchClosed(switch_id="spinner", timestamp_ns=2_000_000_000))
    dispatcher.publish(SwitchClosed(switch_id="orbit_right", timestamp_ns=3_000_000_000))
    dispatcher.process()

    assert [event.group_id for event in completed] == ["alta_curva"]
    assert failed == []

def test_spinner_sequence_times_out_after_last_rotation() -> None:
    """Verify a late next switch fails and cannot complete a stale sequence."""
    dispatcher = EventDispatcher()
    completed = []
    failed = []
    dispatcher.subscribe(GroupCompleted, completed.append)
    dispatcher.subscribe(SequenceFailed, failed.append)
    GroupEngine(
        dispatcher,
        [{
            "id": "alta_curva",
            "type": "SEQUENCE",
            "switches": ["spinner", "orbit_right"],
            "completion_score": 1100,
            "timeout_ms": 1500,
            "entry_repeat_policy": "REFRESH_TIMEOUT",
        }],
    )

    dispatcher.publish(SwitchClosed(switch_id="spinner", timestamp_ns=1_000_000_000))
    dispatcher.publish(SwitchClosed(switch_id="spinner", timestamp_ns=2_000_000_000))
    dispatcher.publish(SwitchClosed(switch_id="orbit_right", timestamp_ns=3_500_000_000))
    dispatcher.process()

    assert completed == []
    assert len(failed) == 1
    assert failed[0].reason == "TIMEOUT"

def test_spinner_sequence_expires_without_another_switch() -> None:
    """Verify timeout is emitted when time passes without another switch event."""
    dispatcher = EventDispatcher()
    failed = []
    dispatcher.subscribe(SequenceFailed, failed.append)
    engine = GroupEngine(
        dispatcher,
        [{
            "id": "alta_curva",
            "type": "SEQUENCE",
            "switches": ["spinner", "orbit_right"],
            "completion_score": 1100,
            "timeout_ms": 2000,
            "entry_repeat_policy": "REFRESH_TIMEOUT",
        }],
    )

    dispatcher.publish(SwitchClosed(switch_id="spinner", timestamp_ns=1_000_000_000))
    dispatcher.process()
    engine.expire_sequences(2_999_999_999)
    dispatcher.process()
    assert failed == []

    engine.expire_sequences(3_000_000_000)
    dispatcher.process()

    assert len(failed) == 1
    assert failed[0].reason == "TIMEOUT"