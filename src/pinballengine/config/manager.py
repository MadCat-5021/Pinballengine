"""Load and validate Pinballengine configuration files."""

import json
from pathlib import Path

class ConfigurationManager:
    """Manage application configuration loading and validation."""
    def __init__(self, config_dir: str | Path = "config") -> None:
        """Initialize the configuration directory."""
        self.config_dir = Path(config_dir)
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
            if not isinstance(switch_id, str) or switch_id not in switch_ids:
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
            if not isinstance(group_id, str) or not group_id:
                raise ValueError("Invalid group identifier")
            if group_id in group_ids:
                raise ValueError(f"Duplicate group identifier: {group_id}")
            if group_type not in ("ALL", "SEQUENCE"):
                raise ValueError(f"Invalid group type: {group_type}")
            if type(completion_score) is not int or completion_score < 0:
                raise ValueError(f"Invalid completion score for group {group_id}: {completion_score}")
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