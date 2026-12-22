"""Keeps every hand in a CSV file so it can be reviewed later."""

import csv
import os
import uuid
from datetime import datetime
from pathlib import Path

import poker

PATH = Path(__file__).parent / "games" / "hands.csv"
FIELDS = (
    "id", "time", "mode", "player", "flop", "turn", "river", "dealer",
    "ante", "flop_bet", "turn_bet", "river_bet",
    "flop_choice", "flop_suggested", "turn_choice", "turn_suggested",
    "river_choice", "river_suggested",
    "result", "net", "note", "spot",
)


def new_id():
    return uuid.uuid4().hex[:8]


def cards_text(cards):
    return " ".join(
        poker.RANKS[poker.rank_of(c)] + poker.SUITS[poker.suit_of(c)]
        for c in cards
    )


def record(hand_id, mode, hole, board, dealer, bets, choices, net, note=""):
    """One row. net is None when the outcome was never entered."""
    row = dict.fromkeys(FIELDS, "")
    row.update(
        id=hand_id, mode=mode, note=note,
        time=datetime.now().isoformat(sep=" ", timespec="seconds"),
        player=cards_text(hole), flop=cards_text(board[:3]),
        turn=cards_text(board[3:4]), river=cards_text(board[4:5]),
        dealer=cards_text(dealer),
        ante=poker.money(bets["ante"]),
        flop_bet=poker.money(bets["flop"]),
        turn_bet=poker.money(bets["turn"]),
        river_bet=poker.money(bets["river"]),
    )
    for street, (choice, suggested) in choices.items():
        row[f"{street}_choice"] = choice
        row[f"{street}_suggested"] = suggested
    if net is None:
        row["result"] = "not recorded"
    else:
        row["result"] = "win" if net > 0 else "loss" if net < 0 else "push"
        row["net"] = poker.money(net, True)
    return row


def read(path=None):
    path = path or PATH
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _write(rows, path):
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".tmp")
    with part.open("w", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(part, path)  # never leave a half-written log


def save(row, path=None):
    """Add the hand, or update it if it is already in the log."""
    path = path or PATH
    rows = read(path)
    for i, old in enumerate(rows):
        if old["id"] == row["id"]:
            rows[i] = {**row, "time": old["time"]}
            break
    else:
        rows.append(row)
    _write(rows, path)


def remove(hand_id, path=None):
    """Take a hand out again, for example after Undo."""
    path = path or PATH
    rows = read(path)
    kept = [r for r in rows if r["id"] != hand_id]
    if len(kept) != len(rows):
        _write(kept, path)


def record_video(hand, note=""):
    """One video poker hand. player holds the five cards dealt, flop the five
    after the draw, ante the bet; flop_choice and flop_suggested are the cards
    held and the cards the app said to hold."""
    row = dict.fromkeys(FIELDS, "")
    dealt = hand.dealt
    held = lambda positions: cards_text([dealt[i] for i in sorted(positions)]) or "none"
    row.update(
        id=hand.id, mode="video", note=note or hand.table,
        time=datetime.now().isoformat(sep=" ", timespec="seconds"),
        player=cards_text(dealt), flop=cards_text(hand.final),
        ante=poker.money(hand.bet),
    )
    if hand.stage != "deal" and len(dealt) == 5:
        row["flop_choice"] = held(hand.held) if hand.done else ""
        if hand.suggested is not None:
            row["flop_suggested"] = held(hand.suggested)
    if hand.done:
        name, mult, net = hand.result
        row["result"] = "win" if net > 0 else "loss" if net < 0 else "push"
        row["net"] = poker.money(net, True)
        row["note"] = f"{hand.table}: {name or 'no win'}"
    else:
        row["result"] = "not recorded"
    return row
