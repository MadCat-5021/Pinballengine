"""Switch input adapters for keyboard and multiplexer hardware."""

import os
import sys
import time
from collections.abc import Callable, Mapping
from queue import Empty, SimpleQueue
from typing import Protocol, TextIO

from pinballengine.hardware.simulator.switches import SwitchSimulator


class MultiplexerReader(Protocol):
    """Read the selected channel from each physical multiplexer."""

    def select_channel(self, channel: int) -> None: ...

    def read_mux(self, mux: int) -> bool: ...

    def close(self) -> None: ...


class SwitchInputSource(Protocol):
    """Provide switch states to the application event loop."""

    def start(self) -> None: ...

    def poll(self) -> None: ...

    def stop(self) -> None: ...


class KeyboardSwitchInput:
    """Translate configured key presses and releases into switch changes."""

    def __init__(
        self,
        switches: SwitchSimulator,
        key_mapping: Mapping[str, str],
        actions: Mapping[str, Callable[[], None]] | None = None,
    ) -> None:
        self.switches = switches
        self._actions = dict(actions or {})
        self._key_mapping: dict[str, str] = {}
        for key, switch_id in key_mapping.items():
            normalized_key = key.strip().lower()
            if not normalized_key or normalized_key in self._key_mapping:
                raise ValueError(f"Invalid or duplicate keyboard key: {key}")
            if switch_id not in self._actions:
                switches.is_closed(switch_id)
            self._key_mapping[normalized_key] = switch_id
        self._pending: SimpleQueue[tuple[str, bool]] = SimpleQueue()
        self._listener = None

    def start(self) -> None:
        """Start listening for global keyboard events."""
        if self._listener is not None:
            return
        try:
            from pynput import keyboard
        except ImportError as error:
            raise RuntimeError("Keyboard input requires the 'pynput' optional dependency") from error
        self._listener = keyboard.Listener(
            on_press=lambda key: self.handle_key(key, True),
            on_release=lambda key: self.handle_key(key, False),
        )
        self._listener.start()

    def handle_key(self, key: object, pressed: bool) -> None:
        """Queue one key transition for processing on the application thread."""
        normalized_key = self._normalize_key(key)
        if normalized_key in self._key_mapping:
            self._pending.put((normalized_key, pressed))

    def poll(self) -> None:
        """Apply queued keyboard transitions to registered switches."""
        while True:
            try:
                key, pressed = self._pending.get_nowait()
            except Empty:
                return
            switch_id = self._key_mapping[key]
            action = self._actions.get(switch_id)
            if action is not None:
                if pressed:
                    action()
                continue
            if pressed:
                self.switches.close(switch_id)
            else:
                self.switches.open(switch_id)

    def stop(self) -> None:
        """Stop the keyboard listener if it was started."""
        if self._listener is not None:
            self._listener.stop()
            self._listener.join()
            self._listener = None

    @staticmethod
    def _normalize_key(key: object) -> str:
        if isinstance(key, str):
            return key.strip().lower()
        character = getattr(key, "char", None)
        if character:
            return character.lower()
        name = getattr(key, "name", None)
        return name.lower() if isinstance(name, str) else ""


