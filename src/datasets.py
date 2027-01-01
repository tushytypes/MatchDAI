"""Store a collected gameweek on W&B, for example as fpl-2025-26:gw14 (WBS 2.4.2).

uv run python -m src.datasets --season 2025-26 --gw 14
"""

import argparse
from pathlib import Path

import yaml

from src import data


def main(argv=None):
    parser = argparse.ArgumentParser(description="Store a collected gameweek on W&B.")
    parser.add_argument("--season", required=True, help="for example 2025-26")
    parser.add_argument("--gw", required=True, type=int)
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("configs/data.yaml").read_text())
    ingestion = yaml.safe_load(Path("configs/ingestion.yaml").read_text())
    # The collection job writes here only the batches that passed the data gate
    folder = Path(ingestion["output_dir"])
    paths = [
        folder / f"{args.season}_gw{args.gw}_{table}.csv"
        for table in ("before", "after")
    ]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise SystemExit(f"Not collected or not accepted: {', '.join(missing)}")
    config["artifact_name"] = f"fpl-{args.season}"
    data.upload(paths, config, aliases=[f"gw{args.gw}"])


if __name__ == "__main__":
    main()
