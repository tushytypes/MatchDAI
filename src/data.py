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
    "{commit}/data/{season}/{file}"
)
COLUMNS = Path(__file__).parent.parent / "configs" / "columns.yaml"


def load_columns():
    return yaml.safe_load(COLUMNS.read_text())


def check_columns(frames):
    """Stop if a season lacks an agreed column, or has it with another type."""
    columns = load_columns()
    # season and code are added by download()
    names = columns["key"] + columns["before"] + columns["after"]
    names = [c for c in names if c not in ("season", "code")]
    types = next(iter(frames.values())).dtypes
    errors = []
    for season, df in frames.items():
        for name in names:
            if name not in df:
                errors.append(f"{season}: missing {name}")
            elif name in types and df[name].dtype != types[name]:
                errors.append(
                    f"{season}: {name} is {df[name].dtype} instead of {types[name]}"
                )
    if errors:
        raise ValueError("; ".join(errors))


def download(commit, seasons):
    def read(season, file, **options):
        url = URL.format(commit=commit, season=season, file=file)
        return pd.read_csv(url, low_memory=False, **options)

    frames = {s: read(s, "gws/merged_gw.csv") for s in seasons}
    check_columns(frames)
    for season, df in frames.items():
        # `element` changes every season, `code` does not
        players = read(season, "players_raw.csv", usecols=["id", "code"])
        codes = players.set_index("id")["code"]
        frames[season] = df.assign(season=season, code=df["element"].map(codes))
    return pd.concat(frames.values(), ignore_index=True)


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


def split(path):
    """Tables of what is known before each deadline and of the results.

    The only function that reads the full CSV.
    """
    columns = load_columns()
    df = pd.read_csv(path, low_memory=False)
    before = df[columns["key"] + columns["before"]]
    after = df[columns["key"] + columns["after"] + columns["defensive"]]
    return before, after


def as_of(before, after, season, gw):
    """What is known at the deadline of `gw`: results stop at the gameweek before."""

    def earlier(df):
        return (df["season"] < season) | ((df["season"] == season) & (df["GW"] < gw))

    this_gw = (before["season"] == season) & (before["GW"] == gw)
    return before[earlier(before) | this_gw], after[earlier(after)]


def gameweek_results(before, after, season):
    """One row per footballer per gameweek, from this season and the one before.

    A double gameweek is the sum of its matches. `code` links the two seasons.
    """
    past = after.loc[after["season"] < season, "season"]
    recent = after[after["season"] >= past.max()] if len(past) else after
    key = load_columns()["key"]
    results = recent.merge(before[[*key, "code", "position"]], on=key)
    groups = results.groupby(["code", "season", "GW", "position"])
    return groups[["total_points", "minutes"]].sum().reset_index()


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def upload(paths, config, aliases=None):
    import wandb

    if git("status", "--porcelain"):
        raise SystemExit("Commit your changes first: W&B must record the exact code.")
    metadata = {**config, "git_commit": git("rev-parse", "HEAD")}
    with wandb.init(project=config["wandb_project"], job_type="data") as run:
        artifact = wandb.Artifact(
            config["artifact_name"], type="dataset", metadata=metadata
        )
        for path in paths:
            artifact.add_file(str(path))
        run.log_artifact(artifact, aliases=aliases)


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
    for file in (path, Path(config["report"])):
        file.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    report.to_csv(config["report"])
    print(report)
    if args.upload:
        upload([path], config)


if __name__ == "__main__":
    main()
