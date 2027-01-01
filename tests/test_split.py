"""The leakage rule: to predict gameweek n, "before" tables up to n and results up to n-1."""

import pandas as pd
import pytest

from src import data


@pytest.fixture
def csv(tmp_path):
    """Invented CSV: one footballer, last gameweek of a season and three of the next."""
    columns = data.load_columns()
    rows = [("2022-23", 38), ("2023-24", 1), ("2023-24", 2), ("2023-24", 3)]
    df = pd.DataFrame(rows, columns=["season", "GW"])
    names = columns["before"] + columns["after"] + columns["defensive"]
    df = df.assign(element=1, fixture=1, xP=9.9, **dict.fromkeys(names, 1))
    path = tmp_path / "clean.csv"
    df.to_csv(path, index=False)
    return path


def test_results_are_only_in_the_after_table(csv):
    columns = data.load_columns()
    before, after = data.split(csv)
    assert not set(before) & set(columns["after"] + columns["defensive"])
    assert set(before) & set(after) == set(columns["key"])


def test_excluded_columns_are_in_neither_table(csv):
    before, after = data.split(csv)
    assert "xP" not in before and "xP" not in after


def test_as_of_stops_before_the_results_of_the_gameweek(csv):
    before, after = data.as_of(*data.split(csv), "2023-24", 2)
    known = [("2022-23", 38), ("2023-24", 1)]
    assert list(zip(after["season"], after["GW"])) == known
    assert list(zip(before["season"], before["GW"])) == [*known, ("2023-24", 2)]
