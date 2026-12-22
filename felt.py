"""The look of the table: cards, card zones, bet circles and chips."""

import flet as ft

import poker
from poker import money

BACKGROUND = "#2b5b58"
TEXT = "#e6ff8f"
ZONE, ZONE_EDGE, ZONE_LABEL = "#3e7570", "#1d4542", "#285350"
PANEL = "#26524d"
IDLE = "#5a9a90"
# One set of colours for results and popups, everywhere.
WIN, LOSS, DIM = "#7ee787", "#ff8a80", "#d5e8e2"
SUIT_SYMBOLS = "♠♥♦♣"
BETS = ("ante", "flop", "turn", "river")

# value -> (ring colour, centre colour)
CHIPS = {
    0.1: ("#3a8fb7", "#1f607f"),
    0.25: ("#7fb069", "#5d9447"),
    1: ("#4a5263", "#2f3541"),
    5: ("#a32a2a", "#6e1a1a"),
    25: ("#6d9a2e", "#3f5c19"),
    100: ("#333333", "#1c1c1c"),
    500: ("#3d27a8", "#27167a"),
    1000: ("#9a621c", "#6a400f"),
}


def suit_color(card):
    return "#c62828" if poker.suit_of(card) in (1, 2) else "#111111"


def rank_text(card):
    return poker.RANKS[poker.rank_of(card)].replace("T", "10")


HOLDEM_CHIPS = (0.25, 1, 5, 25, 100, 500, 1000)


