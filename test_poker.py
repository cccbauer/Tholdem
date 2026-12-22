from itertools import combinations

import poker


def hand(text):
    return [poker.card(t) for t in text.split()]


def test_category_order():
    hands = [
        "As Kd 9h 7c 4s 3d 2h",
        "As Ad 9h 7c 4s 3d 2h",
        "As Ad 9h 9c 4s 3d 2h",
        "As Ad Ah 9c 4s 3d 2h",
        "5s 4d 3h 2c As 9d 9h",
        "As Js 9s 7s 4s 3d 2h",
        "As Ad Ah 9c 9s 3d 2h",
        "As Ad Ah Ac 4s 3d 2h",
        "9s 8s 7s 6s 5s Ad Ah",
    ]
    scores = [poker.evaluate(hand(h)) for h in hands]
    assert [s[0] for s in scores] == list(range(9))


def test_wheel_is_the_lowest_straight():
    wheel = poker.evaluate(hand("5s 4d 3h 2c As"))
    six = poker.evaluate(hand("6s 5d 4h 3c 2s"))
    assert wheel < six


def test_seven_cards_match_best_of_five():
    import random

    rng = random.Random(1)
    for _ in range(3000):
        cards = rng.sample(poker.DECK, 7)
        best = max(poker.evaluate(five) for five in combinations(cards, 5))
        assert poker.evaluate(cards) == best


def test_royal_flush_name():
    assert poker.hand_name(hand("As Ks Qs Js Ts")) == "Royal flush"


BETS = dict(ante=10, flop=20, turn=10, river=10)


def test_ante_pushes_below_a_straight():
    r = poker.settle(hand("As Ad"), hand("Ks Kd"), hand("2h 5c 9d Jh 3s"), **BETS)
    assert (r.ante, r.flop, r.turn, r.river) == (0, 20, 10, 10)


def test_ante_pays_with_a_straight():
    r = poker.settle(hand("6s 7d"), hand("Ks Kd"), hand("3h 4c 5d Jh 9s"), **BETS)
    assert r.net == 50


def test_loss_takes_everything():
    r = poker.settle(hand("Ks Kd"), hand("As Ad"), hand("2h 5c 9d Jh 3s"), **BETS)
    assert r.net == -50


def test_tie_pushes_everything():
    r = poker.settle(hand("2s 3d"), hand("2h 3c"), hand("As Ks Qd Jh Tc"), **BETS)
    assert r.net == 0


def test_fold_loses_only_the_ante():
    r = poker.settle(
        hand("2s 3d"), hand("As Ad"), hand("4h 5c 9d Jh Kc"),
        ante=10, flop=0, turn=0, river=0, folded=True,
    )
    assert r.net == -10


def test_fold_rule():
    assert poker.should_fold(hand("2s 7d"))
    assert poker.should_fold(hand("3d 2s"))
    assert not poker.should_fold(hand("2s 7s"))  # suited
    assert not poker.should_fold(hand("2s 8d"))
    assert not poker.should_fold(hand("2s 2d"))


def test_river_odds_are_exact_and_nuts_never_lose():
    o = poker.odds(hand("As Ks"), hand("Qs Js Ts 2d 3c"))
    assert o.exact and o.win == 1


def cards(text):
    return [poker.card(t) for t in text.split()]


def test_plan_bets_made_hands_that_use_your_cards():
    assert poker.plan_bet(cards("As 7d"), cards("Ah 9c 2s"))[0]
    assert not poker.plan_bet(cards("As Kd"), cards("7h 9c 2s"))[0]
    assert not poker.plan_bet(cards("As Kd"), cards("7h 7c 2s"))[0]  # board pair
    assert poker.plan_bet(cards("As 2d"), cards("7h 7c 2s"))[0]  # two pair


def test_plan_bets_draws_better_than_even_after_the_flop():
    big = cards("Jh Th"), cards("9h 8h 2c")  # open straight flush draw
    assert poker.draw_chance(*big) > 0.5 and poker.plan_bet(*big)[0]
    assert not poker.plan_bet(cards("Ah 3h"), cards("9h 8h Kc"))[0]  # flush only


def test_describe_names_the_ranks():
    assert poker.describe(cards("Ks Kd 4h 4c 9s")) == "Two pair, Kings and 4s"
    assert poker.describe(cards("Ah 2d 3h 4c 5s")) == "Straight to the 5"
    assert poker.describe(cards("7s 7d 7h 2c 2s Ad Kd")) == "Full house, 7s over 2s"
    assert poker.describe(cards("As Ks Qs Js Ts")) == "Royal flush"
