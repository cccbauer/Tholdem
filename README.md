# Tholdem

A Flet app that guides you through Texas Hold'em Bonus (you against the dealer) and single-hand video poker.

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
  pay even money and do not change any later choice. A note shows when your
  playing plan (made hand, or a draw better than 50%) would do otherwise.
- **Colours:** green means put the bet in, red means fold or check.
- Odds are against a random dealer hand. They are sampled with 0 or 3 board
  cards and exact with 4.

## Video Poker

A second game for a spot (chosen when you create it): a single hand at a time, as
at the casino's First Person Video Poker. Pay tables: Jacks or Better, Tens or
Better, Deuces Wild, Bonus Poker, Double Double Bonus (chosen in the setup).

1. Place the bet with the chips (from 0.10 to 250).
2. Tap the five cards you were dealt. The app counts every possible draw for
   each of the 32 ways to hold, and suggests the one that returns the most
   (the casino's own on-screen hint is simpler and often worse).
3. Tap cards to hold or let it **Use suggestion**, then **Draw**.
4. Tap the new cards. The hand is scored and logged.

Green outlines mark cards to keep, red cards to replace. A pay table multiplier
is what comes back for one unit bet, so 1x is a push. Setup, KICK OUT, stats and
the stop loss work as for Hold'em; one round risks only the bet.

## Game log

Finished hands are saved to `games/hands.csv` (not committed to git): cards,
bets, what you chose, what was suggested and the result. Open it in any
spreadsheet.

## Spots and sessions (as in Wheelsurfer)

**New spot:** name and capital, then the table setup, which also opens every
time you press PLAY:

- **Bank** (starts at 3% of capital) and **base chip**.
- **Ante** (suggested): flat, sized so a full hand (5 Antes) risks at most 3% of
  the bank. A 0.25 Ante needs $41.67. Below $30 the plan says stop or move down.
- **Max loss** (stop loss, suggested 10% of bank, 10 to 15 allowed), as % of
  capital and of bank; the two are linked.
- **Progression:** hands planned for a session (20, 50, 100 or 200). The Ante is
  never raised to win back losses.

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
