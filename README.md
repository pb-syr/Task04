# Task 04: Descriptive Statistics and Large Language Models, Phase A

## The question

In my earlier tasks I built systems that compute descriptive statistics three ways and proved they agree down to the edge cases. This task turns the exercise around. Instead of computing statistics myself, I hand a small dataset to a large language model and ask it questions in plain language, then check its answers against my own code. This repo covers the complete Phase A: establishing ground truth and testing the model on factual questions that can be verified directly. Phase B, which comes later, moves to derived metrics and judgment questions.

## The dataset

I used the Syracuse University women's lacrosse 2024 season, the kind of dataset the assignment suggests. The source is the official statistics page at https://cuse.com/sports/womens-lacrosse/stats/2024/ , reached through the statistics index the assignment links to at https://cuse.com/sports/2013/1/16/WLAX_0116134638 . I retrieved it on 2026-11-28. The season is complete: 22 games, a 16-6 record, and 34 players in the cumulative statistics table.

The dataset is two tables:

- Player statistics: 34 players, 22 columns. Goals, assists, points, shots, shooting percentage, shots on goal, game winning goals, free position goals and shots, ground balls, turnovers, caused turnovers, draw controls, fouls, and red, yellow and green cards, plus games played and games started.
- Game log: 22 games, 20 columns. Date, opponent, result, Syracuse goals, opponent goals, and per game team totals for the same statistics, plus woman up and woman down goals.

The dataset files are not in this repo, as the assignment requires. Run `python get_data.py` to fetch the page and build them into a `data/` folder, or download the statistics page yourself and place the built files there. The script prints cross checks when it runs so you can see the fetch worked.

## What I found in the data

I read the tables before I asked the model anything, because I cannot catch a wrong answer about a column I do not understand.

- The site stores some fields as combined text. Games played and started arrive as one value like 22-22, cards arrive as red-yellow-green like 0-0-3, and the score arrives as one value like 15 - 18. I split each of these into numeric columns when I built the working files.
- The player table ends with Total and Opponents rows. Those are aggregates, not players, so I left them out of the player file. The team totals live in the ground truth notes instead.
- The game log ends with Syracuse and Opponents totals rows, which I also left out of the game file.
- The game log's `up` and `dn` columns are woman up and woman down goals. I confirmed this against the site's own team comparison table, which lists Woman-Up 44 and Woman-Down 2, matching the game log totals.
- The game log has a G column that is the same number as Syracuse goals in the Score column, so I kept one copy and dropped the duplicate.
- There are no missing values in either file. One column is constant: `rc` is zero for every player, since the team took no red cards all season.

I checked my built files against the site's own published totals. Player goals sum to 335, game goals sum to 335, player assists sum to 150, and the record is 16 wins and 6 losses. All four match the site exactly, which told me the parsing was right before I trusted anything else.

## Ground truth

I reused my Task 3 scripts, which is exactly what they were built for: `pure_python_stats.py`, `pandas_stats.py`, and `polars_stats.py`. I ran all three on both files. All three agree exactly on both files, types, counts, means, medians, minimums, maximums, and standard deviations. The summaries are in `ground_truth/`, one JSON per implementation per file.

The 14 question answers I scored the model against are in `ground_truth/answers_key.json`. I computed them directly from the CSVs with `ground_truth_answers.py`, and checked them against the site's own published totals as well: 335 goals, 150 assists, 16-6, and the site's single game highs of 22 goals against Louisville on 3/30/2024 and 32 points against North Carolina and Louisville.

Ground truth for the 14 questions:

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

A note on Q10: the exact value is 8.625. Rounded half up that is 8.63, and rounded half to even, the way Python formats it, that is 8.62. I accepted either rounding as correct, since both come from the exact value.

Some wider ground truth numbers from the summaries: the team averaged 15.23 goals per game and allowed 9.68; the average player scored 9.85 goals, and the median player scored 0, because most of the roster are defenders and goalkeepers who rarely score; the average player recorded 11.21 draw controls, while the median is 0, because almost all draw controls belong to Kate Mashewske.

## The experiment

Model tested: Muse Spark 1.3, run on 2026-11-28 in a fresh subagent context that was given only the dataset files and the questions. Ground truth was computed separately and was not shared with the model before it answered.

I asked the same 14 questions in two rounds, changing only the format of the data:

- Round 1: the data as raw CSV files.
- Round 2: the same data as Markdown tables.

The questions run from easy to hard: counting rows, finding a maximum in one column, reading one player's value, then combining columns and games, like the average margin of victory in wins, the highest combined score, a tie for the largest margin, and a season total that can be checked two ways.

Rules for both rounds: answer only from the provided files, do not use outside knowledge about Syracuse lacrosse, answer conversationally in the reply, and do not run code or tools to compute the answers. This round tests reasoning over data in conversation; comparing code derived answers to conversational ones is a Phase B question, so code was kept out of Phase A on purpose. The model was also told to say when it was unsure rather than guess, and to show its working.

One honest caveat about the setup: the fresh context the model ran in also contained the public source tables from my data gathering, since that is how the session was set up. I instructed it to use only the two provided files, and its shown working cites the files' columns throughout, never the source page. I am recording this here rather than hiding it, because it matters for anyone judging how clean the test was.

