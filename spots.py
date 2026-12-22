"""Spots, sessions and their statistics, following Wheelsurfer.

A spot is a table you play, with its own start capital. Hands belong to the
open session until you KICK OUT. Current capital is the start capital plus
every ended session plus the open one. No UI code here.
"""

import json
import math
import os
import random
import uuid
from datetime import datetime
from pathlib import Path

import poker

PATH = Path(__file__).parent / "games" / "spots.json"
DEFAULT_MAX_LOSS_PCT = 10.0
# Table setup, as in Wheelsurfer: bank and max loss a new spot starts with.
BANK_SHARE = 0.03
DEFAULT_BASE_CHIP = 0.25
# The playing plan. The progression is a flat Ante over a planned number of
# hands; the stop loss, not the number of hands, limits the session.
HAND_CHOICES = (20, 50, 100, 200)
DEFAULT_HANDS = 100
STOP_LOSS_PCT = 10.0  # of the bank (the plan allows 10 to 15)
HAND_RISK = 0.03  # most of the bank one hand may lose
MOVE_DOWN_HANDS = 24  # below this many full hands of bank, stop
# The games a spot can be for. units: the most one hand can lose, in bets
# (Hold'em: Ante 1 + Flop 2 + Turn 1 + River 1). edge: the casino's share of
# the bet with perfect play; for video poker it depends on the pay table.
GAMES = {
    "holdem": {"label": "Hold'em Bonus", "mode": "table", "units": 5,
               "bet": "Ante", "min": poker.MIN_ANTE, "max": poker.MAX_ANTE,
               "chips": (0.25, 1, 5, 25, 100, 500, 1000), "edge": 0.0204},
    "video": {"label": "Video Poker", "mode": "video", "units": 1,
              "bet": "Bet", "min": 0.10, "max": 250,
              "chips": (0.1, 0.25, 1, 5, 25, 100), "edge": None},
}
HOUSE_EDGE = GAMES["holdem"]["edge"]
UNITS_PER_HAND = GAMES["holdem"]["units"]
# Goal / max loss, from Wheelsurfer's wheelsurfer_goal.py
FALLBACK_RATIO, MIN_RATIO, MAX_RATIO = 0.2, 0.2, 1.0


def new_id():
    return uuid.uuid4().hex[:8]


def number(text, above_zero=True):
    """A typed amount, or None. Negative values only if above_zero is False."""
    try:
        value = round(float(str(text).strip().replace("$", "").replace(",", "")), 2)
    except ValueError:
        return None
    if not -1e12 < value < 1e12 or (above_zero and value <= 0):
        return None
    return value


def usd(value, signed=False):
    value = round(value, 2) + 0.0
    sign = "-" if value < 0 else "+" if signed else ""
    return f"{sign}${abs(value):,.2f}"


def pct(value):
    return f"{'+' if value >= 0 else ''}{value:.1f}%"


# ── store ────────────────────────────────────────────────────────────

def load(path=None):
    path = path or PATH
    if path.exists():
        return json.loads(path.read_text())
    return {"active": None, "spots": []}


def save(data, path=None):
    path = path or PATH
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".tmp")
    part.write_text(json.dumps(data, indent=2))
    os.replace(part, path)


def get(data, spot_id):
    return next((s for s in data["spots"] if s["id"] == spot_id), None)


def game_of(spot):
    return GAMES[spot.get("game", "holdem")]


def house_edge(spot):
    """The casino's share of each bet with perfect play."""
    game = game_of(spot)
    if game["edge"] is not None:
        return game["edge"]
    import videopoker  # not needed for Hold'em, and it loads numpy
    return videopoker.house_edge(spot.get("paytable", videopoker.DEFAULT_TABLE))


def add_spot(data, name, capital, max_loss_pct=DEFAULT_MAX_LOSS_PCT,
             game="holdem"):
    spot = {
        "id": new_id(), "name": name, "capital": capital, "game": game,
        "max_loss_pct": max_loss_pct, "archived": False,
        # hands logged before there were spots belong to the first one
        "first": not data["spots"],
        "sessions": [], "dropped": [],
    }
    data["spots"].append(spot)
    data["active"] = spot["id"]
    return spot


def delete_spot(data, spot_id):
    data["spots"] = [s for s in data["spots"] if s["id"] != spot_id]
    if data["active"] == spot_id:
        data["active"] = None


# ── table setup ──────────────────────────────────────────────────────

