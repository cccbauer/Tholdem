import gamelog
import poker
from table import TableHand


def enter(hand, text):
    for t in text.split():
        hand.add_card(poker.card(t))


def test_full_hand_and_session_total():
    h = TableHand(ante=10)
    enter(h, "As Ad")
    h.decide(True)
    enter(h, "2h 5c 9d")
    h.decide(True)
    enter(h, "Jh")
    h.decide(False)
    enter(h, "3s Ks Kd")
    assert h.result.net == 30  # ante pushes, flop 20 + turn 10
    assert h.session == 30
    h.clear()
    assert h.cards == [] and h.session == 30


def test_cannot_run_ahead_of_a_decision_or_repeat_a_card():
    h = TableHand(10)
    h.decide(True)  # no cards yet
    enter(h, "As As Ad 2h")  # duplicate ignored, 2h waits for the decision
    assert h.cards == [poker.card("As"), poker.card("Ad")]
    assert h.stage == "hole"


def test_fold_and_undo():
    h = TableHand(ante=10)
    enter(h, "2s 7d")
    h.decide(False)
    assert h.done and h.session == -10
    h.undo()
    assert not h.done and h.session == 0 and h.ready_to_decide


def test_ante_locked_once_cards_are_in():
    h = TableHand(ante=10)
    h.set_ante(25)
    enter(h, "As")
    h.set_ante(100)
    assert h.ante == 25 and h.at_risk == 25


def test_chips_build_the_ante_up_to_the_maximum():
    assert poker.add_chip(0, 0.25) == 0.25
    assert poker.add_chip(390, 1000) == 1390
    assert poker.add_chip(1390, 0.25) is None
    assert poker.money(0.5, True) == "+0.50"
    assert poker.money(-1390) == "-1390"


def test_no_cards_until_an_ante_is_placed():
    h = TableHand()
    enter(h, "As")
    assert h.cards == []
    h.set_ante(0.25)
    enter(h, "2s 7d")
    h.decide(False)
    assert h.session == -0.25


def test_log_save_update_remove(tmp_path):
    path = tmp_path / "hands.csv"
    h = TableHand(1)
    enter(h, "As Ad")
    h.decide(True, True)
    enter(h, "2h 5c 9d")
    h.decide(False, True)
    enter(h, "Jh")
    h.decide(False, False)
    enter(h, "3s")
    h.declare("win")
    assert h.result.net == 2  # ante pushes, flop bet of 2 pays
    gamelog.save(h.record(), path)
    gamelog.save(h.record(), path)
    (row,) = gamelog.read(path)
    assert row["player"] == "As Ad" and row["net"] == "+2"
    assert (row["turn_choice"], row["turn_suggested"]) == ("check", "bet")
    h.undo()
    assert not h.done and h.session == 0
    gamelog.remove(h.id, path)
    assert gamelog.read(path) == []