class TerminalKeyboardSwitchInput:
    """Turn mapped terminal key presses into momentary switch events."""

    def __init__(
        self,
        switches: SwitchSimulator,
        key_mapping: Mapping[str, str],
        *,
        key_reader: Callable[[], str | None] | None = None,
        stream: TextIO | None = None,
        actions: Mapping[str, Callable[[], None]] | None = None,
    ) -> None:
        self.switches = switches
        self._actions = dict(actions or {})
        self._key_mapping: dict[str, str] = {}
        for key, switch_id in key_mapping.items():
            normalized_key = key.strip().lower()
            if len(normalized_key) != 1 or normalized_key in self._key_mapping:
                raise ValueError(f"Terminal keys must be unique single characters: {key}")
            if switch_id not in self._actions:
                switches.is_closed(switch_id)
            self._key_mapping[normalized_key] = switch_id
        self._key_reader = key_reader
        self._stream = stream or sys.stdin
        self._terminal_state = None
        self._terminal_fd: int | None = None

    def start(self) -> None:
        """Prepare non-blocking character input from the controlling terminal."""
        if self._key_reader is not None:
            return
        if os.name == "nt":
            import msvcrt

            self._key_reader = lambda: msvcrt.getwch() if msvcrt.kbhit() else None
        else:
            import select
            import termios
            import tty

            self._terminal_fd = self._stream.fileno()
            if self._stream.isatty():
                self._terminal_state = termios.tcgetattr(self._terminal_fd)
                tty.setraw(self._terminal_fd)
                raw_state = termios.tcgetattr(self._terminal_fd)
                raw_state[1] |= termios.OPOST | getattr(termios, "ONLCR", 0)
                termios.tcsetattr(self._terminal_fd, termios.TCSADRAIN, raw_state)

            def read_character() -> str | None:
                ready, _, _ = select.select([self._terminal_fd], [], [], 0)
                if not ready:
                    return None
                return os.read(self._terminal_fd, 1).decode("utf-8", errors="ignore")

            self._key_reader = read_character
        print("Keyboard ready: mapped keys pulse switches; press Ctrl+C to stop.", flush=True)

    def poll(self) -> None:
        """Process available key presses without blocking the event loop."""
        if self._key_reader is None:
            return
        while (key := self._key_reader()) is not None:
            if key == "":
                self._key_reader = lambda: None
                return
            if key == "\x03":
                raise KeyboardInterrupt
            switch_id = self._key_mapping.get(key.lower())
            if switch_id is not None:
                action = self._actions.get(switch_id)
                if action is not None:
                    print(f"Key {key!r} -> action {switch_id}", flush=True)
                    action()
                    continue
                print(f"Key {key!r} -> switch {switch_id}", flush=True)
                self.switches.close(switch_id)
                self.switches.open(switch_id)

    def stop(self) -> None:
        """Restore terminal settings after the app exits."""
        if self._terminal_state is not None and self._terminal_fd is not None:
            import termios

            termios.tcsetattr(self._terminal_fd, termios.TCSADRAIN, self._terminal_state)
            self._terminal_state = None


class MultiplexerSwitchInput:
    """Scan four 16-channel multiplexers and debounce their switch states."""

    def __init__(
        self,
        switches: SwitchSimulator,
        switch_config: list[dict],
        reader: MultiplexerReader,
        *,
        active_low: bool = True,
        clock_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self.switches = switches
        self.reader = reader
        self.active_low = active_low
        self._clock_ns = clock_ns
        self._switches_by_channel: dict[tuple[int, int], tuple[str, int]] = {}
        self._states: dict[str, bool] = {}
        self._candidates: dict[str, tuple[bool, int]] = {}
        for switch in switch_config:
            switch_id = switch["id"]
            mux = switch["mux"]
            channel = switch["channel"]
            switches.is_closed(switch_id)
            self._switches_by_channel[(mux, channel)] = (
                switch_id,
                switch["debounce_ms"] * 1_000_000,
            )
            self._states[switch_id] = switches.is_closed(switch_id)

    def start(self) -> None:
        """The GPIO reader is initialized when the adapter is constructed."""

    def poll(self) -> None:
        """Read every configured mux channel and publish stable transitions."""
        for channel in range(16):
            self.reader.select_channel(channel)
            sampled_at = self._clock_ns()
            for mux in range(4):
                config = self._switches_by_channel.get((mux, channel))
                if config is None:
                    continue
                switch_id, debounce_ns = config
                signal_high = self.reader.read_mux(mux)
                closed = not signal_high if self.active_low else signal_high
                self._accept_sample(switch_id, closed, debounce_ns, sampled_at)

    def _accept_sample(
        self,
        switch_id: str,
        closed: bool,
        debounce_ns: int,
        sampled_at: int,
    ) -> None:
        if closed == self._states[switch_id]:
            self._candidates.pop(switch_id, None)
            return
        candidate = self._candidates.get(switch_id)
        if candidate is None or candidate[0] != closed:
            self._candidates[switch_id] = (closed, sampled_at)
            return
        if sampled_at - candidate[1] < debounce_ns:
            return
        self._states[switch_id] = closed
        self._candidates.pop(switch_id, None)
        if closed:
            self.switches.close(switch_id)
        else:
            self.switches.open(switch_id)

    def stop(self) -> None:
        """Release the GPIO resources owned by the multiplexer reader."""
        self.reader.close()