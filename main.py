"""Tholdem: a guided Texas Hold'em Bonus trainer."""

import random

import flet as ft

import felt
import gamelog
import poker
import spots
from screens import Screens
from felt import SUIT_SYMBOLS, TEXT, card_view
from poker import MIN_ANTE, money
from table import SLOTS, TableHand

START_CHIPS = 10000  # enough for a full hand at the largest Ante
# Size and position the desktop window always opens with.
WINDOW = {"width": 422, "height": 1318, "left": 0, "top": 36}

# How many community cards are visible while each decision is made.
BOARD_SHOWN = {"bet": 0, "preflop": 0, "flop": 3, "turn": 4, "done": 5}
PLACE_ANTE = "Place your bet on ANTE to start!"

RULES = """\
1. Place an **Ante**. You get two cards; the dealer's stay face down.
2. **Fold**, or make the **Flop bet** (2× Ante). Three cards are dealt.
3. **Check** or make the **Turn bet** (1× Ante). A fourth card is dealt.
4. **Check** or make the **River bet** (1× Ante). A fifth card is dealt.
5. Best five cards out of seven wins.

**Payouts:** if you win, the Flop, Turn and River bets pay even money. The Ante
pays even money only with a straight or better, otherwise it pushes. If the
dealer wins you lose every wager. A tie pushes every wager.

**Hands, best first:** royal flush, straight flush, four of a kind, full house,
flush, straight, three of a kind, two pair, pair, high card.
"""


class Game:
    def __init__(self):
        self.chips = START_CHIPS
        self.ante_size = 0
        self.stage = "bet"
        self.hole, self.dealer, self.board = [], [], []
        self.bets = {"ante": 0, "flop": 0, "turn": 0, "river": 0}
        self.folded = False
        self.result = None
        self.feedback = ""
        self.id, self.choices = "", {}

    @property
    def at_risk(self):
        return sum(self.bets.values())

    @property
    def max_exposure(self):
        return self.ante_size * 5  # ante + 2 + 1 + 1

    def deal(self):
        cards = random.sample(poker.DECK, 9)
        self.hole, self.dealer, self.board = cards[:2], cards[2:4], cards[4:]
        self.bets = {"ante": self.ante_size, "flop": 0, "turn": 0, "river": 0}
        self.folded, self.result, self.feedback = False, None, ""
        self.stage = "preflop"
        self.id, self.choices = gamelog.new_id(), {}

    def act(self, bet, advised_bet):
        """Apply the player's choice at the current decision point."""
        self.feedback = ""
        street = {"preflop": "flop", "flop": "turn", "turn": "river"}[self.stage]
        no = "fold" if self.stage == "preflop" else "check"
        self.choices[street] = (
            "bet" if bet else no,
            "" if advised_bet is None else "bet" if advised_bet else no,
        )
        if advised_bet is not None and bet != advised_bet:
            better = {
                "preflop": ("Folding", "Betting"),
                "flop": ("Checking", "Betting"),
                "turn": ("Checking", "Betting"),
            }[self.stage][advised_bet]
            self.feedback = f"{better} was the better play on that last decision."

        if self.stage == "preflop":
            if not bet:
                self.folded = True
                self.finish()
                return
            self.bets["flop"] = 2 * self.bets["ante"]
            self.stage = "flop"
        elif self.stage == "flop":
            self.bets["turn"] = self.bets["ante"] if bet else 0
            self.stage = "turn"
        elif self.stage == "turn":
            self.bets["river"] = self.bets["ante"] if bet else 0
            self.finish()

    def finish(self):
        self.result = poker.settle(
            self.hole, self.dealer, self.board, folded=self.folded, **self.bets
        )
        self.chips += self.result.net
        self.stage = "done"
        gamelog.save(gamelog.record(
            self.id, "practice", self.hole, self.board, self.dealer, self.bets,
            self.choices, self.result.net,
        ))


