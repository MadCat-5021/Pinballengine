"""GPIO Zero adapter for four CD74HC4067 multiplexer boards."""

import time
from collections.abc import Sequence


class RaspberryPiMuxReader:
    """Control shared address pins and read four mux signal pins."""

    def __init__(
        self,
        select_pins: Sequence[int],
        mux_pins: Sequence[int],
        *,
        active_low: bool = True,
        settle_time_us: int = 10,
    ) -> None:
        if len(select_pins) != 4 or len(mux_pins) != 4:
            raise ValueError("Exactly four select pins and four mux signal pins are required")
        if set(select_pins) & set(mux_pins):
            raise ValueError("Select pins and mux signal pins must be distinct")
        try:
            from gpiozero import DigitalInputDevice, OutputDevice
        except ImportError as error:
            raise RuntimeError("Raspberry Pi input requires the 'gpiozero' optional dependency") from error
        self._select_outputs = [OutputDevice(pin, initial_value=False) for pin in select_pins]
        self._mux_inputs = [DigitalInputDevice(pin, pull_up=active_low) for pin in mux_pins]
        self._settle_time = settle_time_us / 1_000_000

    def select_channel(self, channel: int) -> None:
        """Set the shared four-bit address for a mux channel."""
        for bit, output in enumerate(self._select_outputs):
            output.value = bool(channel & (1 << bit))
        if self._settle_time:
            time.sleep(self._settle_time)

    def read_mux(self, mux: int) -> bool:
        """Return the electrical HIGH/LOW level on a mux signal pin."""
        value = bool(self._mux_inputs[mux].value)
        return not value if self._mux_inputs[mux].pull_up else value

    def close(self) -> None:
        """Release all GPIO devices."""
        for device in (*self._select_outputs, *self._mux_inputs):
            device.close()