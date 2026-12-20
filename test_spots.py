import random

import spots


def hand(hid, net, spot="", mode="table"):
    return {"id": hid, "net": net, "spot": spot, "mode": mode}


def make(capital=100.0):
    data = {"active": None, "spots": []}
    return data, spots.add_spot(data, "Main", capital)


def test_kick_out_closes_the_open_hands():
    _, spot = make()
    rows = [hand("a", "+1"), hand("b", "-3"), hand("c", ""),
            hand("p", "+9", mode="practice")]
    assert spots.current_capital(spot, rows) == 98
    session = spots.kick_out(spot, rows, saved=True)
    assert session["profit"] == -2 and session["hands"] == ["a", "b", "c"]
    assert spots.open_hands(spot, rows) == []
    assert spots.current_capital(spot, rows) == 98
    assert spots.kick_out(spot, rows, saved=True) is None


def test_deleting_a_session_does_not_reopen_its_hands():
    _, spot = make()
    rows = [hand("a", "+5")]
    session = spots.kick_out(spot, rows, saved=True)
    spots.delete_session(spot, session["id"])
    assert spots.open_hands(spot, rows) == []
    assert spots.current_capital(spot, rows) == 100


def test_hands_stay_with_their_spot():
    data, first = make()
    second = spots.add_spot(data, "Other", 50)
    rows = [hand("old", "+1"), hand("new", "+2", second["id"])]
    assert spots.current_capital(first, rows) == 101
    assert spots.current_capital(second, rows) == 52


def test_efficiency_history_and_statistics():
    _, spot = make()
    for profit in (10, -5, 0, 20):
        spots.add_session(spot, profit)
    spot["sessions"][2]["saved"] = False
    wins, losses, eff = spots.efficiency(spot)
    assert (wins, losses, round(eff)) == (2, 1, 67)
    assert [s["bank_end"] for s in spots.history(spot)] == [110, 105, 125]
    stats = spots.statistics(spot)
    assert stats["Total sessions"] == 3 and stats["Total growth"] == "+25.0%"
    assert (stats["Best streak"], stats["Worst streak"]) == (1, 1)


def test_goal_follows_efficiency():
    _, spot = make()
    assert spots.goal(spot) == (10, 2)  # no session yet: 20% of max loss
    spots.add_session(spot, 1)
    spots.add_session(spot, -1)
    assert spots.goal(spot) == (10, 10)  # EFF 50%: 1 to 1


def test_compound_matches_efficiency():
    rows = spots.compound(10, 100, 0.01, 70, random.Random(1))
    assert [r[1] for r in rows].count("W") == 7 and len(rows) == 10


def test_amounts():
    assert spots.number("$1,250.50") == 1250.5
    assert spots.number("-3", above_zero=False) == -3
    for bad in ("", "0", "-3", "abc", "inf", "nan"):
        assert spots.number(bad) is None
