"""Video poker: pay tables, scoring and the best cards to hold. No UI code.

Cards are ints 0..51 as in poker.py (rank = c // 4, 0 is a deuce, suit = c % 4).
A pay table multiplier is what comes back for one unit bet, the bet included:
1x is a push, 0 loses the bet. The best hold is found exactly, by scoring
every possible draw for each of the 32 ways to hold five cards.
"""

from itertools import chain, combinations
from math import comb

import numpy as np

import poker

ACE, TWO = 12, 0
WHEEL = 0b1000000001111  # A-2-3-4-5 as a rank mask

# name -> (RTP with perfect play as the casino states it, [(hand, multiplier)])
TABLES = {
    "Jacks or Better": (99.54, [
        ("Royal Flush", 800), ("Straight Flush", 50), ("Four of a Kind", 25),
        ("Full House", 9), ("Flush", 6), ("Straight", 4),
        ("Three of a Kind", 3), ("Two Pairs", 2), ("Jacks or Better", 1)]),
    "Tens or Better": (97.96, [
        ("Royal Flush", 800), ("Straight Flush", 50), ("Four of a Kind", 20),
        ("Full House", 6), ("Flush", 5), ("Straight", 4),
        ("Three of a Kind", 3), ("Two Pairs", 2), ("Tens or Better", 1)]),
    "Deuces Wild": (98.91, [
        ("Natural Royal Flush", 800), ("Four Deuces", 200),
        ("Wild Royal Flush", 25), ("Five of a Kind", 15),
        ("Straight Flush", 9), ("Four of a Kind", 4), ("Full House", 4),
        ("Flush", 3), ("Straight", 2), ("Three of a Kind", 1)]),
    "Bonus Poker": (99.17, [
        ("Royal Flush", 800), ("Straight Flush", 50), ("4 Aces", 80),
        ("4 2s, 3s or 4s", 40), ("Other Four of a Kind", 25),
        ("Full House", 8), ("Flush", 5), ("Straight", 4),
        ("Three of a Kind", 3), ("Two Pairs", 2), ("Jacks or Better", 1)]),
    "Double Double Bonus": (98.98, [
        ("Royal Flush", 800), ("Straight Flush", 50),
        ("4 Aces, 2/3/4 Kicker", 400), ("4 2s/3s/4s, A/2/3/4 Kicker", 160),
        ("4 Aces, 5+ Kicker", 160), ("4 2s/3s/4s, 5+ Kicker", 80),
        ("Other Four of a Kind", 50), ("Full House", 9), ("Flush", 6),
        ("Straight", 4), ("Three of a Kind", 3), ("Two Pairs", 1),
        ("Jacks or Better", 1)]),
}
DEFAULT_TABLE = "Jacks or Better"
MIN_BET, MAX_BET = 0.10, 250


def house_edge(table):
    return 1 - TABLES[table][0] / 100


# ── scoring many hands at once ───────────────────────────────────────

def _counts(ranks):
    return np.stack([(ranks == r).sum(1) for r in range(13)], axis=1)


def _plain_index(hands, table):
    """Index into the table's hand list for each hand (-1 pays nothing),
    for the games without wild cards."""
    ranks, suits = hands >> 2, hands & 3
    counts = _counts(ranks)
    top = counts.max(1)
    pairs = (counts == 2).sum(1)
    trips = (counts == 3).sum(1)
    flush = (suits == suits[:, :1]).all(1)
    mask = ((counts > 0) * (1 << np.arange(13))).sum(1)
    straight = ((top == 1) & (ranks.max(1) - ranks.min(1) == 4)) | (mask == WHEEL)
    royal = straight & flush & (ranks.min(1) == 8)
    quad = top == 4
    quad_rank = (counts == 4).argmax(1)
    kicker = (counts == 1).argmax(1)
    full = (trips == 1) & (pairs == 1)
    three = (top == 3) & (pairs == 0)
    two = pairs == 2
    one = (pairs == 1) & (trips == 0)
    pair_rank = (counts == 2).argmax(1)
    high_pair = one & (pair_rank >= (8 if table == "Tens or Better" else 9))
    common = [royal, straight & flush]

    if table in ("Jacks or Better", "Tens or Better"):
        conds = [*common, quad, full, flush, straight, three, two, high_pair]
    elif table == "Bonus Poker":
        conds = [*common, quad & (quad_rank == ACE),
                 quad & (quad_rank <= 2), quad, full, flush, straight,
                 three, two, high_pair]
    else:  # Double Double Bonus
        low = quad & (quad_rank <= 2)
        aces = quad & (quad_rank == ACE)
        conds = [*common,
                 aces & (kicker <= 2), low & ((kicker <= 2) | (kicker == ACE)),
                 aces, low, quad, full, flush, straight, three, two, high_pair]
    return np.select(conds, np.arange(len(conds)), default=-1)


