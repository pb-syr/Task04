# Task 04: Descriptive Statistics and Large Language Models, Phase A, Ground Truth Half

## The question

In my earlier tasks I built systems that compute descriptive statistics three ways and proved they agree down to the edge cases. That gave me something I did not fully appreciate at the time: a trustworthy answer key. This task turns the exercise around. Instead of computing statistics myself, I will hand a small dataset to a large language model and ask it questions in plain language, then check its answers against my own code. Before any of that can happen, I need ground truth I trust completely, because I generated it. This repo holds that ground truth half of Phase A. The baseline question and answer half will be added later.

## The dataset

I used the Syracuse University women's lacrosse 2024 season, the kind of dataset the assignment suggests. The source is the official statistics page at https://cuse.com/sports/womens-lacrosse/stats/2024/ , reached through the statistics index the assignment links to at https://cuse.com/sports/2013/1/16/WLAX_0116134638 . I retrieved it on 2026-11-28. The season is complete: 22 games, a 16-6 record, and 34 players in the cumulative statistics table.

The dataset is two tables:

- Player statistics: 34 players, 22 columns. Goals, assists, points, shots, shooting percentage, shots on goal, game winning goals, free position goals and shots, ground balls, turnovers, caused turnovers, draw controls, fouls, and red, yellow and green cards, plus games played and games started.
- Game log: 22 games, 20 columns. Date, opponent, result, Syracuse goals, opponent goals, and per game team totals for the same statistics, plus woman up and woman down goals.

The dataset files are not in this repo, as the assignment requires. Run `python get_data.py` to fetch the page and build them into a `data/` folder, or download the statistics page yourself and place the built files there. The script prints cross checks when it runs so you can see the fetch worked.

## What I found in the data

I read the tables before doing anything else, because I cannot trust an answer about a column I do not understand.

- The site stores some fields as combined text. Games played and started arrive as one value like 22-22, cards arrive as red-yellow-green like 0-0-3, and the score arrives as one value like 15 - 18. I split each of these into numeric columns when I built the working files.
- The player table ends with Total and Opponents rows. Those are aggregates, not players, so I left them out of the player file. The team totals live in the ground truth notes instead.
- The game log ends with Syracuse and Opponents totals rows, which I also left out of the game file.
- The game log's `up` and `dn` columns are woman up and woman down goals. I confirmed this against the site's own team comparison table, which lists Woman-Up 44 and Woman-Down 2, matching the game log totals.
- The game log has a G column that is the same number as Syracuse goals in the Score column, so I kept one copy and dropped the duplicate.
- There are no missing values in either file. One column is constant: `rc` is zero for every player, since the team took no red cards all season.

I checked my built files against the site's own published totals. Player goals sum to 335, game goals sum to 335, player assists sum to 150, and the record is 16 wins and 6 losses. All four match the site exactly, which told me the parsing was right before I trusted anything else.

## Ground truth

I reused my Task 3 scripts, which is exactly what they were built for: `pure_python_stats.py`, `pandas_stats.py`, and `polars_stats.py`. I ran all three on both files. All three agree exactly on both files, types, counts, means, medians, minimums, maximums, and standard deviations. The summaries are in `ground_truth/`, one JSON per implementation per file.

The answer key for the factual questions is in `ground_truth/answers_key.json`. I computed it directly from the CSVs with `ground_truth_answers.py`, and checked it against the site's own published totals as well: 335 goals, 150 assists, 16-6, and the site's single game highs of 22 goals against Louisville on 3/30/2024 and 32 points against North Carolina and Louisville.

Answer key:

- Q1: 34 players
- Q2: Emma Tyrrell, 70 goals
- Q3: Emma Tyrrell, 92 points
- Q4: Emma Ward, 37 assists
- Q5: Emma Tyrrell, shooting percentage .519 (51.9%)
- Q6: Kate Mashewske, 234 draw controls
- Q7: Delaney Sweitzer, 54 ground balls
- Q8: 22 games
- Q9: 16-6
- Q10: average margin of victory in wins, 8.625 goals exactly (margins sum to 138 over 16 wins)
- Q11: Louisville on 3/30/2024, 34 combined goals (22-12)
- Q12: Louisville on 3/30/2024, 22 goals
- Q13: largest margin of victory, 15 goals, in two games: North Carolina on 3/16/2024 (20-5) and Virginia on 4/26/2024 (19-4)
- Q14: 335 goals in total

A note on Q10: the exact value is 8.625. Rounded half up that is 8.63, and rounded half to even, the way Python formats it, that is 8.62. I accept either rounding as correct, since both come from the exact value.

Some wider ground truth numbers from the summaries: the team averaged 15.23 goals per game and allowed 9.68; the average player scored 9.85 goals, and the median player scored 0, because most of the roster are defenders and goalkeepers who rarely score; the average player recorded 11.21 draw controls, while the median is 0, because almost all draw controls belong to Kate Mashewske.

## Reproduce this work

You need Python 3.12 and, for the Pandas and Polars scripts, the packages in `requirements.txt`.

1. Build the dataset: `python get_data.py` . This downloads the statistics page, writes the four files into `data/`, and prints its cross checks.
2. Ground truth statistics: `python pure_python_stats.py data/syracuse_wlax_2024_players.csv --json-out ground_truth/players_python.json` , and the same for the games file, with `pandas_stats.py` and `polars_stats.py` for the other two implementations. All three should agree.
3. The 14 answers: `python ground_truth_answers.py` . It reads the files in `data/` and writes `ground_truth/answers_key.json`.

## Files in this repo

- `README.md`: this file.
- `get_data.py`: fetches the statistics page and builds the dataset files.
- `pure_python_stats.py`, `pandas_stats.py`, `polars_stats.py`: the ground truth scripts, reused from my Task 3 work.
- `ground_truth_answers.py`: computes the 14 answers directly from the CSVs.
- `requirements.txt`: pandas and polars versions used.
- `ground_truth/`: the JSON summaries from all three implementations on both files, plus `answers_key.json`.
- No dataset files are included, as the assignment requires. Run `get_data.py` to build them.

## What comes next

The second half of Phase A is the baseline factual question and answer probe: the same 14 questions put to a language model, with a prompt and response log scoring every answer against this ground truth. That half will be added to this repo only when I decide to do it.

## A note on naming

The assignment file is named Research_Task_04_05.docx and the document itself is titled Research Task 5, while the repo is named Task04 at my direction. This repo currently holds the ground truth half of Phase A only.
