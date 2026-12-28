"""Pinballengine application lifecycle management."""

import argparse
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from pinballengine.config.manager import ConfigurationManager
from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    AppModeChanged,
    BallDrained,
    BallLaunched,
    BallStaged,
    ComboCompleted,
    GameEnded,
    GameStarted,
    GroupCompleted,
    GroupStreakAdvanced,
    PlayerEnrolled,
    PlayerTurnChanged,
    ScoreChanged,
    SequenceFailed,
)
from pinballengine.core.combos import ComboEngine
from pinballengine.core.game import GameEngine
from pinballengine.core.groups import GroupEngine
from pinballengine.core.modes import AppModeController
from pinballengine.core.modes import AppMode
from pinballengine.core.scoring import ScoreEngine
from pinballengine.core.streaks import GroupStreakEngine
from pinballengine.hardware.inputs import (
    KeyboardSwitchInput,
    MultiplexerSwitchInput,
    SwitchInputSource,
    TerminalKeyboardSwitchInput,
)
from pinballengine.hardware.raspberry_mux import RaspberryPiMuxReader
from pinballengine.hardware.simulator.switches import SwitchSimulator

if TYPE_CHECKING:
    from pinballengine.presentation.display_manager import DisplayManager


class PinballApplication:
    """Manage application initialization, execution, and shutdown."""
    def __init__(
        self,
        config_dir: str = "config",
        input_mode: str = "simulator",
        keyboard_input: str = "none",
        display: bool = False,
    ) -> None:
        """Initialize application state and components."""
        if input_mode not in ("simulator", "keyboard", "terminal", "raspberry"):
            raise ValueError(f"Unsupported input mode: {input_mode}")
        if keyboard_input not in ("none", "terminal", "desktop"):
            raise ValueError(f"Unsupported keyboard input: {keyboard_input}")
        if input_mode in ("keyboard", "terminal") and keyboard_input != "none":
            raise ValueError("Select keyboard input either with input_mode or keyboard_input, not both")
        self.is_running = False
        self.input_mode = input_mode
        self.keyboard_input = keyboard_input
        self.display_enabled = display
        self.display_manager: DisplayManager | None = None
        self._boot_deadline_ns: int | None = None
        self.dispatcher = EventDispatcher()
        self.dispatcher.subscribe(GroupCompleted, self._on_group_completed)
        self.dispatcher.subscribe(AppModeChanged, self._on_app_mode_changed)
        self.dispatcher.subscribe(GroupStreakAdvanced, self._on_group_streak_advanced)
        self.dispatcher.subscribe(ComboCompleted, self._on_combo_completed)
        self.dispatcher.subscribe(PlayerEnrolled, self._on_player_enrolled)
        self.dispatcher.subscribe(GameStarted, self._on_game_started)
        self.dispatcher.subscribe(BallStaged, self._on_ball_staged)
        self.dispatcher.subscribe(BallLaunched, self._on_ball_launched)
        self.dispatcher.subscribe(BallDrained, self._on_ball_drained)
        self.dispatcher.subscribe(PlayerTurnChanged, self._on_player_turn_changed)
        self.dispatcher.subscribe(GameEnded, self._on_game_ended)
        self.dispatcher.subscribe(SequenceFailed, self._on_sequence_failed)
        self.dispatcher.subscribe(ScoreChanged, self._on_score_changed)
        self.switches = SwitchSimulator(self.dispatcher)
        self.config = ConfigurationManager(config_dir)
        self.input_source: SwitchInputSource | None = None
        self.input_sources: list[SwitchInputSource] = []
        self.group_engine = None
        self.group_streak_engine = None
        self.combo_engine = None
        self.score_engine = None
        self.game_engine = None
        self.mode_controller = AppModeController(self.dispatcher)
        self._initialized = False
    def initialize(self) -> None:
        """Load configuration and initialize application components."""
        if self._initialized:
            return
        print("Initializing Pinballengine...")
        switch_config = self.config.load_switches()
        settings = self.config.load_settings({switch["id"] for switch in switch_config})
        self.mode_controller.configure(
            settings["app_modes"],
            settings.get("controls", {}).get("admin_hold_switch_ids"),
        )
        for switch in switch_config:
            self.switches.register(switch["id"])
        group_config = self.config.load_groups()
        combo_config = self.config.load_combos(group_config)
        self.group_engine = GroupEngine(self.dispatcher, group_config)
        self.group_streak_engine = GroupStreakEngine(self.dispatcher, group_config)
        self.combo_engine = ComboEngine(self.dispatcher, combo_config)
        self.score_engine = ScoreEngine(
            self.dispatcher,
            group_config,
            switch_config,
            combo_config,
        )
        self.game_engine = GameEngine(
            self.dispatcher,
            self.score_engine,
            settings,
            is_admin_mode=lambda: self.mode_controller.mode is AppMode.ADMIN,
        )
        if self.input_mode == "raspberry":
            hardware = self.config.load_hardware()
            reader = RaspberryPiMuxReader(
                hardware["select_pins"],
                hardware["mux_pins"],
                active_low=hardware.get("active_low", True),
                settle_time_us=hardware.get("settle_time_us", 10),
            )
            self._add_input_source(
                MultiplexerSwitchInput(
                    self.switches,
                    switch_config,
                    reader,
                    active_low=hardware.get("active_low", True),
                )
            )
        if self.input_mode == "keyboard" or self.keyboard_input == "desktop":
            self._add_input_source(
                KeyboardSwitchInput(
                    self.switches,
                    self.config.load_keyboard_mapping(),
                    actions=self._keyboard_actions(),
                )
            )
        elif self.input_mode == "terminal" or self.keyboard_input == "terminal":
            self._add_input_source(
                TerminalKeyboardSwitchInput(
                    self.switches,
                    self.config.load_keyboard_mapping(),
                    actions=self._keyboard_actions(),
                )
            )
        if self.display_manager is None:
            self.mode_controller.finish_boot()
        self._initialized = True

    @staticmethod
    def _on_group_completed(event: GroupCompleted) -> None:
        print(f"Group completed: {event.group_id}", flush=True)

    def _on_app_mode_changed(self, event: AppModeChanged) -> None:
        print(f"App mode: {event.previous_mode} -> {event.current_mode}", flush=True)
        if self.display_manager is not None:
            self.display_manager.show_mode(event.current_mode)
        if (
            event.previous_mode == "HIGHSCORE"
            and event.current_mode == "PASSIVE"
            and self.game_engine is not None
        ):
            self.game_engine.reset_for_next_game()

    @staticmethod
    def _on_player_enrolled(event: PlayerEnrolled) -> None:
        print(f"Player {event.player_number} enrolled", flush=True)

    @staticmethod
    def _on_game_started(event: GameStarted) -> None:
        print(f"Game started: {event.mode} ({event.player_count} players)", flush=True)

    @staticmethod
    def _on_ball_staged(event: BallStaged) -> None:
        print(f"Ball ready: player {event.player_number}, ball {event.ball_number}", flush=True)

    @staticmethod
    def _on_ball_launched(event: BallLaunched) -> None:
        print(f"Ball launched: player {event.player_number}, ball {event.ball_number}", flush=True)

    @staticmethod
    def _on_ball_drained(event: BallDrained) -> None:
        print(f"Ball drained: player {event.player_number}, ball {event.ball_number}", flush=True)

    @staticmethod
    def _on_player_turn_changed(event: PlayerTurnChanged) -> None:
        print(f"Player turn: {event.player_number}, ball {event.ball_number}", flush=True)

    @staticmethod
    def _on_game_ended(event: GameEnded) -> None:
        print(f"Game ended: {event.reason}", flush=True)

    @staticmethod
    def _on_group_streak_advanced(event: GroupStreakAdvanced) -> None:
        print(f"Group streak: {event.group_id} x{event.streak_count}", flush=True)

    @staticmethod
    def _on_combo_completed(event: ComboCompleted) -> None:
        print(
            f"Combo completed: {event.combo_id} (streak {event.streak_count})",
            flush=True,
        )

    @staticmethod
    def _on_sequence_failed(event: SequenceFailed) -> None:
        print(f"Sequence failed: {event.group_id} ({event.reason})", flush=True)

    @staticmethod
    def _on_score_changed(event: ScoreChanged) -> None:
        score_label = f"Player {event.player_number} score" if event.player_number is not None else "Score"
        print(
            f"{score_label}: {event.total_score} (+{event.points_awarded} from "
            f"{event.source_type} {event.source_id})",
            flush=True,
        )

    def _add_input_source(self, source: SwitchInputSource) -> None:
        source.start()
        self.input_sources.append(source)
        if self.input_source is None:
            self.input_source = source

    def _keyboard_actions(self) -> dict[str, Callable[[], None]]:
        return {
            "admin": self._open_admin_from_keyboard,
            "exit": self._close_admin_from_keyboard,
        }

    def _open_admin_from_keyboard(self) -> None:
        if self.mode_controller.mode in (AppMode.ATTRACT, AppMode.PASSIVE, AppMode.ATTENTIVE):
            self.mode_controller.open_admin()

    def _close_admin_from_keyboard(self) -> None:
        if self.mode_controller.mode is AppMode.ADMIN:
            self.mode_controller.close_admin()

    def run(self) -> None:
        """Run the application."""
        try:
            if self.display_enabled:
                try:
                    from pinballengine.presentation.display_manager import DisplayManager
                except ModuleNotFoundError as error:
                    if error.name and error.name.startswith("PySide6"):
                        raise RuntimeError(
                            "Display requires the 'display' optional dependency"
                        ) from error
                    raise
                self.display_manager = DisplayManager(Path("assets/images/boot-splash.jpg"))
                self.display_manager.start()
                self._boot_deadline_ns = time.monotonic_ns() + 2_000_000_000
            self.initialize()
            self.is_running = True
            print("Pinballengine started.")
            if not self.input_sources and self.display_manager is None:
                self.process_events()
            else:
                while self.is_running:
                    self.process_events()
                    time.sleep(0.001)
        finally:
            self.shutdown()
    def process_events(self) -> None:
        """Process pending application events."""
        if self.display_manager is not None:
            if not self.display_manager.poll():
                self.is_running = False
                return
            if self.mode_controller.mode is AppMode.BOOT:
                now_ns = time.monotonic_ns()
                if self._boot_deadline_ns is not None and now_ns >= self._boot_deadline_ns:
                    self.mode_controller.finish_boot(now_ns)
                    self.dispatcher.process()
                return
        for source in self.input_sources:
            source.poll()
        self.dispatcher.process()
        now_ns = time.monotonic_ns()
        if self.group_engine is not None:
            self.group_engine.expire_sequences(now_ns)
        if self.group_streak_engine is not None:
            self.group_streak_engine.expire_streaks(now_ns)
        if self.combo_engine is not None:
            self.combo_engine.expire_combos(now_ns)
        if self.game_engine is not None:
            self.game_engine.process_time(now_ns)
        if self.mode_controller is not None:
            self.mode_controller.process_time(now_ns)
        self.dispatcher.process()
    def shutdown(self) -> None:
        """Shut down application components."""
        self.is_running = False
        for source in reversed(self.input_sources):
            source.stop()
        self.input_sources.clear()
        self.input_source = None
        if self.display_manager is not None:
            self.display_manager.close()
            self.display_manager = None
        print("Pinballengine stopped.")

def main() -> None:
    """Start the Pinballengine application."""
    parser = argparse.ArgumentParser(description="Run Pinballengine with a selected switch input")
    parser.add_argument(
        "--input",
        choices=("simulator", "terminal", "keyboard", "raspberry"),
        default="terminal",
        help="switch input source (default: terminal)",
    )
    parser.add_argument(
        "--keyboard-input",
        choices=("none", "terminal", "desktop"),
        default="none",
        help="add keyboard input alongside Raspberry Pi mux input",
    )
    parser.add_argument(
        "--display",
        action="store_true",
        help="show the full-screen display in the local graphical session",
    )
    args = parser.parse_args()
    application = PinballApplication(
        input_mode=args.input,
        keyboard_input=args.keyboard_input,
        display=args.display,
    )
    application.run()

if __name__ == "__main__":
    main()