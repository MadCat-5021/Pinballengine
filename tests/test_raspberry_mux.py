"""Tests for the Raspberry Pi multiplexer GPIO adapter."""

import sys
from types import SimpleNamespace

import pytest

from pinballengine.hardware.raspberry_mux import RaspberryPiMuxReader


class FakeOutputDevice:
    """Simulate a GPIO output pin."""

    instances = []

    def __init__(self, pin, initial_value=False):
        self.pin = pin
        self.value = initial_value
        self.closed = False
        self.instances.append(self)

    def close(self):
        self.closed = True


class FakeDigitalInputDevice:
    """Simulate a GPIO input with gpiozero polarity behavior."""

    instances = []

    def __init__(self, pin, pull_up=False):
        self.pin = pin
        self.pull_up = pull_up
        self.electrical_high = bool(pull_up)
        self.closed = False
        self.instances.append(self)

    @property
    def value(self):
        return (
            not self.electrical_high
            if self.pull_up
            else self.electrical_high
        )

    def close(self):
        self.closed = True


@pytest.fixture
def fake_gpio(monkeypatch):
    """Replace gpiozero with fake GPIO devices."""
    FakeOutputDevice.instances.clear()
    FakeDigitalInputDevice.instances.clear()

    fake_module = SimpleNamespace(
        OutputDevice=FakeOutputDevice,
        DigitalInputDevice=FakeDigitalInputDevice,
    )

    monkeypatch.setitem(sys.modules, "gpiozero", fake_module)
    return fake_module


def test_gpio_initialization(fake_gpio):
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23],
        [5, 6, 13, 19],
    )

    assert [device.pin for device in FakeOutputDevice.instances] == [
        17, 27, 22, 23
    ]

    assert [device.pin for device in FakeDigitalInputDevice.instances] == [
        5, 6, 13, 19
    ]

    assert all(device.pull_up for device in FakeDigitalInputDevice.instances)

    reader.close()


def test_channel_selection(fake_gpio):
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23],
        [5, 6, 13, 19],
        settle_time_us=0,
    )

    reader.select_channel(5)

    assert [device.value for device in FakeOutputDevice.instances] == [
        True, False, True, False
    ]

    reader.select_channel(15)

    assert all(device.value for device in FakeOutputDevice.instances)

    reader.close()


def test_active_low_signal_interpretation(fake_gpio):
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23],
        [5, 6, 13, 19],
        active_low=True,
    )

    mux = FakeDigitalInputDevice.instances[0]

    # Open switch: electrical HIGH.
    mux.electrical_high = True
    assert reader.read_mux(0) is True

    # Closed switch: electrical LOW.
    mux.electrical_high = False
    assert reader.read_mux(0) is False

    reader.close()


def test_gpio_resources_are_released(fake_gpio):
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23],
        [5, 6, 13, 19],
    )

    reader.close()

    assert all(device.closed for device in FakeOutputDevice.instances)
    assert all(device.closed for device in FakeDigitalInputDevice.instances)