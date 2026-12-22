"""Test Pinballengine configuration loading and validation."""

import json
import pytest
from pinballengine.config.manager import ConfigurationManager

def _valid_settings() -> dict:
    return {
        "max_players": 4,
        "modes": {
            "standard": {
                "balls_per_player_options": [3, 5],
                "default_balls_per_player": 3,
            },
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

def test_load_settings(tmp_path) -> None:
    """Verify settings for players, modes, and audio load together."""
    settings = _valid_settings()
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_settings() == settings

def test_settings_reject_invalid_standard_ball_count(tmp_path) -> None:
    """Verify standard mode defaults to one of the configured ball options."""
    settings = _valid_settings()
    settings["modes"]["standard"]["default_balls_per_player"] = 4
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid default balls per player"):
        ConfigurationManager(tmp_path).load_settings()

def test_settings_require_unlimited_timed_mode(tmp_path) -> None:
    """Verify timed mode cannot accidentally impose a ball limit."""
    settings = _valid_settings()
    settings["modes"]["timed"]["unlimited_balls"] = False
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    with pytest.raises(ValueError, match="must use unlimited balls"):
        ConfigurationManager(tmp_path).load_settings()

def test_settings_reject_out_of_range_volume(tmp_path) -> None:
    """Verify audio volumes are percentages in the 0-100 range."""
    settings = _valid_settings()
    settings["audio"]["effects_volume"] = 101
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid effects_volume"):
        ConfigurationManager(tmp_path).load_settings()

def test_settings_reject_non_positive_app_mode_duration(tmp_path) -> None:
    """Verify app-mode transitions are configured with positive durations."""
    settings = _valid_settings()
    settings["app_modes"]["passive_idle_timeout_seconds"] = 0
    (tmp_path / "settings.json").write_text(json.dumps(settings), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid passive_idle_timeout_seconds"):
        ConfigurationManager(tmp_path).load_settings()

def test_load_switches(tmp_path) -> None:
    """Verify that a valid switch configuration can be loaded."""
    data = {"switches": [{"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    switches = manager.load_switches()
    assert len(switches) == 1
    assert switches[0]["id"] == "test_switch"

def test_switch_activation_score_is_optional_and_validated(tmp_path) -> None:
    """Verify missing scores default to zero and explicit scores are accepted."""
    switches = {
        "switches": [
            {"id": "unscored", "name": "Unscored", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"},
            {"id": "scored", "name": "Scored", "mux": 0, "channel": 1, "debounce_ms": 5, "type": "mechanical", "activation_score": 10},
        ]
    }
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_switches() == switches["switches"]

def test_switch_rejects_invalid_activation_score(tmp_path) -> None:
    """Verify switch scores must be non-negative integers."""
    switch = {"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical", "activation_score": -10}
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid activation score"):
        ConfigurationManager(tmp_path).load_switches()

def test_load_keyboard_mapping(tmp_path) -> None:
    """Verify that keyboard keys can map to configured switches."""
    switch = {"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "keyboard.json").write_text(json.dumps({"keys": {"a": "test_switch"}}), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_keyboard_mapping() == {"a": "test_switch"}

def test_load_keyboard_mapping_accepts_admin_actions(tmp_path) -> None:
    """Verify admin and exit targets are actions, not hardware switches."""
    switch = {"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    mappings = {"[": "admin", "]": "exit"}
    (tmp_path / "keyboard.json").write_text(json.dumps({"keys": mappings}), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_keyboard_mapping() == mappings

def test_load_hardware_configuration(tmp_path) -> None:
    """Verify the four shared address and four mux signal pins are validated."""
    hardware = {
        "select_pins": [5, 6, 13, 19],
        "mux_pins": [12, 16, 20, 21],
        "active_low": True,
        "settle_time_us": 10,
    }
    (tmp_path / "hardware.json").write_text(json.dumps(hardware), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_hardware() == hardware

def test_hardware_configuration_rejects_non_gpio_pin(tmp_path) -> None:
    """Verify that hardware pin numbers use the Raspberry Pi BCM GPIO range."""
    hardware = {"select_pins": [5, 6, 13, 40], "mux_pins": [12, 16, 20, 21]}
    (tmp_path / "hardware.json").write_text(json.dumps(hardware), encoding="utf-8")

    with pytest.raises(ValueError, match="four distinct GPIO pins"):
        ConfigurationManager(tmp_path).load_hardware()

def test_duplicate_switch_id(tmp_path) -> None:
    """Verify that duplicate switch identifiers are rejected."""
    switch = {"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    data = {"switches": [switch, {**switch, "channel": 1}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    with pytest.raises(ValueError, match="Duplicate switch identifier"):
        manager.load_switches()

def test_duplicate_mux_channel(tmp_path) -> None:
    """Verify that duplicate multiplexer assignments are rejected."""
    switch = {"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    data = {"switches": [switch, {**switch, "id": "switch_2"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    with pytest.raises(ValueError, match="Duplicate multiplexer assignment"):
        manager.load_switches()

def test_invalid_mux(tmp_path) -> None:
    """Verify that invalid multiplexer numbers are rejected."""
    data = {"switches": [{"id": "test_switch", "name": "Test Switch", "mux": 4, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    with pytest.raises(ValueError, match="Invalid multiplexer"):
        manager.load_switches()

def test_missing_field(tmp_path) -> None:
    """Verify that missing required fields are rejected."""
    data = {"switches": [{"id": "test_switch"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    with pytest.raises(ValueError, match="Missing required"):
        manager.load_switches()

def test_application_switch_registration(tmp_path) -> None:
    """Verify that the application registers configured switches."""
    from pinballengine.app import PinballApplication
    data = {"switches": [{"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (tmp_path / "settings.json").write_text(json.dumps(_valid_settings()), encoding="utf-8")
    application = PinballApplication(config_dir=str(tmp_path))
    application.initialize()
    application.initialize()
    assert application.switches.switch_count == 1
    assert application.group_engine is not None

def test_load_groups(tmp_path) -> None:
    """Verify that valid ALL and SEQUENCE groups can be loaded."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}, {"id": "switch_2", "name": "Switch 2", "mux": 0, "channel": 1, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "gates", "type": "ALL", "switches": ["switch_1", "switch_2"], "completion_score": 100}, {"id": "right_ramp", "type": "SEQUENCE", "switches": ["switch_1", "switch_2"], "completion_score": 250}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    assert manager.load_groups() == groups["groups"]

def test_load_combos_validates_group_references(tmp_path) -> None:
    """Verify combos reference configured groups and preserve their settings."""
    groups = [
        {"id": "left_ramp", "type": "SEQUENCE", "switches": ["s1"], "completion_score": 100},
        {"id": "alta_curva", "type": "SEQUENCE", "switches": ["s2"], "completion_score": 100},
    ]
    combos = [{"id": "left_ramp_alta_curva", "groups": ["left_ramp", "alta_curva"], "window_ms": 5000, "streak_window_ms": 8000, "bonus_score": 500, "repeat_bonus": 250}]
    (tmp_path / "combos.json").write_text(json.dumps({"combos": combos}), encoding="utf-8")

    assert ConfigurationManager(tmp_path).load_combos(groups) == combos

def test_load_combos_defaults_to_empty_when_not_configured(tmp_path) -> None:
    """Verify projects without combos keep working with no combo definitions."""
    assert ConfigurationManager(tmp_path).load_combos([]) == []

def test_load_combos_rejects_unknown_group(tmp_path) -> None:
    """Verify a combo cannot reference a group that does not exist."""
    combo = {"id": "bad_combo", "groups": ["left_ramp", "missing_group"], "window_ms": 5000, "streak_window_ms": 8000, "bonus_score": 500, "repeat_bonus": 250}
    (tmp_path / "combos.json").write_text(json.dumps({"combos": [combo]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Unknown group in combo"):
        ConfigurationManager(tmp_path).load_combos([{"id": "left_ramp"}])

def test_load_combos_rejects_invalid_streak_settings(tmp_path) -> None:
    """Verify streak windows must be positive and repeat bonuses non-negative."""
    combo = {
        "id": "left_ramp_alta_curva",
        "groups": ["left_ramp", "alta_curva"],
        "window_ms": 5000,
        "streak_window_ms": 8000,
        "bonus_score": 500,
        "repeat_bonus": -250,
    }
    (tmp_path / "combos.json").write_text(json.dumps({"combos": [combo]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid repeated combo bonus"):
        ConfigurationManager(tmp_path).load_combos([{"id": "left_ramp"}, {"id": "alta_curva"}])

def test_duplicate_group_id(tmp_path) -> None:
    """Verify that duplicate group identifiers are rejected."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["switch_1"], "completion_score": 100}, {"id": "group_1", "type": "SEQUENCE", "switches": ["switch_1"], "completion_score": 100}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate group identifier"):
        ConfigurationManager(tmp_path).load_groups()

def test_group_requires_completion_score(tmp_path) -> None:
    """Verify that every group defines its completion score."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["switch_1"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")

    with pytest.raises(ValueError, match="Missing required group configuration field"):
        ConfigurationManager(tmp_path).load_groups()

def test_group_rejects_invalid_completion_score(tmp_path) -> None:
    """Verify completion scores must be non-negative integers."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["switch_1"], "completion_score": True}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid completion score"):
        ConfigurationManager(tmp_path).load_groups()

def test_group_streak_settings_must_be_configured_together(tmp_path) -> None:
    """Verify group streak options require both a timeout and repeat bonus."""
    switch = {"id": "right_ramp", "name": "Right Ramp", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}
    group = {"id": "right_ramp", "type": "ALL", "switches": ["right_ramp"], "completion_score": 100, "repeat_bonus": 250}
    (tmp_path / "switches.json").write_text(json.dumps({"switches": [switch]}), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": [group]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Group streak requires both"):
        ConfigurationManager(tmp_path).load_groups()

def test_refresh_timeout_policy_requires_timeout(tmp_path) -> None:
    """Verify spinner repeat policy cannot be enabled without a timeout."""
    switches = {"switches": [{"id": "spinner", "name": "Spinner", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    group = {
        "id": "spinner_shot",
        "type": "SEQUENCE",
        "switches": ["spinner"],
        "completion_score": 100,
        "entry_repeat_policy": "REFRESH_TIMEOUT",
    }
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": [group]}), encoding="utf-8")

    with pytest.raises(ValueError, match="REFRESH_TIMEOUT requires timeout_ms"):
        ConfigurationManager(tmp_path).load_groups()

def test_sequence_rejects_non_positive_timeout(tmp_path) -> None:
    """Verify sequence timeouts must be positive integer milliseconds."""
    switches = {"switches": [{"id": "spinner", "name": "Spinner", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    group = {
        "id": "spinner_shot",
        "type": "SEQUENCE",
        "switches": ["spinner"],
        "completion_score": 100,
        "timeout_ms": 0,
    }
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps({"groups": [group]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid sequence timeout"):
        ConfigurationManager(tmp_path).load_groups()

def test_invalid_group_type(tmp_path) -> None:
    """Verify that unsupported group types are rejected."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "RANDOM", "switches": ["switch_1"], "completion_score": 100}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid group type"):
        ConfigurationManager(tmp_path).load_groups()

def test_group_requires_switch(tmp_path) -> None:
    """Verify that a group cannot be empty."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": [], "completion_score": 100}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one switch"):
        ConfigurationManager(tmp_path).load_groups()

def test_unknown_group_switch(tmp_path) -> None:
    """Verify that every group switch exists in the switch configuration."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["missing_switch"], "completion_score": 100}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown switch"):
        ConfigurationManager(tmp_path).load_groups()

def test_duplicate_group_switch(tmp_path) -> None:
    """Verify that a switch cannot occur twice in one group."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "SEQUENCE", "switches": ["switch_1", "switch_1"], "completion_score": 100}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate switch"):
        ConfigurationManager(tmp_path).load_groups()