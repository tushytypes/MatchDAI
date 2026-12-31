"""Feature building on an invented league of four teams, one footballer each."""

import pandas as pd
import pytest

from src import features

CONFIG = {"form_gameweeks": [3, 5], "strength_matches": 10}
# Goals of the home team in every match; the away team never scores
FIXTURES = {
    ("2023-24", 1): [("Reds", "Blues", 2), ("Greens", "Whites", 0)],
    ("2023-24", 2): [("Reds", "Greens", 4), ("Whites", "Blues", 1)],
    ("2024-25", 1): [("Reds", "Blues", 1), ("Greens", "Pinks", 0)],
    ("2024-25", 2): [("Blues", "Reds", 3), ("Reds", "Pinks", 1)],
}
CODES = {"Reds": 1, "Blues": 2, "Greens": 3, "Whites": 4, "Pinks": 5}


def league():
    """Every footballer plays 90 minutes and scores as many points as his code."""
    rows = []
    for (season, gw), matches in FIXTURES.items():
        for fixture, (home, away, goals) in enumerate(matches, 10 * gw):
            for team in (home, away):
                rows.append(
                    {
                        "season": season,
                        "GW": gw,
                        "code": CODES[team],
                        # `element` changes every season: only `code` links the two
                        "element": CODES[team] * 100 + int(season[-2:]),
                        "fixture": fixture,
                        "team": team,
                        "was_home": team == home,
                        "position": "MID",
                        "value": 50,
                        "selected": 1000,
                        "transfers_balance": -7,
                        "total_points": CODES[team],
                        "minutes": 90,
                        "team_h_score": goals,
                        "team_a_score": 0,
                    }
                )
    df = pd.DataFrame(rows)
    results = ["total_points", "minutes", "team_h_score", "team_a_score"]
    after = df[["season", "GW", "element", "fixture", *results]]
    return df.drop(columns=results), after


def build(season, gw):
    return features.build(*league(), season, gw, CONFIG).set_index(["code", "fixture"])


def test_one_row_per_match():
    rows = build("2024-25", 2)
    assert list(rows.index) == [(2, 20), (1, 20), (1, 21), (5, 21)]
    assert list(rows["matches_in_gw"]) == [1, 2, 2, 1]
    assert list(rows["home"]) == [1, 0, 1, 0]


def test_known_values_are_copied():
    row = build("2024-25", 2).loc[(5, 21)]
    assert (row["price"], row["selected"], row["net_transfers"]) == (50, 1000, -7)
    assert row["position"] == "MID"


def test_form_and_minutes_come_from_past_gameweeks():
    row = build("2024-25", 1).loc[(1, 10)]
    assert row["form_3"] == row["form_5"] == 1
    assert row["minutes_3"] == 90


def test_opponent_strength_is_its_average_goal_difference():
    rows = build("2024-25", 1)
    assert rows.loc[(1, 10), "opponent_strength"] == (-2 - 1) / 2  # Blues
    assert rows.loc[(2, 10), "opponent_strength"] == (2 + 4) / 2  # Reds


def test_promoted_team_is_as_strong_as_the_three_weakest():
    rows = build("2024-25", 1)
    blues, greens, whites = -1.5, -2, 0.5
    expected = (blues + greens + whites) / 3
    assert rows.loc[(3, 11), "opponent_strength"] == pytest.approx(expected)


def test_new_footballer_gets_the_average_of_his_position():
    row = build("2024-25", 1).loc[(5, 11)]
    assert row["form_5"] == (1 + 2 + 3 + 4) / 4
    assert row["minutes_5"] == 90


def test_training_rows_are_the_serving_rows_plus_the_result():
    rows = features.training_rows(*league(), "2024-25", 2, CONFIG)
    assert set(zip(rows["season"], rows["GW"])) == {("2023-24", 2), ("2024-25", 1)}
    last = rows[rows["season"] == "2024-25"].reset_index(drop=True)
    served = features.build(*league(), "2024-25", 1, CONFIG)
    pd.testing.assert_frame_equal(last[served.columns], served)
    assert list(last["total_points"]) == list(last["code"])
