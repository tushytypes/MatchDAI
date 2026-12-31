"""Leakage tests (WBS 5.1.2): nothing used to predict gameweek n may depend on its results."""

import pytest

from src import baselines, data, features
from tests.test_features import CONFIG, league

GW = ("2024-25", 2)
BUILDERS = {
    "features": lambda b, a: features.build(b, a, *GW, CONFIG),
    "baselines": lambda b, a: baselines.predict(b, a, *GW, form_gameweeks=5),
}


def leaks(build):
    """Delete every result from gameweek n on: if the output changes, they were used."""
    before, after = league()
    future = (after["season"] == GW[0]) & (after["GW"] >= GW[1])
    return not build(before, after).equals(build(before, after[~future]))


@pytest.mark.parametrize("name", BUILDERS)
def test_results_of_the_gameweek_do_not_change_the_output(name):
    assert not leaks(BUILDERS[name])


@pytest.mark.parametrize("name", BUILDERS)
def test_a_leak_added_on_purpose_is_caught(name, monkeypatch):
    monkeypatch.setattr(
        data, "as_of", lambda before, after, season, gw: (before, after)
    )
    assert leaks(BUILDERS[name])


def test_no_result_xp_or_defensive_column_is_a_feature():
    columns = data.load_columns()
    forbidden = {"xP", *columns["after"], *columns["defensive"]}
    assert not forbidden & set(BUILDERS["features"](*league()))
