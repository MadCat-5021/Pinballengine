"""Test Pinballengine configuration loading and validation."""

import json
import pytest
from pinballengine.config.manager import ConfigurationManager

def test_load_switches(tmp_path) -> None:
    """Verify that a valid switch configuration can be loaded."""
    data = {"switches": [{"id": "test_switch", "name": "Test Switch", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    (tmp_path / "switches.json").write_text(json.dumps(data), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    switches = manager.load_switches()
    assert len(switches) == 1
    assert switches[0]["id"] == "test_switch"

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
    application = PinballApplication(config_dir=str(tmp_path))
    application.initialize()
    application.initialize()
    assert application.switches.switch_count == 1