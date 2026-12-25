"""The five facts we need from every insurance paper."""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Policy(BaseModel):
    # The descriptions are also sent to Document AI, so it knows what to look for.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    insurer: str = Field(min_length=1, description="Name of the insurance company")
    policy_number: str = Field(min_length=1, description="Insurance policy number")
    premium: Decimal = Field(gt=0, description="Premium paid or renewal premium in rupees. Not the sum insured")
    discount_percent: Decimal = Field(
        ge=0, le=100, description="Discount in percent. 0 if the paper says the discount is not applied"
    )
    expiry_date: date = Field(description="Date the policy ends, as YYYY-MM-DD")

    @field_validator("premium", mode="before")
    @classmethod
    def allow_commas(cls, value):
        """You may type 9,200."""
        return value.replace(",", "") if isinstance(value, str) else value
