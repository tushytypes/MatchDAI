"""Data gate tests: leakage, freshness, and double GWs (WBS 2.3.2)."""

import logging
from pathlib import Path

import pandas as pd
import pytest
import yaml

from src import data
from src.gate import DataGate


def make_before(gw: int = 1, season: str = "2025-26") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "season": season,
                "GW": gw,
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
                "season": season,
                "GW": gw,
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


def make_after(gw: int = 2, season: str = "2025-26") -> pd.DataFrame:
    cols = data.load_columns()
    stat_cols = [*cols["after"], *cols["defensive"]]
    base = {**dict.fromkeys(stat_cols, 0), "minutes": 90, "total_points": 6}
    return pd.DataFrame(
        [
            {"season": season, "GW": gw, "element": 1, "fixture": 20, **base},
            {
                "season": season,
                "GW": gw,
                "element": 2,
                "fixture": 20,
                **base,
                "total_points": 2,
            },
        ]
    )


def load_gate(tmp_path: Path) -> DataGate:
    cfg = yaml.safe_load(Path("configs/data_gate.yaml").read_text())
    cfg["quarantine_dir"] = str(tmp_path / "quarantine")
    cfg["state_path"] = str(tmp_path / "gate_state.json")
    path = tmp_path / "data_gate.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return DataGate.from_config(path)


@pytest.fixture
def gate(tmp_path: Path) -> DataGate:
    return load_gate(tmp_path)


def test_post_match_columns_in_before_table_fail_leakage(gate: DataGate, caplog):
    leaked_points = make_before()
    leaked_points["total_points"] = [6, 2]

    with caplog.at_level(logging.ERROR):
        result = gate.validate(leaked_points, "before", "2025-26", 1)

    assert not result.passed
    assert result.alert == "gate_leakage"
    assert result.quarantine_path is not None and result.quarantine_path.exists()
    assert "gate_leakage" in caplog.text

    def_col = data.load_columns()["defensive"][0]
    leaked_def = make_before()
    leaked_def[def_col] = [1, 0]
    assert gate.validate(leaked_def, "before", "2025-26", 1).alert == "gate_leakage"


def test_future_gw_or_season_rows_fail_leakage(gate: DataGate):
    future_gw = make_after(gw=2)
    future_gw.loc[1, "GW"] = 3
    assert gate.validate(future_gw, "after", "2025-26", 2).alert == "gate_leakage"

    future_season = make_after(gw=2)
    future_season.loc[1, "season"] = "2026-27"
    assert gate.validate(future_season, "after", "2025-26", 2).alert == "gate_leakage"


def test_double_gameweek_rows_pass_for_before_and_after(gate: DataGate):
    dgw_before = pd.concat(
        [
            make_before(gw=25),
            pd.DataFrame(
                [
                    {
                        **make_before(gw=25).iloc[0].to_dict(),
                        "fixture": 11,
                    },
                    {
                        **make_before(gw=25).iloc[1].to_dict(),
                        "element": 3,
                        "fixture": 11,
                        "code": 103,
                        "name": "Gamma",
                    },
                ]
            ),
        ],
        ignore_index=True,
    )
    res_before = gate.validate(
        dgw_before, "before", "2025-26", 25, expected_fixtures={10, 11}
    )
    assert res_before.passed

    dgw_after = pd.concat(
        [
            make_after(gw=25),
            make_after(gw=25).assign(fixture=21),
        ],
        ignore_index=True,
    )
    res_after = gate.validate(
        dgw_after, "after", "2025-26", 25, expected_fixtures={20, 21}
    )
    assert res_after.passed


def test_duplicate_key_rows_in_same_batch_fail_freshness(gate: DataGate):
    after = make_after(gw=2)
    duplicated = pd.concat([after, after.iloc[[0]]], ignore_index=True)
    result = gate.validate(duplicated, "after", "2025-26", 2)
    assert not result.passed
    assert result.alert == "gate_freshness"
    assert result.response == "quarantine_copy"


def test_stale_gw_or_season_batch_fails_freshness(gate: DataGate):
    stale_gw = make_after(gw=1)
    assert gate.validate(stale_gw, "after", "2025-26", 2).alert == "gate_freshness"

    stale_season = make_after(gw=2, season="2024-25")
    assert gate.validate(stale_season, "after", "2025-26", 2).alert == "gate_freshness"


def test_duplicate_batch_delivery_quarantines_copy_and_persists_state(
    tmp_path: Path, caplog
):
    gate_first = load_gate(tmp_path)
    batch = make_after(gw=2)

    assert gate_first.validate(batch, "after", "2025-26", 2).passed

    # Fresh instance simulates a separate collection job run (F1).
    gate_second = load_gate(tmp_path)
    with caplog.at_level(logging.ERROR):
        second = gate_second.validate(batch, "after", "2025-26", 2)

    assert not second.passed
    assert second.alert == "gate_freshness"
    assert second.response == "quarantine_copy"
    assert second.quarantine_path is not None and second.quarantine_path.exists()
    assert "gate_freshness" in caplog.text
    assert "quarantine_copy" in caplog.text


def test_failed_batch_does_not_block_clean_retry(gate: DataGate):
    bad = make_after(gw=2)
    bad.loc[0, "minutes"] = 200
    assert gate.validate(bad, "after", "2025-26", 2).alert == "gate_range"

    clean = make_after(gw=2)
    assert gate.validate(clean, "after", "2025-26", 2).passed
