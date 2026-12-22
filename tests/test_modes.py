"""Tests for application presentation mode transitions."""

import pytest

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    AppModeChanged,
    GameEnded,
    GameStarted,
    SwitchClosed,
    SwitchOpened,
)
from pinballengine.core.modes import AppMode, AppModeController


def test_boot_attract_passive_and_button_attention_transitions() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(dispatcher)
    changes = []
    dispatcher.subscribe(AppModeChanged, changes.append)

    controller.finish_boot()
    controller.finish_attract()
    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()

    assert controller.mode is AppMode.ATTENTIVE
    assert [(change.previous_mode, change.current_mode) for change in changes] == [
        ("BOOT", "ATTRACT"),
        ("ATTRACT", "PASSIVE"),
        ("PASSIVE", "ATTENTIVE"),
    ]


def test_game_lifecycle_enters_playing_then_highscore_and_passive() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(dispatcher)
    controller.finish_boot()

    dispatcher.publish(GameStarted(mode="standard", player_count=2))
    dispatcher.process()
    assert controller.mode is AppMode.PLAYING

    dispatcher.publish(GameEnded(mode="standard", reason="BALLS_COMPLETE"))
    dispatcher.process()
    assert controller.mode is AppMode.HIGHSCORE

    controller.finish_highscore()
    assert controller.mode is AppMode.PASSIVE


def test_admin_returns_to_mode_it_was_opened_from() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(dispatcher)
    controller.finish_boot()
    controller.finish_attract()
    controller.open_admin()
    assert controller.mode is AppMode.ADMIN

    controller.close_admin()

    assert controller.mode is AppMode.PASSIVE

    controller.on_switch_closed(SwitchClosed(switch_id="start"))
    controller.open_admin()
    controller.close_admin()

    assert controller.mode is AppMode.ATTENTIVE


def test_invalid_application_mode_transition_is_rejected() -> None:
    controller = AppModeController(EventDispatcher())

    with pytest.raises(ValueError, match="Cannot enter admin mode"):
        controller.open_admin()


def test_configured_mode_durations_and_admin_chord_are_loaded() -> None:
    controller = AppModeController(EventDispatcher())
    controller.configure(
        {
            "attract_duration_seconds": 5,
            "passive_idle_timeout_seconds": 30,
            "attentive_idle_timeout_seconds": 10,
            "highscore_duration_seconds": 5,
            "admin_hold_duration_seconds": 5,
        },
        ["enroll", "start"],
    )

    assert controller.attract_duration_seconds == 5
    assert controller.passive_idle_timeout_seconds == 30
    assert controller.highscore_duration_seconds == 5
    assert controller.admin_hold_duration_seconds == 5
    assert controller.admin_hold_switch_ids == ("enroll", "start")


def test_passive_idle_transition_returns_to_attract() -> None:
    controller = AppModeController(EventDispatcher())
    controller.finish_boot()
    controller.finish_attract()

    controller.on_idle_timeout()

    assert controller.mode is AppMode.ATTRACT


def test_attract_and_passive_timers_run_transitions() -> None:
    dispatcher = EventDispatcher()
    settings = {
        "attract_duration_seconds": 5,
        "passive_idle_timeout_seconds": 30,
        "highscore_duration_seconds": 5,
        "admin_hold_duration_seconds": 5,
    }
    controller = AppModeController(dispatcher, settings, clock_ns=lambda: 0)
    controller.finish_boot(now_ns=0)

    controller.process_time(4_999_999_999)
    assert controller.mode is AppMode.ATTRACT
    controller.process_time(5_000_000_000)
    assert controller.mode is AppMode.PASSIVE
    controller.process_time(34_999_999_999)
    assert controller.mode is AppMode.PASSIVE
    controller.process_time(35_000_000_000)

    assert controller.mode is AppMode.ATTRACT


def test_highscore_timer_returns_to_passive() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(dispatcher, clock_ns=lambda: 0)
    controller.finish_boot(now_ns=0)
    dispatcher.publish(GameStarted(mode="standard", player_count=1, timestamp_ns=1))
    dispatcher.publish(GameEnded(mode="standard", reason="BALLS_COMPLETE", timestamp_ns=2))
    dispatcher.process()

    controller.process_time(5_000_000_001)
    assert controller.mode is AppMode.HIGHSCORE
    controller.process_time(5_000_000_002)

    assert controller.mode is AppMode.PASSIVE


def test_admin_chord_enters_admin_only_after_continuous_hold() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(
        dispatcher,
        {"admin_hold_duration_seconds": 5},
        ["enroll", "start"],
        clock_ns=lambda: 0,
    )
    controller.finish_boot(now_ns=0)
    controller.finish_attract(now_ns=1)
    dispatcher.publish(SwitchClosed(switch_id="enroll", timestamp_ns=10))
    dispatcher.publish(SwitchClosed(switch_id="start", timestamp_ns=11))
    dispatcher.process()

    controller.process_time(5_000_000_010)
    assert controller.mode is AppMode.ATTENTIVE
    controller.process_time(5_000_000_011)

    assert controller.mode is AppMode.ADMIN


def test_releasing_admin_chord_cancels_hold_timer() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(
        dispatcher,
        {"admin_hold_duration_seconds": 5},
        ["enroll", "start"],
        clock_ns=lambda: 0,
    )
    controller.finish_boot(now_ns=0)
    controller.finish_attract(now_ns=1)
    dispatcher.publish(SwitchClosed(switch_id="enroll", timestamp_ns=10))
    dispatcher.publish(SwitchClosed(switch_id="start", timestamp_ns=11))
    dispatcher.process()
    dispatcher.publish(SwitchOpened(switch_id="enroll", timestamp_ns=2_000_000_000))
    dispatcher.process()
    controller.process_time(6_000_000_000)

    assert controller.mode is AppMode.ATTENTIVE


def test_attentive_mode_returns_to_passive_after_ten_seconds() -> None:
    dispatcher = EventDispatcher()
    controller = AppModeController(
        dispatcher,
        {
            "attract_duration_seconds": 5,
            "passive_idle_timeout_seconds": 30,
            "attentive_idle_timeout_seconds": 10,
            "highscore_duration_seconds": 5,
            "admin_hold_duration_seconds": 5,
        },
        clock_ns=lambda: 0,
    )
    controller.finish_boot(now_ns=0)
    controller.finish_attract(now_ns=5_000_000_000)
    dispatcher.publish(SwitchClosed(switch_id="left_sling", timestamp_ns=6_000_000_000))
    dispatcher.process()

    controller.process_time(15_999_999_999)
    assert controller.mode is AppMode.ATTENTIVE
    controller.process_time(16_000_000_000)

    assert controller.mode is AppMode.PASSIVE