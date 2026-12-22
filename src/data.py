"""Download and clean the FPL seasons (WBS 3.1.1).

uv run python -m src.data            save the clean data locally
uv run python -m src.data --upload   also store it on W&B
"""

import socket
import subprocess
import sys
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


def upload(path, config):
    import wandb

    git_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True)
    metadata = {**config, "git_commit": git_commit.strip()}
    with wandb.init(project=config["wandb_project"], job_type="data") as run:
        artifact = wandb.Artifact("fpl-clean", type="dataset", metadata=metadata)
        artifact.add_file(str(path))
        run.log_artifact(artifact)


def main():
    socket.setdefaulttimeout(60)  # fail instead of hanging on a stalled download
    config = yaml.safe_load(Path("configs/data.yaml").read_text())
    df = clean(download(config["vaastav_commit"], config["seasons"]))
    path = Path(config["output"])
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(df.groupby("season").size())
    if "--upload" in sys.argv:
        upload(path, config)


if __name__ == "__main__":
    main()
