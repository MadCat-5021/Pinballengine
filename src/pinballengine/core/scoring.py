"""Award configured points for completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, ScoreChanged


class ScoreEngine:
    """Track the current score and award points for completed groups."""

    def __init__(self, dispatcher: EventDispatcher, groups: list[dict]) -> None:
        self.dispatcher = dispatcher
        self._completion_scores = {
            group["id"]: group["completion_score"]
            for group in groups
        }
        self._total_score = 0
        dispatcher.subscribe(GroupCompleted, self.on_group_completed)

    @property
    def total_score(self) -> int:
        """Return the accumulated score."""
        return self._total_score

    def on_group_completed(self, event: GroupCompleted) -> None:
        """Add the group's configured score and publish the new total."""
        try:
            points_awarded = self._completion_scores[event.group_id]
        except KeyError as error:
            raise KeyError(f"No score configured for group: {event.group_id}") from error
        self._total_score += points_awarded
        self.dispatcher.publish(
            ScoreChanged(
                group_id=event.group_id,
                points_awarded=points_awarded,
                total_score=self._total_score,
            )
        )