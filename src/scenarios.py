"""Scenario loading and Replay API fault injection (WBS 2.1.4)."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScenarioSpec:
    """One scenario entry matching configs/scenarios.yaml."""

    id: str
    name: str
    season: str
    inject_in: str
    gameweek: int | None
    change: dict
    expect: dict


class ScenarioInjector:
    """Injects configured Replay API scenarios during a replay run."""

    def __init__(self, scenarios: Iterable[ScenarioSpec] = ()):
        self.scenarios = tuple(scenarios)
        self._triggered: set[str] = set()
        for scenario in self.scenarios:
            if not self._is_supported(scenario):
                raise ValueError(
                    f"Unsupported scenario for replay API injector: {scenario.id}"
                )

    @staticmethod
    def _is_supported(scenario: ScenarioSpec) -> bool:
        return (
            scenario.id == "F1"
            and scenario.inject_in == "replay_api"
            and scenario.gameweek is not None
            and scenario.change.get("table") == "after"
            and scenario.change.get("deliver_twice") is True
        )

    @classmethod
    def from_config(
        cls,
        path: Path | str,
        enabled: Iterable[str] = (),
    ) -> "ScenarioInjector":
        raw = yaml.safe_load(Path(path).read_text())
        season = str(raw["season"])
        by_id = {str(item["id"]): item for item in raw.get("scenarios", [])}
        selected: list[ScenarioSpec] = []
        for scenario_id in enabled:
            if scenario_id not in by_id:
                raise ValueError(f"Unknown scenario id: '{scenario_id}'")
            item = by_id[scenario_id]
            gw = item.get("gameweek")
            selected.append(
                ScenarioSpec(
                    id=str(item["id"]),
                    name=str(item["name"]),
                    season=season,
                    inject_in=str(item["inject_in"]),
                    gameweek=int(gw) if gw is not None else None,
                    change=dict(item.get("change", {})),
                    expect=dict(item.get("expect", {})),
                )
            )
        return cls(selected)

    def should_repeat_after_delivery(
        self,
        season: str,
        gw: int,
        results_published: bool,
    ) -> bool:
        """Return True once when F1 requires repeating the current GW results."""
        if not results_published:
            return False
        for scenario in self.scenarios:
            if (
                scenario.id == "F1"
                and scenario.id not in self._triggered
                and scenario.season == season
                and scenario.gameweek == gw
            ):
                self._triggered.add(scenario.id)
                logger.info(
                    "scenario=%s name=%s season=%s gw=%s table=after "
                    "action=deliver_twice",
                    scenario.id,
                    scenario.name,
                    season,
                    gw,
                )
                return True
        return False
