"""Tests for the Pinballengine application lifecycle."""

import json

from pinballengine.core.events import GroupCompleted, SwitchClosed
from pinballengine.app import PinballApplication
from pinballengine.hardware.inputs import KeyboardSwitchInput, TerminalKeyboardSwitchInput
from pinballengine.core.modes import AppMode

def _write_settings(config_dir, *, controls: bool = False) -> None:
    settings = {
        "max_players": 4,
        "default_mode": "standard",
        "modes": {
            "standard": {"balls_per_player_options": [3, 5], "default_balls_per_player": 3},
            "timed": {"duration_seconds": 300, "unlimited_balls": True},
            "one_ball": {"balls_per_player": 1},
        },
        "app_modes": {
            "attract_duration_seconds": 5,
            "passive_idle_timeout_seconds": 30,
            "attentive_idle_timeout_seconds": 10,
            "highscore_duration_seconds": 5,
            "admin_hold_duration_seconds": 5,
        },
        "audio": {"master_volume": 80, "music_volume": 70, "effects_volume": 80},
    }
    if controls:
        settings["controls"] = {
            "start_switch_id": "start",
            "enroll_switch_id": "enroll",
            "launch_switch_id": "plunger",
            "drain_switch_id": "drain",
        }
    (config_dir / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

def test_initial_state() -> None:
    """Verify that a new application is not running."""
    application = PinballApplication()
    assert application.is_running is False

def test_shutdown() -> None:
    """Verify that shutdown resets the running state."""
    application = PinballApplication()
    application.is_running = True
    application.shutdown()
    assert application.is_running is False

def test_run() -> None:
    """Verify that the initial application lifecycle completes."""
    application = PinballApplication()
    application.run()
    assert application.is_running is False

def test_dispatcher_initialization() -> None:
    """Verify that the application initializes an event dispatcher."""
    application = PinballApplication()
    assert application.dispatcher is not None

def test_application_event_processing() -> None:
    """Verify that the application processes queued events."""
    from pinballengine.core.events import SwitchClosed
    application = PinballApplication()
    received = []
    application.dispatcher.subscribe(SwitchClosed, received.append)
    application.dispatcher.publish(SwitchClosed(switch_id="test_switch"))
    application.process_events()
    assert len(received) == 1
    assert received[0].switch_id == "test_switch"

def test_application_reports_completed_group(capsys, tmp_path) -> None:
    """Verify keyboard-compatible switch events report a completed group."""
    import json

    switch = {
        "id": "left_sling",
        "name": "Left Sling",
        "mux": 0,
        "channel": 0,
        "debounce_ms": 5,
        "type": "mechanical",
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(
        json.dumps({"groups": [{"id": "left_sling_shot", "type": "ALL", "switches": ["left_sling"], "completion_score": 300}]}),
        encoding="utf-8",
    )
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()
    application.game_engine.enroll_player()
    application.game_engine.start_game("standard", now_ns=1_000)
    application.dispatcher.process()

    application.dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    application.process_events()

    output = capsys.readouterr().out
    assert "Group completed: left_sling_shot" in output
    assert "Player 1 score: 300 (+300 from group left_sling_shot)" in output
    assert application.score_engine.total_score == 300

def test_application_reports_sequence_failure(capsys, tmp_path) -> None:
    """Verify interrupted switch sequences show a readable reason."""
    import json

    switches = [
        {"id": switch_id, "name": switch_id, "mux": 0, "channel": channel, "debounce_ms": 5, "type": "mechanical"}
        for channel, switch_id in enumerate(("ramp_entry", "ramp_exit", "escape"))
    ]
    groups = [{"id": "left_ramp", "type": "SEQUENCE", "switches": ["ramp_entry", "ramp_exit"], "completion_score": 500}]
    (tmp_path / "switches.json").write_text(json.dumps({"switches": switches}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": groups}), encoding="utf-8")
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()

    application.dispatcher.publish(SwitchClosed(switch_id="ramp_entry"))
    application.dispatcher.publish(SwitchClosed(switch_id="escape"))
    application.process_events()

    assert "Sequence failed: left_ramp (WRONG_SWITCH)" in capsys.readouterr().out

def test_application_scores_switch_activation(capsys, tmp_path) -> None:
    """Verify switch points and group points share the app score total."""
    switch = {
        "id": "left_sling",
        "name": "Left Sling",
        "mux": 0,
        "channel": 0,
        "debounce_ms": 5,
        "type": "mechanical",
        "activation_score": 10,
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()
    application.game_engine.enroll_player()
    application.game_engine.start_game("standard", now_ns=1_000)
    application.dispatcher.process()

    application.dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    application.process_events()

    assert application.score_engine.total_score == 10
    assert "Player 1 score: 10 (+10 from switch left_sling)" in capsys.readouterr().out

def test_keyboard_mode_routes_key_events_through_application(tmp_path, monkeypatch) -> None:
    """Verify that keyboard input reaches the app's normal switch events."""
    switch = {
        "id": "left_sling",
        "name": "Left Sling",
        "mux": 0,
        "channel": 0,
        "debounce_ms": 5,
        "type": "mechanical",
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"a": "left_sling"}}),
        encoding="utf-8",
    )
    _write_settings(tmp_path)
    monkeypatch.setattr(KeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="keyboard")
    application.initialize()
    received = []
    application.dispatcher.subscribe(SwitchClosed, received.append)

    application.input_source.handle_key("a", True)
    application.process_events()

    assert application.switches.is_closed("left_sling") is True
    assert len(received) == 1
    application.shutdown()

def test_raspberry_mode_can_run_mux_and_terminal_keyboard_together(tmp_path, monkeypatch) -> None:
    """Verify Raspberry switch scans and keyboard input share one app loop."""
    import json

    import pinballengine.app as app_module

    switch = {
        "id": "left_sling",
        "name": "Left Sling",
        "mux": 0,
        "channel": 0,
        "debounce_ms": 5,
        "type": "mechanical",
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"a": "left_sling"}}),
        encoding="utf-8",
    )
    (tmp_path / "hardware.json").write_text(
        json.dumps({"select_pins": [5, 6, 13, 19], "mux_pins": [12, 16, 20, 21]}),
        encoding="utf-8",
    )
    _write_settings(tmp_path)

    class FakeReader:
        def select_channel(self, channel: int) -> None:
            pass

        def read_mux(self, mux: int) -> bool:
            return True

        def close(self) -> None:
            pass

    monkeypatch.setattr(app_module, "RaspberryPiMuxReader", lambda *args, **kwargs: FakeReader())
    monkeypatch.setattr(TerminalKeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="raspberry", keyboard_input="terminal")

    application.initialize()

    assert len(application.input_sources) == 2
    assert application.input_source is application.input_sources[0]
    application.shutdown()