def suggested_ante(table_bank, base_chip, game="holdem"):
    """The largest multiple of the base chip that keeps a full hand within
    HAND_RISK of the bank, never below one chip or the table minimum."""
    rules = GAMES[game]
    most = max(table_bank, 0) * HAND_RISK / rules["units"]
    ante = max(math.floor(round(most / base_chip, 8)), 1) * base_chip
    return round(min(max(ante, rules["min"]), rules["max"]), 2)


def hand_risk(ante, game="holdem"):
    """What one hand loses with every bet placed."""
    return round(ante * GAMES[game]["units"], 2)


def bank_needed(ante, game="holdem"):
    return round(hand_risk(ante, game) / HAND_RISK, 2)


def bank_warnings(table_bank, ante, max_loss, game="holdem"):
    """Where a setup breaks the plan."""
    out = []
    risk = hand_risk(ante, game)
    if table_bank < risk * MOVE_DOWN_HANDS:
        out.append(f"Bank below {usd(risk * MOVE_DOWN_HANDS)}: the plan says "
                   f"move to a lower limit than {usd(ante)}, or stop.")
    elif risk > table_bank * HAND_RISK + 1e-9:
        out.append(f"A full hand risks {risk / table_bank * 100:.1f}% "
                   f"of the bank; 3% needs {usd(bank_needed(ante, game))}.")
    if max_loss < risk - 1e-9:
        out.append(f"The max loss is under one full hand ({usd(risk)}): "
                   "one lost hand can end the session.")
    return out


def bank(spot):
    """Money on the table at the start of the open session. What is kept off
    the table stays fixed, so the bank follows the sessions."""
    return round(bank_before_session(spot) - spot.get("aside", 0), 2)


def apply_setup(spot, table_bank, base_chip, max_loss_pct, hands, ante,
                paytable=None):
    spot.update(
        aside=round(bank_before_session(spot) - table_bank, 2),
        base_chip=base_chip, max_loss_pct=max_loss_pct, hands=hands, ante=ante,
    )
    if paytable:
        spot["paytable"] = paytable


# ── hands and sessions ───────────────────────────────────────────────

def spot_hands(spot, rows):
    return [
        r for r in rows
        if r["mode"] == game_of(spot)["mode"]
        and (r.get("spot") == spot["id"] or (spot["first"] and not r.get("spot")))
    ]


def open_hands(spot, rows):
    """Hands of the session that has not been kicked out yet."""
    closed = set(spot["dropped"])
    for s in spot["sessions"]:
        closed.update(s["hands"])
    return [r for r in spot_hands(spot, rows) if r["id"] not in closed]


def profit_of(hands):
    return round(sum(float(r["net"]) for r in hands if r["net"]), 2)


def bank_before_session(spot):
    return round(spot["capital"] + sum(s["profit"] for s in spot["sessions"]), 2)


def current_capital(spot, rows):
    return round(bank_before_session(spot) + profit_of(open_hands(spot, rows)), 2)


def kick_out(spot, rows, saved, when=None):
    """End the open session. saved=False is Wheelsurfer's SKIP: it counts for
    capital and EFF but is left out of the session list and graph."""
    hands = open_hands(spot, rows)
    if not hands:
        return None
    session = {
        "id": new_id(),
        "date": (when or datetime.now()).strftime("%Y-%m-%d"),
        "profit": profit_of(hands),
        "hands": [r["id"] for r in hands],
        "saved": saved,
    }
    spot["sessions"].append(session)
    return session


def add_session(spot, profit, date=None):
    session = {
        "id": new_id(), "date": date or datetime.now().strftime("%Y-%m-%d"),
        "profit": profit, "hands": [], "saved": True,
    }
    spot["sessions"].append(session)
    return session


def delete_session(spot, session_id):
    for s in spot["sessions"]:
        if s["id"] == session_id:
            spot["dropped"] += s["hands"]  # they must not reopen
    spot["sessions"] = [s for s in spot["sessions"] if s["id"] != session_id]


def move_session(spot, session_id, step):
    sessions = spot["sessions"]
    i = next(i for i, s in enumerate(sessions) if s["id"] == session_id)
    j = i + step
    if 0 <= j < len(sessions):
        sessions[i], sessions[j] = sessions[j], sessions[i]


def history(spot):
    """Saved sessions with their bank before and after and their return."""
    bank, out = spot["capital"], []
    for s in spot["sessions"]:
        if not s["saved"]:
            continue
        end = round(bank + s["profit"], 2)
        out.append({
            **s, "bank_start": bank, "bank_end": end,
            "pct": s["profit"] / bank * 100 if bank > 0 else 0.0,
        })
        bank = end
    return out


# ── statistics ───────────────────────────────────────────────────────

