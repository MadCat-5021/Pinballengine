"""Tests for the Pinballengine application lifecycle."""

import json

from pinballengine.core.events import SwitchClosed
from pinballengine.app import PinballApplication
from pinballengine.hardware.inputs import KeyboardSwitchInput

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

def test_keyboard_mode_routes_key_events_through_application(tmp_path, monkeypatch) -> None:
    """Verify that keyboard input reaches the app's normal switch events."""
    switch = {
        "id": "left_sling",
        "name": "Left Sling",
        "mux": 0,
        "channel": 0,
        "debounce_ms": 5,
        "type": "mechanical",
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"a": "left_sling"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(KeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="keyboard")
    application.initialize()
    received = []
    application.dispatcher.subscribe(SwitchClosed, received.append)

    application.input_source.handle_key("a", True)
    application.process_events()

    assert application.switches.is_closed("left_sling") is True
    assert len(received) == 1
    application.shutdown()