"""Tests for score awards from completed groups."""

from pinballengine.core.dispatcher import EventDispatcher
from pinballengine.core.events import GroupCompleted, ScoreChanged
from pinballengine.core.scoring import ScoreEngine


def test_group_completion_awards_configured_score() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [{"id": "left_ramp", "completion_score": 1100}],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(GroupCompleted(group_id="left_ramp"))
    dispatcher.process()

    assert score_engine.total_score == 1100
    assert len(updates) == 1
    assert updates[0].group_id == "left_ramp"
    assert updates[0].points_awarded == 1100
    assert updates[0].total_score == 1100


def test_repeated_group_completion_accumulates_score() -> None:
    dispatcher = EventDispatcher()
    score_engine = ScoreEngine(
        dispatcher,
        [{"id": "gates", "completion_score": 1250}],
    )
    updates = []
    dispatcher.subscribe(ScoreChanged, updates.append)

    dispatcher.publish(GroupCompleted(group_id="gates"))
    dispatcher.publish(GroupCompleted(group_id="gates"))
    dispatcher.process()

    assert score_engine.total_score == 2500
    assert [update.total_score for update in updates] == [1250, 2500]