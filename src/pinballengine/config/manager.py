"""Load and validate Pinballengine configuration files."""

import json
from pathlib import Path

class ConfigurationManager:
    """Manage application configuration loading and validation."""
    def __init__(self, config_dir: str | Path = "config") -> None:
        """Initialize the configuration directory."""
        self.config_dir = Path(config_dir)
    def load_settings(self, switch_ids: set[str] | None = None) -> dict:
        """Load and validate game modes and general application settings."""
        file_path = self.config_dir / "settings.json"
        with file_path.open("r", encoding="utf-8") as file:
            settings = json.load(file)
        if not isinstance(settings, dict):
            raise ValueError("Invalid settings configuration format")
        max_players = settings.get("max_players")
        if type(max_players) is not int or not 1 <= max_players <= 4:
            raise ValueError(f"Invalid maximum player count: {max_players}")
        modes = settings.get("modes")
        if not isinstance(modes, dict):
            raise ValueError("Invalid game modes configuration")
        default_mode = settings.get("default_mode", "standard")
        if default_mode not in modes:
            raise ValueError(f"Invalid default game mode: {default_mode}")
        controls = settings.get("controls", {})
        if not isinstance(controls, dict):
            raise ValueError("Invalid game controls configuration")
        control_fields = (
            "start_switch_id",
            "enroll_switch_id",
            "launch_switch_id",
            "drain_switch_id",
        )
        control_switch_ids = [controls.get(field) for field in control_fields if field in controls]
        if any(not isinstance(switch_id, str) or not switch_id for switch_id in control_switch_ids):
            raise ValueError("Invalid game control switch identifier")
        if len(set(control_switch_ids)) != len(control_switch_ids):
            raise ValueError("Game control switch identifiers must be unique")
        if switch_ids is not None:
            unknown_controls = set(control_switch_ids) - switch_ids
            if unknown_controls:
                raise ValueError(f"Unknown game control switch: {min(unknown_controls)}")
        admin_hold_switch_ids = controls.get("admin_hold_switch_ids")
        if admin_hold_switch_ids is not None and (
            not isinstance(admin_hold_switch_ids, list)
            or len(admin_hold_switch_ids) != 2
            or any(not isinstance(switch_id, str) or not switch_id for switch_id in admin_hold_switch_ids)
            or len(set(admin_hold_switch_ids)) != 2
        ):
            raise ValueError("Admin hold requires two distinct switch identifiers")
        if switch_ids is not None and admin_hold_switch_ids is not None:
            unknown_admin_switches = set(admin_hold_switch_ids) - switch_ids
            if unknown_admin_switches:
                raise ValueError(f"Unknown admin hold switch: {min(unknown_admin_switches)}")
        app_modes = settings.get("app_modes", {})
        if not isinstance(app_modes, dict):
            raise ValueError("Invalid application modes configuration")
        for duration_name in (
            "attract_duration_seconds",
            "passive_idle_timeout_seconds",
            "attentive_idle_timeout_seconds",
            "highscore_duration_seconds",
            "admin_hold_duration_seconds",
        ):
            duration = app_modes.get(duration_name)
            if type(duration) is not int or duration <= 0:
                raise ValueError(f"Invalid {duration_name}: {duration}")
        self._validate_standard_mode(modes.get("standard"))
        self._validate_timed_mode(modes.get("timed"))
        self._validate_one_ball_mode(modes.get("one_ball"))
        audio = settings.get("audio")
        if not isinstance(audio, dict):
            raise ValueError("Invalid audio configuration")
        for volume_name in ("master_volume", "music_volume", "effects_volume"):
            volume = audio.get(volume_name)
            if type(volume) is not int or not 0 <= volume <= 100:
                raise ValueError(f"Invalid {volume_name}: {volume}")
        return settings
    @staticmethod
    def _validate_standard_mode(mode: object) -> None:
        if not isinstance(mode, dict):
            raise ValueError("Invalid standard mode configuration")
        ball_options = mode.get("balls_per_player_options")
        default_balls = mode.get("default_balls_per_player")
        if (
            not isinstance(ball_options, list)
            or not ball_options
            or any(type(value) is not int or value <= 0 for value in ball_options)
            or len(set(ball_options)) != len(ball_options)
        ):
            raise ValueError("Invalid standard-mode ball options")
        if type(default_balls) is not int or default_balls not in ball_options:
            raise ValueError(f"Invalid default balls per player: {default_balls}")
    @staticmethod
    def _validate_timed_mode(mode: object) -> None:
        if not isinstance(mode, dict):
            raise ValueError("Invalid timed mode configuration")
        duration_seconds = mode.get("duration_seconds")
        unlimited_balls = mode.get("unlimited_balls")
        if type(duration_seconds) is not int or duration_seconds <= 0:
            raise ValueError(f"Invalid timed-mode duration: {duration_seconds}")
        if unlimited_balls is not True:
            raise ValueError("Timed mode must use unlimited balls")
    @staticmethod
    def _validate_one_ball_mode(mode: object) -> None:
        if not isinstance(mode, dict) or mode.get("balls_per_player") != 1:
            raise ValueError("One-ball mode must have exactly one ball per player")
    def load_switches(self) -> list[dict]:
        """Load and validate switch configuration."""
        file_path = self.config_dir / "switches.json"
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("switches"), list):
            raise ValueError("Invalid switch configuration format")
        switches = data["switches"]
        self._validate_switches(switches)
        return switches
    def load_keyboard_mapping(self) -> dict[str, str]:
        """Load key-to-switch mappings and verify their switch identifiers."""
        file_path = self.config_dir / "keyboard.json"
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
            raise ValueError("Invalid keyboard configuration format")
        switch_ids = {switch["id"] for switch in self.load_switches()}
        mappings = data["keys"]
        seen_keys = set()
        for key, switch_id in mappings.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"Invalid keyboard key: {key}")
            normalized_key = key.strip().lower()
            if normalized_key in seen_keys:
                raise ValueError(f"Duplicate keyboard key: {key}")
            if not isinstance(switch_id, str) or (
                switch_id not in switch_ids and switch_id not in ("admin", "exit")
            ):
                raise ValueError(f"Unknown switch in keyboard mapping: {switch_id}")
            seen_keys.add(normalized_key)
        return mappings
    def load_hardware(self) -> dict:
        """Load and validate Raspberry Pi multiplexer GPIO configuration."""
        file_path = self.config_dir / "hardware.json"
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            raise ValueError("Invalid hardware configuration format")
        select_pins = data.get("select_pins")
        mux_pins = data.get("mux_pins")
        if not self._valid_pin_list(select_pins) or not self._valid_pin_list(mux_pins):
            raise ValueError("Hardware configuration requires four distinct GPIO pins per pin list")
        if set(select_pins) & set(mux_pins):
            raise ValueError("Select pins and mux signal pins must be distinct")
        if "active_low" in data and type(data["active_low"]) is not bool:
            raise ValueError("Invalid active_low value")
        settle_time_us = data.get("settle_time_us", 10)
        if type(settle_time_us) is not int or settle_time_us < 0:
            raise ValueError(f"Invalid mux settle time: {settle_time_us}")
        return data
    @staticmethod
    def _valid_pin_list(pins: object) -> bool:
        return (
            isinstance(pins, list)
            and len(pins) == 4
            and all(type(pin) is int and 0 <= pin <= 27 for pin in pins)
            and len(set(pins)) == 4
        )
    def _validate_switches(self, switches: list[dict]) -> None:
        """Validate switch identifiers and multiplexer assignments."""
        switch_ids = set()
        mux_channels = set()
        for switch in switches:
            if not isinstance(switch, dict):
                raise ValueError("Invalid switch entry")
            required = ("id", "name", "mux", "channel", "debounce_ms", "type")
            if any(key not in switch for key in required):
                raise ValueError("Missing required switch configuration field")
            switch_id = switch["id"]
            mux = switch["mux"]
            channel = switch["channel"]
            debounce = switch["debounce_ms"]
            activation_score = switch.get("activation_score", 0)
            if not isinstance(switch_id, str) or not switch_id:
                raise ValueError("Invalid switch identifier")
            if switch_id in switch_ids:
                raise ValueError(f"Duplicate switch identifier: {switch_id}")
            if type(mux) is not int or not 0 <= mux <= 3:
                raise ValueError(f"Invalid multiplexer: {mux}")
            if type(channel) is not int or not 0 <= channel <= 15:
                raise ValueError(f"Invalid multiplexer channel: {channel}")
            if (mux, channel) in mux_channels:
                raise ValueError(f"Duplicate multiplexer assignment: {mux}/{channel}")
            if type(debounce) is not int or debounce < 0:
                raise ValueError(f"Invalid debounce value: {debounce}")
            if type(activation_score) is not int or activation_score < 0:
                raise ValueError(f"Invalid activation score for switch {switch_id}: {activation_score}")
            switch_ids.add(switch_id)
            mux_channels.add((mux, channel))
    def load_groups(self) -> list[dict]:
        """Load and validate group configuration."""
        file_path = self.config_dir / "groups.json"
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
            raise ValueError("Invalid group configuration format")
        groups = data["groups"]
        switches = self.load_switches()
        switch_ids = {switch["id"] for switch in switches}
        self._validate_groups(groups, switch_ids)
        return groups
    def load_combos(self, groups: list[dict]) -> list[dict]:
        """Load and validate ordered group combos and their bonus settings."""
        file_path = self.config_dir / "combos.json"
        if not file_path.exists():
            return []
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict) or not isinstance(data.get("combos"), list):
            raise ValueError("Invalid combo configuration format")
        combos = data["combos"]
        group_ids = {group["id"] for group in groups}
        self._validate_combos(combos, group_ids)
        return combos
    def _validate_combos(self, combos: list[dict], group_ids: set[str]) -> None:
        """Validate combo identifiers, group order, time windows, and bonuses."""
        combo_ids = set()
        for combo in combos:
            if not isinstance(combo, dict):
                raise ValueError("Invalid combo entry")
            required = (
                "id",
                "groups",
                "window_ms",
                "streak_window_ms",
                "bonus_score",
                "repeat_bonus",
            )
            if any(key not in combo for key in required):
                raise ValueError("Missing required combo configuration field")
            combo_id = combo["id"]
            group_sequence = combo["groups"]
            window_ms = combo["window_ms"]
            streak_window_ms = combo["streak_window_ms"]
            bonus_score = combo["bonus_score"]
            repeat_bonus = combo["repeat_bonus"]
            if not isinstance(combo_id, str) or not combo_id:
                raise ValueError("Invalid combo identifier")
            if combo_id in combo_ids:
                raise ValueError(f"Duplicate combo identifier: {combo_id}")
            if not isinstance(group_sequence, list) or len(group_sequence) < 2:
                raise ValueError(f"Combo must contain at least two groups: {combo_id}")
            if any(not isinstance(group_id, str) or group_id not in group_ids for group_id in group_sequence):
                raise ValueError(f"Unknown group in combo: {combo_id}")
            if type(window_ms) is not int or window_ms <= 0:
                raise ValueError(f"Invalid combo window for {combo_id}: {window_ms}")
            if type(streak_window_ms) is not int or streak_window_ms <= 0:
                raise ValueError(f"Invalid combo streak window for {combo_id}: {streak_window_ms}")
            if type(bonus_score) is not int or bonus_score < 0:
                raise ValueError(f"Invalid combo bonus for {combo_id}: {bonus_score}")
            if type(repeat_bonus) is not int or repeat_bonus < 0:
                raise ValueError(f"Invalid repeated combo bonus for {combo_id}: {repeat_bonus}")
            combo_ids.add(combo_id)
    def _validate_groups(self, groups: list[dict], switch_ids: set[str]) -> None:
        """Validate group identifiers, types, and switch references."""
        group_ids = set()
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError("Invalid group entry")
            required = ("id", "type", "switches", "completion_score")
            if any(key not in group for key in required):
                raise ValueError("Missing required group configuration field")
            group_id = group["id"]
            group_type = group["type"]
            group_switches = group["switches"]
            completion_score = group["completion_score"]
            timeout_ms = group.get("timeout_ms")
            entry_repeat_policy = group.get("entry_repeat_policy", "ROLLBACK")
            streak_window_ms = group.get("streak_window_ms")
            repeat_bonus = group.get("repeat_bonus")
            if not isinstance(group_id, str) or not group_id:
                raise ValueError("Invalid group identifier")
            if group_id in group_ids:
                raise ValueError(f"Duplicate group identifier: {group_id}")
            if group_type not in ("ALL", "SEQUENCE"):
                raise ValueError(f"Invalid group type: {group_type}")
            if type(completion_score) is not int or completion_score < 0:
                raise ValueError(f"Invalid completion score for group {group_id}: {completion_score}")
            if group_type != "SEQUENCE" and (
                "timeout_ms" in group or "entry_repeat_policy" in group
            ):
                raise ValueError(f"Sequence options are only valid for SEQUENCE groups: {group_id}")
            if timeout_ms is not None and (type(timeout_ms) is not int or timeout_ms <= 0):
                raise ValueError(f"Invalid sequence timeout for group {group_id}: {timeout_ms}")
            if entry_repeat_policy not in ("ROLLBACK", "REFRESH_TIMEOUT"):
                raise ValueError(f"Invalid entry repeat policy for group {group_id}: {entry_repeat_policy}")
            if entry_repeat_policy == "REFRESH_TIMEOUT" and timeout_ms is None:
                raise ValueError(f"REFRESH_TIMEOUT requires timeout_ms for group {group_id}")
            if (streak_window_ms is None) != (repeat_bonus is None):
                raise ValueError(f"Group streak requires both streak_window_ms and repeat_bonus: {group_id}")
            if streak_window_ms is not None and (type(streak_window_ms) is not int or streak_window_ms <= 0):
                raise ValueError(f"Invalid group streak window for {group_id}: {streak_window_ms}")
            if repeat_bonus is not None and (type(repeat_bonus) is not int or repeat_bonus < 0):
                raise ValueError(f"Invalid group repeat bonus for {group_id}: {repeat_bonus}")
            if not isinstance(group_switches, list) or not group_switches:
                raise ValueError(f"Group must contain at least one switch: {group_id}")
            seen_switches = set()
            for switch_id in group_switches:
                if not isinstance(switch_id, str) or not switch_id:
                    raise ValueError(f"Invalid switch identifier in group: {group_id}")
                if switch_id in seen_switches:
                    raise ValueError(f"Duplicate switch in group: {switch_id}")
                if switch_id not in switch_ids:
                    raise ValueError(f"Unknown switch in group: {switch_id}")
                seen_switches.add(switch_id)
            group_ids.add(group_id)