"""Per-gameweek collection job CLI (WBS 2.2.2)."""

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd
import yaml

from src.client import DataClient
from src.gate import DataGate, GateResult

logger = logging.getLogger(__name__)

TableName = Literal["before", "after"]


@dataclass(frozen=True)
class CollectResult:
    """Outcome of fetching, validating, and optionally saving one batch."""

    gate_result: GateResult
    output_path: Path | None
    rows: int


def _extract_rows(payload: dict | list, key: str) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise TypeError(f"Expected JSON object with list field '{key}'")
    return payload[key]


def _extract_expected_fixtures(payload: dict | list) -> set[int] | None:
    rows = payload["fixtures"] if isinstance(payload, dict) else payload
    if not rows:
        return None
    ids = {int(row["fixture"]) for row in rows if "fixture" in row}
    return ids or None


def _write_csv_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    df.to_csv(tmp_path, index=False)
    tmp_path.replace(path)


def collect_gameweek(
    client: DataClient,
    gate: DataGate,
    season: str,
    gw: int,
    table: TableName,
    output_dir: Path | str = "data/collected",
) -> CollectResult:
    """Fetch one GW table, validate it with DataGate, and save if accepted."""
    if table == "before":
        rows = _extract_rows(client.get_bootstrap_static(event=gw), "elements")
    elif table == "after":
        rows = _extract_rows(client.get_event_live(gw), "results")
    else:
        raise ValueError(f"Unknown table '{table}'. Expected 'before' or 'after'.")

    expected_fixtures = _extract_expected_fixtures(client.get_fixtures(event=gw))
    df = pd.DataFrame(rows)
    gate_result = gate.validate(
        df, table, season, gw, expected_fixtures=expected_fixtures
    )
    if not gate_result.passed:
        return CollectResult(gate_result=gate_result, output_path=None, rows=len(df))

    out_path = Path(output_dir) / f"{season}_gw{gw}_{table}.csv"
    _write_csv_atomic(df, out_path)
    logger.info(
        "accepted season=%s gw=%s table=%s rows=%s path=%s",
        season,
        gw,
        table,
        len(df),
        out_path,
    )
    return CollectResult(gate_result=gate_result, output_path=out_path, rows=len(df))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch, validate, and store a single gameweek batch."
    )
    parser.add_argument("--season", required=True, help="Season label, e.g. 2025-26")
    parser.add_argument("--gw", required=True, type=int, help="Gameweek number")
    parser.add_argument(
        "--table",
        required=True,
        choices=["before", "after"],
        help="Table to collect",
    )
    parser.add_argument(
        "--ingestion-config",
        default="configs/ingestion.yaml",
        help="Path to ingestion YAML config",
    )
    parser.add_argument(
        "--gate-config",
        default=None,
        help="Override path to data gate YAML config",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Override directory for accepted batch CSVs",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    args = build_parser().parse_args(argv)
    ingestion_cfg = yaml.safe_load(Path(args.ingestion_config).read_text())
    gate_config = args.gate_config or ingestion_cfg.get(
        "gate_config", "configs/data_gate.yaml"
    )
    output_dir = args.output_dir or ingestion_cfg.get("output_dir", "data/collected")
    gate = DataGate.from_config(gate_config)
    with DataClient.from_config(args.ingestion_config) as client:
        result = collect_gameweek(
            client=client,
            gate=gate,
            season=args.season,
            gw=args.gw,
            table=args.table,
            output_dir=output_dir,
        )
    return 0 if result.gate_result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
