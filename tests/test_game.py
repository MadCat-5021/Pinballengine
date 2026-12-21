"""Tests for game enrollment, ball flow, and mode-specific lifecycle."""

import pytest

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    BallStaged,
    GameEnded,
    GameStarted,
    PlayerEnrolled,
    SwitchClosed,
    SwitchOpened,
)
from pinballengine.core.game import GameEngine
from pinballengine.core.modes import AppMode, AppModeController


class FakeScoreEngine:
    def __init__(self) -> None:
        self.players: dict[int, int] = {}
        self.active_player: int | None = None

    def configure_players(self, player_numbers: list[int]) -> None:
        self.players = dict.fromkeys(player_numbers, 0)
        self.active_player = None

    def add_player(self, player_number: int) -> None:
        self.players[player_number] = 0

    def start_game(self, player_numbers: list[int], active_player_number: int) -> None:
        self.configure_players(player_numbers)
        self.active_player = active_player_number

    def set_active_player(self, player_number: int) -> None:
        self.active_player = player_number

    def end_game(self) -> None:
        self.active_player = None


def game_settings() -> dict:
    return {
        "max_players": 4,
        "default_mode": "standard",
        "controls": {
            "start_switch_id": "start",
            "enroll_switch_id": "enroll",
            "launch_switch_id": "plunger",
            "drain_switch_id": "drain",
        },
        "modes": {
            "standard": {"balls_per_player_options": [3, 5], "default_balls_per_player": 3},
            "timed": {"duration_seconds": 10, "unlimited_balls": True},
            "one_ball": {"balls_per_player": 1},
        },
    }


def test_players_can_enroll_until_first_ball_launch() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())
    enrolled = []
    staged = []
    dispatcher.subscribe(PlayerEnrolled, enrolled.append)
    dispatcher.subscribe(BallStaged, staged.append)

    assert game.enroll_player() == 1
    game.start_game("standard", balls_per_player=3, now_ns=1_000)
    assert game.enroll_player() == 2
    dispatcher.process()

    assert [event.player_number for event in enrolled] == [1, 2]
    assert [event.player_number for event in staged] == [1]
    game.launch_ball(now_ns=2_000)
    with pytest.raises(ValueError, match="enrollment is closed"):
        game.enroll_player()


def test_standard_mode_rotates_players_then_ball_rounds() -> None:
    dispatcher = EventDispatcher()
    scores = FakeScoreEngine()
    game = GameEngine(dispatcher, scores, game_settings())
    ended = []
    dispatcher.subscribe(GameEnded, ended.append)
    game.enroll_player()
    game.enroll_player()
    game.start_game("standard", balls_per_player=3, now_ns=1_000)

    for timestamp in range(2_000, 14_000, 2_000):
        game.launch_ball(now_ns=timestamp)
        game.drain_ball(now_ns=timestamp + 1)
    dispatcher.process()

    assert game.is_game_over is True
    assert ended[0].reason == "BALLS_COMPLETE"
    assert scores.players == {1: 0, 2: 0}


def test_enrollment_after_start_joins_before_first_launch() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())
    game.enroll_player()
    game.start_game("standard", now_ns=1_000)
    assert game.is_roster_locked is False

    game.enroll_player()
    assert game.players == [1, 2]


def test_timed_mode_clock_starts_at_start_and_ends_on_timeout() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())
    started = []
    ended = []
    dispatcher.subscribe(GameStarted, started.append)
    dispatcher.subscribe(GameEnded, ended.append)
    game.enroll_player()
    game.start_game("timed", now_ns=1_000_000_000)

    assert game.timer_deadline_ns == 11_000_000_000
    game.process_time(10_999_999_999)
    assert game.is_game_started is True
    game.process_time(11_000_000_000)
    dispatcher.process()

    assert game.is_game_over is True
    assert ended[0].reason == "TIME_LIMIT"


def test_one_ball_mode_ends_after_every_player_uses_one_ball() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())
    ended = []
    dispatcher.subscribe(GameEnded, ended.append)
    game.enroll_player()
    game.enroll_player()
    game.start_game("one_ball", now_ns=1_000)

    game.launch_ball(now_ns=2_000)
    game.drain_ball(now_ns=3_000)
    assert game.current_player_number == 2
    assert game.current_ball_number == 1
    game.launch_ball(now_ns=4_000)
    game.drain_ball(now_ns=5_000)
    dispatcher.process()

    assert game.is_game_over is True
    assert ended[0].reason == "BALLS_COMPLETE"


def test_switch_controls_enroll_start_launch_and_drain() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())

    dispatcher.publish(SwitchClosed(switch_id="enroll"))
    dispatcher.publish(SwitchOpened(switch_id="enroll"))
    dispatcher.publish(SwitchClosed(switch_id="start"))
    dispatcher.publish(SwitchOpened(switch_id="start"))
    dispatcher.publish(SwitchClosed(switch_id="enroll"))
    dispatcher.publish(SwitchOpened(switch_id="enroll"))
    dispatcher.process()

    assert game.players == [1, 2]
    assert game.is_ball_staged is True
    assert game.is_roster_locked is False

    dispatcher.publish(SwitchClosed(switch_id="plunger"))
    dispatcher.publish(SwitchClosed(switch_id="drain"))
    dispatcher.process()

    assert game.is_roster_locked is True
    assert game.current_player_number == 2
    assert game.is_ball_staged is True


def test_start_switch_automatically_enrolls_player_one() -> None:
    dispatcher = EventDispatcher()
    game = GameEngine(dispatcher, FakeScoreEngine(), game_settings())

    dispatcher.publish(SwitchClosed(switch_id="start"))
    dispatcher.publish(SwitchOpened(switch_id="start"))
    dispatcher.process()

    assert game.players == [1]
    assert game.is_game_started is True
    assert game.is_ball_staged is True


def test_admin_chord_suppresses_enroll_and_start_actions() -> None:
    dispatcher = EventDispatcher()
    mode_controller = AppModeController(
        dispatcher,
        {
            "attract_duration_seconds": 5,
            "passive_idle_timeout_seconds": 30,
            "highscore_duration_seconds": 5,
            "admin_hold_duration_seconds": 5,
        },
        ["enroll", "start"],
        clock_ns=lambda: 0,
    )
    game = GameEngine(
        dispatcher,
        FakeScoreEngine(),
        game_settings(),
        is_admin_mode=lambda: mode_controller.mode is AppMode.ADMIN,
    )
    mode_controller.finish_boot(now_ns=0)
    mode_controller.finish_attract(now_ns=1)

    dispatcher.publish(SwitchClosed(switch_id="enroll", timestamp_ns=10))
    dispatcher.publish(SwitchClosed(switch_id="start", timestamp_ns=11))
    dispatcher.process()
    mode_controller.process_time(5_000_000_011)
    dispatcher.publish(SwitchOpened(switch_id="enroll", timestamp_ns=5_000_000_012))
    dispatcher.publish(SwitchOpened(switch_id="start", timestamp_ns=5_000_000_013))
    dispatcher.process()

    assert mode_controller.mode is AppMode.ADMIN
    assert game.players == []
    assert game.is_game_started is False