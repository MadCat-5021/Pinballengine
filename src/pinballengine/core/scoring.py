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
        self._player_scores: dict[int, int] | None = None
        self._active_player_number: int | None = None
        self._game_active = False
        dispatcher.subscribe(SwitchClosed, self.on_switch_closed)
        dispatcher.subscribe(GroupCompleted, self.on_group_completed)
        dispatcher.subscribe(GroupStreakAdvanced, self.on_group_streak_advanced)
        dispatcher.subscribe(ComboCompleted, self.on_combo_completed)

    @property
    def total_score(self) -> int:
        """Return the accumulated score."""
        if self._player_scores is not None and self._game_active and self._active_player_number is not None:
            return self._player_scores[self._active_player_number]
        return self._total_score

    @property
    def player_scores(self) -> dict[int, int]:
        """Return a copy of the current player's score table."""
        return {} if self._player_scores is None else dict(self._player_scores)

    def configure_players(self, player_numbers: list[int]) -> None:
        """Switch from standalone scoring to scores owned by a game session."""
        self._player_scores = dict.fromkeys(player_numbers, 0)
        self._active_player_number = None
        self._game_active = False
        self._total_score = 0

    def add_player(self, player_number: int) -> None:
        """Create a score entry for a newly enrolled player."""
        if self._player_scores is None:
            raise RuntimeError("Player scoring has not been configured")
        if player_number in self._player_scores:
            raise ValueError(f"Player already exists: {player_number}")
        self._player_scores[player_number] = 0

    def start_game(self, player_numbers: list[int], active_player_number: int) -> None:
        """Reset player scores and begin scoring for a game."""
        self.configure_players(player_numbers)
        self._game_active = True
        self.set_active_player(active_player_number)

    def set_active_player(self, player_number: int) -> None:
        """Set which enrolled player receives subsequent points."""
        if not self._game_active or self._player_scores is None:
            raise RuntimeError("No game is active")
        if player_number not in self._player_scores:
            raise ValueError(f"Unknown player: {player_number}")
        self._active_player_number = player_number

    def end_game(self) -> None:
        """Stop player scoring while retaining final scores."""
        self._game_active = False
        self._active_player_number = None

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
        player_number = None
        if self._player_scores is not None:
            if not self._game_active or self._active_player_number is None:
                return
            player_number = self._active_player_number
            self._player_scores[player_number] += points_awarded
            player_total = self._player_scores[player_number]
        else:
            self._total_score += points_awarded
            player_total = self._total_score
        self.dispatcher.publish(
            ScoreChanged(
                source_type=source_type,
                source_id=source_id,
                points_awarded=points_awarded,
                total_score=player_total,
                player_number=player_number,
            )
        )