def card_view(card=None, outline=None):
    """A face-up card, or the back of one when card is None. outline adds a
    coloured edge, to mark a card."""
    if card is None:
        return ft.Container(
            width=56, height=80, border_radius=7, bgcolor="#8e1f2f",
            border=ft.Border.all(3, "white"), alignment=ft.Alignment.CENTER,
            content=ft.Text("◆", size=20, color="white"),
        )
    color = suit_color(card)
    return ft.Container(
        width=56, height=80, border_radius=7, bgcolor="white",
        border=ft.Border.all(4, outline) if outline else None,
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            [
                ft.Text(rank_text(card), size=21, weight=ft.FontWeight.BOLD,
                        color=color),
                ft.Text(SUIT_SYMBOLS[poker.suit_of(card)], size=25, color=color),
            ],
            spacing=0, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def zone(label, cards, width):
    """A marked area of the felt. Shows its name until cards land in it."""
    content = (
        ft.Row(cards, tight=True, spacing=4)
        if cards
        else ft.Text(
            label, size=15, color=ZONE_LABEL,
            style=ft.TextStyle(letter_spacing=2, weight=ft.FontWeight.BOLD),
        )
    )
    return ft.Container(
        width=width, height=94, bgcolor=ZONE, border_radius=6,
        border=ft.Border.all(2, ZONE_EDGE), alignment=ft.Alignment.CENTER,
        content=content,
    )


def header():
    return ft.Text("Tholdem", size=34, color=TEXT, font_family="Georgia",
                   weight=ft.FontWeight.BOLD)


def result_color(net):
    return WIN if net > 0 else LOSS if net < 0 else TEXT


def odds_line(odds):
    """Win in green, lose in red."""
    def span(value, color):
        return ft.TextSpan(value, ft.TextStyle(color=color))

    return ft.Text(
        spans=[span(f"Win {odds.win:.0%}", WIN),
               span(f"  ·  Tie {odds.tie:.0%}  ·  ", DIM),
               span(f"Lose {odds.loss:.0%}", LOSS),
               span("" if odds.exact else "  (estimate)", DIM)],
        size=15, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER,
    )


def message_bar(title, detail="", color=TEXT, odds=None, note=""):
    lines = [ft.Text(title, size=16, color=color, weight=ft.FontWeight.BOLD,
                     text_align=ft.TextAlign.CENTER)]
    if detail:
        lines.append(ft.Text(detail, size=12, color=DIM,
                             text_align=ft.TextAlign.CENTER))
    if odds:
        lines.append(odds_line(odds))
    if note:
        lines.append(ft.Text(note, size=12, color=TEXT,
                             text_align=ft.TextAlign.CENTER))
    return ft.Container(
        width=406, bgcolor=PANEL, padding=8, alignment=ft.Alignment.CENTER,
        content=ft.Column(
            lines, tight=True, spacing=2,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def bet_circle(name, amount, on_tap=None):
    """A betting spot. It is highlighted while it can be tapped."""
    lines = [
        ft.Text(name.upper(), size=13, color=TEXT if on_tap or amount else IDLE,
                style=ft.TextStyle(letter_spacing=2))
    ]
    if amount:
        lines.append(ft.Text(money(amount), size=17, color="white",
                             weight=ft.FontWeight.BOLD))
    return ft.Container(
        width=84, height=84, shape=ft.BoxShape.CIRCLE, bgcolor="#1f4645",
        border=ft.Border.all(2, TEXT if on_tap else IDLE),
        alignment=ft.Alignment.CENTER,
        on_click=(lambda _: on_tap()) if on_tap else None,
        content=ft.Column(
            lines, tight=True, spacing=2,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def felt(dealer, board, player, message, bets, taps):
    """The whole table, top to bottom, as a list of controls.

    board holds up to five card controls; taps maps a bet name to the
    function to call when its circle can be tapped.
    """
    return [
        header(),
        zone("DEALER", dealer, 134),
        ft.Row(
            [
                zone("FLOP", board[:3], 196),
                zone("TURN", board[3:4], 76),
                zone("RIVER", board[4:5], 76),
            ],
            alignment=ft.MainAxisAlignment.CENTER, spacing=8,
        ),
        message,
        zone("PLAYER", player, 134),
        ft.Row(
            [bet_circle(name, bets[name], taps.get(name)) for name in BETS],
            alignment=ft.MainAxisAlignment.CENTER, spacing=14,
        ),
    ]


def chip(value, selected, on_tap):
    ring, centre = CHIPS[value]
    return ft.Container(
        width=50, height=50, shape=ft.BoxShape.CIRCLE, bgcolor="white",
        border=ft.Border.all(4, ring), padding=3,
        shadow=ft.BoxShadow(blur_radius=12, spread_radius=3, color=TEXT)
        if selected else None,
        on_click=(lambda _: on_tap(value)) if on_tap else None,
        content=ft.Container(
            shape=ft.BoxShape.CIRCLE, bgcolor=centre,
            alignment=ft.Alignment.CENTER,
            content=ft.Text(f"{value:.2f}" if value < 1 else f"{value:g}", size=12, color="white",
                            weight=ft.FontWeight.BOLD),
        ),
    )


def chip_row(selected, on_tap, values=None):
    """on_tap is None once the Ante can no longer be changed."""
    return ft.Container(
        opacity=1 if on_tap else 0.35, padding=6,
        content=ft.Row(
            [chip(v, v == selected, on_tap) for v in (values or HOLDEM_CHIPS)],
            alignment=ft.MainAxisAlignment.CENTER, spacing=6,
        ),
    )


def card_picker(used, on_pick):
    """All 52 cards to tap, four rows of thirteen. Cards in used are greyed."""
    def cell(c):
        taken = c in used
        return ft.Container(
            width=27, height=42, border_radius=4,
            bgcolor="white", opacity=0.2 if taken else 1,
            alignment=ft.Alignment.CENTER,
            on_click=None if taken else lambda _: on_pick(c),
            content=ft.Text(
                f"{rank_text(c)}\n{SUIT_SYMBOLS[poker.suit_of(c)]}",
                size=13, text_align=ft.TextAlign.CENTER,
                weight=ft.FontWeight.BOLD, color=suit_color(c),
            ),
        )

    return ft.Column(
        [ft.Row([cell(r * 4 + suit) for r in range(12, -1, -1)],
                tight=True, spacing=2) for suit in range(4)],
        tight=True, spacing=3,
    )
