"""Manage multiplayer game lifecycle and ball progression."""

import time

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    BallDrained,
    BallLaunched,
    BallStaged,
    GameEnded,
    GameStarted,
    PlayerEnrolled,
    PlayerTurnChanged,
    SwitchClosed,
)


class GameEngine:
    """Manage enrollment, game start, player turns, and mode-specific endings."""

    def __init__(self, dispatcher: EventDispatcher, score_engine: object, settings: dict) -> None:
        self.dispatcher = dispatcher
        self.score_engine = score_engine
        self.settings = settings
        self.players: list[int] = []
        self.mode: str | None = None
        self.balls_per_player: int | None = None
        self.current_player_number: int | None = None
        self.current_ball_number: int | None = None
        self.started_at_ns: int | None = None
        self.timer_deadline_ns: int | None = None
        self.is_game_started = False
        self.is_game_over = False
        self.is_ball_staged = False
        self.is_ball_in_play = False
        self.is_roster_locked = False
        self._player_index = 0
        self.score_engine.configure_players([])
        self.control_switches = self.settings.get("controls", {})
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)

    def enroll_player(self) -> int:
        """Add a player before the first ball is launched."""
        if self.is_game_over or self.is_roster_locked:
            raise ValueError("Player enrollment is closed")
        if len(self.players) >= self.settings["max_players"]:
            raise ValueError("Maximum player count reached")
        player_number = len(self.players) + 1
        self.players.append(player_number)
        self.score_engine.add_player(player_number)
        self.dispatcher.publish(PlayerEnrolled(player_number=player_number))
        return player_number

    def start_game(
        self,
        mode: str,
        *,
        balls_per_player: int | None = None,
        now_ns: int | None = None,
    ) -> None:
        """Start the selected mode and stage the first player's first ball."""
        if self.is_game_started or self.is_game_over:
            raise ValueError("A game has already started")
        if not self.players:
            self.enroll_player()
        if mode not in self.settings["modes"]:
            raise ValueError(f"Unknown game mode: {mode}")
        mode_settings = self.settings["modes"][mode]
        if mode == "standard":
            selected_balls = (
                mode_settings["default_balls_per_player"]
                if balls_per_player is None
                else balls_per_player
            )
            if selected_balls not in mode_settings["balls_per_player_options"]:
                raise ValueError(f"Unsupported balls per player: {selected_balls}")
            self.balls_per_player = selected_balls
            self.current_ball_number = 1
        elif mode == "one_ball":
            if balls_per_player not in (None, 1):
                raise ValueError("One-ball mode always uses one ball per player")
            self.balls_per_player = 1
            self.current_ball_number = 1
        else:
            if balls_per_player is not None:
                raise ValueError("Timed mode does not use a balls-per-player setting")
            self.balls_per_player = None
            self.current_ball_number = None
        started_at_ns = time.monotonic_ns() if now_ns is None else now_ns
        self.mode = mode
        self.started_at_ns = started_at_ns
        self.timer_deadline_ns = (
            started_at_ns + mode_settings["duration_seconds"] * 1_000_000_000
            if mode == "timed"
            else None
        )
        self.is_game_started = True
        self._player_index = 0
        self.current_player_number = self.players[0]
        self.score_engine.start_game(self.players, self.current_player_number)
        self.dispatcher.publish(
            GameStarted(mode=mode, player_count=len(self.players), timestamp_ns=started_at_ns)
        )
        self._stage_ball()

    def on_switch_closed(self, event: SwitchClosed) -> None:
        """Route configured control switches to the game lifecycle."""
        controls = self.control_switches
        if event.switch_id == controls.get("enroll_switch_id"):
            if (
                not self.is_game_over
                and not self.is_roster_locked
                and len(self.players) < self.settings["max_players"]
            ):
                self.enroll_player()
            return
        if event.switch_id == controls.get("start_switch_id"):
            if not self.is_game_started and not self.is_game_over:
                self.start_game(self.settings.get("default_mode", "standard"))
            return
        if event.switch_id == controls.get("launch_switch_id"):
            if self.is_game_started and self.is_ball_staged:
                self.launch_ball(now_ns=event.timestamp_ns)
            return
        if event.switch_id == controls.get("drain_switch_id") and self.is_ball_in_play:
            self.drain_ball(now_ns=event.timestamp_ns)

    def launch_ball(self, *, now_ns: int | None = None) -> None:
        """Launch the staged ball and permanently lock player enrollment."""
        launched_at_ns = time.monotonic_ns() if now_ns is None else now_ns
        self.process_time(launched_at_ns)
        if not self.is_game_started or not self.is_ball_staged:
            raise ValueError("No ball is staged for launch")
        self.is_roster_locked = True
        self.is_ball_staged = False
        self.is_ball_in_play = True
        self.dispatcher.publish(
            BallLaunched(
                player_number=self.current_player_number,
                ball_number=self.current_ball_number,
                timestamp_ns=launched_at_ns,
            )
        )

    def drain_ball(self, *, now_ns: int | None = None) -> None:
        """End the active ball and stage the next player's ball or finish."""
        drained_at_ns = time.monotonic_ns() if now_ns is None else now_ns
        if not self.is_game_started or not self.is_ball_in_play:
            raise ValueError("There is no ball in play")
        self.is_ball_in_play = False
        self.dispatcher.publish(
            BallDrained(
                player_number=self.current_player_number,
                ball_number=self.current_ball_number,
                timestamp_ns=drained_at_ns,
            )
        )
        self.process_time(drained_at_ns)
        if not self.is_game_started:
            return
        self._advance_turn(drained_at_ns)

    def process_time(self, now_ns: int | None = None) -> None:
        """End a timed game when its duration expires."""
        current_time_ns = time.monotonic_ns() if now_ns is None else now_ns
        if (
            self.is_game_started
            and self.timer_deadline_ns is not None
            and current_time_ns >= self.timer_deadline_ns
        ):
            self._end_game("TIME_LIMIT", current_time_ns)

    def _advance_turn(self, timestamp_ns: int) -> None:
        if self.mode == "timed":
            self._player_index = (self._player_index + 1) % len(self.players)
        elif self._player_index + 1 < len(self.players):
            self._player_index += 1
        elif self.current_ball_number < self.balls_per_player:
            self.current_ball_number += 1
            self._player_index = 0
        else:
            self._end_game("BALLS_COMPLETE", timestamp_ns)
            return
        self.current_player_number = self.players[self._player_index]
        self.score_engine.set_active_player(self.current_player_number)
        self.dispatcher.publish(
            PlayerTurnChanged(
                player_number=self.current_player_number,
                ball_number=self.current_ball_number,
                timestamp_ns=timestamp_ns,
            )
        )
        self._stage_ball(timestamp_ns)

    def _stage_ball(self, timestamp_ns: int | None = None) -> None:
        self.is_ball_staged = True
        self.dispatcher.publish(
            BallStaged(
                player_number=self.current_player_number,
                ball_number=self.current_ball_number,
                **({} if timestamp_ns is None else {"timestamp_ns": timestamp_ns}),
            )
        )

    def _end_game(self, reason: str, timestamp_ns: int) -> None:
        self.is_game_started = False
        self.is_game_over = True
        self.is_ball_staged = False
        self.is_ball_in_play = False
        self.is_roster_locked = True
        self.score_engine.end_game()
        self.dispatcher.publish(
            GameEnded(mode=self.mode, reason=reason, timestamp_ns=timestamp_ns)
        )