def advise(hole, shown_board, stage):
    """(should the player bet?, headline, explanation, odds) for this decision."""
    odds = poker.odds(hole, shown_board)

    if stage == "preflop":
        if poker.should_fold(hole):
            return False, "Fold", (
                "An unsuited 2 with a 7 or lower is one of the few hands too "
                "weak to play. Losing the Ante costs less than betting on."
            ), odds
        return True, "Make the Flop bet", (
            "Almost every starting hand is worth playing. Only unsuited 2-3 "
            "through 2-7 should be folded, even if you are behind right now."
        ), odds

    name = "Turn" if stage == "flop" else "River"
    if odds.edge > 0:
        return True, f"Make the {name} bet", (
            "You win more often than you lose, so every extra chip bet here "
            "earns money on average."
        ), odds
    return False, "Check", (
        "You do not win more often than you lose. Checking is free and keeps "
        "you in the hand."
    ), odds


def figures(odds):
    return (
        f"Win {odds.win:.0%}  ·  Tie {odds.tie:.0%}  ·  Lose {odds.loss:.0%}"
        + ("" if odds.exact else "  (estimate)")
    )


def button(label, handler, primary=False):
    style = (
        ft.ButtonStyle(bgcolor=TEXT, color="black")
        if primary
        else ft.ButtonStyle(color="white")
    )
    kind = ft.Button if primary else ft.OutlinedButton
    return kind(content=label, on_click=lambda _: handler(), style=style)


def centered(*controls):
    return ft.Row(list(controls), alignment=ft.MainAxisAlignment.CENTER, wrap=True)


def table_view(page, chips):
    """Enter the cards you see at a real table and get advice for them."""
    hand = TableHand(0)
    body = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
    # Names used by advise() for the three decision points.
    streets = {"hole": "preflop", "flop": "flop", "turn": "turn"}
    # The bet circle that each decision fills.
    bet_spots = {"hole": "flop", "flop": "turn", "turn": "river"}
    prompts = {
        "hole": "Tap your two cards",
        "flop": "Tap the three flop cards",
        "turn": "Tap the turn card",
        "river": "Tap the river card",
        "dealer": "Tap the dealer's cards, or say who won",
    }

    def log_hand():
        gamelog.save({**hand.record(), "spot": spots.load()["active"] or ""})

    def keep_log():
        if hand.done:
            log_hand()
            screens.check_limits()
        else:
            gamelog.remove(hand.id)

    def then_render(change):
        def run(*args):
            change(*args)
            keep_log()
            render()

        return run

    def pick_chip(value):
        chips["selected"] = value

    def clear():
        # A hand left without a result is still worth reviewing.
        if hand.started and not hand.done:
            log_hand()
        hand.clear()

    def add_to_ante():
        ante = poker.add_chip(hand.ante, chips["selected"])
        if ante:
            hand.set_ante(ante)

    def picker():
        def cell(c):
            used = c in hand.cards

            return ft.Container(
                width=27, height=42, border_radius=4,
                bgcolor="white", opacity=0.2 if used else 1,
                alignment=ft.Alignment.CENTER,
                on_click=None if used else lambda _: then_render(hand.add_card)(c),
                content=ft.Text(
                    f"{felt.rank_text(c)}\n{SUIT_SYMBOLS[poker.suit_of(c)]}",
                    size=13, text_align=ft.TextAlign.CENTER,
                    weight=ft.FontWeight.BOLD, color=felt.suit_color(c),
                ),
            )

        return ft.Column(
            [
                ft.Row(
                    [cell(r * 4 + suit) for r in range(12, -1, -1)],
                    tight=True, spacing=2,
                )
                for suit in range(4)
            ],
            tight=True, spacing=3,
        )

    screen = None  # a function drawing a spot screen, or None for the table

    def show(next_screen):
        nonlocal screen
        screen = next_screen
        render()

    screens = Screens(page, show, lambda: clear())

    def render():
        data = spots.load()
        spot = spots.get(data, data["active"])
        draw = screen or (
            None if spot
            else screens.spot_list() if data["spots"]
            else screens.spot_form()
        )
        if draw:
            body.controls = draw()
            page.update()
            return

        entered = lambda name: [
            card_view(c) for c in hand.cards[slice(*SLOTS[name])]
        ]
        ready = hand.ready_to_decide
        betting = hand.ante >= MIN_ANTE
        taps, actions = {}, []

        if not hand.started:
            taps["ante"] = then_render(add_to_ante)

        if hand.done:
            r = hand.result
            title = (
                "You folded" if hand.folded
                else "You win" if r.net > 0
                else "Dealer wins" if r.net < 0
                else "Push"
            )
            message = felt.message_bar(f"{title}  ({money(r.net, True)})")
        elif ready:
            advised, headline, _, odds = advise(
                hand.hole, hand.board, streets[hand.stage]
            )
            message = felt.message_bar(f"Suggested: {headline}", figures(odds))
            bet_spot = bet_spots[hand.stage]
            taps[bet_spot] = then_render(lambda: hand.decide(True, advised))
            amount = hand.ante * (2 if bet_spot == "flop" else 1)
            actions.append(centered(
                button(
                    "I folded" if hand.stage == "hole" else "I checked",
                    then_render(lambda: hand.decide(False, advised)), not advised,
                ),
                button(
                    f"I bet {bet_spot.title()} {money(amount)}",
                    then_render(lambda: hand.decide(True, advised)), advised,
                ),
            ))
        else:
            message = felt.message_bar(
                prompts[hand.stage] if betting else PLACE_ANTE
            )
            if hand.stage == "dealer" and not hand.dealer:
                actions.append(centered(*[
                    button(label, then_render(
                        lambda outcome=outcome: hand.declare(outcome)))
                    for label, outcome in (
                        ("I won", "win"), ("I lost", "loss"), ("Push", "push"))
                ]))

        footer = [button("Undo", then_render(hand.undo)),
                  button("Clear / next hand", then_render(clear), hand.done)]
        if not hand.started and hand.ante:
            footer.append(button("Remove Ante", then_render(lambda: hand.set_ante(0))))

        status = ""
        if len(hand.cards) >= 5:
            status = poker.hand_name(hand.hole + hand.board)

        body.controls = [
            screens.header(spot),
            *felt.felt(
                entered("dealer"), entered("flop") + entered("turn")
                + entered("river"), entered("hole"), message,
                hand.bets, taps,
            ),
            felt.chip_row(
                chips["selected"],
                None if hand.started else then_render(pick_chip),
            ),
            *actions,
            *([picker()] if betting and not ready and not hand.done else []),
            centered(*footer),
            ft.Text(status, size=13, color="white"),
        ]
        page.update()

    return body, render


