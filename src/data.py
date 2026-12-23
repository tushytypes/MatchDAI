"""Download and clean the FPL seasons (WBS 3.1.1).

uv run python -m src.data            save the clean data locally
uv run python -m src.data --upload   also store it on W&B
"""

import argparse
import socket
import subprocess
from pathlib import Path

import pandas as pd
import yaml

URL = (
    "https://raw.githubusercontent.com/vaastav/Fantasy-Premier-League/"
    "{commit}/data/{season}/gws/merged_gw.csv"
)


def download(commit, seasons):
    frames = [
        pd.read_csv(URL.format(commit=commit, season=s), low_memory=False).assign(
            season=s
        )
        for s in seasons
    ]
    return pd.concat(frames, ignore_index=True)


def clean(df):
    """Drop managers (AM) and repeated rows. Double gameweeks stay as two rows."""
    return df[df["position"] != "AM"].drop_duplicates().reset_index(drop=True)


def cleaning_report(raw, cleaned):
    """Rows per season before and after cleaning, and why they were dropped."""
    report = pd.DataFrame(
        {
            "raw": raw.groupby("season").size(),
            "managers": (raw["position"] == "AM").groupby(raw["season"]).sum(),
            "clean": cleaned.groupby("season").size(),
        }
    )
    duplicates = report["raw"] - report["managers"] - report["clean"]
    report.insert(2, "duplicates", duplicates)
    return report


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def upload(path, config):
    import wandb

    if git("status", "--porcelain"):
        raise SystemExit("Commit your changes first: W&B must record the exact code.")
    metadata = {**config, "git_commit": git("rev-parse", "HEAD")}
    with wandb.init(project=config["wandb_project"], job_type="data") as run:
        artifact = wandb.Artifact(
            config["artifact_name"], type="dataset", metadata=metadata
        )
        artifact.add_file(str(path))
        run.log_artifact(artifact)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Download and clean the FPL seasons.")
    parser.add_argument("--upload", action="store_true", help="also store it on W&B")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("configs/data.yaml").read_text())
    # Fail instead of hanging on a stalled download
    socket.setdefaulttimeout(config["download_timeout"])
    raw = download(config["vaastav_commit"], config["seasons"])
    df = clean(raw)
    report = cleaning_report(raw, df)

    path = Path(config["output"])
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    report.to_csv(config["report"])
    print(report)
    if args.upload:
        upload(path, config)


if __name__ == "__main__":
    main()
