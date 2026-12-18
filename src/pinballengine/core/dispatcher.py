"""Distribute application events to registered handlers."""

from collections import deque
from collections.abc import Callable
from pinballengine.core.events import Event

EventHandler = Callable[[Event], None]

class EventDispatcher:
    """Manage event subscriptions and queued event processing."""
    def __init__(self) -> None:
        """Initialize subscriptions and the event queue."""
        self._handlers: dict[type[Event], list[EventHandler]] = {}
        self._queue: deque[Event] = deque()
        self._processing = False
    def subscribe(self, event_type: type[Event], handler: EventHandler) -> None:
        """Register a handler for an event type."""
        handlers = self._handlers.setdefault(event_type, [])
        if handler not in handlers:
            handlers.append(handler)
    def unsubscribe(self, event_type: type[Event], handler: EventHandler) -> None:
        """Remove a previously registered handler."""
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)
    def publish(self, event: Event) -> None:
        """Add an event to the processing queue."""
        self._queue.append(event)
    def process(self) -> None:
        """Process queued events in their arrival order."""
        if self._processing:
            return
        self._processing = True
        try:
            while self._queue:
                event = self._queue.popleft()
                for handler in tuple(self._handlers.get(type(event), [])):
                    handler(event)
        finally:
            self._processing = False
    @property
    def pending_count(self) -> int:
        """Return the number of queued events."""
        return len(self._queue)