def main(page: ft.Page):
    page.title = "Tholdem"
    page.bgcolor = felt.BACKGROUND
    page.theme_mode = ft.ThemeMode.DARK
    page.scroll = ft.ScrollMode.AUTO
    page.padding = 8
    for name, value in WINDOW.items():
        setattr(page.window, name, value)
    page.window.resizable = False

    game = Game()
    show_guide = True
    advice = None  # advice for the current decision
    body = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
    chips = {"selected": 0.25}  # shared by both modes

    def refresh():
        nonlocal advice
        deciding = game.stage in ("preflop", "flop", "turn")
        advice = None
        if deciding:
            board = game.board[: BOARD_SHOWN[game.stage]]
            advice = advise(game.hole, board, game.stage)
        render()

    def action(label, handler, primary=False):
        # A second click on a button from an earlier street is ignored.
        stage = game.stage

        def clicked():
            if game.stage == stage:
                handler()
                refresh()

        return button(label, clicked, primary)

    def pick_chip(value):
        chips["selected"] = value
        render()

    def add_to_ante():
        ante = poker.add_chip(game.ante_size, chips["selected"])
        # A full hand costs five Antes, so never take one you cannot cover.
        if ante and ante * 5 <= game.chips:
            game.ante_size = ante
        refresh()

    def reset_chips():
        game.chips = START_CHIPS
        game.stage = "bet"

    def toggle_guide(e):
        nonlocal show_guide
        show_guide = e.control.value
        render()

    def outcome():
        r = game.result
        title = (
            "You folded" if game.folded
            else "You win" if r.net > 0
            else "Dealer wins" if r.net < 0
            else "Push"
        )
        parts = [
            f"{name.title()} "
            + (money(getattr(r, name), True) if getattr(r, name) else "push")
            for name in felt.BETS
            if game.bets[name]
        ]
        return f"{title}  ({money(r.net, True)})", "  ·  ".join(parts)

    def render():
        stage = game.stage
        dealer, board, player, taps, actions = [], [], [], {}, []
        bets = game.bets
        if stage != "bet":
            reveal = stage == "done"
            dealer = [card_view(c if reveal else None) for c in game.dealer]
            shown = BOARD_SHOWN[stage]
            board = [card_view(c) for c in game.board[:shown]]
            player = [card_view(c) for c in game.hole]

        if stage == "bet":
            bets = {"ante": game.ante_size, "flop": 0, "turn": 0, "river": 0}
            taps["ante"] = add_to_ante
            game.ante_size = min(game.ante_size, int(game.chips * 20) / 100)
            if game.chips < MIN_ANTE * 5:
                message = felt.message_bar("Not enough chips for another hand.")
                actions = [action("Start over", reset_chips, True)]
            elif game.ante_size < MIN_ANTE:
                message = felt.message_bar(PLACE_ANTE)
            else:
                message = felt.message_bar("Add more chips, or deal.")

                def remove():
                    game.ante_size = 0

                actions = [action("Remove Ante", remove),
                           action("Deal", game.deal, True)]
        elif stage == "done":
            title, detail = outcome()
            names = (f"You: {poker.hand_name(game.hole + game.board)}   ·   "
                     f"Dealer: {poker.hand_name(game.dealer + game.board)}")
            message = felt.message_bar(title, f"{detail}\n{names}")

            def next_hand():
                game.stage = "bet"

            actions = [action("Next hand", next_hand, True)]
        else:
            advised = advice[0]
            spot = {"preflop": "flop", "flop": "turn", "turn": "river"}[stage]
            amount = bets["ante"] * (2 if spot == "flop" else 1)
            hint = advised if show_guide else None

            def bet():
                game.act(True, advised)

            if show_guide:
                title, detail = f"Suggested: {advice[1]}", (
                    f"{advice[2]}\n{figures(advice[3])}"
                )
            else:
                title, detail = f"Your move: {spot} bet?", ""
            if game.feedback:
                detail = f"{game.feedback}\n{detail}".strip()
            message = felt.message_bar(title, detail)

            def tap_spot():
                if game.stage == stage:
                    bet()
                    refresh()

            taps[spot] = tap_spot
            actions = [
                action("Fold" if stage == "preflop" else "Check",
                       lambda: game.act(False, advised), hint is False),
                action(f"{spot.title()} bet {money(amount)}", bet, hint is True),
            ]

        status = f"Chips {money(game.chips)}"
        if stage not in ("bet", "done"):
            status += f"   ·   On the table {money(game.at_risk)}"

        body.controls = [
            *felt.felt(dealer, board, player, message, bets, taps),
            felt.chip_row(chips["selected"], pick_chip if stage == "bet" else None),
            centered(*actions),
            ft.Text(status, size=13, color="white"),
            ft.Switch(label="Guide me", value=show_guide, on_change=toggle_guide),
            ft.ExpansionTile(
                title=ft.Text("Rules", color="white"),
                controls=[ft.Container(ft.Markdown(RULES), padding=12)],
            ),
        ]
        page.update()

    table_body, render_table = table_view(page, chips)
    holder = ft.SafeArea(content=table_body)

    def switch_mode(e):
        practising = "practice" in e.control.selected
        holder.content = body if practising else table_body
        refresh() if practising else render_table()

    modes = ft.SegmentedButton(
        segments=[
            ft.Segment(value="table", label=ft.Text("At the table")),
            ft.Segment(value="practice", label=ft.Text("Practice")),
        ],
        selected=["table"],
        on_change=switch_mode,
    )
    page.add(ft.Row([modes], alignment=ft.MainAxisAlignment.CENTER), holder)
    render_table()


if __name__ == "__main__":
    ft.run(main)
