"""Fetch the Phase A dataset and build the working files.

Source: Syracuse University women's lacrosse, 2024 season,
https://cuse.com/sports/womens-lacrosse/stats/2024/
(linked from the statistics index the assignment points to,
https://cuse.com/sports/2013/1/16/WLAX_0116134638).
Retrieved 2026-11-28.

Run: python get_data.py

Writes (kept out of the repo by design; the assignment asks that the
dataset file not be included, so these live in data/ next to this script):
  data/syracuse_wlax_2024_players.csv  (34 players)
  data/syracuse_wlax_2024_games.csv    (22 games)
  data/syracuse_wlax_2024_players.md   (same player table as Markdown)
  data/syracuse_wlax_2024_games.md     (same game log as Markdown)

Cleaning, all documented in the README as well:
  - The site's Total and Opponents rows are aggregates, not players,
    so they are left out of the player file. Team totals are recorded
    in the ground truth notes instead.
  - Combined fields are split into numeric columns: "gp - gs" becomes
    gp and gs; "RC-YC-GC" becomes rc, yc, gc; "Score" becomes
    syracuse_goals and opponent_goals. The game log's G column is the
    same number as syracuse_goals, so it is dropped rather than kept
    twice.
  - The game log "up" and "dn" columns are woman-up and woman-down
    goals, confirmed against the site's team comparison table.
"""
import csv
import urllib.request
from html.parser import HTMLParser

STATS_URL = "https://cuse.com/sports/womens-lacrosse/stats/2024/"


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.cur_table = None
        self.cur_row = None
        self.cur_cell = None
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.cur_table = []
            self.tables.append(self.cur_table)
        elif tag == 'tr' and self.cur_table is not None:
            self.cur_row = []
            self.cur_table.append(self.cur_row)
        elif tag in ('td', 'th') and self.cur_row is not None:
            self.cur_cell = []
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.in_cell:
            self.cur_row.append(''.join(self.cur_cell).strip())
            self.cur_cell = None
            self.in_cell = False
        elif tag == 'tr':
            self.cur_row = None
        elif tag == 'table':
            self.cur_table = None

    def handle_data(self, data):
        if self.in_cell:
            self.cur_cell.append(data)


def write_csv(path, header, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def write_md(path, header, rows):
    with open(path, 'w', encoding='utf-8') as f:
        f.write('| ' + ' | '.join(header) + ' |\n')
        f.write('|' + '---|' * len(header) + '\n')
        for r in rows:
            f.write('| ' + ' | '.join(str(v) for v in r) + ' |\n')


def main():
    req = urllib.request.Request(STATS_URL, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'})
    html = urllib.request.urlopen(req, timeout=60).read().decode('utf-8', 'ignore')
    p = TableParser()
    p.feed(html)
    players_raw = p.tables[0]
    games_raw = p.tables[2]
    assert players_raw[0][1] == 'Player', players_raw[0]
    assert games_raw[0][0] == 'Date' and games_raw[0][3] == 'Score', games_raw[0]

    player_header = ['number', 'player', 'gp', 'gs', 'g', 'a', 'pts', 'sh',
                     'sh_pct', 'sog', 'sog_pct', 'gwg', 'fpg', 'fps', 'gb',
                     'to', 'ct', 'dc', 'fouls', 'rc', 'yc', 'gc']
    player_rows = []
    for r in players_raw[1:]:
        if r[1] in ('Total', 'Opponents'):
            continue
        gp, gs = r[2].split('-')
        rc, yc, gc = r[18].split('-')
        row = [r[0], r[1], gp, gs, r[3], r[4], r[5], r[6], r[7],
               r[8], r[9], r[10], r[11], r[12], r[13], r[14],
               r[15], r[16], r[17], rc, yc, gc]
        assert len(row) == len(player_header)
        player_rows.append(row)
    assert len(player_rows) == 34, len(player_rows)

    game_header = ['date', 'opponent', 'result', 'syracuse_goals',
                   'opponent_goals', 'a', 'pts', 'sh', 'sh_pct', 'sog',
                   'sog_pct', 'gw', 'fpg', 'fps', 'up', 'dn', 'gb', 'to',
                   'cto', 'dc']
    game_rows = []
    for r in games_raw[1:]:
        if r[1] in ('Syracuse', 'Opponents'):
            continue
        su, opp = [x.strip() for x in r[3].split('-')]
        row = [r[0], r[1], r[2], su, opp, r[5], r[6], r[7], r[8], r[9],
               r[10], r[11], r[12], r[13], r[14], r[15], r[16], r[17],
               r[18], r[19]]
        assert len(row) == len(game_header)
        game_rows.append(row)
    assert len(game_rows) == 22, len(game_rows)

    import os
    os.makedirs('data', exist_ok=True)
    write_csv('data/syracuse_wlax_2024_players.csv', player_header, player_rows)
    write_csv('data/syracuse_wlax_2024_games.csv', game_header, game_rows)
    write_md('data/syracuse_wlax_2024_players.md', player_header, player_rows)
    write_md('data/syracuse_wlax_2024_games.md', game_header, game_rows)

    # Cross-checks against the site's own published totals.
    assert sum(int(r[4]) for r in player_rows) == 335
    assert sum(int(r[5]) for r in player_rows) == 150
    assert sum(int(g[3]) for g in game_rows) == 335
    assert (sum(1 for g in game_rows if g[2] == 'W'),
            sum(1 for g in game_rows if g[2] == 'L')) == (16, 6)
    print("players: 34 rows, games: 22 rows")
    print("Cross-checks pass: 335 goals, 150 assists, 16-6 record.")


if __name__ == '__main__':
    main()