def _wild_index(hands):
    """The same for Deuces Wild, where every 2 stands for any card."""
    ranks, suits = hands >> 2, hands & 3
    counts = _counts(ranks)
    wild = counts[:, 0]
    plain = counts.copy()
    plain[:, 0] = 0
    top = plain.max(1)
    pairs = (plain == 2).sum(1)
    trips = (plain == 3).sum(1)
    natural = 5 - wild
    one_suit = np.stack([((suits == s) & (ranks != 0)).sum(1)
                         for s in range(4)], axis=1).max(1) == natural
    distinct = top <= 1
    # Rank r (3 up to K) is bit r + 1; an Ace counts low (bit 0) or high (bit 13).
    low = ((plain[:, 1:12] > 0) * (1 << np.arange(2, 13))).sum(1)
    ace = plain[:, ACE] > 0
    window = np.zeros(len(hands), dtype=bool)
    for start in range(10):
        run = 0b11111 << start
        fits = (low & ~run) == 0
        if start not in (0, 9):
            fits &= ~ace
        window |= fits
    run_ok = distinct & window
    royal_ok = distinct & ((low & ~(0b1111 << 9)) == 0) & (
        ranks.min(1, where=ranks > 0, initial=12) >= 8)
    natural_royal = (wild == 0) & one_suit & run_ok & royal_ok
    wild_royal = (wild >= 1) & one_suit & royal_ok
    conds = [
        natural_royal,
        wild == 4,
        wild_royal,
        top + wild >= 5,
        one_suit & run_ok,
        top + wild >= 4,
        ((wild == 0) & (trips == 1) & (pairs == 1)) | ((wild == 1) & (pairs == 2)),
        one_suit,
        run_ok,
        top + wild >= 3,
    ]
    return np.select(conds, np.arange(len(conds)), default=-1)


def multipliers(hands, table):
    """Multiplier for each row of an (N, 5) array of cards."""
    hands = np.asarray(hands, dtype=np.int16)
    index = (_wild_index(hands) if table == "Deuces Wild"
             else _plain_index(hands, table))
    pays = np.array([m for _, m in TABLES[table][1]] + [0], dtype=np.float64)
    return pays[index]  # index -1 picks the trailing 0


def name_of(hand, table):
    """What the five cards are called in this pay table, or "" if nothing."""
    hands = np.asarray([hand], dtype=np.int16)
    index = (_wild_index(hands) if table == "Deuces Wild"
             else _plain_index(hands, table))[0]
    return "" if index < 0 else TABLES[table][1][index][0]


def payout(hand, table):
    return float(multipliers([hand], table)[0])


# ── the best hold ────────────────────────────────────────────────────

_combos = {}


def _draws(k):
    """Every way to pick k of the 47 cards that are left, as index rows."""
    if k == 0:
        return np.zeros((1, 0), dtype=np.int8)
    if k not in _combos:
        rows = combinations(range(47), k)
        flat = np.fromiter(chain.from_iterable(rows), dtype=np.int8,
                           count=comb(47, k) * k)
        _combos[k] = flat.reshape(-1, k)
    return _combos[k]


def warm_up():
    """Build the draw lists now, so the first hand is not slow."""
    for k in range(6):
        _draws(k)


