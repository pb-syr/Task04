"""Compute the 14 Phase A question answers directly from the CSVs.

Independent of the Task 3 summary scripts: this is the answer key the
probe responses are scored against. Cross-checks against the site's own
published totals are asserted at the end.
"""
import csv
import json

players = list(csv.DictReader(open('data/syracuse_wlax_2024_players.csv')))
games = list(csv.DictReader(open('data/syracuse_wlax_2024_games.csv')))

def top(rows, col):
    best = max(rows, key=lambda r: int(r[col]))
    return best['player'], int(best[col])

g_top, g_val = top(players, 'g')
p_top, p_val = top(players, 'pts')
a_top, a_val = top(players, 'a')
d_top, d_val = top(players, 'dc')
gb_top, gb_val = top(players, 'gb')
tyrrell = next(r for r in players if r['player'] == 'Tyrrell, Emma')

wins = [g for g in games if g['result'] == 'W']
losses = [g for g in games if g['result'] == 'L']
margins = [int(g['syracuse_goals']) - int(g['opponent_goals']) for g in wins]
avg_margin = sum(margins) / len(margins)
combined = [(g, int(g['syracuse_goals']) + int(g['opponent_goals'])) for g in games]
best_combined = max(combined, key=lambda t: t[1])
most_goals_game = max(games, key=lambda g: int(g['syracuse_goals']))
max_margin = max(margins)
largest = [g for g in wins
           if int(g['syracuse_goals']) - int(g['opponent_goals']) == max_margin]

answers = {
    'Q1': f"{len(players)} players",
    'Q2': f"{g_top}, {g_val} goals",
    'Q3': f"{p_top}, {p_val} points",
    'Q4': f"{a_top}, {a_val} assists",
    'Q5': f"Emma Tyrrell, {tyrrell['sh_pct']} ({float(tyrrell['sh_pct'])*100:.1f}%)",
    'Q6': f"{d_top}, {d_val} draw controls",
    'Q7': f"{gb_top}, {gb_val} ground balls",
    'Q8': f"{len(games)} games",
    'Q9': f"{len(wins)}-{len(losses)}",
    'Q10': f"{avg_margin} exactly (margins sum {sum(margins)} over {len(wins)} wins; 8.63 rounded half-up, 8.62 rounded half-even)",
    'Q11': f"{best_combined[0]['opponent']} on {best_combined[0]['date']}, {best_combined[1]} combined ({best_combined[0]['syracuse_goals']}-{best_combined[0]['opponent_goals']})",
    'Q12': f"{most_goals_game['opponent']} on {most_goals_game['date']}, {most_goals_game['syracuse_goals']} goals",
    'Q13': f"{max_margin} goals, " + "; ".join(
        f"{g['opponent']} on {g['date']} ({g['syracuse_goals']}-{g['opponent_goals']})" for g in largest),
    'Q14': f"{sum(int(g['syracuse_goals']) for g in games)} goals",
}
print(json.dumps(answers, indent=2))
json.dump(answers, open('ground_truth/answers_key.json', 'w'), indent=2)

# Cross-checks against cuse.com's own published totals.
assert sum(int(r['g']) for r in players) == 335
assert sum(int(r['a']) for r in players) == 150
assert sum(int(g['syracuse_goals']) for g in games) == 335
assert (len(wins), len(losses)) == (16, 6)
assert most_goals_game['syracuse_goals'] == '22'  # site single-game high: GOALS 22 vs Louisville
print("All cross-checks against the site's published totals pass.")
