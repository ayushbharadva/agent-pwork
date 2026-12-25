"""Find what changed between two policies. Plain Python, no AI, so the maths is always right."""

from decimal import Decimal

from pydantic import BaseModel

from app.policy import Policy


class Changes(BaseModel):
    insurer: str
    policy_number: str
    old_premium: Decimal
    new_premium: Decimal
    old_discount: Decimal
    new_discount: Decimal

    @property
    def premium_change(self) -> Decimal:
        return self.new_premium - self.old_premium

    @property
    def premium_change_percent(self) -> Decimal:
        return round(self.premium_change / self.old_premium * 100, 1)

    @property
    def discount_removed(self) -> bool:
        return self.old_discount > 0 and self.new_discount == 0

    @property
    def worth_asking(self) -> bool:
        """Only a change that costs you money needs an email."""
        return self.premium_change > 0 or self.new_discount < self.old_discount

    def lines(self) -> list[str]:
        """The changes in simple sentences. The email is written from these."""
        return list(self.by_field().values())

    def by_field(self) -> dict[str, str]:
        """The same sentences, each with the name of the field it is about."""
        lines = {}
        if self.premium_change:
            direction = "up" if self.premium_change > 0 else "down"
            lines["premium"] = (
                f"Premium went {direction} by {rupees(abs(self.premium_change))} "
                f"({percent(abs(self.premium_change_percent))}): "
                f"from {rupees(self.old_premium)} to {rupees(self.new_premium)}"
            )
        if self.discount_removed:
            old = percent(self.old_discount)
            lines["discount_percent"] = f"Discount is missing: it was {old}, now it is not applied"
        elif self.new_discount != self.old_discount:
            old, new = percent(self.old_discount), percent(self.new_discount)
            lines["discount_percent"] = f"Discount changed: from {old} to {new}"
        return lines


def compare(old: Policy, new: Policy) -> Changes:
    if old.policy_number != new.policy_number:
        raise ValueError(f"These are two different policies: {old.policy_number} and {new.policy_number}")
    return Changes(
        insurer=new.insurer,
        policy_number=new.policy_number,
        old_premium=old.premium,
        new_premium=new.premium,
        old_discount=old.discount_percent,
        new_discount=new.discount_percent,
    )


def percent(number: Decimal) -> str:
    """10.0 becomes 10%, and 17.9 stays 17.9%."""
    return f"{number.normalize():f}%"


def rupees(amount: Decimal) -> str:
    """Indian style commas: 125000 becomes ₹1,25,000."""
    whole, _, paise = f"{amount:f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = ",".join([*groups, tail])
    return f"₹{text}.{paise.ljust(2, '0')}" if paise.strip("0") else f"₹{text}"
