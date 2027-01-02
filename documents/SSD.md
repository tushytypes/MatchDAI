# System Specification Document

## Data Specification

### Source

The data comes from the public [vaastav/Fantasy-Premier-League](https://github.com/vaastav/Fantasy-Premier-League) dataset, pinned to commit `7ca01d3821a68ced454cd1f2195be40ed697629b`. Its MIT licence covers the code, not the data (see `documents/data-rules.md`). It has one row per footballer per match. Seasons 2022/23 to 2024/25 are used for training and 2025/26 for the replay.

### Flow

`src/data.py` reads the commit and the seasons from `configs/data.yaml`, downloads the files, cleans them, saves a report of the dropped rows and, with `--upload`, stores the result as the W&B artifact `fpl-clean`. Data files are never committed to Git.

During the replay, `src/datasets.py` stores each gameweek that passed the data gate as a version of the artifact `fpl-<season>`, tagged with the replay and the gameweek, for example `fpl-2025-26:clean-gw14`, because the clean and the injected replay have different data. It holds the before and after tables, with the data and data gate settings and the Git commit.

### Quality

| Season | Raw rows | Clean rows | Gameweeks | Players | Issue found |
|---|---|---|---|---|---|
| 2022/23 | 26,505 | 26,505 | 37 | 778 | Gameweek 7 is missing |
| 2023/24 | 29,725 | 29,725 | 38 | 865 | None |
| 2024/25 | 27,605 | 27,283 | 38 | 784 | 322 manager rows (`AM`) |
| 2025/26 | 29,757 | 29,747 | 38 | 841 | 10 repeated rows |

- The 41 columns shared by all seasons have the same types and no missing values.
- Defensive statistics exist only in 2025/26, so they are not used as features.
- FPL's expected points (xP) are collected after each gameweek, and are zero for every footballer in 27 of the 38 gameweeks of 2025/26. We cannot verify that they were available before the deadline.
- Price (`value`) has no missing values and is stored in tenths of a million (140 = 14.0 million).

### Preprocessing

- Manager rows and repeated rows are removed.
- Double gameweeks stay as two rows, because the model predicts each match separately.
- A `season` column is added, and `code`, which identifies a footballer in every season (`element` changes each year). It comes from `players_raw.csv` at the same commit.
- The download stops if a season lacks one of the agreed columns or has it with another type.

### Before and after tables

Each gameweek is split into two tables, listed in `configs/columns.yaml` and linked by season, gameweek, `element` and fixture:

- **before**: known before the deadline (fixture, position, price, ownership, transfers);
- **after**: the results.

`split()` in `src/data.py` is the only function that reads the full CSV. `as_of()` applies the leakage rule: to predict gameweek n it returns the before tables up to n and the results up to n-1.

We assume that price, ownership and transfers are the values at the deadline. The dataset does not say it, but in all four seasons the change of `selected` between two gameweeks follows the `transfers_balance` of the second one (correlation 0.93 to 0.96), and transfers are almost zero in gameweek 1.

The fixture calendar in the dataset is the final one, postponed matches included. In the replay we therefore know from the start the gameweek in which a postponed match was played, which a real user would not. This is a limit of the replay.

The full analysis is in `notebooks/data_inspection.ipynb`.

## Baselines

`src/baselines.py` predicts each footballer's points in a gameweek in two ways: his points in the last gameweek, and the average of his last 5 gameweeks (the form baseline of O1).

- The last 5 gameweeks are the last 5 his team played, so blank gameweeks do not count. A double gameweek is one gameweek, with the sum of its matches.
- The first gameweeks use the end of the previous season, matching footballers by `code`. Older seasons are not used.
- Footballers with no history get the average of their position.

Scores on 2024/25, walk-forward, on the 15,462 footballer-gameweeks with an appearance in the previous 5 gameweeks:

| | Rows | Last gameweek MAE | Last gameweek RMSE | Form MAE | Form RMSE |
|---|---|---|---|---|---|
| **All** | 15,462 | 1.980 | 3.397 | **1.809** | 2.755 |
| GK | 1,018 | 2.253 | 3.538 | 2.055 | 2.833 |
| DEF | 5,314 | 1.942 | 3.225 | 1.764 | 2.616 |
| MID | 7,467 | 1.899 | 3.358 | 1.722 | 2.727 |
| FWD | 1,663 | 2.304 | 3.966 | 2.189 | 3.222 |

On this season, a 10% improvement (O1) means an MAE of 1.628 or less. MAE alone is easy to improve without predicting anything: always answering 1 point scores 1.676, because a third of these rows are zeros. So we read it together with RMSE.

## Features

`build()` in `src/features.py` makes the features of one gameweek, one row per footballer per match. Training and serving both call it: `training_rows()` repeats it for each past gameweek and adds the results. The windows are set in `configs/features.yaml`.

| Feature | Meaning |
|---|---|
| `position`, `home`, `price` | As in the before table |
| `matches_in_gw` | Matches of the footballer in the gameweek (2 in a double gameweek) |
| `selected` | Raw number of teams that own him, not a share. A share of the total would hide a scaling error, because the total changes too |
| `net_transfers` | Transfers in minus transfers out |
| `form_3`, `form_5` | Average points over his last 3 and 5 gameweeks |
| `minutes_3`, `minutes_5` | Average minutes over the same gameweeks |
| `opponent_strength` | The opponent's average goal difference over its last 10 matches: higher is stronger. A promoted team with no history gets the average of the three weakest teams |

Footballers with no history get the average form and minutes of their position. The 2025/26 defensive statistics and xP are not used.

`tests/test_leakage.py` deletes the results from gameweek n on and checks that the features and the baselines for n stay the same. It also removes the `as_of()` filter on purpose and checks that the leak is caught.
