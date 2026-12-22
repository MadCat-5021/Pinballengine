"""Manage multiplayer game lifecycle and ball progression."""

import time
from collections.abc import Callable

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
    SwitchOpened,
)


class GameEngine:
    """Manage enrollment, game start, player turns, and mode-specific endings."""

    def __init__(
        self,
        dispatcher: EventDispatcher,
        score_engine: object,
        settings: dict,
        *,
        is_admin_mode: Callable[[], bool] | None = None,
    ) -> None:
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
        self.last_game_scores: dict[int, int] = {}
        self.is_ball_staged = False
        self.is_ball_in_play = False
        self.is_roster_locked = False
        self._player_index = 0
        self._enroll_button_pressed = False
        self._start_button_pressed = False
        self._is_admin_mode = is_admin_mode or (lambda: False)
        self.score_engine.configure_players([])
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)
        dispatcher.subscribe(SwitchOpened, self.on_switch_opened)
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

    def on_switch_closed(self, event: SwitchClosed) -> None:
        """Route configured game controls while preserving switch events."""
        controls = self.settings.get("controls", {})
        if event.switch_id == controls.get("start_switch_id"):
            if not self.is_game_started and not self.is_game_over:
                self._start_button_pressed = True
            return
        if event.switch_id == controls.get("enroll_switch_id"):
            if not self.is_game_over and not self.is_roster_locked:
                self._enroll_button_pressed = True
            return
        if event.switch_id == controls.get("launch_switch_id"):
            if self.is_game_started and self.is_ball_staged:
                self.launch_ball(now_ns=event.timestamp_ns)
            return
        if event.switch_id == controls.get("drain_switch_id") and self.is_ball_in_play:
            self.drain_ball(now_ns=event.timestamp_ns)

    def on_switch_opened(self, event: SwitchOpened) -> None:
        """Apply button actions on release unless the Admin chord won."""
        if event.switch_id == self.settings.get("controls", {}).get("enroll_switch_id"):
            if not self._enroll_button_pressed:
                return
            self._enroll_button_pressed = False
            if (
                not self._is_admin_mode()
                and not self.is_game_over
                and not self.is_roster_locked
                and len(self.players) < self.settings["max_players"]
            ):
                self.enroll_player()
            return
        if event.switch_id != self.settings.get("controls", {}).get("start_switch_id"):
            return
        if not self._start_button_pressed:
            return
        self._start_button_pressed = False
        if self._is_admin_mode() or self.is_game_started or self.is_game_over:
            return
        self.start_game(self.settings.get("default_mode", "standard"), now_ns=event.timestamp_ns)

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

    def reset_for_next_game(self) -> None:
        """Clear the completed session after its highscore presentation ends."""
        if not self.is_game_over:
            return
        self.last_game_scores = self.score_engine.player_scores
        self.score_engine.configure_players([])
        self.players.clear()
        self.mode = None
        self.balls_per_player = None
        self.current_player_number = None
        self.current_ball_number = None
        self.started_at_ns = None
        self.timer_deadline_ns = None
        self.is_game_started = False
        self.is_game_over = False
        self.is_ball_staged = False
        self.is_ball_in_play = False
        self.is_roster_locked = False
        self._player_index = 0
        self._enroll_button_pressed = False
        self._start_button_pressed = False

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