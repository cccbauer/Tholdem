"""State of a hand whose cards are entered by the player. No UI code here."""

import gamelog
import poker

# Cards to enter at each stage, and where they sit among the entered cards.
SLOTS = {
    "hole": (0, 2),
    "flop": (2, 5),
    "turn": (5, 6),
    "river": (6, 7),
    "dealer": (7, 9),
}
ORDER = tuple(SLOTS)
# Stages that end in a bet/fold/check choice.
DECISIONS = ("hole", "flop", "turn")


class TableHand:
    def __init__(self, ante=0):
        self.ante = ante
        self.session = 0  # net result of all finished hands
        self.clear()

    def clear(self):
        """Forget the current hand. The session total is kept."""
        self.id = gamelog.new_id()
        self.cards = []
        self.choices = {}  # street -> (what you did, what was suggested)
        self.stage = "hole"
        self.bets = {"ante": self.ante, "flop": 0, "turn": 0, "river": 0}
        self.result = None
        self.folded = False
        self._history = []

    @property
    def started(self):
        return bool(self.cards)

    @property
    def hole(self):
        return self.cards[0:2]

    @property
    def board(self):
        return self.cards[2:7]

    @property
    def dealer(self):
        return self.cards[7:9]

    @property
    def at_risk(self):
        return sum(self.bets.values())

    @property
    def done(self):
        return self.result is not None

    @property
    def ready_to_decide(self):
        return (
            not self.done
            and self.stage in DECISIONS
            and len(self.cards) == SLOTS[self.stage][1]
        )

    def set_ante(self, ante):
        if not self.started:
            self.ante = self.bets["ante"] = ante

    def _save(self):
        self._history.append(
            (list(self.cards), self.stage, dict(self.bets), self.result,
             self.folded, self.session, dict(self.choices))
        )

    def undo(self):
        if self._history:
            (self.cards, self.stage, self.bets, self.result,
             self.folded, self.session, self.choices) = self._history.pop()

    def add_card(self, card):
        if (
            self.ante < poker.MIN_ANTE
            or self.done
            or card in self.cards
            or len(self.cards) >= SLOTS[self.stage][1]
        ):
            return
        self._save()
        self.cards.append(card)
        if len(self.cards) < SLOTS[self.stage][1]:
            return
        if self.stage == "river":
            self.stage = "dealer"
        elif self.stage == "dealer":
            self._finish()

    def decide(self, bet, suggested=None):
        """Record what the player did at the table."""
        if not self.ready_to_decide:
            return
        self._save()
        street = {"hole": "flop", "flop": "turn", "turn": "river"}[self.stage]
        no = "fold" if self.stage == "hole" else "check"
        self.choices[street] = (
            "bet" if bet else no,
            "" if suggested is None else "bet" if suggested else no,
        )
        if self.stage == "hole":
            if not bet:
                self.folded = True
                self._finish()
                return
            self.bets["flop"] = 2 * self.ante
        elif bet:
            self.bets["turn" if self.stage == "flop" else "river"] = self.ante
        self.stage = ORDER[ORDER.index(self.stage) + 1]

    def declare(self, outcome):
        """Score the hand without entering the dealer's cards."""
        if self.stage == "dealer" and not self.done and not self.dealer:
            self._save()
            self._finish(outcome)

    def record(self):
        return gamelog.record(
            self.id, "table", self.hole, self.board, self.dealer, self.bets,
            self.choices, self.result.net if self.done else None,
        )

    def _finish(self, declared=None):
        if declared:
            self.result = poker.settle_declared(
                self.hole, self.board, declared, **self.bets
            )
        else:
            self.result = poker.settle(
                self.hole, self.dealer, self.board, folded=self.folded,
                **self.bets,
            )
        self.session += self.result.net
