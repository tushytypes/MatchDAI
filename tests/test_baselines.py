"""Invented footballers. Alpha (DEF) and Beta (MID) played last season, Gamma (MID) is new."""

import pandas as pd
import pytest

from src import baselines

POSITIONS = {1: "DEF", 2: "MID", 3: "MID"}


def tables(rows):
    """Before and after tables from (season, GW, code, fixture, points, minutes)."""
    columns = ["season", "GW", "code", "fixture", "total_points", "minutes"]
    df = pd.DataFrame(rows, columns=columns)
    # `element` changes every season: only `code` links the two
    df["element"] = df["code"] * 100 + df["season"].str[-2:].astype(int)
    key = ["season", "GW", "element", "fixture"]
    before = df[[*key, "code"]].assign(position=df["code"].map(POSITIONS))
    return before, df[[*key, "total_points", "minutes"]]


def predict(rows, season, gw):
    return baselines.predict(*tables(rows), season, gw, form_gameweeks=5)


SEASON = [("2023-24", gw, 1, gw, points, 90) for gw, points in enumerate(range(8), 1)]


def test_last_gameweek_and_average_of_the_last_five():
    row = predict(SEASON, "2023-24", 8).loc[1]
    assert row["last_gameweek"] == 6
    assert row["form"] == pytest.approx((2 + 3 + 4 + 5 + 6) / 5)


def test_results_of_the_predicted_gameweek_are_not_used():
    changed = [*SEASON[:-1], ("2023-24", 8, 1, 8, 99, 90)]
    pd.testing.assert_frame_equal(
        predict(SEASON, "2023-24", 8), predict(changed, "2023-24", 8)
    )


def test_missing_gameweek_number_is_skipped():
    rows = [r for r in SEASON if r[1] != 5]
    assert predict(rows, "2023-24", 8).loc[1, "form"] == (1 + 2 + 3 + 5 + 6) / 5


def test_double_gameweek_counts_as_one_gameweek():
    rows = [
        ("2023-24", 1, 1, 1, 2, 90),
        ("2023-24", 2, 1, 2, 3, 90),
        ("2023-24", 2, 1, 3, 5, 90),
        ("2023-24", 3, 1, 4, 0, 0),
    ]
    row = predict(rows, "2023-24", 3).loc[1]
    assert row["last_gameweek"] == 8
    assert row["form"] == (2 + 8) / 2


NEW_SEASON = [
    ("2022-23", 38, 2, 1, 9, 90),
    ("2023-24", 38, 1, 1, 6, 90),
    ("2023-24", 38, 2, 1, 4, 90),
    ("2024-25", 1, 1, 1, 0, 0),
    ("2024-25", 1, 2, 1, 0, 0),
    ("2024-25", 1, 3, 1, 0, 0),
]


def test_first_gameweek_uses_only_the_previous_season():
    predictions = predict(NEW_SEASON, "2024-25", 1)
    assert predictions.loc[1, "form"] == 6
    assert predictions.loc[2, "form"] == 4


def test_new_footballer_gets_the_average_of_his_position():
    row = predict(NEW_SEASON, "2024-25", 1).loc[3]
    assert row["form"] == row["last_gameweek"] == 4
    assert not row["appeared"]


def test_only_footballers_who_appeared_recently_are_scored():
    rows = [
        ("2023-24", 1, 1, 1, 6, 90),
        ("2023-24", 1, 2, 1, 0, 0),
        ("2023-24", 2, 1, 2, 2, 90),
        ("2023-24", 2, 2, 2, 1, 10),
    ]
    scored = baselines.walk_forward(*tables(rows), "2023-24", form_gameweeks=5)
    assert list(scored["code"]) == [1]
    assert list(scored["points"]) == [2]


def test_errors_overall_and_per_position():
    scored = pd.DataFrame(
        {
            "position": ["DEF", "MID"],
            "points": [2, 0],
            "last_gameweek": [2, 4],
            "form": [3, 1],
        }
    )
    errors = baselines.errors(scored)
    assert errors.loc["all", "last_gameweek_mae"] == 2
    assert errors.loc["all", "last_gameweek_rmse"] == pytest.approx(8**0.5)
    assert errors.loc["DEF", "form_mae"] == 1
