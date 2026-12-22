"""Manage application presentation and administration modes."""

from enum import StrEnum
import time
from collections.abc import Callable

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    AppModeChanged,
    GameEnded,
    GameStarted,
    SwitchClosed,
    SwitchOpened,
)


class AppMode(StrEnum):
    BOOT = "BOOT"
    ATTRACT = "ATTRACT"
    PASSIVE = "PASSIVE"
    ATTENTIVE = "ATTENTIVE"
    PLAYING = "PLAYING"
    HIGHSCORE = "HIGHSCORE"
    ADMIN = "ADMIN"


class AppModeController:
    """Track high-level machine modes separately from gameplay modes."""

    def __init__(
        self,
        dispatcher: EventDispatcher,
        mode_settings: dict | None = None,
        admin_hold_switch_ids: list[str] | None = None,
        *,
        clock_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self.dispatcher = dispatcher
        self._clock_ns = clock_ns
        self.mode = AppMode.BOOT
        self._mode_before_admin = AppMode.PASSIVE
        mode_settings = mode_settings or {}
        self.attract_duration_seconds = mode_settings.get("attract_duration_seconds", 5)
        self.passive_idle_timeout_seconds = mode_settings.get("passive_idle_timeout_seconds", 30)
        self.attentive_idle_timeout_seconds = mode_settings.get("attentive_idle_timeout_seconds", 10)
        self.highscore_duration_seconds = mode_settings.get("highscore_duration_seconds", 5)
        self.admin_hold_duration_seconds = mode_settings.get("admin_hold_duration_seconds", 5)
        self.admin_hold_switch_ids = tuple(admin_hold_switch_ids or ())
        self._entered_at_ns = self._clock_ns()
        self._last_activity_at_ns = self._entered_at_ns
        self._held_switches: set[str] = set()
        self._admin_hold_started_at_ns: int | None = None
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)
        dispatcher.subscribe(SwitchOpened, self.on_switch_opened)
        dispatcher.subscribe(GameStarted, self.on_game_started)
        dispatcher.subscribe(GameEnded, self.on_game_ended)

    def configure(self, mode_settings: dict, admin_hold_switch_ids: list[str] | None = None) -> None:
        """Apply validated presentation durations and the Admin button chord."""
        self.attract_duration_seconds = mode_settings["attract_duration_seconds"]
        self.passive_idle_timeout_seconds = mode_settings["passive_idle_timeout_seconds"]
        self.attentive_idle_timeout_seconds = mode_settings["attentive_idle_timeout_seconds"]
        self.highscore_duration_seconds = mode_settings["highscore_duration_seconds"]
        self.admin_hold_duration_seconds = mode_settings["admin_hold_duration_seconds"]
        self.admin_hold_switch_ids = tuple(admin_hold_switch_ids or ())

    def finish_boot(self, now_ns: int | None = None) -> None:
        """Enter the active attract presentation after configuration loads."""
        self._transition(AppMode.ATTRACT, allowed_from=(AppMode.BOOT,), timestamp_ns=now_ns)

    def finish_attract(self, now_ns: int | None = None) -> None:
        """Enter the passive idle mode after attract presentation finishes."""
        self._transition(AppMode.PASSIVE, allowed_from=(AppMode.ATTRACT,), timestamp_ns=now_ns)

    def on_idle_timeout(self) -> None:
        """Return passive mode to attract after its configured idle period."""
        self._transition(AppMode.ATTRACT, allowed_from=(AppMode.PASSIVE,))

    def finish_highscore(self, now_ns: int | None = None) -> None:
        """Return to passive mode after highscore presentation finishes."""
        self._transition(AppMode.PASSIVE, allowed_from=(AppMode.HIGHSCORE,), timestamp_ns=now_ns)

    def open_admin(self) -> None:
        """Enter administration while preserving the previous idle mode."""
        allowed_modes = (AppMode.ATTRACT, AppMode.PASSIVE, AppMode.ATTENTIVE)
        if self.mode not in allowed_modes:
            raise ValueError(f"Cannot enter admin mode from {self.mode}")
        self._mode_before_admin = self.mode
        self._transition(AppMode.ADMIN, allowed_from=allowed_modes)

    def close_admin(self) -> None:
        """Return from administration to the mode that opened it."""
        self._transition(self._mode_before_admin, allowed_from=(AppMode.ADMIN,))

    def on_switch_closed(self, event: SwitchClosed) -> None:
        """Treat switch activity as attention when the machine is idle."""
        self._last_activity_at_ns = event.timestamp_ns
        if self.mode in (AppMode.ATTRACT, AppMode.PASSIVE):
            self._transition(
                AppMode.ATTENTIVE,
                allowed_from=(self.mode,),
                timestamp_ns=event.timestamp_ns,
            )
        if (
            self.mode in (AppMode.ATTRACT, AppMode.PASSIVE, AppMode.ATTENTIVE)
            and event.switch_id in self.admin_hold_switch_ids
        ):
            self._held_switches.add(event.switch_id)
            if (
                set(self.admin_hold_switch_ids).issubset(self._held_switches)
                and self._admin_hold_started_at_ns is None
            ):
                self._admin_hold_started_at_ns = event.timestamp_ns

    def on_switch_opened(self, event: SwitchOpened) -> None:
        """Cancel an Admin hold if either required control is released."""
        self._held_switches.discard(event.switch_id)
        if not set(self.admin_hold_switch_ids).issubset(self._held_switches):
            self._admin_hold_started_at_ns = None

    def on_game_started(self, event: GameStarted) -> None:
        """Enter gameplay mode when a game session starts."""
        self._transition(
            AppMode.PLAYING,
            allowed_from=(AppMode.ATTRACT, AppMode.PASSIVE, AppMode.ATTENTIVE),
            timestamp_ns=event.timestamp_ns,
        )

    def on_game_ended(self, event: GameEnded) -> None:
        """Show the highscore mode after gameplay ends."""
        self._transition(
            AppMode.HIGHSCORE,
            allowed_from=(AppMode.PLAYING,),
            timestamp_ns=event.timestamp_ns,
        )

    def process_time(self, now_ns: int | None = None) -> None:
        """Advance timed application modes and held-button Admin entry."""
        current_time_ns = self._clock_ns() if now_ns is None else now_ns
        if (
            self.mode == AppMode.ATTRACT
            and current_time_ns - self._entered_at_ns >= self.attract_duration_seconds * 1_000_000_000
        ):
            self.finish_attract(current_time_ns)
        elif (
            self.mode == AppMode.PASSIVE
            and current_time_ns - self._last_activity_at_ns
            >= self.passive_idle_timeout_seconds * 1_000_000_000
        ):
            self.on_idle_timeout()
        elif (
            self.mode == AppMode.ATTENTIVE
            and current_time_ns - self._last_activity_at_ns
            >= self.attentive_idle_timeout_seconds * 1_000_000_000
        ):
            self._transition(AppMode.PASSIVE, allowed_from=(AppMode.ATTENTIVE,), timestamp_ns=current_time_ns)
        elif (
            self.mode == AppMode.HIGHSCORE
            and current_time_ns - self._entered_at_ns
            >= self.highscore_duration_seconds * 1_000_000_000
        ):
            self.finish_highscore(current_time_ns)

        if (
            self._admin_hold_started_at_ns is not None
            and current_time_ns - self._admin_hold_started_at_ns
            >= self.admin_hold_duration_seconds * 1_000_000_000
        ):
            self.open_admin()
            self._admin_hold_started_at_ns = None

    def _transition(
        self,
        mode: AppMode,
        *,
        allowed_from: tuple[AppMode, ...],
        timestamp_ns: int | None = None,
    ) -> None:
        if self.mode not in allowed_from:
            raise ValueError(f"Cannot transition from {self.mode} to {mode}")
        previous_mode = self.mode
        if previous_mode == mode:
            return
        self.mode = mode
        transition_at_ns = self._clock_ns() if timestamp_ns is None else timestamp_ns
        self._entered_at_ns = transition_at_ns
        if mode == AppMode.PASSIVE:
            self._last_activity_at_ns = transition_at_ns
        self.dispatcher.publish(
            AppModeChanged(
                previous_mode=previous_mode.value,
                current_mode=mode.value,
                timestamp_ns=transition_at_ns,
            )
        )