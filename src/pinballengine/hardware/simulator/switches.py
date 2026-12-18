"""Simulate physical pinball switches and publish state changes."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import SwitchClosed, SwitchOpened

class SwitchSimulator:
    """Manage virtual switch states and generate switch events."""
    def __init__(self, dispatcher: EventDispatcher) -> None:
        """Initialize the simulator with an event dispatcher."""
        self.dispatcher = dispatcher
        self._switches: dict[str, bool] = {}
    def register(self, switch_id: str) -> None:
        """Register a switch in its default open state."""
        if switch_id in self._switches:
            raise ValueError(f"Switch already registered: {switch_id}")
        self._switches[switch_id] = False
    def close(self, switch_id: str) -> None:
        """Close a switch and publish an event if its state changes."""
        self._set_state(switch_id, True)
    def open(self, switch_id: str) -> None:
        """Open a switch and publish an event if its state changes."""
        self._set_state(switch_id, False)
    def _set_state(self, switch_id: str, closed: bool) -> None:
        """Update a switch state and publish the corresponding event."""
        if switch_id not in self._switches:
            raise KeyError(f"Unknown switch: {switch_id}")
        if self._switches[switch_id] == closed:
            return
        self._switches[switch_id] = closed
        event = SwitchClosed(switch_id=switch_id) if closed else SwitchOpened(switch_id=switch_id)
        self.dispatcher.publish(event)
    def is_closed(self, switch_id: str) -> bool:
        """Return the current state of a registered switch."""
        if switch_id not in self._switches:
            raise KeyError(f"Unknown switch: {switch_id}")
        return self._switches[switch_id]
    @property
    def switch_count(self) -> int:
        """Return the number of registered switches."""
        return len(self._switches)