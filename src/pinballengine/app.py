"""Pinballengine application lifecycle management."""

from pinballengine.config.manager import ConfigurationManager
from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.hardware.simulator.switches import SwitchSimulator

class PinballApplication:
    """Manage application initialization, execution, and shutdown."""
    def __init__(self, config_dir: str = "config") -> None:
        """Initialize application state and components."""
        self.is_running = False
        self.dispatcher = EventDispatcher()
        self.switches = SwitchSimulator(self.dispatcher)
        self.config = ConfigurationManager(config_dir)
        self._initialized = False
    def initialize(self) -> None:
        """Load configuration and initialize application components."""
        if self._initialized:
            return
        print("Initializing Pinballengine...")
        switch_config = self.config.load_switches()
        for switch in switch_config:
            self.switches.register(switch["id"])
        self._initialized = True
    def run(self) -> None:
        """Run the application."""
        try:
            self.initialize()
            self.is_running = True
            print("Pinballengine started.")
            self.process_events()
        finally:
            self.shutdown()
    def process_events(self) -> None:
        """Process pending application events."""
        self.dispatcher.process()
    def shutdown(self) -> None:
        """Shut down application components."""
        self.is_running = False
        print("Pinballengine stopped.")

def main() -> None:
    """Start the Pinballengine application."""
    application = PinballApplication()
    application.run()

if __name__ == "__main__":
    main()