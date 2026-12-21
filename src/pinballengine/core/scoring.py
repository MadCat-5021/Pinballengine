"""Award configured points for completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    ComboCompleted,
    GroupCompleted,
    GroupStreakAdvanced,
    ScoreChanged,
    SwitchClosed,
)


class ScoreEngine:
    """Track the current score and award points for completed groups."""

    def __init__(
        self,
        dispatcher: EventDispatcher,
        groups: list[dict],
        switches: list[dict],
        combos: list[dict] | None = None,
    ) -> None:
        self.dispatcher = dispatcher
        self._completion_scores = {
            group["id"]: group["completion_score"]
            for group in groups
        }
        self._group_repeat_bonuses = {
            group["id"]: group.get("repeat_bonus", 0)
            for group in groups
        }
        self._activation_scores = {
            switch["id"]: switch.get("activation_score", 0)
            for switch in switches
        }
        self._combo_bonuses = {
            combo["id"]: (combo["bonus_score"], combo["repeat_bonus"])
            for combo in combos or []
        }
        self._total_score = 0
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)
        dispatcher.subscribe(GroupCompleted, self.on_group_completed)
        dispatcher.subscribe(GroupStreakAdvanced, self.on_group_streak_advanced)
        dispatcher.subscribe(ComboCompleted, self.on_combo_completed)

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
        self._award("group", event.group_id, points_awarded)

    def on_switch_closed(self, event: SwitchClosed) -> None:
        """Add the switch's optional score when it is activated."""
        points_awarded = self._activation_scores.get(event.switch_id, 0)
        self._award("switch", event.switch_id, points_awarded)

    def on_group_streak_advanced(self, event: GroupStreakAdvanced) -> None:
        """Award an incremental bonus for each repeated group completion."""
        repeat_bonus = self._group_repeat_bonuses.get(event.group_id, 0)
        self._award("group_streak", event.group_id, repeat_bonus * (event.streak_count - 1))

    def on_combo_completed(self, event: ComboCompleted) -> None:
        """Award the configured bonus for a completed combo."""
        base_bonus, repeat_bonus = self._combo_bonuses.get(event.combo_id, (0, 0))
        points_awarded = base_bonus + repeat_bonus * (event.streak_count - 1)
        self._award("combo", event.combo_id, points_awarded)

    def _award(self, source_type: str, source_id: str, points_awarded: int) -> None:
        if points_awarded == 0:
            return
        self._total_score += points_awarded
        self.dispatcher.publish(
            ScoreChanged(
                source_type=source_type,
                source_id=source_id,
                points_awarded=points_awarded,
                total_score=self._total_score,
            )
        )