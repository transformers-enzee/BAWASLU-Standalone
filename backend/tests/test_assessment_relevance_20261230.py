"""Offline tests for the derived overall relevance outcome."""
import pytest

from app import assessment_relevance_20261230 as overall


def _states(**overrides):
    states = {code: "NO" for code in overall.CODES}
    states.update(overrides)
    return states


def test_all_twelve_no_is_irrelevant():
    result = overall.derive(_states())
    assert result["label"] == overall.IRRELEVANT
    assert result["legacy_label"] == "IRRELEVANT"


def test_any_er_yes_is_electoral_relevance():
    result = overall.derive(_states(ER04="YES"))
    assert result["label"] == overall.ELECTORAL
    assert result["er_yes"] == ["ER04"] and result["br_yes"] == []


def test_any_br_yes_is_bawaslu_relevance():
    result = overall.derive(_states(BR02="YES"))
    assert result["label"] == overall.BAWASLU


def test_both_groups_with_a_yes_is_both():
    result = overall.derive(_states(ER01="YES", BR01="YES"))
    assert result["label"] == overall.BOTH
    assert result["legacy_label"] == "RELEVANT"


def test_no_yes_with_an_undetermined_is_undetermined():
    result = overall.derive(_states(ER05="UNDETERMINED"))
    assert result["label"] == overall.UNDETERMINED


def test_all_no_beats_a_stray_undetermined_only_when_none_is_undetermined():
    assert overall.derive(_states())["label"] == overall.IRRELEVANT
    assert overall.derive(_states(ER06="UNDETERMINED"))["label"] == overall.UNDETERMINED


def test_a_missing_criterion_state_cannot_support_a_conclusion():
    states = _states()
    del states["BR06"]
    result = overall.derive(states)
    assert result["label"] == overall.UNDETERMINED
    assert result["missing"] == ["BR06"]


def test_a_stated_label_that_contradicts_the_criteria_is_rejected():
    verdict = overall.check(overall.ELECTORAL, _states())
    assert verdict["consistent"] is False
    assert "require" in verdict["reason"]


def test_a_stated_label_that_agrees_is_accepted():
    assert overall.check(overall.BOTH, _states(ER01="YES", BR01="YES"))["consistent"] is True
    assert overall.check("RELEVANT", _states(ER01="YES"))["consistent"] is True
    assert overall.check("IRRELEVANT", _states())["consistent"] is True


def test_the_legacy_label_still_collapses_to_the_three_way_vocabulary():
    for label in (overall.ELECTORAL, overall.BAWASLU, overall.BOTH):
        assert overall.LEGACY[label] == "RELEVANT"
    assert overall.LEGACY[overall.IRRELEVANT] == "IRRELEVANT"
    assert overall.LEGACY[overall.UNDETERMINED] == "UNDETERMINED"


def test_apply_keeps_the_stated_label_and_records_the_disagreement():
    block = overall.apply({"label": "RELEVANT", "criteria": _states()})
    assert block["label"] == "RELEVANT"
    assert block["derived"]["label"] == overall.IRRELEVANT
    assert block["consistent"] is False


def test_an_unknown_label_is_not_silently_accepted():
    assert overall.check("PROBABLY_RELEVANT", _states(ER01="YES"))["consistent"] is False
