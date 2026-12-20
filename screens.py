"""The spot, session, graph and growth screens."""

import csv
from datetime import datetime

import flet as ft

import felt
import gamelog
import spots

GREEN, RED, DIM = "#7ee787", "#ff8a80", "#d5e8e2"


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
    or None to go back to the table. leave_hand() puts away the current hand."""

    def __init__(self, page, show, leave_hand):
        self.page = page
        self.show = show
        self.leave_hand = leave_hand
        self.goal_shown = set()  # (spot, session number) already congratulated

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
        wins, losses, eff = spots.efficiency(spot)
        hands = spots.hand_stats(spots.spot_hands(spot, rows))
        limit, target = spots.goal(spot)
        alert = []
        if open_rows and limit and live <= -limit:
            alert = [text("STOP LOSS reached. Kick out.", 15, RED, True)]
        elif open_rows and target and live >= target:
            alert = [text("GOAL reached. Kick out.", 15, GREEN, True)]
        return panel(
            ft.Row(
                [text(f"{spot['name']}  ·  Capital {spots.usd(current)}",
                      15, bold=True),
                 button("SPOTS", lambda: self.show(self.spot_list()))],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            text(f"P/L {spots.usd(total, True)} "
                 f"({spots.pct(total / spot['capital'] * 100)})",
                 14, color_of(total), True),
            text(f"EFF {'–' if eff is None else f'{eff:.0f}%'}  "
                 f"sessions W:{wins} L:{losses}   ·   hands W:{hands['wins']} "
                 f"L:{hands['losses']} P:{hands['pushes']}", 12, felt.TEXT, True),
            text(f"Session {spots.usd(live, True)}  ·  {len(open_rows)} hands  ·  "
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
        """actions: (label, background, handler). Every button closes it."""

        def run(handler):
            def clicked(_):
                self.page.pop_dialog()
                if handler:
                    handler()

            return clicked

        self.page.show_dialog(ft.AlertDialog(
            modal=True, bgcolor="#1e1e1e",
            title=text(title, 18, color, True, text_align=ft.TextAlign.CENTER),
            content=ft.Column(
                [ft.Divider(color="#444444"), *lines],
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            actions=[
                ft.Button(
                    content=label, on_click=run(handler),
                    style=ft.ButtonStyle(bgcolor=background, color="white"),
                )
                for label, background, handler in actions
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
                "KICK OUT", "#3498db",
                [text("No hands in this session yet.", 14)],
                [("OK", "#555555", None)])

        def end(saved):
            self.leave_hand()
            fresh = spots.load()
            spots.kick_out(spots.get(fresh, spot_id), gamelog.read(), saved)
            spots.save(fresh)
            self.show(self.spot_list())

        stats = spots.hand_stats(hands)
        self.popup(
            f"SUMMARY  {spot['name']}", "#3498db",
            [
                *self.session_figures(spot, hands)[2],
                text(f"{len(hands)} hand{'' if len(hands) == 1 else 's'} this session"
                     f"  ·  W:{stats['wins']} "
                     f"L:{stats['losses']} P:{stats['pushes']}", 11, "#b39ddb"),
            ],
            [("CANCEL", "#c0392b", None),
             ("SKIP", "#555555", lambda: end(False)),
             ("SAVE", "#27ae60", lambda: end(True))])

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
                "STOP LOSS", "#ff4444",
                [
                    text(f"Session loss limit reached "
                         f"({spot['max_loss_pct']:g}% of bank, "
                         f"{spots.usd(limit)}).", 13, "#ff4444"),
                    *figures,
                    text("Saved to history", 13, "#2ecc71"),
                ],
                [("CLOSE LINEUP", "#c0392b", close)])
            return

        key = (spot["id"], len(spot["sessions"]))
        if target and profit >= target and key not in self.goal_shown:
            self.goal_shown.add(key)
            self.popup(
                "CONGRATULATIONS", "#2ecc71",
                [
                    text("Goal achieved!", 15, "#2ecc71", True),
                    text(f"Goal:  +{spots.usd(target)} "
                         f"(+{target / start * 100:.1f}%)", 14),
                    text(f"Current: {spots.pct(profit / start * 100)}", 14,
                         "#2ecc71", True),
                    text(f"Profit:  {spots.usd(profit)}", 20, "#2ecc71", True),
                    text("It's recommended to exit while ahead.", 12,
                         "#f39c12", italic=True),
                ],
                [("EXIT & SAVE", "#27ae60",
                  lambda: self.kick_out(spot["id"])),
                 ("CONTINUE", "#d68910", None)])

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
                label = (f"{spot['name']}  |  "
                         f"{spots.usd(spots.current_capital(spot, rows))}"
                         + ("" if eff is None else f"  |  EFF:{eff:.0f}%"))

                def open_spot(spot_id=spot["id"]):
                    self.leave_hand()
                    fresh = spots.load()
                    fresh["active"] = spot_id
                    spots.save(fresh)
                    self.show(None)

                out.append(panel(
                    text(label, 14, GREEN if eff is None or eff >= 50 else RED,
                         True),
                    buttons(
                        button("PLAY", open_spot, True),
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
        data = spots.load()
        spot = spots.get(data, spot_id)
        name = field("Spot name", spot["name"] if spot else "")
        capital = field("Start capital ($)",
                        f"{spot['capital']:g}" if spot else "")
        limit = field("Max loss per session (% of capital)",
                      f"{spot['max_loss_pct'] if spot else spots.DEFAULT_MAX_LOSS_PCT:g}")
        confirm = {"delete": False}

        def submit():
            money, percent = spots.number(capital.value), spots.number(limit.value)
            capital.error = None if money else "Enter an amount above 0"
            limit.error = None if percent and percent <= 100 else "1 to 100"
            if capital.error or limit.error:
                return self.show(draw)
            fresh = spots.load()
            title = (name.value or "").strip() or "My table"
            target = spots.get(fresh, spot_id)
            if target:
                target.update(name=title, capital=money, max_loss_pct=percent)
            else:
                self.leave_hand()
                spots.add_spot(fresh, title, money, percent)
            spots.save(fresh)
            self.show(None)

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
            back = self.spot_list() if data["spots"] else None
            return [
                self.top("EDIT SPOT" if spot else "NEW SPOT", back)
                if data["spots"] else felt.header(),
                name, capital, limit,
                buttons(button("SAVE" if spot else "Start", submit, True)),
                *extra,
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
                table.append(cells(
                    [i, s["date"], spots.usd(s["profit"], True),
                     spots.usd(s["bank_end"]), spots.pct(s["pct"])],
                    widths, ["white", "white", c, "white", c]))
            if not sessions:
                table.append(text("No sessions saved yet: KICK OUT, then SAVE.",
                                  12, DIM))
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
            for r in spots.bet_review(hands):
                table.append(cells(
                    [r["street"].title(), r["followed"],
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
