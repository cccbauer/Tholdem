import pytest

import poker
import videopoker as vp


def cards(text):
    return [poker.card(t) for t in text.split()]


def name(text, table="Jacks or Better"):
    return vp.name_of(cards(text), table)


def test_jacks_or_better_hands():
    t = "Jacks or Better"
    assert name("As Ks Qs Js Ts", t) == "Royal Flush"
    assert name("9h 8h 7h 6h 5h", t) == "Straight Flush"
    assert name("Ah 2h 3h 4h 5h", t) == "Straight Flush"  # ace low
    assert name("9s 9h 9d 9c 2s", t) == "Four of a Kind"
    assert name("Ks Kh Kd 6s 6c", t) == "Full House"
    assert name("Qc Tc 9c 6c 3c", t) == "Flush"
    assert name("9c 8h 7s 6d 5h", t) == "Straight"
    assert name("Ac 2h 3s 4d 5h", t) == "Straight"
    assert name("Qs Kh Ac 2d 3h", t) == ""  # not a wrap-around straight
    assert name("As Ad Kh Kc 7c", t) == "Two Pairs"
    assert name("As Ad Kh 8c 7c", t) == "Jacks or Better"
    assert name("Js Jd 8h 5c 3c", t) == "Jacks or Better"
    assert name("Ts Td 8h 5c 3c", t) == ""  # tens pay only on Tens or Better
    assert name("Ts Td 8h 5c 3c", "Tens or Better") == "Tens or Better"
    assert vp.payout(cards("As Ks Qs Js Ts"), t) == 800
    assert vp.payout(cards("2s 5d 8h Jc Ks"), t) == 0


def test_tens_or_better_pays_twenty_for_four_of_a_kind():
    assert vp.payout(cards("9s 9h 9d 9c 2s"), "Tens or Better") == 20
    assert vp.payout(cards("Ks Kh Kd 6s 6c"), "Tens or Better") == 6


def test_bonus_poker_four_of_a_kind():
    t = "Bonus Poker"
    assert vp.payout(cards("As Ah Ad Ac 5s"), t) == 80
    assert vp.payout(cards("3s 3h 3d 3c 9s"), t) == 40
    assert vp.payout(cards("9s 9h 9d 9c 2s"), t) == 25
    assert vp.payout(cards("Ks Kh Kd 6s 6c"), t) == 8


def test_double_double_bonus_kickers():
    t = "Double Double Bonus"
    assert vp.payout(cards("As Ah Ad Ac 3s"), t) == 400
    assert vp.payout(cards("As Ah Ad Ac 5s"), t) == 160
    assert vp.payout(cards("4s 4h 4d 4c As"), t) == 160
    assert vp.payout(cards("2s 2h 2d 2c 3s"), t) == 160
    assert vp.payout(cards("4s 4h 4d 4c Ks"), t) == 80
    assert vp.payout(cards("9s 9h 9d 9c As"), t) == 50
    assert vp.payout(cards("As Ad Kh Kc 7c"), t) == 1  # two pairs pay 1
    assert vp.payout(cards("Ks Kh Kd 6s 6c"), t) == 9


def test_deuces_wild_hands():
    t = "Deuces Wild"
    assert name("As Ks Qs Js Ts", t) == "Natural Royal Flush"
    assert name("2d 2s 2h 2c 9d", t) == "Four Deuces"
    assert name("As Ks Qs 2d Ts", t) == "Wild Royal Flush"
    assert name("2d 2s Ks Qs Ts", t) == "Wild Royal Flush"
    assert name("3s 3d 3h 2c 2d", t) == "Five of a Kind"
    assert name("9h 8h 7h 6h 5h", t) == "Straight Flush"
    assert name("9h 8h 7h 2c 5h", t) == "Straight Flush"
    assert name("Ah 2c 3h 4h 5h", t) == "Straight Flush"  # deuce as the 2
    assert name("Ah 2c 3h 4h 6h", t) == "Flush"  # no straight with the gap
    assert name("9s 9h 9d 2c 5s", t) == "Four of a Kind"
    assert name("9s 9h 5d 5c 2s", t) == "Full House"
    assert name("9s 9h 9d 5c 5s", t) == "Full House"
    assert name("Qc Tc 9c 6c 2d", t) == "Flush"
    assert name("9c 8h 7s 2d 5h", t) == "Straight"
    assert name("As Kh Qd 2d Tc", t) == "Straight"  # ace high through a deuce
    assert name("As 2h 3d 4d 5c", t) == "Straight"  # ace low
    assert name("9s 9h 2d 6c 5s", t) == "Three of a Kind"
    assert name("9s 9h 8d 6c 5s", t) == ""  # one pair pays nothing
    assert name("Ks Qh 2d 9c 5s", t) == ""
    assert vp.payout(cards("2d 2s 2h 3c 9d"), t) == 4  # four of a kind


