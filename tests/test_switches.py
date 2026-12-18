"""Test simulated pinball switch behavior."""

import pytest
from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import SwitchClosed, SwitchOpened
from pinballengine.hardware.simulator.switches import SwitchSimulator

def test_switch_registration() -> None:
    """Verify that switches are registered in the open state."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    simulator.register("left_sling")
    assert simulator.switch_count == 1
    assert simulator.is_closed("left_sling") is False

def test_switch_close() -> None:
    """Verify that closing a switch generates a SwitchClosed event."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    simulator.register("left_sling")
    simulator.close("left_sling")
    dispatcher.process()
    assert simulator.is_closed("left_sling") is True
    assert len(received) == 1
    assert received[0].switch_id == "left_sling"

def test_switch_open() -> None:
    """Verify that opening a switch generates a SwitchOpened event."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    received = []
    dispatcher.subscribe(SwitchOpened, received.append)
    simulator.register("left_sling")
    simulator.close("left_sling")
    simulator.open("left_sling")
    dispatcher.process()
    assert simulator.is_closed("left_sling") is False
    assert len(received) == 1

def test_duplicate_state() -> None:
    """Verify that repeated states do not generate duplicate events."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)
    simulator.register("left_sling")
    simulator.close("left_sling")
    simulator.close("left_sling")
    dispatcher.process()
    assert len(received) == 1

def test_unknown_switch() -> None:
    """Verify that unknown switches cannot be activated."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    with pytest.raises(KeyError):
        simulator.close("unknown_switch")

def test_duplicate_registration() -> None:
    """Verify that a switch cannot be registered twice."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    simulator.register("left_sling")
    with pytest.raises(ValueError):
        simulator.register("left_sling")

def test_multiple_switches() -> None:
    """Verify that multiple switches maintain independent states."""
    dispatcher = EventDispatcher()
    simulator = SwitchSimulator(dispatcher)
    simulator.register("left_sling")
    simulator.register("right_sling")
    simulator.close("left_sling")
    assert simulator.is_closed("left_sling") is True
    assert simulator.is_closed("right_sling") is False