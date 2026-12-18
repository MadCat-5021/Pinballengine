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
            switch_ids.add(switch_id)
            mux_channels.add((mux, channel))