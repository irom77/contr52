"""Positions and a full board used by several tests."""

import random

from creole import server as wire

from contr52.position import parse

SEATS = "NESW"
# API §8, board 7: dealer North, NS vulnerable, 4S by North.
HANDS = {"N": "AKQ82.AJ4.KT9.76", "E": "J9.KQ98.876.J432", "S": "T73.762.A54.Q985", "W": "654.T53.QJ32.AKT"}
CTX = "1S--2S--4S------"


def ask(hand, ctx, dealer="N", vul="NS", **more):
    turn = SEATS[(SEATS.index(dealer) + len(ctx) // 2) % 4]
    return parse("bid", dict(hand=hand, ctx=ctx, dealer=dealer, vul=vul, seat=turn, **more))


def card_position(seat, played, ctx=CTX, hands=HANDS, dummy="S"):
    params = dict(hand=hands[seat], seat=seat, dealer="N", vul="NS", ctx=ctx, played=played)
    if played:
        params["dummy"] = hands[dummy]
    return parse("play" if played else "lead", params)


def names(cards):
    return {wire.card_name(c) for c in cards}


def pbn(cards):
    return ".".join("".join(wire.RANKS[c % 13] for c in sorted(cards) if c // 13 == s) for s in range(4))


def random_hands(rng: random.Random):
    deck = list(range(52))
    rng.shuffle(deck)
    return [sorted(deck[i * 13:i * 13 + 13]) for i in range(4)]


def auctions(robot, seeds):
    """Bid whole random deals with one robot in all seats; yields (position, bid)."""
    for seed in seeds:
        rng = random.Random(seed)
        hands, dealer, vul = random_hands(rng), rng.randrange(4), rng.choice(["None", "NS", "EW", "All"])
        ctx = ""
        while not wire.check_auction(wire.parse_calls(ctx)).ended:
            seat = (dealer + len(ctx) // 2) % 4
            p = ask(pbn(hands[seat]), ctx, SEATS[dealer], vul)
            bid = robot.bid(p)
            yield p, bid
            ctx += wire.bid_token(bid.call)
