"""Tests for score awards from completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, ScoreChanged, SwitchClosed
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