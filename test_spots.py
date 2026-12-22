import random

import pytest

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


def test_suggested_ante_keeps_a_hand_within_3_percent():
    assert spots.suggested_ante(41.67, 0.25) == 0.25
    assert spots.suggested_ante(1000, 0.25) == 6  # 1000 * 3% / 5
    assert spots.suggested_ante(999, 1) == 5  # rounded down to the chip
    assert spots.suggested_ante(5, 0.25) == 0.25  # never below one chip
    assert spots.bank_needed(0.25) == 41.67


def test_bank_warnings():
    assert spots.bank_warnings(42, 0.25, 4.2) == []
    assert "3% needs $41.67" in spots.bank_warnings(35, 0.25, 4)[0]
    low, one_hand = spots.bank_warnings(5.48, 0.25, 0.55)
    assert "Bank below $30.00" in low and "one full hand" in one_hand


def test_bank_follows_the_sessions():
    _, spot = make(1000)
    spots.apply_setup(spot, 30, 0.25, 50.0, 10, 0.25)
    assert spots.bank(spot) == 30 and spots.goal(spot)[0] == 15
    spots.add_session(spot, 5)
    assert spots.bank(spot) == 35


def test_video_poker_spots_keep_their_own_hands_and_sizes():
    data = {"active": None, "spots": []}
    holdem = spots.add_spot(data, "H", 100)
    video = spots.add_spot(data, "V", 100, game="video")
    rows = [hand("a", "+1"), hand("b", "-2", video["id"], mode="video"),
            hand("c", "+4", video["id"], mode="video")]
    assert spots.profit_of(spots.spot_hands(holdem, rows)) == 1
    assert spots.profit_of(spots.spot_hands(video, rows)) == 2
    # a round is one bet, with a $0.10 minimum
    assert spots.suggested_ante(41.67, 0.1, "video") == 1.2
    assert spots.suggested_ante(1, 0.1, "video") == 0.1
    assert spots.hand_risk(0.1, "video") == 0.1
    assert spots.bank_warnings(100, 0.1, 10, "video") == []
    assert spots.house_edge({"game": "video", "paytable": "Jacks or Better"}) \
        == pytest.approx(0.0046)
    assert spots.house_edge({"game": "holdem"}) == 0.0204
