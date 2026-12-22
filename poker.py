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


RANK_WORDS = ("2", "3", "4", "5", "6", "7", "8", "9", "10",
              "Jack", "Queen", "King", "Ace")


def describe(cards):
    """The hand with its ranks, e.g. "Two pair, Kings and 4s"."""
    score = evaluate(cards)
    kind, high = score[0], RANK_WORDS[score[1]]
    many = lambda r: RANK_WORDS[r] + "s"
    if kind == 8:
        return "Royal flush" if score[1] == 12 else f"Straight flush to the {high}"
    if kind == 7:
        return f"Four {many(score[1])}"
    if kind == 6:
        return f"Full house, {many(score[1])} over {many(score[2])}"
    if kind == 5:
        return f"Flush, {high} high"
    if kind == 4:
        return f"Straight to the {high}"
    if kind == 3:
        return f"Three {many(score[1])}"
    if kind == 2:
        return f"Two pair, {many(score[1])} and {many(score[2])}"
    if kind == 1:
        return f"Pair of {many(score[1])}"
    return f"High card {high}"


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


# ── the playing plan's Turn and River rule ───────────────────────────

def _improves(hole, board, at_least):
    """Do your own cards make a hand of this category or better? A pair or
    more that is already on the board does not count: the dealer has it too."""
    mine = evaluate([*hole, *board])[0]
    if len(board) >= 5:
        theirs = evaluate(board)[0]
    else:  # fewer than five cards: only pairs, trips and quads can show
        counts = sorted((sum(rank_of(c) == r for c in board) for r in range(13)),
                        reverse=True)
        theirs = (7 if counts[0] == 4 else 3 if counts[0] == 3
                  else 2 if counts[1] == 2 else 1 if counts[0] == 2 else 0)
    return mine >= at_least and mine > theirs


def made_hand(hole, board):
    """A pair or better that uses your cards."""
    return _improves(hole, board, 1)


def draw_chance(hole, board):
    """Chance of ending with your own straight or better by the river."""
    rest = [c for c in DECK if c not in hole and c not in board]
    runouts = list(combinations(rest, 5 - len(board)))
    hits = sum(_improves(hole, [*board, *r], STRAIGHT) for r in runouts)
    return hits / len(runouts)


def plan_bet(hole, board):
    """The plan after the flop (3 board cards) or the turn (4): bet a made
    hand; after the flop also a draw better than even. Returns (bet, why)."""
    if made_hand(hole, board):
        return True, "You have a made hand (a pair or better with your cards)."
    if len(board) == 3:
        chance = draw_chance(hole, board)
        if chance > 0.5:
            return True, f"Your draw gets there {chance:.0%} of the time."
        return False, (f"No made hand, and a straight or better arrives only "
                       f"{chance:.0%} of the time.")
    return False, "No made hand."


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
