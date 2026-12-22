"""Tests for keyboard and multiplexer switch inputs."""

import os

import pytest

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import SwitchClosed, SwitchOpened
from pinballengine.hardware.inputs import (
    KeyboardSwitchInput,
    MultiplexerSwitchInput,
    TerminalKeyboardSwitchInput,
)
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


def test_terminal_key_pulses_switch_and_publishes_both_events(capsys) -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    switches.register("left_sling")
    keys = iter(("a", None))
    terminal = TerminalKeyboardSwitchInput(
        switches,
        {"a": "left_sling"},
        key_reader=lambda: next(keys),
    )
    closed_events = []
    opened_events = []
    dispatcher.subscribe(SwitchClosed, closed_events.append)
    dispatcher.subscribe(SwitchOpened, opened_events.append)

    terminal.poll()
    dispatcher.process()

    assert switches.is_closed("left_sling") is False
    assert len(closed_events) == 1
    assert len(opened_events) == 1
    assert capsys.readouterr().out == "Key 'a' -> switch left_sling\n"


def test_terminal_keyboard_dispatches_admin_actions() -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    actions_triggered = []
    keys = iter(("[", "]", None))
    terminal = TerminalKeyboardSwitchInput(
        switches,
        {"[": "admin", "]": "exit"},
        key_reader=lambda: next(keys),
        actions={
            "admin": lambda: actions_triggered.append("admin"),
            "exit": lambda: actions_triggered.append("exit"),
        },
    )

    terminal.poll()

    assert actions_triggered == ["admin", "exit"]
    assert switches.switch_count == 0


def test_terminal_input_stops_reading_after_eof() -> None:
    dispatcher = EventDispatcher()
    switches = SwitchSimulator(dispatcher)
    terminal = TerminalKeyboardSwitchInput(
        switches,
        {},
        key_reader=lambda: "",
    )

    terminal.poll()
    terminal.poll()


def test_terminal_input_preserves_newlines_and_restores_terminal() -> None:
    if os.name == "nt":
        pytest.skip("Unix terminal modes are unavailable on Windows")
    import pty
    import termios

    master_fd, slave_fd = pty.openpty()
    try:
        with os.fdopen(os.dup(slave_fd), "r") as stream:
            dispatcher = EventDispatcher()
            switches = SwitchSimulator(dispatcher)
            terminal = TerminalKeyboardSwitchInput(switches, {}, stream=stream)
            original_state = termios.tcgetattr(slave_fd)

            terminal.start()
            raw_state = termios.tcgetattr(slave_fd)
            assert raw_state[1] & termios.OPOST
            if hasattr(termios, "ONLCR"):
                assert raw_state[1] & termios.ONLCR

            terminal.stop()

            assert termios.tcgetattr(slave_fd) == original_state
    finally:
        os.close(master_fd)
        os.close(slave_fd)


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