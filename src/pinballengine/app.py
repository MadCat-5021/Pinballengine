"""Pinballengine application lifecycle management."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.hardware.simulator.switches import SwitchSimulator

class PinballApplication:
    """Manage application initialization, execution, and shutdown."""
    def __init__(self) -> None:
        """Initialize application state."""
        self.is_running = False
        self.dispatcher = EventDispatcher()
        self.switches = SwitchSimulator(self.dispatcher)
    def initialize(self) -> None:
        """Initialize application components."""
        print("Initializing Pinballengine...")
        self.switches.register("left_sling")
        self.switches.register("right_sling")
        self.switches.register("left_ramp_entry")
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