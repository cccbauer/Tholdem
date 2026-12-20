"""Cards, hand evaluation, odds, advice and payouts. No UI code here."""

import random
from dataclasses import dataclass
from itertools import combinations

RANKS = "23456789TJQKA"
SUITS = "shdc"

# A card is an int 0..51: rank = card // 4 (0 is a deuce), suit = card % 4.
DECK = tuple(range(52))

HAND_NAMES = (
    "High card",
    "Pair",
    "Two pair",
    "Three of a kind",
    "Straight",
    "Flush",
    "Full house",
    "Four of a kind",
    "Straight flush",
)
STRAIGHT = 4

MIN_ANTE, MAX_ANTE = 0.25, 1390


def add_chip(ante, chip):
    """The Ante after adding a chip, or None if that would pass the maximum."""
    total = round(ante + chip, 2)
    return total if total <= MAX_ANTE else None


def money(value, signed=False):
    """10 -> "10", 0.5 -> "0.50"; signed adds a leading + to gains."""
    value = round(value, 2) + 0.0  # + 0.0 turns -0.0 into 0.0
    digits = 0 if value == int(value) else 2
    sign = "+" if signed and value >= 0 else ""
    return f"{sign}{value:.{digits}f}"


def card(text):
    """card("As") -> int."""
    return RANKS.index(text[0]) * 4 + SUITS.index(text[1])


def rank_of(c):
    return c // 4


def suit_of(c):
    return c % 4


def _straight_high(mask):
    """Highest rank of a straight in a 13-bit rank mask, or -1."""
    for high in range(12, 3, -1):
        run = 0b11111 << (high - 4)
        if mask & run == run:
            return high
    wheel = (1 << 12) | 0b1111  # A-2-3-4-5
    return 3 if mask & wheel == wheel else -1


def evaluate(cards):
    """Score the best five-card hand in 5 to 7 cards.

    Returns a tuple that compares correctly; element 0 indexes HAND_NAMES.
    """
    counts = [0] * 13
    suits = [[], [], [], []]
    mask = 0
    for c in cards:
        r = c >> 2
        counts[r] += 1
        suits[c & 3].append(r)
        mask |= 1 << r

    flush = None
    for ranks in suits:
        if len(ranks) >= 5:
            flush = sorted(ranks, reverse=True)
            flush_mask = 0
            for r in ranks:
                flush_mask |= 1 << r
            high = _straight_high(flush_mask)
            if high >= 0:
                return (8, high)

    quads, trips, pairs, singles = [], [], [], []
    for r in range(12, -1, -1):
        n = counts[r]
        if n == 1:
            singles.append(r)
        elif n == 2:
            pairs.append(r)
        elif n == 3:
            trips.append(r)
        elif n == 4:
            quads.append(r)

    if quads:
        kicker = max(trips + pairs + singles + quads[1:], default=-1)
        return (7, quads[0], kicker)
    if trips and (len(trips) > 1 or pairs):
        return (6, trips[0], max(trips[1:] + pairs))
    if flush:
        return (5, *flush[:5])
    high = _straight_high(mask)
    if high >= 0:
        return (4, high)
    if trips:
        return (3, trips[0], *singles[:2])
    if len(pairs) >= 2:
        return (2, pairs[0], pairs[1], max(pairs[2:] + singles, default=-1))
    if pairs:
        return (1, pairs[0], *singles[:3])
    return (0, *singles[:5])


def hand_name(cards):
    score = evaluate(cards)
    if score[0] == 8 and score[1] == 12:
        return "Royal flush"
    return HAND_NAMES[score[0]]


@dataclass(frozen=True)
class Odds:
    win: float
    tie: float
    loss: float
    exact: bool

    @property
    def edge(self):
        """Expected value of one more unit bet at even money."""
        return self.win - self.loss


def odds(hole, board, samples=20000, rng=random):
    """Chance of beating a random dealer hand.

    Exact with 4 or 5 board cards, sampled otherwise.
    """
    known = set(hole) | set(board)
    rest = [c for c in DECK if c not in known]
    win = tie = total = 0

    if len(board) >= 4:
        runouts = [()] if len(board) == 5 else [(c,) for c in rest]
        for runout in runouts:
            full = [*board, *runout]
            mine = evaluate([*hole, *full])
            left = [c for c in rest if c not in runout]
            for dealer in combinations(left, 2):
                theirs = evaluate([*dealer, *full])
                win += mine > theirs
                tie += mine == theirs
                total += 1
        exact = True
    else:
        need = 5 - len(board)
        for _ in range(samples):
            draw = rng.sample(rest, need + 2)
            full = [*board, *draw[2:]]
            mine = evaluate([*hole, *full])
            theirs = evaluate([draw[0], draw[1], *full])
            win += mine > theirs
            tie += mine == theirs
        total = samples
        exact = False

    return Odds(win / total, tie / total, (total - win - tie) / total, exact)


def should_fold(hole):
    """Before the flop, only unsuited 2-3 through 2-7 are worth folding."""
    low, high = sorted(rank_of(c) for c in hole)
    suited = suit_of(hole[0]) == suit_of(hole[1])
    return not suited and low == 0 and 1 <= high <= 5


@dataclass(frozen=True)
class Result:
    ante: int
    flop: int
    turn: int
    river: int

    @property
    def net(self):
        return self.ante + self.flop + self.turn + self.river


def settle_declared(hole, board, outcome, ante, flop, turn, river):
    """Payout when the player says "win", "loss" or "push" at the table."""
    if outcome == "loss":
        return Result(-ante, -flop, -turn, -river)
    if outcome == "push":
        return Result(0, 0, 0, 0)
    ante_pay = ante if evaluate([*hole, *board])[0] >= STRAIGHT else 0
    return Result(ante_pay, flop, turn, river)


def settle(hole, dealer, board, ante, flop, turn, river, folded=False):
    """Net chips won (+) or lost (-) on each wager."""
    if folded:
        return Result(-ante, -flop, -turn, -river)
    mine = evaluate([*hole, *board])
    theirs = evaluate([*dealer, *board])
    if mine < theirs:
        return Result(-ante, -flop, -turn, -river)
    if mine == theirs:
        return Result(0, 0, 0, 0)
    ante_pay = ante if mine[0] >= STRAIGHT else 0
    return Result(ante_pay, flop, turn, river)
