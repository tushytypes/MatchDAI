"""FPL-like Replay API service (WBS 2.1.2)."""

import json

import pandas as pd
from fastapi import FastAPI, HTTPException, Query

from src import data
from src.clock import ReplayClock
from src.scenarios import ScenarioInjector


def _to_records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    return json.loads(df.to_json(orient="records"))


def _fixtures_from_before(df: pd.DataFrame) -> list[dict]:
    fixtures = []
    for fixture_id, group in df.groupby("fixture", sort=True):
        home = group[group["was_home"]]
        away = group[~group["was_home"]]
        kickoff = None
        if "kickoff_time" in group.columns:
            kickoff = group["kickoff_time"].iloc[0]
        fixtures.append(
            {
                "season": str(group["season"].iloc[0]),
                "GW": int(group["GW"].iloc[0]),
                "fixture": int(fixture_id),
                "kickoff_time": kickoff,
                "home_team": str(home["team"].iloc[0]) if not home.empty else None,
                "away_team": str(away["team"].iloc[0]) if not away.empty else None,
            }
        )
    return fixtures


def create_app(
    before: pd.DataFrame,
    after: pd.DataFrame,
    clock: ReplayClock,
    injector: ScenarioInjector | None = None,
) -> FastAPI:
    """Build a FastAPI app over immutable before/after tables."""
    before_data = before.copy()
    after_data = after.copy()
    app = FastAPI(title="MatchDAI Replay API")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", **clock.state()}

    @app.get("/api/clock")
    def get_clock() -> dict:
        return clock.state()

    @app.post("/api/clock/advance")
    def advance_clock() -> dict:
        if injector is not None and injector.should_repeat_after_delivery(
            clock.season, clock.gw, clock.results_published
        ):
            return clock.state()
        try:
            return clock.advance()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/bootstrap-static/")
    def bootstrap_static(event: int | None = Query(default=None, ge=1)) -> dict:
        target_gw = clock.gw if event is None else event
        if target_gw > clock.gw:
            raise HTTPException(
                status_code=403,
                detail=f"Gameweek {target_gw} is not available yet",
            )
        before_known, _ = data.as_of(before_data, after_data, clock.season, clock.gw)
        rows = before_known[
            (before_known["season"] == clock.season) & (before_known["GW"] == target_gw)
        ]
        events = [
            {
                "id": gw,
                "is_current": gw == clock.gw,
                "finished": clock.can_serve_results(clock.season, gw),
            }
            for gw in range(1, clock.max_gw + 1)
        ]
        return {
            "season": clock.season,
            "current_gw": clock.gw,
            "results_published": clock.results_published,
            "last_result_gw": clock.last_result_gw,
            "gw": target_gw,
            "events": events,
            "elements": _to_records(rows),
        }

    @app.get("/api/fixtures/")
    def fixtures(event: int | None = Query(default=None, ge=1)) -> dict:
        target_gw = clock.gw if event is None else event
        if target_gw > clock.gw:
            raise HTTPException(
                status_code=403,
                detail=f"Gameweek {target_gw} is not available yet",
            )
        before_known, _ = data.as_of(before_data, after_data, clock.season, clock.gw)
        rows = before_known[
            (before_known["season"] == clock.season) & (before_known["GW"] == target_gw)
        ]
        return {
            "season": clock.season,
            "gw": target_gw,
            "fixtures": _fixtures_from_before(rows),
        }

    @app.get("/api/event/{gw}/live/")
    def event_live(gw: int) -> dict:
        if gw < 1:
            raise HTTPException(status_code=400, detail="Gameweek must be >= 1")
        if not clock.can_serve_results(clock.season, gw):
            raise HTTPException(
                status_code=403,
                detail=f"Results for gameweek {gw} are not available before deadline",
            )
        _, after_known = data.as_of(
            before_data, after_data, clock.season, clock.last_result_gw + 1
        )
        rows = after_known[
            (after_known["season"] == clock.season) & (after_known["GW"] == gw)
        ]
        return {"season": clock.season, "gw": gw, "results": _to_records(rows)}

    return app
