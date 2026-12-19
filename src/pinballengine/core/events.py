"""Define events used by the Pinballengine event system."""

from dataclasses import dataclass, field
from time import monotonic_ns

@dataclass(frozen=True)
class Event:
    """Base class for all application events."""
    timestamp_ns: int = field(default_factory=monotonic_ns, kw_only=True)

@dataclass(frozen=True)
class SwitchClosed(Event):
    """Represent a switch activation."""
    switch_id: str

@dataclass(frozen=True)
class SwitchOpened(Event):
    """Represent a switch release."""
    switch_id: str

@dataclass(frozen=True)
class GroupCompleted(Event):
    """Represent completion of an ALL or SEQUENCE group."""
    group_id: str

@dataclass(frozen=True)
class SequenceFailed(Event):
    """Represent failure of a SEQUENCE group."""
    group_id: str
    reason: str