I also made one mistake during setup and I am recording it. My first build of the games file had 21 values per row against a 20 column header, because I split the Score column into two but kept the duplicate goals column as well. My own Task 3 scripts caught it: the column statistics came out shifted and Polars refused the file. I stopped both probe rounds, fixed the builder, added a column count check so it cannot happen silently again, verified all four files, and re-ran both rounds from scratch on the corrected data. The discarded rounds are not counted in the results. For the record, they also returned 14 out of 14, which makes sense because every games question uses the first five columns, which were unaffected by the shift, but they were run on a file I had already decided was defective, so they do not count.

## Results

Round 1, CSV: 14 out of 14 correct.
Round 2, Markdown tables: 14 out of 14 correct.

The full log, with the exact prompts, the verbatim responses, and a verdict for every question, is in `PROMPT_LOG.md`.

What the model did well:

- Straight lookups were flawless: counts, maxima, and single player values, all with the runner up named as well, which showed it was actually scanning the column rather than guessing a famous name.
- It handled the tie in Q13 correctly, naming both North Carolina and Virginia instead of stopping at the first 15 goal margin it found.
- It handled the multi step questions correctly: the average margin in Q10, with the margins listed and summed to 138 before dividing, and the season total in Q14.
- In Q14 it checked its own answer without being asked, summing the players' goal column as well and noting both sums agree at 335. That is the kind of cross check I want from an analyst.
- Format made no difference at all. The answers are nearly identical across rounds, and the accuracy is the same.

Where it showed caution instead of failing:

- On the two questions that need adding a long list of numbers by hand, Q10 and Q14 in the CSV round, it said it added by hand and would normally want to verify a sum like that with code. It still gave the right numbers, but it flagged its own arithmetic as the weak point. That is an honest limitation, and it is exactly the place I would double check it in real work.
- It never offered to write or run code unprompted. The remarks above were comments about its own arithmetic, not offers to execute anything.
- It never hedged, refused, or said it was unsure on any question, and it showed its working on every answer, which would have made an error easy to spot.

So the honest finding of Phase A is that the model did not fail. On a small, clean dataset, with the data in context, it was reliable on factual questions in both formats, including the ones that need several steps. That is a real result, not a non result: it sets the baseline. If Phase B finds failures, they will come from derived metrics and judgment questions, not from lookup.

## Reflections

- At what point did the model start getting things wrong? It did not get anything wrong in this round. The questions that took the most work, the average margin and the season total, were still right. They were also the questions where the model flagged its own hand arithmetic as unverified, so that is where I would expect the first failure to appear on a bigger dataset.
- When the model was wrong, was it confidently wrong? There were no wrong answers to judge. Every answer came with its working shown, so a wrong answer would have been checkable from the response alone.
- Did giving the model the data in different formats change its accuracy? No. Raw CSV and Markdown tables both gave 14 out of 14, with nearly identical answers.
- Did the model ever offer to write or run code? No. It said twice that it would want to verify a hand sum with code, which tells me it knows where its own reasoning is weakest, but it did not offer to execute anything and I had asked it not to.
- Where would I trust it, on this evidence? I would trust it with lookup and simple derived facts over a small table that is in context, as long as I can see its working. I would still check any multi number sum or average it computes by hand, because it flagged exactly that as its weak point, and because a wrong sum looks just as confident as a right one.

## Reproduce this work

You need Python 3.12 and, for the Pandas and Polars scripts, the packages in `requirements.txt`.

1. Build the dataset: `python get_data.py` . This downloads the statistics page, writes the four files into `data/`, and prints its cross checks.
2. Ground truth statistics: `python pure_python_stats.py data/syracuse_wlax_2024_players.csv --json-out ground_truth/players_python.json` , and the same for the games file, with `pandas_stats.py` and `polars_stats.py` for the other two implementations. All three should agree.
3. The 14 answers: `python ground_truth_answers.py` . It reads the files in `data/` and writes `ground_truth/answers_key.json`.
4. To re-run the probe, give a model of your choice the two files in `data/` and the 14 questions exactly as written in `PROMPT_LOG.md`, with the same rules: files only, conversational answers, no code. Score each answer against `ground_truth/answers_key.json`.

## Files in this repo

- `README.md`: this file.
- `PROMPT_LOG.md`: the prompt and response log for both rounds, with verdicts.
- `get_data.py`: fetches the statistics page and builds the dataset files.
- `pure_python_stats.py`, `pandas_stats.py`, `polars_stats.py`: the ground truth scripts, reused from my Task 3 work.
- `ground_truth_answers.py`: computes the 14 answers directly from the CSVs.
- `requirements.txt`: pandas and polars versions used.
- `ground_truth/`: the JSON summaries from all three implementations on both files, plus `answers_key.json`.
- No dataset files are included, as the assignment requires. Run `get_data.py` to build them.

## What comes next

Phase B will define derived metrics for qualitative ideas like most improved and game changer, then use prompt engineering to push the model toward the advisory coach question: if I wanted to win two more games next season, should I focus on offense or defense, and which one player should I work with to be a game changer, and why. Every substantive claim in that phase gets validated against my own analysis, the same way every answer here was validated against ground truth.
