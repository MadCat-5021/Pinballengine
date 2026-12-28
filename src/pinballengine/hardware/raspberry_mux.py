"""lgpio adapter for four CD74HC4067 multiplexer boards on a Raspberry Pi 4."""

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
        if len(set(select_pins) | set(mux_pins)) != 8:
            raise ValueError("Select pins and mux signal pins must all be distinct")
        try:
            import lgpio
        except ImportError as error:
            raise RuntimeError("Raspberry Pi input requires the 'lgpio' optional dependency") from error
        self._gpio = lgpio
        self._select_pins = tuple(select_pins)
        self._mux_pins = tuple(mux_pins)
        self._settle_time = settle_time_us / 1_000_000
        self._handle = lgpio.gpiochip_open(0)
        try:
            for pin in self._select_pins:
                lgpio.gpio_claim_output(self._handle, pin, 0)
            pull = lgpio.SET_PULL_UP if active_low else lgpio.SET_PULL_DOWN
            for pin in self._mux_pins:
                lgpio.gpio_claim_input(self._handle, pin, pull)
        except BaseException:
            lgpio.gpiochip_close(self._handle)
            raise

    def select_channel(self, channel: int) -> None:
        """Set the shared four-bit address for a mux channel."""
        if not 0 <= channel < 16:
            raise ValueError("Mux channel must be between 0 and 15")
        for bit, pin in enumerate(self._select_pins):
            self._gpio.gpio_write(self._handle, pin, int(bool(channel & (1 << bit))))
        if self._settle_time:
            time.sleep(self._settle_time)

    def read_mux(self, mux: int) -> bool:
        """Return the electrical HIGH/LOW level on a mux signal pin."""
        if not 0 <= mux < 4:
            raise ValueError("Mux number must be between 0 and 3")
        return bool(self._gpio.gpio_read(self._handle, self._mux_pins[mux]))

    def close(self) -> None:
        """Release the GPIO chip and its claimed pins."""
        if self._handle is not None:
            self._gpio.gpiochip_close(self._handle)
            self._handle = None