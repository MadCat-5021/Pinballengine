"""
Tests for the Pinballengine application lifecycle.
"""

from pinballengine.app import PinballApplication


def test_application_initial_state():
    """Verify that the application starts in an inactive state."""

    application = PinballApplication()

    assert application.is_running is False


def test_application_shutdown():
    """Verify that shutdown resets the running state."""

    application = PinballApplication()

    application.is_running = True
    application.shutdown()

    assert application.is_running is False


def test_application_run():
    """Verify that the application completes its initial lifecycle."""

    application = PinballApplication()

    application.run()

    assert application.is_running is False
