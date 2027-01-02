"""Simulated replay clock (WBS 2.1.1): no results of GW n before its deadline."""

import pytest
import yaml

from src.clock import ReplayClock


def test_starts_before_deadline_with_no_current_results():
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=3)
    assert clock.gw == 1
    assert not clock.results_published
    assert clock.last_result_gw == 0
    assert not clock.can_serve_results("2025-26", 1)


def test_previous_seasons_results_are_always_available():
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=3)
    assert clock.can_serve_results("2024-25", 38)
    assert not clock.can_serve_results("2026-27", 1)


def test_advance_publishes_results_then_moves_to_next_gameweek():
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=3)

    clock.advance()  # past GW 1 deadline
    assert (clock.gw, clock.results_published, clock.last_result_gw) == (1, True, 1)
    assert clock.can_serve_results("2025-26", 1)
    assert not clock.can_serve_results("2025-26", 2)

    clock.advance()  # before GW 2 deadline
    assert (clock.gw, clock.results_published, clock.last_result_gw) == (2, False, 1)
    assert clock.can_serve_results("2025-26", 1)
    assert not clock.can_serve_results("2025-26", 2)


def test_advance_stops_after_final_gameweek_results():
    clock = ReplayClock(season="2025-26", start_gw=2, max_gw=2)
    clock.advance()  # GW 2 results published
    assert clock.can_serve_results("2025-26", 2)
    with pytest.raises(ValueError, match="finished"):
        clock.advance()


def test_rejects_invalid_settings():
    with pytest.raises(ValueError):
        ReplayClock(season="2025-26", start_gw=0, max_gw=38)
    with pytest.raises(ValueError):
        ReplayClock(season="2025-26", start_gw=5, max_gw=3)
    with pytest.raises(ValueError):
        ReplayClock(season="2025-26", seconds_per_step=-1)


def test_state_and_from_config(tmp_path):
    config = {
        "season": "2025-26",
        "start_gw": 1,
        "max_gw": 38,
        "seconds_per_step": 5.0,
    }
    path = tmp_path / "replay.yaml"
    path.write_text(yaml.safe_dump(config))

    clock = ReplayClock.from_config(path)
    assert clock.seconds_per_step == 5.0
    assert clock.state() == {
        "season": "2025-26",
        "gw": 1,
        "max_gw": 38,
        "results_published": False,
        "last_result_gw": 0,
        "seconds_per_step": 5.0,
    }
