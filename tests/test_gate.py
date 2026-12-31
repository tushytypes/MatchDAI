"""Data gate tests: format, completeness, and ranges (WBS 2.3.1)."""

import logging

import pandas as pd
import pytest
import yaml

from src import data
from src.gate import DataGate


def make_before() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "season": "2025-26",
                "GW": 1,
                "element": 1,
                "fixture": 10,
                "code": 101,
                "name": "Alpha",
                "position": "MID",
                "team": "Reds",
                "opponent_team": "Blues",
                "was_home": True,
                "kickoff_time": "2025-08-15T19:00:00Z",
                "value": 75,
                "selected": 1000,
                "transfers_in": 10,
                "transfers_out": 2,
                "transfers_balance": 8,
            },
            {
                "season": "2025-26",
                "GW": 1,
                "element": 2,
                "fixture": 10,
                "code": 102,
                "name": "Beta",
                "position": "DEF",
                "team": "Blues",
                "opponent_team": "Reds",
                "was_home": False,
                "kickoff_time": "2025-08-15T19:00:00Z",
                "value": 50,
                "selected": 500,
                "transfers_in": 5,
                "transfers_out": 1,
                "transfers_balance": 4,
            },
        ]
    )


def make_after(season: str = "2025-26", include_defensive: bool = True) -> pd.DataFrame:
    cols = data.load_columns()
    stat_cols = list(cols["after"])
    if include_defensive:
        stat_cols.extend(cols["defensive"])
    base = {**dict.fromkeys(stat_cols, 0), "minutes": 90, "total_points": 6}
    return pd.DataFrame(
        [
            {"season": season, "GW": 1, "element": 1, "fixture": 10, **base},
            {
                "season": season,
                "GW": 1,
                "element": 2,
                "fixture": 10,
                **base,
                "total_points": 2,
            },
        ]
    )


@pytest.fixture
def gate(tmp_path) -> DataGate:
    config = {
        "quarantine_dir": str(tmp_path / "quarantine"),
        "defensive_seasons": ["2025-26"],
        "allowed_positions": ["GK", "GKP", "DEF", "MID", "FWD"],
        "alerts": {
            "format": "gate_format",
            "completeness": "gate_completeness",
            "range": "gate_range",
        },
        "response": "quarantine_use_last_valid_data",
        "ranges": {
            "value": {"min": 1, "max": 300},
            "minutes": {"min": 0, "max": 130},
            "total_points": {"min": -20, "max": 60},
            "selected": {"min": 0},
            "transfers_in": {"min": 0},
            "transfers_out": {"min": 0},
            "starts": {"min": 0},
            "goals_scored": {"min": 0},
            "assists": {"min": 0},
            "clean_sheets": {"min": 0},
            "goals_conceded": {"min": 0},
            "own_goals": {"min": 0},
            "penalties_saved": {"min": 0},
            "penalties_missed": {"min": 0},
            "yellow_cards": {"min": 0},
            "red_cards": {"min": 0},
            "saves": {"min": 0},
            "bonus": {"min": 0},
        },
    }
    path = tmp_path / "data_gate.yaml"
    path.write_text(yaml.safe_dump(config))
    return DataGate.from_config(path)


def test_valid_before_and_after_with_float_points_pass(gate):
    assert gate.validate(make_before(), "before", "2025-26", 1).passed

    after = make_after()
    after["total_points"] = after["total_points"].astype(float)
    after.loc[0, "total_points"] = 7.2
    result = gate.validate(after, "after", "2025-26", 1, expected_fixtures={10})
    assert result.passed
    assert result.alert is None
    assert result.quarantine_path is None


def test_renamed_column_fails_format_and_quarantines(gate, caplog):
    bad = make_after().rename(columns={"minutes": "mins"})
    original = bad.copy()

    with caplog.at_level(logging.ERROR):
        result = gate.validate(bad, "after", "2025-26", 1)

    assert not result.passed
    assert result.alert == "gate_format"
    assert result.response == "quarantine_use_last_valid_data"
    assert result.quarantine_path is not None and result.quarantine_path.exists()
    assert "gate_format" in caplog.text
    assert "quarantine_use_last_valid_data" in caplog.text
    pd.testing.assert_frame_equal(bad, original)


def test_bad_dtypes_fail_format(gate):
    bad_points = make_after()
    bad_points["total_points"] = ["six", "two"]
    assert gate.validate(bad_points, "after", "2025-26", 1).alert == "gate_format"

    bad_bool = make_before()
    bad_bool["was_home"] = ["yes", "no"]
    assert gate.validate(bad_bool, "before", "2025-26", 1).alert == "gate_format"

    bool_as_num = make_before()
    bool_as_num["value"] = [True, False]
    assert gate.validate(bool_as_num, "before", "2025-26", 1).alert == "gate_format"


def test_defensive_columns_required_only_for_configured_seasons(gate):
    older = make_after(season="2024-25", include_defensive=False)
    assert gate.validate(older, "after", "2024-25", 1).passed

    current = make_after(season="2025-26", include_defensive=False)
    assert gate.validate(current, "after", "2025-26", 1).alert == "gate_format"


def test_empty_missing_key_and_missing_fixture_fail_completeness(gate):
    empty = make_after().iloc[0:0]
    assert gate.validate(empty, "after", "2025-26", 1).alert == "gate_completeness"

    null_key = make_after()
    null_key.loc[0, "fixture"] = None
    assert gate.validate(null_key, "after", "2025-26", 1).alert == "gate_completeness"

    missing_match = gate.validate(
        make_after(), "after", "2025-26", 1, expected_fixtures={10, 11}
    )
    assert missing_match.alert == "gate_completeness"

    one_side = make_before().iloc[[0]]
    assert gate.validate(one_side, "before", "2025-26", 1).alert == "gate_completeness"


def test_out_of_range_values_and_invalid_position_fail_range(gate):
    neg_price = make_before()
    neg_price.loc[0, "value"] = -5
    assert gate.validate(neg_price, "before", "2025-26", 1).alert == "gate_range"

    bad_pos = make_before()
    bad_pos.loc[0, "position"] = "AM"
    assert gate.validate(bad_pos, "before", "2025-26", 1).alert == "gate_range"

    too_many_mins = make_after()
    too_many_mins.loc[0, "minutes"] = 135
    assert gate.validate(too_many_mins, "after", "2025-26", 1).alert == "gate_range"

    inf_points = make_after()
    inf_points["total_points"] = inf_points["total_points"].astype(float)
    inf_points.loc[0, "total_points"] = float("inf")
    assert gate.validate(inf_points, "after", "2025-26", 1).alert == "gate_range"

    neg_goals = make_after()
    neg_goals.loc[0, "goals_scored"] = -1
    assert gate.validate(neg_goals, "after", "2025-26", 1).alert == "gate_range"


def test_invalid_table_name_raises(gate):
    with pytest.raises(ValueError, match="Unknown table"):
        gate.validate(make_after(), "middle", "2025-26", 1)
