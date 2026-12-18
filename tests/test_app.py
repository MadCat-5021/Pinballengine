"""Tests for the Pinballengine application lifecycle."""

from pinballengine.app import PinballApplication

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