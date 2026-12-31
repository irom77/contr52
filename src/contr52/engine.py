"""Answers one Seat Robot API request with a robot, and refuses to send an illegal answer."""

from collections.abc import Mapping

from creole import server as wire

from contr52.position import parse
from contr52.robots import Robot, legal_calls, legal_cards


class IllegalAnswer(RuntimeError):
    """The robot chose something the rules do not allow: an error, never sent to the table."""


class Engine:
    def __init__(self, robot: Robot):
        self.robot = robot

    def answer(self, endpoint: str, params: Mapping[str, str]) -> dict[str, object]:
        p = parse(endpoint, params)
        if endpoint == "bid":
            bid = self.robot.bid(p)
            if bid.call not in legal_calls(p):
                raise IllegalAnswer(f"{self.robot.name} chose {wire.bid_token(bid.call)}, which is not legal")
            return {"bid": wire.bid_token(bid.call), "explanation": bid.explanation, "alert": bid.alert,
                    "model": self.robot.name}
        passed_out = wire.contract_from_calls(list(p.calls), p.dealer) is None
        if endpoint == "play" and (len(p.played) == 52 or passed_out):
            return {"boardOver": True}
        legal = legal_cards(p)
        card = self.robot.card(p)
        if card not in legal:
            raise IllegalAnswer(f"{self.robot.name} chose {wire.card_name(card)}, which is not legal")
        return {"card": wire.card_name(card), "model": self.robot.name}
