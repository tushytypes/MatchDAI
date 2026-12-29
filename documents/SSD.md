# System Specification Document

## Data Specification

### Source

The data comes from the public [vaastav/Fantasy-Premier-League](https://github.com/vaastav/Fantasy-Premier-League) dataset, pinned to commit `7ca01d3821a68ced454cd1f2195be40ed697629b`. Its MIT licence covers the code, not the data (see `documents/data-rules.md`). It has one row per footballer per match. Seasons 2022/23 to 2024/25 are used for training and 2025/26 for the replay.

### Flow

`src/data.py` reads the commit and the seasons from `configs/data.yaml`, downloads the files, cleans them, saves a report of the dropped rows and, with `--upload`, stores the result as the W&B artifact `fpl-clean`. Data files are never committed to Git.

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