def test_the_best_hold_matches_known_values():
    vp.warm_up()
    best = vp.best_holds(cards("Ks Kh 7s 4s 2s"), "Jacks or Better", 2)
    assert best[0][0] == (0, 1) and best[0][1] == pytest.approx(1.537, abs=0.001)
    # low pair against a four-flush: the flush wins
    low = vp.hold_values(cards("5s 5h 9s 3s 2s"), "Jacks or Better")
    assert low[(0, 1)] == pytest.approx(0.824, abs=0.001)
    assert low[(0, 2, 3, 4)] == pytest.approx(1.149, abs=0.001)
    # three to a royal beats the lone high card
    royal = vp.hold_values(cards("Kh Qh Jh 7d 2c"), "Jacks or Better")
    assert royal[(0, 1, 2)] == pytest.approx(1.533, abs=0.001)
    # a made hand is worth exactly its pay
    done = vp.hold_values(cards("9h 8h 7h 6h 5h"), "Jacks or Better")
    assert max(done.values()) == 50 and done[(0, 1, 2, 3, 4)] == 50


def test_final_cards_keep_held_positions():
    assert vp.final_cards([10, 11, 12, 13, 14], (1, 3), [0, 1, 2]) == [0, 11, 1, 13, 2]


def test_a_hand_from_deal_to_result():
    hand = vp.VideoHand("Jacks or Better", bet=0.10)
    for c in cards("Ks Kh 7s 4s 2s"):
        hand.add_card(c)
    assert hand.stage == "hold" and hand.to_draw == 5
    hand.advice = [((0, 1), 1.537)]
    hand.hold_suggested()
    assert hand.followed() and hand.to_draw == 3
    hand.confirm()
    assert hand.stage == "draw"
    for c in cards("Kd 9c 3h"):
        hand.add_card(c)
    assert hand.done
    assert hand.final == cards("Ks Kh Kd 9c 3h")
    name, mult, net = hand.result
    assert (name, mult, net) == ("Three of a Kind", 3.0, 0.2)
    hand.undo()  # back to entering the last card
    assert hand.stage == "draw" and len(hand.drawn) == 2


def test_declaring_how_a_hand_ended():
    def at_draw(table="Jacks or Better", bet=0.5):
        hand = vp.VideoHand(table, bet)
        for c in cards("Ks Kh 7s 4s 2s"):
            hand.add_card(c)
        hand.advice = [((0, 1), 1.537)]
        hand.hold_suggested()
        hand.confirm()
        return hand

    hand = at_draw()
    hand.declare("Two Pairs")
    assert hand.done and hand.declared and hand.final == []
    assert hand.result == ("Two Pairs", 2.0, 0.5)
    hand.undo()
    assert hand.stage == "draw" and not hand.declared and hand.result is None
    hand.declare()
    assert hand.result == ("", 0.0, -0.5)
    deuces = at_draw("Deuces Wild", 1)
    deuces.declare("Five of a Kind")
    assert deuces.result == ("Five of a Kind", 15.0, 14.0)
    other = vp.VideoHand(bet=1)
    other.declare("Flush")  # nothing dealt yet: ignored
    assert not other.done


def test_no_cards_without_a_bet_and_no_repeats():
    hand = vp.VideoHand(bet=0)
    hand.add_card(0)
    assert hand.dealt == []
    hand.set_bet(0.1)
    hand.add_card(0)
    hand.add_card(0)
    assert hand.dealt == [0]


def test_losing_hand_loses_the_bet():
    hand = vp.VideoHand("Jacks or Better", bet=1)
    for c in cards("2s 5d 8h Jc Ks"):
        hand.add_card(c)
    hand.advice = [((), 0.36)]
    hand.confirm()  # nothing held: draw five
    for c in cards("3d 6h 9c Qd Ah"):
        hand.add_card(c)
    assert hand.result == ("", 0.0, -1.0)
