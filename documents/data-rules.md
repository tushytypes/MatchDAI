# Data Rules

Licence, terms of use and data handling rules (WBS 1.3.1 and 1.3.2). All sources were read on 24/12/2026. This is our own reading, not legal advice.

## Dataset licence

We use [vaastav/Fantasy-Premier-League](https://github.com/vaastav/Fantasy-Premier-League). Its [LICENSE](https://github.com/vaastav/Fantasy-Premier-League/blob/7ca01d3821a68ced454cd1f2195be40ed697629b/LICENSE) file is the MIT licence, with a note at the end: the data belongs to Fantasy Premier League (FPL) and Understat, not to the author. So we treat the MIT licence as covering the code, not as permission to republish the data. The README asks users to link back to the repository.

## Terms of use

[FPL Terms & Conditions 2026/27](https://fantasy.premierleague.com/en/help/terms), which apply to people who register for the game:

- Using automated systems to extract information from the game is not allowed (28d).
- Using information from the game for commercial purposes is not allowed (28b).
- The Premier League owns the game data, and using it requires its written consent (29).

[Premier League website Terms of Use](https://www.premierleague.com/en/terms-and-conditions): material may be downloaded for private and personal use. Republishing it, or building a database from it, requires written approval.

Neither page mentions student or research projects, or datasets collected by other people. We do not have written consent, so we keep our use small, non-commercial and private.

## Our rules

1. We use only footballer and match statistics, and no data about individual FPL managers.
2. Raw and cleaned data stay in private storage: local `data/raw/`, which Git ignores, and a private W&B project.
3. The public repository contains only code, documents and a small synthetic sample for the tests. The sample is invented, not copied from real rows.
4. The data is downloaded by script from the fixed commit in `configs/data.yaml`, and we credit the source.
5. The project is for a university course. We do not sell the data or the predictions.
6. We do not call the official FPL API. The live 2026/27 stretch goal needs written consent from the Premier League first.
