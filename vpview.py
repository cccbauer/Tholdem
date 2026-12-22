"""The video poker table: enter the five cards, see what to hold, enter the
new cards and see how the hand paid. One hand at a time."""

import flet as ft

import felt
import gamelog
import poker
import spots
import videopoker as vp
from poker import money

HOLD_PROMPTS = {
    "deal": "Tap your five cards",
    "draw": "Tap the new cards",
}


def short(card):
    return felt.rank_text(card) + poker.SUITS[poker.suit_of(card)]


def button(label, handler, color=None):
    style = (ft.ButtonStyle(bgcolor=color, color="black") if color
             else ft.ButtonStyle(color="white"))
    kind = ft.Button if color else ft.OutlinedButton
    return kind(content=label, on_click=lambda _: handler(), style=style)


def centered(*controls):
    return ft.Row(list(controls), alignment=ft.MainAxisAlignment.CENTER, wrap=True)


class VideoTable:
    """Holds the hand being played. screens is the shared Screens object,
    render redraws the page, chips is the chip selection shared with Hold'em."""

    def __init__(self, page, screens, render, chips):
        self.page, self.screens, self.render, self.chips = page, screens, render, chips
        self.hand = vp.VideoHand()
        self.spot_id = None
        self.working = False
        self.choosing = False  # picking the hand that won

    # ── the hand ─────────────────────────────────────────────────────
    def leave(self):
        """Put the hand away. One that was started but not finished is logged."""
        if self.hand.started and not self.hand.done:
            gamelog.save({**gamelog.record_video(self.hand),
                          "spot": self.spot_id or ""})
        self.hand.clear()

    def set_bet(self, bet):
        self.hand.set_bet(bet)

    def _sync(self, spot):
        table = spot.get("paytable", vp.DEFAULT_TABLE)
        if spot["id"] != self.spot_id:
            self.spot_id = spot["id"]
            self.hand = vp.VideoHand(table, spot.get("ante", 0))
        if not self.hand.started:
            self.hand.table = table
            if not self.hand.bet:
                self.hand.bet = spot.get("ante", 0)

    def _keep_log(self):
        hand = self.hand
        if hand.done:
            gamelog.save({**gamelog.record_video(hand), "spot": self.spot_id or ""})
            self.screens.check_limits()
        else:
            gamelog.remove(hand.id)

    def _then(self, change):
        def run(*args):
            self.choosing = False
            change(*args)
            self._keep_log()
            self.render()

        return run

    def _pick(self, card):
        hand = self.hand
        hand.add_card(card)
        self._keep_log()
        if hand.stage == "hold" and not hand.advice:
            self.working = True
            self.render()
            try:
                hand.advice = vp.best_holds(hand.dealt, hand.table)
            finally:
                self.working = False
        self.render()

    def _add_to_bet(self):
        total = round(self.hand.bet + self.chips["selected"], 2)
        if total <= vp.MAX_BET:
            self.hand.set_bet(total)

    # ── drawing ──────────────────────────────────────────────────────
    def _slots(self):
        """(card or None, outline, label under it) for the five positions."""
        hand = self.hand
        out = []
        new = iter(hand.drawn)
        for i in range(5):
            card = hand.dealt[i] if i < len(hand.dealt) else None
            outline, label = None, ""
            if hand.stage == "hold":
                kept = i in hand.held
                good = i in (hand.suggested or ())
                outline = felt.WIN if good else felt.LOSS
                label = "HELD" if kept else "DRAW"
            elif hand.stage in ("draw", "done"):
                if i in hand.held:
                    label = "HELD"
                else:
                    card = next(new, None)
                    label = "NEW"
            out.append((card, outline, label))
        return out

    def _card(self, i, slot):
        card, outline, label = slot
        face = (felt.card_view(card, outline) if card is not None
                else ft.Container(width=56, height=80, border_radius=7,
                                  bgcolor=felt.ZONE, border=ft.Border.all(2, felt.ZONE_EDGE)))
        tap = (lambda _: self._then(self.hand.toggle)(i)
               ) if self.hand.stage == "hold" else None
        return ft.Container(
            on_click=tap,
            content=ft.Column(
                [face, ft.Text(label, size=12, weight=ft.FontWeight.BOLD,
                               color=felt.TEXT if label == "HELD" else felt.DIM)],
                spacing=3, tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def _message(self):
        hand = self.hand
        if hand.bet < vp.MIN_BET:
            return felt.message_bar("Place your bet", f"From {money(vp.MIN_BET)} "
                                    f"to {money(vp.MAX_BET)}")
        if hand.done:
            name, mult, net = hand.result
            title = (f"You win with {name}" if net > 0 else
                     f"Push with {name}" if name and not net else
                     "You lost" if hand.declared else "No win")
            return felt.message_bar(
                f"{title}  (pays {mult:g}x, {money(net, True)})",
                color=felt.result_color(net))
        if self.working:
            return felt.message_bar("Working out the best hold…",
                                    "Every possible draw is counted.")
        if hand.stage == "hold" and hand.advice:
            best, value = hand.advice[0]
            cards = " ".join(short(hand.dealt[i]) for i in sorted(best))
            title = f"Suggested: hold {cards}" if best else "Suggested: draw all five"
            lines = [f"Next best: " + (" ".join(short(hand.dealt[i]) for i in sorted(h))
                                       or "draw all five") + f" ({v:.1%})"
                     for h, v in hand.advice[1:3]]
            return felt.message_bar(
                title, f"Returns {value:.1%} of the bet on average.\n" + "\n".join(lines),
                felt.WIN if best else felt.LOSS)
        prompt = HOLD_PROMPTS.get(hand.stage, "")
        if hand.stage == "deal":
            prompt += f"  ({len(hand.dealt)} of 5)"
        if hand.stage == "draw":
            prompt = (f"Tap the {hand.to_draw} new card" + ("s" if hand.to_draw > 1 else "")
                      + ", or say how it ended")
            if self.choosing:
                prompt = "Which hand did you win with?"
        return felt.message_bar(prompt)

    def _actions(self):
        hand = self.hand
        out = []
        if hand.stage == "hold" and hand.advice:
            matches = hand.followed()
            out.append(centered(
                button("Use suggestion", self._then(hand.hold_suggested),
                       None if matches else felt.WIN),
                button("Keep all five" if len(hand.held) == 5
                       else f"Draw {hand.to_draw} card" + ("s" if hand.to_draw != 1 else ""),
                       self._then(hand.confirm),
                       felt.WIN if matches else None),
            ))
        if hand.stage == "draw":
            if self.choosing:
                out.append(self._winning_hands())
            else:
                out.append(centered(
                    button("I lost", self._then(hand.declare), felt.LOSS),
                    button("I won", self._choose, felt.WIN)))
        return out

    def _choose(self):
        self.choosing = True
        self.render()

    def _winning_hands(self):
        """The pay table's hands to tap, lowest first."""
        rows = list(reversed(vp.TABLES[self.hand.table][1]))
        buttons = [button(f"{name}  ·  {mult:g}x",
                          self._then(lambda n=name: self.hand.declare(n)),
                          felt.WIN)
                   for name, mult in rows]
        buttons.append(button("Back", self._then(lambda: None)))
        return ft.Column(buttons, spacing=4, tight=True,
                         horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def _pay_table(self):
        rows = vp.TABLES[self.hand.table][1]
        return ft.ExpansionTile(
            title=ft.Text(f"{self.hand.table}  ·  {vp.TABLES[self.hand.table][0]:g}% RTP",
                          color="white"),
            controls=[ft.Container(padding=12, content=ft.Column(
                [ft.Row([ft.Text(name, size=12, color="white", width=250),
                         ft.Text(f"{mult:g}x", size=12, color=felt.TEXT)])
                 for name, mult in rows], spacing=2, tight=True))],
        )

    def controls(self, spot):
        self._sync(spot)
        hand = self.hand
        betting = not hand.started
        entering = (hand.stage in ("deal", "draw") and hand.bet >= vp.MIN_BET
                    and not self.choosing)
        footer = [button("Undo", self._then(hand.undo)),
                  button("Clear / next hand", self._then(self._clear),
                         felt.TEXT if hand.done else None)]
        if betting and hand.bet:
            footer.append(button("Remove bet", self._then(lambda: hand.set_bet(0))))
        values = spots.GAMES["video"]["chips"]
        return [
            self.screens.header(spot),
            ft.Text("Video Poker", size=26, color=felt.TEXT, font_family="Georgia",
                    weight=ft.FontWeight.BOLD),
            self._message(),
            ft.Row([self._card(i, s) for i, s in enumerate(self._slots())],
                   alignment=ft.MainAxisAlignment.CENTER, spacing=6),
            felt.bet_circle("bet", hand.bet,
                            self._then(self._add_to_bet) if betting else None),
            felt.chip_row(self.chips["selected"],
                          self._pick_chip if betting else None, values),
            *self._actions(),
            *([felt.card_picker(hand.cards, self._pick)] if entering else []),
            centered(*footer),
            ft.Text(self._status(), size=13, color="white"),
            self._pay_table(),
        ]

    def _pick_chip(self, value):
        self.chips["selected"] = value
        self.render()

    def _clear(self):
        self.leave()

    def _status(self):
        hand = self.hand
        if hand.stage in ("draw", "done") and hand.dealt:
            return "Dealt: " + " ".join(short(c) for c in hand.dealt)
        return ""
