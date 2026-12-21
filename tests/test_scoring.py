"""Tests for score awards from completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import (
    ComboCompleted,
    GroupCompleted,
    GroupStreakAdvanced,
    ScoreChanged,
    SwitchClosed,
)
from pinballengine.core.scoring import ScoreEngine


def test_group_completion_awards_configured_score() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [{"id": "left_ramp", "completion_score": 1100}],
        [],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(GroupCompleted(group_id="left_ramp"))
    dispatcher.process()

    assert score_engine.total_score == 1100
    assert len(updates) == 1
    assert updates[0].source_type == "group"
    assert updates[0].source_id == "left_ramp"
    assert updates[0].points_awarded == 1100
    assert updates[0].total_score == 1100


def test_repeated_group_completion_accumulates_score() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [{"id": "gates", "completion_score": 1250}],
        [],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(GroupCompleted(group_id="gates"))
    dispatcher.publish(GroupCompleted(group_id="gates"))
    dispatcher.process()

    assert score_engine.total_score == 2500
    assert [update.total_score for update in updates] == [1250, 2500]


def test_switch_activation_awards_configured_score() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [],
        [{"id": "left_sling", "activation_score": 10}],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()

    assert score_engine.total_score == 10
    assert updates[0].source_type == "switch"
    assert updates[0].source_id == "left_sling"
    assert updates[0].points_awarded == 10


def test_switch_without_activation_score_adds_no_points() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(dispatcher, [], [{"id": "left_ramp"}])
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(SwitchClosed(switch_id="left_ramp"))
    dispatcher.process()

    assert score_engine.total_score == 0
    assert updates == []


def test_combo_completion_awards_configured_bonus() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [],
        [],
        [{"id": "left_ramp_alta_curva", "bonus_score": 500, "repeat_bonus": 250}],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(ComboCompleted(combo_id="left_ramp_alta_curva"))
    dispatcher.process()

    assert score_engine.total_score == 500
    assert updates[0].source_type == "combo"
    assert updates[0].source_id == "left_ramp_alta_curva"
    assert updates[0].points_awarded == 500


def test_repeated_combo_bonus_increases_by_fixed_increment() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [],
        [],
        [{"id": "left_ramp_alta_curva", "bonus_score": 500, "repeat_bonus": 250}],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(ComboCompleted(combo_id="left_ramp_alta_curva", streak_count=1))
    dispatcher.publish(ComboCompleted(combo_id="left_ramp_alta_curva", streak_count=2))
    dispatcher.process()

    assert [update.points_awarded for update in updates] == [500, 750]
    assert score_engine.total_score == 1250


def test_group_streak_bonus_increases_by_fixed_increment() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [{"id": "right_ramp", "completion_score": 1000, "repeat_bonus": 250}],
        [],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(GroupStreakAdvanced(group_id="right_ramp", streak_count=2))
    dispatcher.publish(GroupStreakAdvanced(group_id="right_ramp", streak_count=3))
    dispatcher.process()

    assert [update.points_awarded for update in updates] == [250, 500]
    assert score_engine.total_score == 750


def test_scores_are_assigned_to_the_active_player() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [],
        [{"id": "left_sling", "activation_score": 10}],
    )
    score_engine.start_game([1, 2], active_player_number=1)
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()
    score_engine.set_active_player(2)
    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()

    assert score_engine.player_scores == {1: 10, 2: 10}
    assert [update.player_number for update in updates] == [1, 2]


def test_game_player_scores_ignore_awards_before_game_starts() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [],
        [{"id": "left_sling", "activation_score": 10}],
    )
    score_engine.configure_players([])

    dispatcher.publish(SwitchClosed(switch_id="left_sling"))
    dispatcher.process()

    assert score_engine.player_scores == {}