def efficiency(spot):
    """(wins, losses, EFF% or None) over ended sessions, break-even left out."""
    wins = sum(s["profit"] > 0 for s in spot["sessions"])
    losses = sum(s["profit"] < 0 for s in spot["sessions"])
    played = wins + losses
    return wins, losses, (wins / played * 100 if played else None)


def goal(spot):
    """(max loss, goal) in dollars for one session. A session won with
    probability e breaks even when e * P = (1 - e) * L."""
    wins, losses, eff = efficiency(spot)
    if eff is None:
        ratio = FALLBACK_RATIO
    elif eff <= 0:
        ratio = MAX_RATIO
    else:
        e = eff / 100
        ratio = max(MIN_RATIO, min((1 - e) / e, MAX_RATIO))
    limit = bank(spot) * spot["max_loss_pct"] / 100
    return round(max(limit, 0), 2), round(max(limit, 0) * ratio, 2)


def hand_stats(hands):
    nets = [float(r["net"]) for r in hands if r["net"]]
    return {
        "wins": sum(n > 0 for n in nets),
        "losses": sum(n < 0 for n in nets),
        "pushes": sum(n == 0 for n in nets),
        "unscored": len(hands) - len(nets),
    }


def bet_review(hands):
    """For each decision point: how often you followed the suggestion, and the
    net of the hands where you did and did not."""
    out = []
    for street in ("flop", "turn", "river"):
        row = {"street": street, "followed": 0, "ignored": 0,
               "net_followed": 0.0, "net_ignored": 0.0}
        for r in hands:
            choice = r.get(f"{street}_choice")
            suggested = r.get(f"{street}_suggested")
            if not choice or not suggested:
                continue
            key = "followed" if choice == suggested else "ignored"
            row[key] += 1
            row[f"net_{key}"] += float(r["net"] or 0)
        out.append(row)
    return out


def statistics(spot):
    """The figures behind Wheelsurfer's ACTUAL GRAPH screen."""
    sessions = history(spot)
    returns = [s["pct"] for s in sessions]
    n = len(returns)
    start = spot["capital"]
    final = sessions[-1]["bank_end"] if sessions else start
    wins = sum(r > 0 for r in returns)
    losses = sum(r < 0 for r in returns)
    avg = sum(returns) / n if n else 0.0
    gained = sum(r for r in returns if r > 0)
    lost = -sum(r for r in returns if r < 0)

    best = worst = won = lost_run = 0
    for r in returns:
        won = won + 1 if r > 0 else 0
        lost_run = lost_run + 1 if r < 0 else 0
        best, worst = max(best, won), max(worst, lost_run)

    peak, drawdown = start, 0.0
    for s in sessions:
        peak = max(peak, s["bank_end"])
        if peak > 0:
            drawdown = max(drawdown, (peak - s["bank_end"]) / peak * 100)

    return {
        "Total sessions": n,
        "Winning sessions": wins,
        "Losing sessions": losses,
        "Success rate": f"{wins / n * 100 if n else 0:.1f}%",
        "Max gain": pct(max(returns, default=0)),
        "Max loss": pct(min(returns, default=0)),
        "Average per session": f"{avg:+.3f}%",
        "Consistency": f"{(sum((r - avg) ** 2 for r in returns) / n) ** 0.5 if n else 0:.2f}",
        "Win/loss ratio": f"{gained / lost if lost else gained:.2f}",
        "Best streak": best,
        "Worst streak": worst,
        "Max drawdown": f"{drawdown:.2f}%",
        "Initial capital": usd(start),
        "Final capital": usd(final),
        "Total growth": pct((final - start) / start * 100 if start else 0),
    }


def compound(periods, capital, rate, eff_pct, rng=random):
    """Wheelsurfer's compound growth table: a shuffled W/L run matching EFF,
    with a symmetric win/loss rate whose average is the session rate."""
    e = max(0.0, min(100.0, eff_pct)) / 100
    r = abs(rate / (2 * e - 1)) if abs(2 * e - 1) > 0.01 else abs(rate)
    results = ["W"] * round(periods * e)
    results += ["L"] * (periods - len(results))
    rng.shuffle(results)
    rows, bank = [], capital
    for day, result in enumerate(results, 1):
        new = bank * (1 + r) if result == "W" else bank * (1 - r)
        rows.append((day, result, new, new - bank,
                     (new - capital) / capital * 100 if capital else 0.0))
        bank = new
    return rows


def session_rate(spot):
    """Average gain per saved session as a share of the start capital."""
    sessions = history(spot)
    if not sessions or spot["capital"] <= 0:
        return 0.0
    return sum(s["profit"] for s in sessions) / spot["capital"] / len(sessions)
