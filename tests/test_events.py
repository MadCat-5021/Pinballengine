"""Test event definitions and event dispatching."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import SwitchClosed, SwitchOpened

def test_event_creation() -> None:
    """Verify that switch events contain the expected data."""
    event = SwitchClosed(switch_id="left_sling")
    assert event.switch_id == "left_sling"
    assert event.timestamp_ns > 0

def test_event_subscription() -> None:
    """Verify that subscribed handlers receive events."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()
    assert len(received) == 1
    assert received[0].switch_id == "left_sling"

def test_multiple_subscribers() -> None:
    """Verify that multiple handlers receive the same event."""
    dispatcher = EventDispatcher()
    first = []
    second = []
    dispatcher.subscribe(SwitchClosed, first.append)
    dispatcher.subscribe(SwitchClosed, second.append)
    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()
    assert len(first) == 1
    assert len(second) == 1

def test_event_filtering() -> None:
    """Verify that handlers receive only subscribed event types."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    dispatcher.publish(SwitchOpened(switch_id="left_sling"))
    dispatcher.process()
    assert received == []

def test_event_order() -> None:
    """Verify that events are processed in publication order."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    dispatcher.publish(SwitchClosed(switch_id="switch_1"))
    dispatcher.publish(SwitchClosed(switch_id="switch_2"))
    dispatcher.publish(SwitchClosed(switch_id="switch_3"))
    dispatcher.process()
    assert [event.switch_id for event in received] == ["switch_1", "switch_2", "switch_3"]

def test_unsubscribe() -> None:
    """Verify that unsubscribed handlers stop receiving events."""
    dispatcher = EventDispatcher()
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    dispatcher.unsubscribe(SwitchClosed, received.append)
    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()
    assert received == []

def test_pending_count() -> None:
    """Verify that the queue reports its pending events."""
    dispatcher = EventDispatcher()
    dispatcher.publish(SwitchClosed(switch_id="switch_1"))
    dispatcher.publish(SwitchClosed(switch_id="switch_2"))
    assert dispatcher.pending_count == 2
    dispatcher.process()
    assert dispatcher.pending_count == 0

def test_events_published_during_processing() -> None:
    """Verify that newly published events are processed afterward."""
    dispatcher = EventDispatcher()
    received = []
    def handler(event) -> None:
        """Handle an event and publish a follow-up event."""
        received.append(event.switch_id)
        if event.switch_id == "switch_1":
            dispatcher.publish(SwitchClosed(switch_id="switch_2"))
    dispatcher.subscribe(SwitchClosed, handler)
    dispatcher.publish(SwitchClosed(switch_id="switch_1"))
    dispatcher.process()
    assert received == ["switch_1", "switch_2"]