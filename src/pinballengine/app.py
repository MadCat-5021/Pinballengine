"""Pinballengine application lifecycle management."""

import argparse
import time

from pinballengine.config.manager import ConfigurationManager
from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.groups import GroupEngine
from pinballengine.hardware.inputs import KeyboardSwitchInput, MultiplexerSwitchInput
from pinballengine.hardware.raspberry_mux import RaspberryPiMuxReader
from pinballengine.hardware.simulator.switches import SwitchSimulator

class PinballApplication:
    """Manage application initialization, execution, and shutdown."""
    def __init__(self, config_dir: str = "config", input_mode: str = "simulator") -> None:
        """Initialize application state and components."""
        if input_mode not in ("simulator", "keyboard", "raspberry"):
            raise ValueError(f"Unsupported input mode: {input_mode}")
        self.is_running = False
        self.input_mode = input_mode
        self.dispatcher = EventDispatcher()
        self.switches = SwitchSimulator(self.dispatcher)
        self.config = ConfigurationManager(config_dir)
        self.input_source = None
        self.group_engine = None
        self._initialized = False
    def initialize(self) -> None:
        """Load configuration and initialize application components."""
        if self._initialized:
            return
        print("Initializing Pinballengine...")
        switch_config = self.config.load_switches()
        for switch in switch_config:
            self.switches.register(switch["id"])
        group_config = self.config.load_groups()
        self.group_engine = GroupEngine(self.dispatcher, group_config)
        if self.input_mode == "keyboard":
            self.input_source = KeyboardSwitchInput(
                self.switches,
                self.config.load_keyboard_mapping(),
            )
            self.input_source.start()
        elif self.input_mode == "raspberry":
            hardware = self.config.load_hardware()
            reader = RaspberryPiMuxReader(
                hardware["select_pins"],
                hardware["mux_pins"],
                active_low=hardware.get("active_low", True),
                settle_time_us=hardware.get("settle_time_us", 10),
            )
            self.input_source = MultiplexerSwitchInput(
                self.switches,
                switch_config,
                reader,
                active_low=hardware.get("active_low", True),
            )
        self._initialized = True
    def run(self) -> None:
        """Run the application."""
        try:
            self.initialize()
            self.is_running = True
            print("Pinballengine started.")
            if self.input_mode == "simulator":
                self.process_events()
            else:
                while self.is_running:
                    self.process_events()
                    time.sleep(0.001)
        finally:
            self.shutdown()
    def process_events(self) -> None:
        """Process pending application events."""
        if self.input_source is not None:
            self.input_source.poll()
        self.dispatcher.process()
    def shutdown(self) -> None:
        """Shut down application components."""
        self.is_running = False
        if self.input_source is not None:
            self.input_source.stop()
            self.input_source = None
        print("Pinballengine stopped.")

def main() -> None:
    """Start the Pinballengine application."""
    parser = argparse.ArgumentParser(description="Run Pinballengine with a selected switch input")
    parser.add_argument(
        "--input",
        choices=("simulator", "keyboard", "raspberry"),
        default="keyboard",
        help="switch input source (default: keyboard)",
    )
    args = parser.parse_args()
    application = PinballApplication(input_mode=args.input)
    application.run()

if __name__ == "__main__":
    main()