def hold_values(dealt, table):
    """{held positions (a tuple of 0..4): average multiplier}, exact."""
    dealt = list(dealt)
    rest = np.array([c for c in range(52) if c not in dealt], dtype=np.int8)
    values = {}
    for bits in range(32):
        held = tuple(i for i in range(5) if bits >> i & 1)
        k = 5 - len(held)
        drawn = rest[_draws(k)]
        keep = np.tile(np.array([dealt[i] for i in held], dtype=np.int8),
                       (len(drawn), 1))
        values[held] = float(multipliers(np.hstack([keep, drawn]), table).mean())
    return values


def best_holds(dealt, table, top=4):
    """The best ways to hold, [(positions, average multiplier)], best first.
    When two come out equal, the one that draws fewer cards comes first."""
    values = hold_values(dealt, table)
    ranked = sorted(values.items(), key=lambda item: (-round(item[1], 9),
                                                      -len(item[0])))
    return ranked[:top]


def final_cards(dealt, held, drawn):
    """The five cards after the draw, keeping the held positions in place."""
    new = iter(drawn)
    return [dealt[i] if i in held else next(new) for i in range(5)]


class VideoHand:
    """One hand entered from the casino: five cards, what you hold, the new
    cards, and the result."""

    def __init__(self, table=DEFAULT_TABLE, bet=0):
        self.table = table
        self.bet = bet
        self.clear()

    def clear(self):
        import gamelog  # for the id; gamelog does not know about this module

        self.id = gamelog.new_id()
        self.dealt, self.drawn = [], []
        self.held = set()
        self.stage = "deal"  # deal -> hold -> draw -> done
        self.advice = []  # [(held positions, average multiplier)], best first
        self.result = None  # (name, multiplier, net)
        self.declared = False  # scored by saying how it ended, not by the cards
        self._history = []

    @property
    def started(self):
        return bool(self.dealt)

    @property
    def done(self):
        return self.stage == "done"

    @property
    def suggested(self):
        return self.advice[0][0] if self.advice else None

    @property
    def to_draw(self):
        return 5 - len(self.held)

    @property
    def cards(self):
        """Everything entered so far, for greying out in the picker."""
        return self.dealt + self.drawn

    @property
    def final(self):
        if not self.done or self.declared:
            return []
        return final_cards(self.dealt, self.held, self.drawn)

    def set_bet(self, bet):
        if not self.started:
            self.bet = bet

    def _save(self):
        self._history.append((list(self.dealt), list(self.drawn),
                              set(self.held), self.stage, self.advice,
                              self.result, self.declared))

    def undo(self):
        if self._history:
            (self.dealt, self.drawn, self.held, self.stage, self.advice,
             self.result, self.declared) = self._history.pop()

    def add_card(self, card):
        if (self.bet < MIN_BET or self.done or card in self.cards
                or self.stage not in ("deal", "draw")):
            return
        self._save()
        if self.stage == "deal":
            self.dealt.append(card)
            if len(self.dealt) == 5:
                self.stage = "hold"
        else:
            self.drawn.append(card)
            if len(self.drawn) == self.to_draw:
                self._finish()

    def toggle(self, position):
        if self.stage == "hold":
            self._save()
            self.held ^= {position}

    def hold_suggested(self):
        if self.stage == "hold" and self.suggested is not None:
            self._save()
            self.held = set(self.suggested)

    def confirm(self):
        """The hold is made: draw the other cards."""
        if self.stage != "hold":
            return
        self._save()
        if not self.to_draw:
            self._finish()
        else:
            self.stage = "draw"

    def declare(self, name=None):
        """Score the hand without entering the new cards: name is the winning
        hand from the pay table, or None if it lost."""
        if self.stage != "draw":
            return
        mult = dict(TABLES[self.table][1]).get(name, 0) if name else 0
        self._save()
        self.stage, self.declared = "done", True
        self.result = (name or "", float(mult), round(self.bet * (mult - 1), 2))

    def followed(self):
        return self.suggested is not None and set(self.suggested) == self.held

    def _finish(self):
        self.stage = "done"
        final = self.final
        mult = payout(final, self.table)
        self.result = (name_of(final, self.table), mult,
                       round(self.bet * (mult - 1), 2))
