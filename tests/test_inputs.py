"""Tests for keyboard and multiplexer switch inputs."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import SwitchClosed, SwitchOpened
from pinballengine.hardware.inputs import KeyboardSwitchInput, MultiplexerSwitchInput
from pinballengine.hardware.simulator.switches import SwitchSimulator


class FakeMuxReader:
    def __init__(self) -> None:
        self.channel = 0
        self.levels: dict[tuple[int, int], bool] = {}
        self.closed = False

    def select_channel(self, channel: int) -> None:
        self.channel = channel

    def read_mux(self, mux: int) -> bool:
        return self.levels.get((mux, self.channel), True)

    def close(self) -> None:
        self.closed = True


def test_keyboard_key_transitions_publish_switch_events() -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    switches.register("left_sling")
    keyboard = KeyboardSwitchInput(switches, {"A": "left_sling"})
    closed_events = []
    opened_events = []
    dispatcher.subscribe(SwitchClosed, closed_events.append)
    dispatcher.subscribe(SwitchOpened, opened_events.append)

    keyboard.handle_key("a", True)
    keyboard.poll()
    keyboard.handle_key("a", False)
    keyboard.poll()
    dispatcher.process()

    assert switches.is_closed("left_sling") is False
    assert len(closed_events) == 1
    assert len(opened_events) == 1


def test_multiplexer_input_debounces_active_low_switch() -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    switches.register("left_sling")
    reader = FakeMuxReader()
    now_ns = 0
    mux_input = MultiplexerSwitchInput(
        switches,
        [{"id": "left_sling", "mux": 0, "channel": 0, "debounce_ms": 5}],
        reader,
        clock_ns=lambda: now_ns,
    )
    received = []
    dispatcher.subscribe(SwitchClosed, received.append)

    reader.levels[(0, 0)] = False
    mux_input.poll()
    assert switches.is_closed("left_sling") is False
    now_ns = 5_000_000
    mux_input.poll()
    dispatcher.process()

    assert switches.is_closed("left_sling") is True
    assert len(received) == 1


def test_multiplexer_input_scans_four_muxes_and_releases_reader() -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    reader = FakeMuxReader()
    mux_input = MultiplexerSwitchInput(switches, [], reader)

    mux_input.poll()
    mux_input.stop()

    assert reader.closed is True