def test_application_awards_left_ramp_alta_curva_combo(tmp_path, capsys) -> None:
    """Verify group scores and combo bonus accumulate through the app."""
    switches = [
        {"id": switch_id, "name": switch_id, "mux": 0, "channel": channel, "debounce_ms": 5, "type": "mechanical"}
        for channel, switch_id in enumerate(("left_ramp", "escape", "spinner", "orbit_right"))
    ]
    groups = [
        {"id": "left_ramp", "type": "SEQUENCE", "switches": ["left_ramp", "escape"], "completion_score": 1100},
        {"id": "alta_curva", "type": "SEQUENCE", "switches": ["spinner", "orbit_right"], "completion_score": 1100},
    ]
    combos = [{"id": "left_ramp_alta_curva", "groups": ["left_ramp", "alta_curva"], "window_ms": 5000, "streak_window_ms": 8000, "bonus_score": 500, "repeat_bonus": 250}]
    (tmp_path / "switches.json").write_text(json.dumps({"switches": switches}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": groups}), encoding="utf-8")
    (tmp_path / "combos.json").write_text(json.dumps({"combos": combos}), encoding="utf-8")
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()
    application.game_engine.enroll_player()
    application.game_engine.start_game("standard", now_ns=1_000)
    application.dispatcher.process()

    for switch_id in ("left_ramp", "escape", "spinner", "orbit_right"):
        application.dispatcher.publish(SwitchClosed(switch_id=switch_id))
    application.process_events()

    output = capsys.readouterr().out
    assert "Combo completed: left_ramp_alta_curva (streak 1)" in output
    assert "Player 1 score: 2700 (+500 from combo left_ramp_alta_curva)" in output
    assert application.score_engine.total_score == 2700

def test_application_awards_repeated_right_ramp_streak(tmp_path, capsys) -> None:
    """Verify repeated group completions earn incremental streak bonuses."""
    switch = {"id": "right_ramp", "name": "Right Ramp", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    group = {
        "id": "right_ramp",
        "type": "ALL",
        "switches": ["right_ramp"],
        "completion_score": 1000,
        "streak_window_ms": 8000,
        "repeat_bonus": 250,
    }
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": [group]}), encoding="utf-8")
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()
    application.game_engine.enroll_player()
    application.game_engine.start_game("standard", now_ns=1_000)
    application.dispatcher.process()

    for _ in range(3):
        application.dispatcher.publish(GroupCompleted(group_id="right_ramp"))
    application.process_events()

    output = capsys.readouterr().out
    assert "Group streak: right_ramp x2" in output
    assert "Group streak: right_ramp x3" in output
    assert application.score_engine.total_score == 3750

def test_app_mode_controller_tracks_game_and_switch_activity(tmp_path, monkeypatch) -> None:
    """Verify app starts in attract, responds to controls, and enters gameplay."""
    switches = [
        {"id": switch_id, "name": switch_id, "mux": 0, "channel": channel, "debounce_ms": 5, "type": "mechanical"}
        for channel, switch_id in enumerate(("start", "enroll", "plunger", "drain"))
    ]
    (tmp_path / "switches.json").write_text(json.dumps({"switches": switches}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"m": "start", "n": "enroll", "x": "plunger", "c": "drain"}}),
        encoding="utf-8",
    )
    _write_settings(tmp_path, controls=True)
    monkeypatch.setattr(KeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="keyboard")
    application.initialize()

    assert application.mode_controller.mode is AppMode.ATTRACT
    application.input_source.handle_key("m", True)
    application.input_source.handle_key("m", False)
    application.process_events()

    assert application.mode_controller.mode is AppMode.PLAYING

def test_app_loop_executes_attract_timeout(tmp_path, monkeypatch) -> None:
    """Verify app event processing advances timed presentation modes."""
    import pinballengine.app as app_module

    (tmp_path / "switches.json").write_text(json.dumps({"switches": []}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    _write_settings(tmp_path)
    application = PinballApplication(str(tmp_path))
    application.initialize()
    entered_at_ns = application.mode_controller._entered_at_ns
    monkeypatch.setattr(
        app_module.time,
        "monotonic_ns",
        lambda: entered_at_ns + 5_000_000_000,
    )

    application.process_events()

    assert application.mode_controller.mode is AppMode.PASSIVE


def test_display_boot_waits_two_seconds_before_enabling_inputs(tmp_path, monkeypatch) -> None:
    """Keep the splash visible and do not process game inputs during BOOT."""
    import pinballengine.app as app_module

    (tmp_path / "switches.json").write_text(json.dumps({"switches": []}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    _write_settings(tmp_path)

    class FakeDisplay:
        def __init__(self) -> None:
            self.modes = []

        def poll(self) -> bool:
            return True

        def show_mode(self, mode: str) -> None:
            self.modes.append(mode)

        def close(self) -> None:
            pass

    class FakeInput:
        def __init__(self) -> None:
            self.poll_count = 0

        def poll(self) -> None:
            self.poll_count += 1

        def stop(self) -> None:
            pass

    application = PinballApplication(str(tmp_path), display=True)
    display = FakeDisplay()
    source = FakeInput()
    application.display_manager = display
    application._boot_deadline_ns = 2_000_000_000
    application.initialize()
    application.input_sources.append(source)

    monkeypatch.setattr(app_module.time, "monotonic_ns", lambda: 1_999_999_999)
    application.process_events()
    assert application.mode_controller.mode is AppMode.BOOT
    assert source.poll_count == 0

    monkeypatch.setattr(app_module.time, "monotonic_ns", lambda: 2_000_000_000)
    application.process_events()
    assert application.mode_controller.mode is AppMode.ATTRACT
    assert display.modes == ["ATTRACT"]
    assert source.poll_count == 0

    application.process_events()
    assert source.poll_count == 1
    application.shutdown()


def test_display_close_stops_event_loop(tmp_path) -> None:
    class ClosedDisplay:
        def poll(self) -> bool:
            return False

    application = PinballApplication(str(tmp_path), display=True)
    application.display_manager = ClosedDisplay()
    application.is_running = True

    application.process_events()

    assert application.is_running is False


def test_admin_keyboard_shortcuts_open_and_close_admin(tmp_path, monkeypatch) -> None:
    """Verify keyboard action mappings control Admin without fake switches."""
    switch = {"id": "left_sling", "name": "Left Sling", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"[": "admin", "]": "exit"}}),
        encoding="utf-8",
    )
    _write_settings(tmp_path)
    monkeypatch.setattr(KeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="keyboard")
    application.initialize()

    application.input_source.handle_key("[", True)
    application.process_events()
    assert application.mode_controller.mode is AppMode.ADMIN

    application.input_source.handle_key("]", True)
    application.process_events()
    assert application.mode_controller.mode is AppMode.ATTRACT
    assert application.switches.switch_count == 1
    application.shutdown()


def test_new_game_can_start_after_highscore_returns_to_passive(tmp_path) -> None:
    """Verify ending one game and returning to passive permits another game."""
    switches = [
        {"id": switch_id, "name": switch_id, "mux": 0, "channel": channel, "debounce_ms": 5, "type": "mechanical"}
        for channel, switch_id in enumerate(("start", "enroll", "plunger", "drain"))
    ]
    (tmp_path / "switches.json").write_text(json.dumps({"switches": switches}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    _write_settings(tmp_path, controls=True)
    application = PinballApplication(str(tmp_path))
    application.initialize()

    application.game_engine.enroll_player()
    application.game_engine.start_game("one_ball")
    application.dispatcher.process()
    application.game_engine.launch_ball()
    application.game_engine.drain_ball()
    application.dispatcher.process()
    assert application.mode_controller.mode is AppMode.HIGHSCORE

    application.mode_controller.finish_highscore()
    application.dispatcher.process()
    assert application.mode_controller.mode is AppMode.PASSIVE
    assert application.game_engine.is_game_over is False
    assert application.game_engine.players == []

    application.game_engine.enroll_player()
    application.game_engine.start_game("one_ball")
    application.dispatcher.process()

    assert application.game_engine.is_game_started is True
    assert application.game_engine.players == [1]

def test_keyboard_controls_enroll_start_launch_and_advance_player(tmp_path, monkeypatch) -> None:
    """Verify keyboard buttons drive the multiplayer game lifecycle."""
    import pinballengine.app as app_module

    switches = [
        {"id": switch_id, "name": switch_id, "mux": 1, "channel": channel, "debounce_ms": 5, "type": "mechanical"}
        for channel, switch_id in enumerate(("enroll", "start", "plunger", "drain"), start=6)
    ]
    (tmp_path / "switches.json").write_text(json.dumps({"switches": switches}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(
        json.dumps({"keys": {"n": "enroll", "m": "start", "x": "plunger", "c": "drain"}}),
        encoding="utf-8",
    )
    _write_settings(tmp_path, controls=True)
    monkeypatch.setattr(app_module.KeyboardSwitchInput, "start", lambda self: None)
    application = PinballApplication(str(tmp_path), input_mode="keyboard")
    application.initialize()

    def press_key(key: str) -> None:
        application.input_source.handle_key(key, True)
        application.input_source.handle_key(key, False)
        application.process_events()

    press_key("n")
    press_key("m")
    press_key("n")

    assert application.game_engine.players == [1, 2]
    assert application.game_engine.is_game_started is True
    assert application.game_engine.is_roster_locked is False

    press_key("x")
    press_key("c")

    assert application.game_engine.is_roster_locked is True
    assert application.game_engine.current_player_number == 2
    assert application.game_engine.is_ball_staged is True
    application.shutdown()