"""The spot, session, graph and growth screens."""

import csv
from datetime import datetime

import flet as ft

import felt
import gamelog
import spots
import videopoker

GREEN, RED, DIM = felt.WIN, felt.LOSS, felt.DIM


def color_of(value):
    return GREEN if value >= 0 else RED


def text(value, size=13, color="white", bold=False, **more):
    return ft.Text(value, size=size, color=color,
                   weight=ft.FontWeight.BOLD if bold else None, **more)


def button(label, handler, primary=False):
    style = (ft.ButtonStyle(bgcolor=felt.TEXT, color="black") if primary
             else ft.ButtonStyle(color="white"))
    kind = ft.Button if primary else ft.OutlinedButton
    return kind(content=label, on_click=lambda _: handler(), style=style)


def buttons(*controls):
    return ft.Row(list(controls), wrap=True,
                  alignment=ft.MainAxisAlignment.CENTER)


def panel(*controls):
    return ft.Container(
        width=406, bgcolor=felt.PANEL, padding=8, border_radius=6,
        content=ft.Column(list(controls), tight=True, spacing=2),
    )


def cells(values, widths, color="white", bold=False):
    colors = color if isinstance(color, list) else [color] * len(values)
    return ft.Row(
        [text(str(v), 11, c, bold, width=w)
         for v, w, c in zip(values, widths, colors)],
        spacing=4,
    )


def field(label, value="", width=280):
    return ft.TextField(label=label, value=value, width=width, color="white")


