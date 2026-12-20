# Tholdem

A Flet app that guides you through Texas Hold'em Bonus (you against the dealer).

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flet run main.py          # desktop window
.venv/bin/flet run --web main.py    # in the browser
```

Tests: `.venv/bin/pip install pytest && .venv/bin/pytest`

## Two modes

In both, pick a chip and tap ANTE to place it. Tap a highlighted circle to bet.

- **At the table:** tap in the cards you see, get the advice, record your bets.
  Enter the dealer's cards to score the hand.
- **Practice:** the app deals.

Using a device to work out odds or strategy at a casino table is illegal in some
places (for example Nevada, NRS 465.075). Check the rules where you play.

## How the advice works

- **Fold or Flop bet:** fold only unsuited 2-3 through 2-7.
- **Turn and River bets:** bet when you win more often than you lose. These bets
  pay even money and do not change any later choice.
- Odds are against a random dealer hand. They are sampled with 0 or 3 board
  cards and exact with 4.

## Game log

Finished hands are saved to `games/hands.csv` (not committed to git): cards,
bets, what you chose, what was suggested and the result. Open it in any
spreadsheet.

## Spots and sessions (as in Wheelsurfer)

- **Spot:** a table with its own start capital and max loss. Spots can be
  edited, beached (archived) or deleted.
- **KICK OUT:** ends the session. SAVE lists it; SKIP only counts it for capital
  and EFF.
- **EFF:** winning sessions / (winning + losing sessions).
- **Max loss and goal:** goal = max loss x (1 - e) / e, between 20% and 100% of
  max loss, where e is EFF (20% before any session).
- **STATS:** session list, compound growth table, graph and figures with CSV
  export, session editing and bet review.
- **Popups:** reaching the goal offers Exit & Save or Continue. Reaching max
  loss saves the session and closes the spot.
- **END DAY:** today's totals and a copy of the data in `games/snapshots/`.
