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
    (tmp_path / "groups.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    application = PinballApplication(config_dir=str(tmp_path))
    application.initialize()
    application.initialize()
    assert application.switches.switch_count == 1
    assert application.group_engine is not None

def test_load_groups(tmp_path) -> None:
    """Verify that valid ALL and SEQUENCE groups can be loaded."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}, {"id": "switch_2", "name": "Switch 2", "mux": 0, "channel": 1, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "gates", "type": "ALL", "switches": ["switch_1", "switch_2"]}, {"id": "right_ramp", "type": "SEQUENCE", "switches": ["switch_1", "switch_2"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    manager = ConfigurationManager(tmp_path)
    assert manager.load_groups() == groups["groups"]

def test_duplicate_group_id(tmp_path) -> None:
    """Verify that duplicate group identifiers are rejected."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["switch_1"]}, {"id": "group_1", "type": "SEQUENCE", "switches": ["switch_1"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate group identifier"):
        ConfigurationManager(tmp_path).load_groups()

def test_invalid_group_type(tmp_path) -> None:
    """Verify that unsupported group types are rejected."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "RANDOM", "switches": ["switch_1"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid group type"):
        ConfigurationManager(tmp_path).load_groups()

def test_group_requires_switch(tmp_path) -> None:
    """Verify that a group cannot be empty."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": []}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one switch"):
        ConfigurationManager(tmp_path).load_groups()

def test_unknown_group_switch(tmp_path) -> None:
    """Verify that every group switch exists in the switch configuration."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "ALL", "switches": ["missing_switch"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown switch"):
        ConfigurationManager(tmp_path).load_groups()

def test_duplicate_group_switch(tmp_path) -> None:
    """Verify that a switch cannot occur twice in one group."""
    switches = {"switches": [{"id": "switch_1", "name": "Switch 1", "mux": 0, "channel": 0, "debounce_ms": 5, "type": "mechanical"}]}
    groups = {"groups": [{"id": "group_1", "type": "SEQUENCE", "switches": ["switch_1", "switch_1"]}]}
    (tmp_path / "switches.json").write_text(json.dumps(switches), encoding="utf-8")
    (tmp_path / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate switch"):
        ConfigurationManager(tmp_path).load_groups()