class Screens:
    """show(screen) swaps the view; screen is a function returning controls,
    or None to go back to the table. leave_hand() puts away the current hand
    and set_ante() puts the setup's Ante on the table."""

    def __init__(self, page, show, leave_hand, set_ante):
        self.page = page
        self.show = show
        self.leave_hand = leave_hand
        self.set_ante = set_ante
        self.goal_shown = set()  # (spot, session number) already congratulated
        self.hands_shown = set()  # same, for "all hands played"

    def top(self, title, back):
        return ft.Row(
            [button("← Back", lambda: self.show(back)),
             text(title, 18, felt.TEXT, True)],
            width=406,
        )

    # ── the panel above the table ────────────────────────────────────
    def header(self, spot):
        rows = gamelog.read()
        open_rows = spots.open_hands(spot, rows)
        live = spots.profit_of(open_rows)
        current = spots.current_capital(spot, rows)
        total = round(current - spot["capital"], 2)
        start = spots.bank_before_session(spot)  # this session's starting bank
        wins, losses, eff = spots.efficiency(spot)
        hands = spots.hand_stats(spots.spot_hands(spot, rows))
        limit, target = spots.goal(spot)
        planned = spot.get("hands")
        plan = (f"{len(open_rows)} of {planned} hands" if planned
                else f"{len(open_rows)} hands")
        alert = []
        if open_rows and limit and live <= -limit:
            alert = [text("STOP LOSS reached. Kick out.", 15, RED, True)]
        elif open_rows and target and live >= target:
            alert = [text("GOAL reached. Kick out.", 15, GREEN, True)]
        elif planned and len(open_rows) >= planned:
            alert = [text(f"{planned} hands played. Kick out.", 15, felt.TEXT, True)]
        return panel(
            ft.Row(
                [text(f"{spot['name']}  ·  Capital {spots.usd(current)}",
                      15, bold=True),
                 button("SPOTS", lambda: self.show(self.spot_list()))],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            text(f"P/L {spots.usd(live, True)} "
                 f"({spots.pct(live / start * 100 if start else 0)})",
                 14, color_of(live), True),
            text(f"Total since start {spots.usd(total, True)} "
                 f"({spots.pct(total / spot['capital'] * 100)})",
                 11, color_of(total)),
            text(f"EFF {'–' if eff is None else f'{eff:.0f}%'}  "
                 f"sessions W:{wins} L:{losses}   ·   hands W:{hands['wins']} "
                 f"L:{hands['losses']} P:{hands['pushes']}", 12, felt.TEXT, True),
            text(f"{plan}  ·  "
                 f"max loss {spots.usd(limit)}  ·  goal {spots.usd(target)}",
                 11, DIM),
            *alert,
            buttons(
                button("KICK OUT", lambda: self.kick_out(spot["id"])),
                button("STATS", lambda: self.show(self.dashboard(spot["id"]))),
            ),
        )

    # ── popups, as in Wheelsurfer ────────────────────────────────────
    def popup(self, title, color, lines, actions):
        """color tints the title and border: GREEN a win, RED a loss, TEXT
        anything else. actions: (label, main, handler). Every button closes it."""

        def run(handler):
            def clicked(_):
                self.page.pop_dialog()
                if handler:
                    handler()

            return clicked

        self.page.show_dialog(ft.AlertDialog(
            modal=True, bgcolor=felt.BACKGROUND,
            shape=ft.RoundedRectangleBorder(
                radius=10, side=ft.BorderSide(2, color)),
            title=text(title, 18, color, True, text_align=ft.TextAlign.CENTER),
            content=ft.Column(
                [ft.Divider(color=felt.IDLE), *lines],
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            actions=[
                (ft.Button if main else ft.OutlinedButton)(
                    content=label, on_click=run(handler),
                    style=ft.ButtonStyle(bgcolor=felt.TEXT, color="black")
                    if main else ft.ButtonStyle(color="white"),
                )
                for label, main, handler in actions
            ],
            actions_alignment=ft.MainAxisAlignment.CENTER,
        ))

    def session_figures(self, spot, hands):
        """(bank at the start, profit, the lines that show them)."""
        start = spots.bank_before_session(spot)
        profit = spots.profit_of(hands)
        share = profit / start * 100 if start else 0
        return start, profit, [
            text(f"Initial bank:  {spots.usd(start)}", 14),
            text(f"Final bank:    {spots.usd(start + profit)}", 14),
            text(f"P/L:  {spots.usd(profit, True)}   ({spots.pct(share)})",
                 20, color_of(profit), True),
        ]

    def kick_out(self, spot_id):
        data = spots.load()
        spot = spots.get(data, spot_id)
        hands = spots.open_hands(spot, gamelog.read())
        if not hands:
            return self.popup(
                "KICK OUT", felt.TEXT,
                [text("No hands in this session yet.", 14)],
                [("OK", True, None)])

        def end(saved):
            self.leave_hand()
            fresh = spots.load()
            spots.kick_out(spots.get(fresh, spot_id), gamelog.read(), saved)
            spots.save(fresh)
            self.show(self.spot_list())

        stats = spots.hand_stats(hands)
        self.popup(
            f"SUMMARY  {spot['name']}",
            felt.result_color(spots.profit_of(hands)),
            [
                *self.session_figures(spot, hands)[2],
                text(f"{len(hands)} hand{'' if len(hands) == 1 else 's'} this session"
                     f"  ·  W:{stats['wins']} "
                     f"L:{stats['losses']} P:{stats['pushes']}", 11, DIM),
            ],
            [("CANCEL", False, None),
             ("SKIP", False, lambda: end(False)),
             ("SAVE", True, lambda: end(True))])

    def check_limits(self):
        """Call after each scored hand: pops STOP LOSS or CONGRATULATIONS."""
        data = spots.load()
        spot = spots.get(data, data["active"])
        if not spot:
            return
        rows = gamelog.read()
        hands = spots.open_hands(spot, rows)
        if not hands:
            return
        limit, target = spots.goal(spot)
        start, profit, figures = self.session_figures(spot, hands)

        if limit and profit <= -limit:
            # Wheelsurfer closes and saves the session on its own.
            spots.kick_out(spot, rows, saved=True)
            spots.save(data)

            def close():
                self.leave_hand()
                self.show(self.spot_list())

            self.popup(
                "STOP LOSS", RED,
                [
                    text(f"Session loss limit reached "
                         f"({spot['max_loss_pct']:g}% of bank, "
                         f"{spots.usd(limit)}).", 13, RED),
                    *figures,
                    text("Saved to history", 13, DIM),
                ],
                [("CLOSE LINEUP", True, close)])
            return

        key = (spot["id"], len(spot["sessions"]))
        if target and profit >= target and key not in self.goal_shown:
            self.goal_shown.add(key)
            self.popup(
                "CONGRATULATIONS", GREEN,
                [
                    text("Goal achieved!", 15, GREEN, True),
                    text(f"Goal:  +{spots.usd(target)} "
                         f"(+{target / start * 100:.1f}%)", 14),
                    text(f"Current: {spots.pct(profit / start * 100)}", 14,
                         GREEN, True),
                    text(f"Profit:  {spots.usd(profit)}", 20, GREEN, True),
                    text("It's recommended to exit while ahead.", 12,
                         felt.TEXT, italic=True),
                ],
                [("EXIT & SAVE", True,
                  lambda: self.kick_out(spot["id"])),
                 ("CONTINUE", False, None)])
            return

        planned = spot.get("hands")
        if planned and len(hands) >= planned and key not in self.hands_shown:
            self.hands_shown.add(key)
            self.popup(
                f"{planned} HANDS PLAYED", felt.result_color(profit),
                [text("You have played the planned hands.", 14), *figures],
                [("KICK OUT", True, lambda: self.kick_out(spot["id"])),
                 ("CONTINUE", False, None)])

    # ── spots ────────────────────────────────────────────────────────
    def spot_list(self, archived=False):
        def draw():
            data = spots.load()
            rows = gamelog.read()
            out = [
                felt.header(),
                buttons(
                    button("LINEUP", lambda: self.show(self.spot_list()),
                           not archived),
                    button("BEACHED", lambda: self.show(self.spot_list(True)),
                           archived),
                ),
            ]
            for spot in reversed(data["spots"]):
                if spot["archived"] != archived:
                    continue
                eff = spots.efficiency(spot)[2]
                label = (f"{spot['name']} ({spots.game_of(spot)['label']})  |  "
                         f"{spots.usd(spots.current_capital(spot, rows))}"
                         + ("" if eff is None else f"  |  EFF:{eff:.0f}%"))

                out.append(panel(
                    text(label, 14, GREEN if eff is None or eff >= 50 else RED,
                         True),
                    buttons(
                        button("PLAY", lambda i=spot["id"]:
                               self.show(self.setup(i)), True),
                        button("STATS", lambda i=spot["id"]:
                               self.show(self.dashboard(i))),
                        button("EDIT", lambda i=spot["id"]:
                               self.show(self.spot_form(i))),
                    ),
                ))
            out.append(buttons(
                button("NEW SPOT", lambda: self.show(self.spot_form()), True),
                button("END DAY", lambda: self.show(self.end_day())),
            ))
            return out

        return draw

    def spot_form(self, spot_id=None):
        """Name and capital. A new spot goes on to the table setup."""
        data = spots.load()
        spot = spots.get(data, spot_id)
        name = field("Spot name", spot["name"] if spot else "", 406)
        capital = field("Capital ($)", f"{spot['capital']:g}" if spot else "", 406)
        confirm = {"delete": False}
        chosen = {"game": spot.get("game", "holdem") if spot else "holdem"}

        def pick_game(game):
            chosen["game"] = game
            self.show(draw)

        def submit():
            money = spots.number(capital.value)
            capital.error = None if money else "Enter an amount above 0"
            if capital.error:
                return self.show(draw)
            fresh = spots.load()
            title = (name.value or "").strip() or "My table"
            target = spots.get(fresh, spot_id)
            if target:
                target.update(name=title, capital=money)
                spots.save(fresh)
                return self.show(self.spot_list())
            active = fresh["active"]
            new = spots.add_spot(fresh, title, money, game=chosen["game"])
            fresh["active"] = active  # it becomes active on OPEN LINEUP
            spots.save(fresh)
            self.show(self.setup(new["id"]))

        def archive():
            fresh = spots.load()
            target = spots.get(fresh, spot_id)
            target["archived"] = not target["archived"]
            if target["archived"] and fresh["active"] == spot_id:
                self.leave_hand()
                fresh["active"] = None
            spots.save(fresh)
            self.show(self.spot_list(not target["archived"]))

        def delete():
            if not confirm["delete"]:
                confirm["delete"] = True
                return self.show(draw)
            self.leave_hand()
            fresh = spots.load()
            spots.delete_spot(fresh, spot_id)
            spots.save(fresh)
            self.show(self.spot_list())

        def draw():
            extra = []
            if spot:
                extra = [buttons(
                    button("↺ PADDLE OUT" if spot["archived"] else "▣ BEACH IT",
                           archive),
                    button("Tap again to delete" if confirm["delete"]
                           else "DELETE SPOT", delete),
                )]
            return [
                self.top("EDIT SPOT" if spot else "NEW SPOT", self.spot_list())
                if data["spots"] else felt.header(),
                name, capital,
                *([buttons(*[
                    button(rules["label"], lambda g=game: pick_game(g),
                           game == chosen["game"])
                    for game, rules in spots.GAMES.items()])]
                  if not spot else
                  [text(f"Game: {spots.game_of(spot)['label']}", 12, DIM)]),
                buttons(button("SAVE" if spot else "NEXT →", submit, True)),
                *extra,
            ]

        return draw

    # ── table setup, as in Wheelsurfer ───────────────────────────────
    def setup(self, spot_id):
        """Bank, base chip, max loss, planned hands and Ante, pre-filled with
        the plan's suggestions. The two max loss fields are one amount."""
        spot = spots.get(spots.load(), spot_id)
        kind = spot.get("game", "holdem")
        rules = spots.GAMES[kind]
        rows = gamelog.read()
        capital = spots.current_capital(spot, rows)
        resume = bool(spots.open_hands(spot, rows))
        if "hands" in spot:
            table_bank = spots.bank(spot)
        elif spot["sessions"] or resume:  # a spot from before there was a setup
            table_bank = spots.bank_before_session(spot)
        else:
            table_bank = round(spot["capital"] * spots.BANK_SHARE, 2)
        cap_pct = spot.get("max_loss_cap") or (
            table_bank * spots.STOP_LOSS_PCT / capital if capital > 0 else 0)

        def bank_share(of_capital):
            return capital * of_capital / table_bank if table_bank > 0 else 0

        state = {
            "bank": table_bank,
            "base": spot.get("base_chip", rules["chips"][0]),
            "table": spot.get("paytable", "Jacks or Better"),
            "hands": spot.get("hands", spots.DEFAULT_HANDS),
            "pct": bank_share(cap_pct),  # max loss, % of bank
            "ante": 0,
        }

        def show_number(value):
            return f"{round(value, 4):g}"

        def amount_field(value, color, on_change):
            return ft.TextField(
                value=value, width=406, height=45, color="black",
                cursor_color="black", filled=True, bgcolor=color,
                fill_color=color, keyboard_type=ft.KeyboardType.TEXT,
                on_change=on_change)

        def typed(control):
            return spots.number(control.value) or 0

        def budget():
            return state["bank"] * state["pct"] / 100

        def derive_ante():
            state["ante"] = spots.suggested_ante(state["bank"], state["base"], kind)
            ante.value = show_number(state["ante"])

        def refresh(source=None):
            """Update every field except the one being typed in, and the text."""
            cap = budget() / capital * 100 if capital > 0 else 0
            if source is not cap_input:
                cap_input.value = show_number(cap)
            if source is not bank_input:
                bank_input.value = show_number(state["pct"])
            money = spots.usd(budget())
            cap_label.value = f"= {money}"
            bank_label.value = f"= {money}  ·  the plan: 10 to 15% of bank"
            risk = spots.hand_risk(state["ante"], kind)
            sized = (f"A full hand risks 5 x {spots.usd(state['ante'])} = "
                     if kind == "holdem" else "A hand risks ")
            ante_label.value = (
                f"{sized}{spots.usd(risk)}"
                + (f" · {risk / state['bank'] * 100:.1f}% of bank"
                   if state["bank"] > 0 else ""))
            edge = spots.house_edge({"game": kind, "paytable": state["table"]})
            drain = edge * state["ante"] * state["hands"]
            hands_label.value = (
                f"{state['hands']} hands at this {rules['bet']} lose about "
                f"{spots.usd(drain)} on average ({edge * 100:.2f}% edge); "
                "the swings are far larger.")
            suggestion.value = (
                f"SUGGESTED: {rules['bet']} {spots.usd(spots.suggested_ante(state['bank'], state['base'], kind))}"
                f"  ·  max loss {spots.STOP_LOSS_PCT:g}% of bank "
                f"({spots.usd(state['bank'] * spots.STOP_LOSS_PCT / 100)})")
            warning.value = "\n".join(
                spots.bank_warnings(state["bank"], state["ante"], budget(), kind))
            warning.visible = bool(warning.value)
            bank_title.value = f"{spot['name']} | {spots.usd(state['bank'])}"

        def use_suggested():
            state["pct"] = spots.STOP_LOSS_PCT
            derive_ante()
            refresh()
            self.show(draw)

        def changed(source=None):
            refresh(source)
            self.page.update()

        def on_bank(_):
            state["bank"] = typed(bank_field)
            derive_ante()
            changed(bank_field)

        def on_cap(_):
            money = capital * typed(cap_input) / 100
            state["pct"] = money / state["bank"] * 100 if state["bank"] > 0 else 0
            changed(cap_input)

        def on_pct(_):
            state["pct"] = typed(bank_input)
            changed(bank_input)

        def on_ante(_):
            state["ante"] = typed(ante)
            changed(ante)

        def pick_base(value):
            state["base"] = value
            derive_ante()
            refresh()
            self.show(draw)

        def pick_table(name):
            state["table"] = name
            refresh()
            self.show(draw)

        def pick_hands(count):
            state["hands"] = count
            refresh()
            self.show(draw)

        bank_field = amount_field(show_number(state["bank"]), "white", on_bank)
        cap_input = amount_field("", "#cd6155", on_cap)
        bank_input = amount_field("", "#f1948a", on_pct)
        ante = amount_field("", "#82e0aa", on_ante)
        cap_label = text("", 11, DIM, width=406)
        bank_label = text("", 11, DIM, width=406)
        ante_label = text("", 11, DIM, width=406)
        warning = text("", 12, RED, width=406)
        hands_label = text("", 11, DIM, width=406)
        suggestion = text("", 12, felt.TEXT, True, width=406)
        bank_title = text("", 13, "#8ecbff", True)
        derive_ante()
        if spot.get("ante"):  # reopen with the Ante that was saved
            state["ante"], ante.value = spot["ante"], show_number(spot["ante"])
        refresh()

        def open_lineup():
            problems = [
                (bank_field, state["bank"] > 0, "Enter an amount above 0"),
                (bank_input, 0 < state["pct"], "Enter a max loss above 0"),
                (ante, rules["min"] <= state["ante"] <= rules["max"],
                 f"Table limits {rules['min']:g} to {rules['max']:g}"),
            ]
            for control, fine, message in problems:
                control.error = None if fine else message
            if not all(fine for _, fine, _ in problems):
                return self.show(draw)
            self.leave_hand()
            fresh = spots.load()
            target = spots.get(fresh, spot_id)
            spots.apply_setup(target, state["bank"], state["base"],
                              state["pct"], state["hands"], state["ante"],
                              state["table"] if kind == "video" else None)
            target["max_loss_cap"] = (budget() / capital * 100
                                      if capital > 0 else cap_pct)
            fresh["active"] = spot_id
            spots.save(fresh)
            self.set_ante(state["ante"])
            self.show(None)

        def title(value, color="white"):
            return ft.Row([text(value, 15, color, True)], width=406)

        def draw():
            return [
                ft.Row([button("CANCEL", lambda: self.show(self.spot_list()))],
                       width=406),
                text(f"INITIAL CAPITAL | {spots.usd(spot['capital'])}", 12, DIM, True),
                text(f"CURRENT CAPITAL | {spots.usd(capital)}", 14, bold=True),
                bank_title,
                title("BANK"), bank_field,
                title("BASE CHIP"),
                ft.Row([text("Smallest chip denomination for bets on this lineup.",
                             11, DIM)], width=406),
                felt.chip_row(state["base"], pick_base, rules["chips"]),
                *([title("PAY TABLE")] + [
                    button(f"{name}  ·  {rtp:g}% RTP", lambda n=name: pick_table(n),
                           name == state["table"])
                    for name, (rtp, _) in videopoker.TABLES.items()]
                  if kind == "video" else []),
                panel(suggestion, buttons(
                    button("USE SUGGESTED", use_suggested))),
                title("MAX LOSS % OF CAPITAL", RED), cap_label, cap_input,
                title("MAX LOSS % OF BANK", RED), bank_label, bank_input,
                title("PROGRESSION: HANDS"),
                ft.Row([text(f"Hands planned for a session, at a flat {rules['bet']}.",
                             11, DIM)], width=406),
                ft.Row([
                    ft.Container(width=100, content=ft.Checkbox(
                        label=f"{n} hands", value=n == state["hands"],
                        on_change=lambda _, n=n: pick_hands(n)))
                    for n in spots.HAND_CHOICES
                ], width=406, spacing=2),
                hands_label,
                title(rules["bet"].upper(), GREEN), ante_label, ante,
                warning,
                buttons(button("RESUME LINEUP" if resume else "OPEN LINEUP",
                               open_lineup, True)),
            ]

        return draw

    # ── statistics ───────────────────────────────────────────────────
    def dashboard(self, spot_id):
        def draw():
            spot = spots.get(spots.load(), spot_id)
            sessions = spots.history(spot)
            wins, losses, eff = spots.efficiency(spot)
            widths = [30, 78, 90, 80, 70]
            table = [cells(["#", "DATE", "P/L", "BANK", "%"], widths, DIM, True)]
            for i, s in enumerate(sessions, 1):
                c = color_of(s["profit"])
                table.append(ft.Container(
                    on_click=lambda _, i=i: self.show(self.session(spot_id, i)),
                    content=cells(
                        [i, s["date"], spots.usd(s["profit"], True),
                         spots.usd(s["bank_end"]), spots.pct(s["pct"])],
                        widths, ["white", "white", c, "white", c])))
            if not sessions:
                table.append(text("No sessions saved yet: KICK OUT, then SAVE.",
                                  12, DIM))
            else:
                table.append(text("Tap a session to see its hands.", 11, DIM))
            current = spots.current_capital(spot, gamelog.read())
            total = current - spot["capital"]
            return [
                self.top(spot["name"], None),
                panel(
                    text(f"EFF: {'–' if eff is None else f'{eff:.0f}%'}  "
                         f"W:{wins} L:{losses}", 18, felt.TEXT, True),
                    text(f"{spots.usd(current)}  |  P/L: {spots.usd(total, True)} "
                         f"({spots.pct(total / spot['capital'] * 100)})",
                         14, color_of(total), True),
                ),
                panel(text("ACTUAL SESSIONS", 12, felt.TEXT, True), *table),
                buttons(
                    button("COMPOUND GROWTH",
                           lambda: self.show(self.growth(spot_id))),
                    button("ACTUAL GRAPH",
                           lambda: self.show(self.graph(spot_id))),
                    button("EDIT SESSIONS",
                           lambda: self.show(self.edit_sessions(spot_id))),
                    button("BET REVIEW",
                           lambda: self.show(self.review(spot_id))),
                ),
            ]

        return draw

    def session(self, spot_id, number):
        """One saved session: its figures and every hand in it."""
        def draw():
            spot = spots.get(spots.load(), spot_id)
            saved = spots.history(spot)
            entry = saved[number - 1]
            by_id = {r["id"]: r for r in gamelog.read()}
            hands = [by_id[h] for h in entry["hands"] if h in by_id]
            stats = spots.hand_stats(hands)
            color = color_of(entry["profit"])
            recent = [
                cells([h["time"][5:16], h["player"] or "-",
                       (h["flop"] or h["note"].split(": ")[-1]
                        if h["mode"] == "video" else
                        f"{h['flop']} {h['turn']} {h['river']}".strip()) or "-",
                       h["net"] or "?"], [82, 100, 130, 50])
                for h in hands
            ]
            if not hands:
                recent = [text("No hands were logged for this session "
                               "(it was added by hand).", 12, DIM)]
            return [
                self.top(f"SESSION {number}", self.dashboard(spot_id)),
                panel(
                    text(f"{entry['date']}  ·  {spots.usd(entry['profit'], True)} "
                         f"({spots.pct(entry['pct'])})", 16, color, True),
                    text(f"Bank {spots.usd(entry['bank_start'])} to "
                         f"{spots.usd(entry['bank_end'])}", 13),
                    text(f"{len(hands)} hand{'' if len(hands) == 1 else 's'}  ·  W:{stats['wins']} "
                         f"L:{stats['losses']} P:{stats['pushes']}", 12, DIM),
                ),
                panel(cells(["TIME", "DEALT", "RESULT", "NET"],
                            [82, 100, 130, 50], DIM, True), *recent),
            ]

        return draw

    def growth(self, spot_id):
        periods = field("Sessions to project", "30", 200)

        def draw():
            spot = spots.get(spots.load(), spot_id)
            try:
                count = max(1, min(730, int(periods.value)))
            except (ValueError, TypeError):
                count = 30
            rate = spots.session_rate(spot)
            eff = spots.efficiency(spot)[2] or 0.0
            widths = [34, 30, 110, 100, 70]
            table = [
                cells(["DAY", "RES", "CAPITAL", "GAIN", "TOT%"], widths, DIM, True),
                cells([0, "—", spots.usd(spot["capital"]), "—", "0.0%"], widths),
            ]
            for day, result, bank, gain, total in spots.compound(
                    count, spot["capital"], rate, eff):
                c = GREEN if result == "W" else RED
                table.append(cells(
                    [day, result, spots.usd(bank), spots.usd(gain, True),
                     spots.pct(total)], widths, ["white", c, "white", c, c]))
            return [
                self.top("COMPOUND GROWTH", self.dashboard(spot_id)),
                text(f"{rate * 100:+.2f}% / session  ·  EFF {eff:.0f}%", 13, DIM),
                text("An illustration from your past sessions, not a forecast. "
                     "The house keeps an edge in this game.", 11, DIM),
                ft.Row([periods, button("GENERATE", lambda: self.show(draw), True)],
                       alignment=ft.MainAxisAlignment.CENTER),
                panel(*table),
            ]

        return draw

    def graph(self, spot_id):
        note = {"text": ""}

        def draw():
            spot = spots.get(spots.load(), spot_id)
            sessions = spots.history(spot)
            stats = spots.statistics(spot)

            def export():
                path = gamelog.PATH.parent / f"{spot['id']}_sessions.csv"
                path.parent.mkdir(exist_ok=True)
                with path.open("w", newline="") as f:
                    out = csv.writer(f)
                    out.writerow(["session", "date", "bank_start", "bank_end",
                                  "profit", "pct"])
                    for i, s in enumerate(sessions, 1):
                        out.writerow([i, s["date"], s["bank_start"],
                                      s["bank_end"], s["profit"],
                                      round(s["pct"], 2)])
                    out.writerow([])
                    out.writerows(stats.items())
                note["text"] = f"Saved {path.parent.name}/{path.name}"
                self.show(draw)

            banks = [spot["capital"]] + [s["bank_end"] for s in sessions]
            top = max(banks) or 1
            shown = list(enumerate(banks))[-24:]
            bars = ft.Row(
                [ft.Container(
                    width=max(4, 360 // len(shown) - 3),
                    height=max(2, 120 * max(bank, 0) / top),
                    bgcolor=GREEN if bank >= spot["capital"] else RED,
                    tooltip=f"#{i}: {spots.usd(bank)}")
                 for i, bank in shown],
                height=124, spacing=3,
                vertical_alignment=ft.CrossAxisAlignment.END,
            )
            returns = [s["pct"] for s in sessions]
            buckets = [
                ("< -5%", sum(r < -5 for r in returns)),
                ("-5% to 0%", sum(-5 <= r <= 0 for r in returns)),
                ("0% to 5%", sum(0 < r <= 5 for r in returns)),
                ("5% to 10%", sum(5 < r <= 10 for r in returns)),
                ("> 10%", sum(r > 10 for r in returns)),
            ]
            most = max(count for _, count in buckets) or 1
            return [
                self.top("ACTUAL GRAPH", self.dashboard(spot_id)),
                panel(text("CAPITAL BY SESSION", 12, felt.TEXT, True), bars),
                panel(text("RETURNS", 12, felt.TEXT, True), *[
                    ft.Row([text(label, 11, DIM, width=80),
                            ft.Container(width=max(1, 260 * count / most),
                                         height=10, bgcolor=felt.TEXT),
                            text(str(count), 11)])
                    for label, count in buckets]),
                panel(*[cells([k, v], [220, 140]) for k, v in stats.items()]),
                buttons(button("⬇ EXPORT", export, True)),
                text(note["text"], 12, DIM),
            ]

        return draw

    def edit_sessions(self, spot_id):
        new_profit = field("P/L of a session to add", "", 200)

        def change(action):
            data = spots.load()
            action(spots.get(data, spot_id))
            spots.save(data)
            self.show(draw)

        def draw():
            spot = spots.get(spots.load(), spot_id)
            out = [self.top("EDIT SESSIONS", self.dashboard(spot_id))]
            for i, s in enumerate(spot["sessions"], 1):
                date = field("Date", s["date"], 130)
                profit = field("P/L", f"{s['profit']:g}", 90)

                def keep(_=None, sid=s["id"], date=date, profit=profit):
                    value = spots.number(profit.value, above_zero=False)
                    if value is None:
                        profit.error = "Number"
                        return self.show(lambda: out)

                    def apply(spot):
                        for item in spot["sessions"]:
                            if item["id"] == sid:
                                item.update(date=date.value, profit=value)

                    change(apply)

                sid = s["id"]
                out.append(panel(
                    ft.Row([text(f"#{i}" + ("" if s["saved"] else " skip"), 12),
                            date, profit], spacing=6),
                    buttons(
                        button("Save", keep),
                        button("↑", lambda sid=sid: change(
                            lambda p: spots.move_session(p, sid, -1))),
                        button("↓", lambda sid=sid: change(
                            lambda p: spots.move_session(p, sid, 1))),
                        button("Delete", lambda sid=sid: change(
                            lambda p: spots.delete_session(p, sid))),
                    ),
                ))

            def add():
                value = spots.number(new_profit.value, above_zero=False)
                if value is None:
                    new_profit.error = "Number"
                    return self.show(draw)
                new_profit.value, new_profit.error = "", None
                change(lambda p: spots.add_session(p, value))

            out.append(ft.Row([new_profit, button("Add session", add, True)],
                              alignment=ft.MainAxisAlignment.CENTER))
            return out

        return draw

    def review(self, spot_id):
        def draw():
            spot = spots.get(spots.load(), spot_id)
            hands = spots.spot_hands(spot, gamelog.read())
            widths = [50, 70, 90, 70, 90]
            table = [cells(["BET", "FOLLOWED", "NET", "IGNORED", "NET"],
                           widths, DIM, True)]
            video = spots.game_of(spot)["mode"] == "video"
            for r in spots.bet_review(hands):
                if video and r["street"] != "flop":
                    continue  # one decision a hand: which cards to hold
                table.append(cells(
                    ["Hold" if video else r["street"].title(), r["followed"],
                     spots.usd(r["net_followed"], True), r["ignored"],
                     spots.usd(r["net_ignored"], True)], widths))
            recent = [
                cells([h["time"][:10], h["player"] or "—",
                       f"{h['flop']} {h['turn']} {h['river']}".strip() or "—",
                       h["net"] or "?"], [78, 50, 180, 50])
                for h in reversed(hands[-30:])
            ]
            return [
                self.top("BET REVIEW", self.dashboard(spot_id)),
                panel(*table),
                panel(text("LAST HANDS", 12, felt.TEXT, True), *recent),
            ]

        return draw

    def end_day(self):
        def draw():
            data = spots.load()
            today = datetime.now().strftime("%Y-%m-%d")
            sessions = [(p["name"], s) for p in data["spots"]
                        for s in p["sessions"] if s["date"] == today]
            total = sum(s["profit"] for _, s in sessions)
            folder = gamelog.PATH.parent / "snapshots"
            folder.mkdir(parents=True, exist_ok=True)
            spots.save(data, folder / f"{today}_spots.json")
            if gamelog.PATH.exists():
                (folder / f"{today}_hands.csv").write_bytes(
                    gamelog.PATH.read_bytes())
            return [
                felt.message_bar(
                    f"DAY  {today}",
                    f"Sessions today: {len(sessions)}   P/L: "
                    f"{spots.usd(total, True)}"),
                panel(*[cells([name, spots.usd(s["profit"], True)], [220, 100])
                        for name, s in sessions]
                      or [text("No session ended today.", 12, DIM)]),
                text(f"A copy of your data is in games/{folder.name}.", 12, DIM),
                buttons(button("Back", lambda: self.show(self.spot_list()), True)),
            ]

        return draw
