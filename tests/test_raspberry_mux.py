"""Tests for the Raspberry Pi multiplexer GPIO adapter."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from pinballengine.hardware.raspberry_mux import RaspberryPiMuxReader


@pytest.fixture
def fake_gpio(monkeypatch):
    """Replace lgpio with a fake GPIO chip."""
    fake = SimpleNamespace(
        SET_PULL_UP=1,
        SET_PULL_DOWN=2,
        gpiochip_open=Mock(return_value=42),
        gpiochip_close=Mock(),
        gpio_claim_output=Mock(),
        gpio_claim_input=Mock(),
        gpio_write=Mock(),
        gpio_read=Mock(),
    )
    monkeypatch.setitem(sys.modules, "lgpio", fake)
    return fake


@pytest.mark.parametrize("active_low, expected_pull", [(True, 1), (False, 2)])
def test_gpio_initialization(fake_gpio, active_low, expected_pull):
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23], [5, 6, 13, 19], active_low=active_low
    )

    fake_gpio.gpiochip_open.assert_called_once_with(0)
    assert fake_gpio.gpio_claim_output.call_args_list == [
        call(42, pin, 0) for pin in [17, 27, 22, 23]
    ]
    assert fake_gpio.gpio_claim_input.call_args_list == [
        call(42, pin, expected_pull) for pin in [5, 6, 13, 19]
    ]
    reader.close()


def test_channel_selection(fake_gpio):
    reader = RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19], settle_time_us=0)

    reader.select_channel(5)
    assert fake_gpio.gpio_write.call_args_list == [
        call(42, 17, 1), call(42, 27, 0), call(42, 22, 1), call(42, 23, 0)
    ]

    fake_gpio.gpio_write.reset_mock()
    reader.select_channel(15)
    assert fake_gpio.gpio_write.call_args_list == [
        call(42, pin, 1) for pin in [17, 27, 22, 23]
    ]
    reader.close()


def test_channel_settles_after_selection(fake_gpio, monkeypatch):
    sleep = Mock()
    monkeypatch.setattr("pinballengine.hardware.raspberry_mux.time.sleep", sleep)
    reader = RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19], settle_time_us=10)

    reader.select_channel(0)

    sleep.assert_called_once_with(0.00001)
    reader.close()


@pytest.mark.parametrize("active_low", [True, False])
@pytest.mark.parametrize("level", [0, 1])
def test_read_mux_returns_electrical_level(fake_gpio, active_low, level):
    fake_gpio.gpio_read.return_value = level
    reader = RaspberryPiMuxReader(
        [17, 27, 22, 23], [5, 6, 13, 19], active_low=active_low
    )

    assert reader.read_mux(2) is bool(level)
    fake_gpio.gpio_read.assert_called_once_with(42, 13)
    reader.close()


def test_gpio_resources_are_released(fake_gpio):
    reader = RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19])

    reader.close()
    reader.close()

    fake_gpio.gpiochip_close.assert_called_once_with(42)


def test_gpio_resources_are_released_if_initialization_fails(fake_gpio):
    fake_gpio.gpio_claim_input.side_effect = RuntimeError("claim failed")

    with pytest.raises(RuntimeError, match="claim failed"):
        RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19])

    fake_gpio.gpiochip_close.assert_called_once_with(42)


@pytest.mark.parametrize(
    "select_pins, mux_pins",
    [
        ([17, 27, 22], [5, 6, 13, 19]),
        ([17, 27, 22, 23], [5, 6, 13]),
        ([17, 17, 22, 23], [5, 6, 13, 19]),
        ([17, 27, 22, 23], [5, 5, 13, 19]),
        ([17, 27, 22, 23], [17, 6, 13, 19]),
    ],
)
def test_invalid_pins_are_rejected_before_opening_gpio(fake_gpio, select_pins, mux_pins):
    with pytest.raises(ValueError):
        RaspberryPiMuxReader(select_pins, mux_pins)

    fake_gpio.gpiochip_open.assert_not_called()


@pytest.mark.parametrize("channel", [-1, 16])
def test_invalid_channel_is_rejected(fake_gpio, channel):
    reader = RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19])

    with pytest.raises(ValueError, match="channel"):
        reader.select_channel(channel)
    fake_gpio.gpio_write.assert_not_called()
    reader.close()


@pytest.mark.parametrize("mux", [-1, 4])
def test_invalid_mux_is_rejected(fake_gpio, mux):
    reader = RaspberryPiMuxReader([17, 27, 22, 23], [5, 6, 13, 19])

    with pytest.raises(ValueError, match="Mux number"):
        reader.read_mux(mux)
    fake_gpio.gpio_read.assert_not_called()
    reader.close()
