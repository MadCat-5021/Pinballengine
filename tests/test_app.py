"""Tests for the Pinballengine application lifecycle."""

from pinballengine.app import PinballApplication

def test_initial_state() -> None:
    """Verify that a new application is not running."""
    application = PinballApplication()
    assert application.is_running is False

def test_shutdown() -> None:
    """Verify that shutdown resets the running state."""
    application = PinballApplication()
    application.is_running = True
    application.shutdown()
    assert application.is_running is False

def test_run() -> None:
    """Verify that the initial application lifecycle completes."""
    application = PinballApplication()
    application.run()
    assert application.is_running is False

def test_dispatcher_initialization() -> None:
    """Verify that the application initializes an event dispatcher."""
    application = PinballApplication()
    assert application.dispatcher is not None

def test_application_event_processing() -> None:
    """Verify that the application processes queued events."""
    from pinballengine.core.events import SwitchClosed
    application = PinballApplication()
    received = []
    application.dispatcher.subscribe(SwitchClosed, received.append)
    application.dispatcher.publish(SwitchClosed(switch_id="test_switch"))
    application.process_events()
    assert len(received) == 1
    assert received[0].switch_id == "test_switch"